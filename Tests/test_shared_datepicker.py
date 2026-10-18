from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from Qgis import convertion
from Utils import utils


class _FakeRadarGroup:
    def __init__(self, name: str) -> None:
        self._name = name
        self._children: list["_FakeRadarGroup"] = []

    def name(self) -> str:
        return self._name

    def children(self) -> list["_FakeRadarGroup"]:
        return list(self._children)

    def addGroup(self, name: str) -> "_FakeRadarGroup":
        group = _FakeRadarGroup(name)
        self._children.append(group)
        return group


class SharedDatePickerTests(unittest.TestCase):
    def test_format_picker_date_uses_fixed_2026_year(self) -> None:
        self.assertEqual(utils.format_picker_date(1, 1), "01.01.2026")

    def test_format_picker_date_rejects_invalid_2026_day(self) -> None:
        with self.assertRaises(ValueError):
            utils.format_picker_date(29, 2)

    def test_default_picker_date_uses_todays_month_and_day(self) -> None:
        self.assertEqual(
            utils.get_default_picker_date(date(2026, 5, 13)),
            date(2026, 5, 13),
        )

    def test_default_picker_date_clamps_invalid_leap_day(self) -> None:
        self.assertEqual(
            utils.get_default_picker_date(date(2024, 2, 29)),
            date(2026, 2, 28),
        )

    def test_move_picker_date_crosses_month_boundary(self) -> None:
        self.assertEqual(
            utils.move_picker_date(date(2026, 1, 31), "right"),
            date(2026, 2, 1),
        )

    def test_move_picker_date_clamps_to_2026_bounds(self) -> None:
        self.assertEqual(
            utils.move_picker_date(date(2026, 1, 1), "left"),
            date(2026, 1, 1),
        )
        self.assertEqual(
            utils.move_picker_date(date(2026, 12, 31), "right"),
            date(2026, 12, 31),
        )

    def test_prompt_for_date_supports_arrow_navigation(self) -> None:
        keys = iter(["right", "right", "down", "enter"])
        printed: list[str] = []

        selected_date = utils.prompt_for_date(
            key_reader=lambda: next(keys),
            print_func=printed.append,
            clear_func=lambda: None,
            title="Weather date picker",
            result_label="Using weather date",
            default_date=date(2026, 5, 13),
        )

        self.assertEqual(selected_date, "22.05.2026")
        self.assertTrue(any("Use arrow keys" in line for line in printed))
        self.assertIn("Using weather date: 22.05.2026", printed)

    def test_prompt_for_date_returns_none_on_back_key(self) -> None:
        printed: list[str] = []

        selected_date = utils.prompt_for_date(
            key_reader=lambda: "back",
            print_func=printed.append,
            clear_func=lambda: None,
            default_date=date(2026, 5, 13),
        )

        self.assertIsNone(selected_date)
        self.assertIn("Going back.", printed)

    def test_prompt_for_date_fallback_defaults_to_todays_date(self) -> None:
        answers = iter(["", ""])
        printed: list[str] = []

        selected_date = utils.prompt_for_date_fallback(
            input_func=lambda _prompt: next(answers),
            print_func=printed.append,
            title="Weather date picker",
            result_label="Using weather date",
            default_date=date(2026, 5, 13),
        )

        self.assertEqual(selected_date, "13.05.2026")
        self.assertIn("Using weather date: 13.05.2026", printed)

    def test_prompt_for_date_fallback_returns_none_on_back(self) -> None:
        printed: list[str] = []

        selected_date = utils.prompt_for_date_fallback(
            input_func=lambda _prompt: "b",
            print_func=printed.append,
            default_date=date(2026, 5, 13),
        )

        self.assertIsNone(selected_date)
        self.assertIn("Going back.", printed)

    def test_prompt_for_date_fallback_reprompts_invalid_day_for_month(self) -> None:
        answers = iter(["2", "29", "28"])
        printed: list[str] = []

        selected_date = utils.prompt_for_date_fallback(
            input_func=lambda _prompt: next(answers),
            print_func=printed.append,
            default_date=date(2026, 5, 13),
        )

        self.assertEqual(selected_date, "28.02.2026")
        self.assertIn("Please enter a number between 1 and 28, or b to go back.", printed)


