from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from Qgis import convertion
from Utils import utils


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