class RadarTimingTests(unittest.TestCase):
    def test_get_30_minutes_times_aligns_to_previous_half_hour(self) -> None:
        local_tz = timezone(timedelta(hours=2))
        base = datetime(2026, 5, 10, 9, 15, 27, tzinfo=local_tz)

        self.assertEqual(
            convertion.get_30_minutes_times(base),
            [
                "2026-05-10T07:00:00Z",
                "2026-05-10T06:30:00Z",
                "2026-05-10T06:00:00Z",
                "2026-05-10T05:30:00Z",
                "2026-05-10T05:00:00Z",
                "2026-05-10T04:30:00Z",
                "2026-05-10T04:00:00Z",
            ],
        )

    def test_build_last_3_hours_group_name_uses_local_window_bounds(self) -> None:
        local_tz = timezone(timedelta(hours=2))
        base = datetime(2026, 5, 10, 9, 15, 27, tzinfo=local_tz)

        group_name = convertion.build_last_3_hours_group_name(convertion.get_30_minutes_times(base))

        self.assertEqual(group_name, "radar_last_3_hours06-00-09-00")

    def test_download_last_3h_radar_images_prints_full_url(self) -> None:
        printed: list[str] = []
        timestamp = "2026-05-13T10:30:00Z"
        expected_url = f"{convertion.RADAR_API_URL}&time={timestamp}"

        with (
            patch.object(convertion, "_ensure_dir"),
            patch.object(convertion.time, "sleep"),
            patch.object(convertion.urllib.request, "urlretrieve") as urlretrieve,
            patch.object(convertion.os.path, "exists", return_value=True),
            patch("builtins.print", side_effect=printed.append),
        ):
            saved_files = convertion.download_last_3h_radar_images([timestamp])

        self.assertEqual(urlretrieve.call_args.args[0], expected_url)
        self.assertTrue(any(expected_url in line for line in printed))
        self.assertEqual(len(saved_files), 1)

    def test_download_radar_image_prints_full_url(self) -> None:
        printed: list[str] = []

        with (
            patch.object(convertion, "_ensure_dir"),
            patch.object(convertion.urllib.request, "urlretrieve"),
            patch.object(convertion.os.path, "exists", return_value=True),
            patch.object(convertion, "overlay", None),
            patch("builtins.print", side_effect=printed.append),
        ):
            downloaded_path = convertion.download_radar_image()

        self.assertEqual(downloaded_path, convertion.SRC)
        self.assertTrue(any(convertion.RADAR_API_URL in line for line in printed))

    def test_add_last_3_hours_temporal_layers_saves_under_prod_weather_group(self) -> None:
        timestamps = [
            "2026-05-10T07:00:00Z",
            "2026-05-10T06:30:00Z",
            "2026-05-10T06:00:00Z",
            "2026-05-10T05:30:00Z",
            "2026-05-10T05:00:00Z",
            "2026-05-10T04:30:00Z",
            "2026-05-10T04:00:00Z",
        ]
        final_tifs = [r"C:\temp\0510_0600.tif", r"C:\temp\0510_0900.tif"]
        root = _FakeRadarGroup("root")
        fake_project = Mock()
        fake_project.layerTreeRoot.return_value = root
        fake_project.write.return_value = True

        with (
            patch.object(convertion, "load_project", return_value=fake_project) as mocked_load_project,
            patch.object(convertion, "add_temporal_rasters_to_project", return_value=2) as mocked_add_temporal,
        ):
            result = convertion.add_last_3_hours_temporal_layers(
                final_tifs,
                timestamps,
                project_path=r"C:\repo\geosint.qgz",
            )

        self.assertEqual(result, 2)
        mocked_load_project.assert_called_once_with(r"C:\repo\geosint.qgz")
        mocked_add_temporal.assert_called_once_with(
            fake_project,
            "Prod/Weather/radar_last_3_hours06-00-09-00",
            file_paths=final_tifs,
            clear_existing_group=False,
        )
        fake_project.write.assert_called_once_with()

    def test_add_last_3_hours_temporal_layers_uses_actual_generated_window_for_group_name(self) -> None:
        requested_timestamps = [
            "2026-05-10T07:00:00Z",
            "2026-05-10T06:30:00Z",
            "2026-05-10T06:00:00Z",
            "2026-05-10T05:30:00Z",
            "2026-05-10T05:00:00Z",
            "2026-05-10T04:30:00Z",
            "2026-05-10T04:00:00Z",
        ]
        final_tifs = [
            r"C:\temp\0510_0900.tif",
            r"C:\temp\0510_0830.tif",
            r"C:\temp\0510_0800.tif",
            r"C:\temp\0510_0730.tif",
            r"C:\temp\0510_0700.tif",
            r"C:\temp\0510_0630.tif",
        ]
        root = _FakeRadarGroup("root")
        fake_project = Mock()
        fake_project.layerTreeRoot.return_value = root
        fake_project.write.return_value = True

        with (
            patch.object(convertion, "load_project", return_value=fake_project),
            patch.object(convertion, "add_temporal_rasters_to_project", return_value=6) as mocked_add_temporal,
        ):
            convertion.add_last_3_hours_temporal_layers(final_tifs, requested_timestamps)

        mocked_add_temporal.assert_called_once_with(
            fake_project,
            "Prod/Weather/radar_last_3_hours06-30-09-00",
            file_paths=final_tifs,
            clear_existing_group=False,
        )

    def test_add_last_3_hours_temporal_layers_preserves_existing_time_window_group(self) -> None:
        timestamps = [
            "2026-05-10T07:00:00Z",
            "2026-05-10T06:30:00Z",
            "2026-05-10T06:00:00Z",
            "2026-05-10T05:30:00Z",
            "2026-05-10T05:00:00Z",
            "2026-05-10T04:30:00Z",
            "2026-05-10T04:00:00Z",
        ]
        final_tifs = [r"C:\temp\0510_0600.tif", r"C:\temp\0510_0900.tif"]
        root = _FakeRadarGroup("root")
        prod_group = root.addGroup("Prod")
        weather_group = prod_group.addGroup("Weather")
        weather_group.addGroup("radar_last_3_hours06-00-09-00")
        weather_group.addGroup("radar_last_3_hours06-00-09-00_02")

        fake_project = Mock()
        fake_project.layerTreeRoot.return_value = root
        fake_project.write.return_value = True

        with (
            patch.object(convertion, "load_project", return_value=fake_project),
            patch.object(convertion, "add_temporal_rasters_to_project", return_value=2) as mocked_add_temporal,
        ):
            result = convertion.add_last_3_hours_temporal_layers(final_tifs, timestamps)

        self.assertEqual(result, 2)
        mocked_add_temporal.assert_called_once_with(
            fake_project,
            "Prod/Weather/radar_last_3_hours06-00-09-00_03",
            file_paths=final_tifs,
            clear_existing_group=False,
        )

    def test_process_last_3h_images_reuses_canonical_slot_filename(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            src_png = os.path.join(temp_dir, "radar_20260510T070000Z.png")
            existing_final = os.path.join(temp_dir, "0510_0900.tif")
            with open(src_png, "wb") as handle:
                handle.write(b"png")
            with open(existing_final, "wb") as handle:
                handle.write(b"old")

            with (
                patch.object(convertion, "RADAR_LAST_3_HOURS_DIR", temp_dir),
                patch.object(convertion, "overlay", None),
                patch.object(convertion, "apply_gcps", return_value=True),
                patch.object(convertion, "reproject", return_value=True),
            ):
                generated_tifs = convertion.process_last_3h_images([src_png])

        self.assertEqual(generated_tifs, [existing_final])


class RadarConversionWorkflowTests(unittest.TestCase):
    def test_main_updates_last_3_hours_project_group(self) -> None:
        timestamps = [
            "2026-05-10T07:00:00Z",
            "2026-05-10T06:30:00Z",
            "2026-05-10T06:00:00Z",
            "2026-05-10T05:30:00Z",
            "2026-05-10T05:00:00Z",
            "2026-05-10T04:30:00Z",
            "2026-05-10T04:00:00Z",
        ]
        fake_qgs = Mock()

        with (
            patch.object(convertion, "get_30_minutes_times", return_value=timestamps),
            patch.object(convertion, "download_last_3h_radar_images", return_value=[r"C:\temp\radar_1.png"]),
            patch.object(convertion, "initialize_qgis_application", return_value=fake_qgs),
            patch.object(convertion, "process_last_3h_images", return_value=[r"C:\temp\0510_0600.tif"]),
            patch.object(convertion, "cleanup_radar_intermediates"),
            patch.object(convertion, "add_last_3_hours_temporal_layers", return_value=1) as mocked_add_layers,
            patch.object(convertion, "download_radar_image", return_value=r"C:\temp\radar_image.png"),
            patch.object(convertion, "apply_gcps", return_value=True),
            patch.object(convertion, "reproject", return_value=True),
            patch.object(convertion, "archive_final", return_value=True),
            patch.object(convertion, "cleanup_temp_files"),
        ):
            convertion.main()

        mocked_add_layers.assert_called_once_with([r"C:\temp\0510_0600.tif"], timestamps)
        fake_qgs.exitQgis.assert_called_once_with()
