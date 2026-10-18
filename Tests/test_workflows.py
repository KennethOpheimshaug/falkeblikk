from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Tests import REPO_ROOT
from Utils import paths
import main


class WorkflowDefinitionTests(unittest.TestCase):
    def test_home_menu_exposes_run_tests_entry(self) -> None:
        run_tests_item = next((item for item in main.MAIN_MENU.items if item.label == "Run tests"), None)

        self.assertIsNotNone(run_tests_item)
        self.assertEqual(run_tests_item.label, "Run tests")
        self.assertEqual(run_tests_item.target, "python -m unittest discover -s Tests")

    def test_home_menu_does_not_expose_statskog_entry(self) -> None:
        statskog_item = next((item for item in main.MAIN_MENU.items if item.label == "Statskog"), None)

        self.assertIsNone(statskog_item)

    def test_cabins_menu_exposes_inatur_submenu_entry(self) -> None:
        inatur_item = next((item for item in main.CABINS_MENU.items if item.label == "Inatur"), None)

        self.assertIsNotNone(inatur_item)
        self.assertEqual(inatur_item.target, "Inatur submenu")

    def test_cabins_menu_exposes_airbnb_submenu_entry(self) -> None:
        airbnb_item = next((item for item in main.CABINS_MENU.items if item.label == "Airbnb"), None)

        self.assertIsNotNone(airbnb_item)
        self.assertEqual(airbnb_item.target, "Airbnb submenu")

    def test_cabins_menu_exposes_dnt_submenu_entry(self) -> None:
        dnt_item = next((item for item in main.CABINS_MENU.items if item.label == "DNT"), None)

        self.assertIsNotNone(dnt_item)
        self.assertEqual(dnt_item.target, "DNT submenu")

    def test_cabins_menu_exposes_statskog_submenu_entry(self) -> None:
        statskog_item = next((item for item in main.CABINS_MENU.items if item.label == "Statskog"), None)
        self.assertIsNotNone(statskog_item)
        self.assertEqual(statskog_item.target, "Statskog submenu")

    def test_statskog_menu_exposes_both_statskog_scripts(self) -> None:
        extractor_item = next((item for item in main.STATSKOG_MENU.items if item.label == "Statskog extractor"), None)
        qgis_item = next((item for item in main.STATSKOG_MENU.items if item.label == "Statskog QGIS layer"), None)

        self.assertIsNotNone(extractor_item)
        self.assertEqual(extractor_item.target, "Cabins\\statskog.py")
        self.assertIsNotNone(qgis_item)
        self.assertEqual(qgis_item.target, "Qgis\\statskog_cabins.py")

    def test_airbnb_menu_exposes_both_airbnb_scripts(self) -> None:
        extractor_item = next((item for item in main.AIRBNB_CABINS_MENU.items if item.label == "Airbnb extractor"), None)
        qgis_item = next((item for item in main.AIRBNB_CABINS_MENU.items if item.label == "Airbnb QGIS layer"), None)

        self.assertIsNotNone(extractor_item)
        self.assertEqual(extractor_item.target, "Cabins\\airbnb.py calendar")
        self.assertIsNotNone(qgis_item)
        self.assertEqual(qgis_item.target, "Qgis\\airbnb_cabins.py")

    def test_inatur_menu_exposes_both_inatur_scripts(self) -> None:
        extractor_item = next((item for item in main.INATUR_MENU.items if item.label == "Inatur extractor"), None)
        qgis_item = next((item for item in main.INATUR_MENU.items if item.label == "Inatur QGIS layer"), None)

        self.assertIsNotNone(extractor_item)
        self.assertEqual(extractor_item.target, "Cabins\\inatur.py")
        self.assertIsNotNone(qgis_item)
        self.assertEqual(qgis_item.target, "Qgis\\inatur_cabins.py")

    def test_dnt_menu_exposes_both_dnt_scripts(self) -> None:
        extractor_item = next((item for item in main.DNT_MENU.items if item.label == "DNT extractor"), None)
        qgis_item = next((item for item in main.DNT_MENU.items if item.label == "DNT QGIS layer"), None)

        self.assertIsNotNone(extractor_item)
        self.assertEqual(extractor_item.target, "Cabins\\dnt.py")
        self.assertIsNotNone(qgis_item)
        self.assertEqual(qgis_item.target, "Qgis\\dnt_cabins.py")

    def test_netatmo_menu_exposes_precipitation_export(self) -> None:
        exporter_item = next((item for item in main.NETATMO_MENU.items if item.label == "Netatmo extractor"), None)

        self.assertIsNotNone(exporter_item)
        self.assertEqual(exporter_item.target, "Weather\\netatmo_precipitation.py")

    def test_netatmo_menu_exposes_qgis_layer(self) -> None:
        qgis_item = next((item for item in main.NETATMO_MENU.items if item.label == "Netatmo QGIS layer"), None)

        self.assertIsNotNone(qgis_item)
        self.assertEqual(qgis_item.target, "Qgis\\netatmo_precipitation.py")

    def test_menu_keys_are_unique_within_each_menu(self) -> None:
        for menu in (
            main.MAIN_MENU,
            main.AIRCRAFT_MENU,
            main.WEATHER_MENU,
            main.NETATMO_MENU,
            main.SUN_MENU,
            main.CABINS_MENU,
            main.AIRBNB_CABINS_MENU,
            main.INATUR_MENU,
            main.DNT_MENU,
            main.STATSKOG_MENU,
        ):
            with self.subTest(menu=menu.title):
                keys = [item.key for item in menu.items]
                self.assertEqual(len(keys), len(set(keys)))

    def test_sun_menu_exposes_both_sunmask_scripts(self) -> None:
        county_item = next((item for item in main.SUN_MENU.items if item.label == "County sunrise and sunset"), None)
        series_item = next((item for item in main.SUN_MENU.items if item.label == "Time series processor"), None)

        self.assertIsNotNone(county_item)
        self.assertEqual(county_item.target, "Qgis\\sunmask_parallel.py")
        self.assertIsNotNone(series_item)
        self.assertEqual(series_item.target, "Qgis\\sunmask_time_series_processor.py")

    def test_home_menu_exposes_webcams_entry(self) -> None:
        webcams_item = next((item for item in main.MAIN_MENU.items if item.label == "Webcams"), None)

        self.assertIsNotNone(webcams_item)
        self.assertEqual(webcams_item.target, "Qgis\\webcams_last15.py")

    def test_aircraft_menu_exposes_both_aircraft_entries(self) -> None:
        surveillance_item = next(
            (item for item in main.AIRCRAFT_MENU.items if item.label == "Aircraft surveillance"), None
        )
        snapshot_item = next((item for item in main.AIRCRAFT_MENU.items if item.label == "Snap aircrafts"), None)

        self.assertIsNotNone(surveillance_item)
        self.assertEqual(surveillance_item.target, "Aircraft\\main.py")
        self.assertIsNotNone(snapshot_item)
        self.assertEqual(snapshot_item.target, "Aircraft\\handle_aircraft.py --snap")

    def test_weather_menu_exposes_the_radar_entries(self) -> None:
        expected_targets = {
            "Precipitation": "Weather\\weather.py",
            "Radar conversion": "Qgis\\convertion.py",
            "Add temporal properties": "Qgis\\add_temporal_props.py",
        }

        for label, target in expected_targets.items():
            with self.subTest(label=label):
                item = next((item for item in main.WEATHER_MENU.items if item.label == label), None)
                self.assertIsNotNone(item)
                self.assertEqual(item.target, target)

    def test_wired_workflow_scripts_exist(self) -> None:
        wired_targets = {
            "aircraft": paths.AIRCRAFT_MAIN_SCRIPT,
            "aircraft snapshot": paths.AIRCRAFT_SNAPSHOT_SCRIPT,
            "weather": paths.WEATHER_SCRIPT,
            "weather netatmo precipitation": paths.WEATHER_NETATMO_PRECIPITATION_SCRIPT,
            "weather netatmo qgis": paths.QGIS_NETATMO_PRECIPITATION_SCRIPT,
            "airbnb": paths.CABINS_AIRBNB_SCRIPT,
            "dnt": paths.CABINS_DNT_SCRIPT,
            "inatur": paths.CABINS_INATUR_SCRIPT,
            "statskog": paths.CABINS_STATSKOG_SCRIPT,
            "airbnb qgis": paths.QGIS_AIRBNB_CABINS_SCRIPT,
            "dnt qgis": paths.QGIS_DNT_CABINS_SCRIPT,
            "inatur qgis": paths.QGIS_INATUR_CABINS_SCRIPT,
            "statskog qgis": paths.QGIS_STATSKOG_CABINS_SCRIPT,
            "radar conversion": paths.QGIS_CONVERTION_SCRIPT,
            "temporal props": paths.QGIS_ADD_TEMPORAL_PROPS_SCRIPT,
            "sunmask": paths.QGIS_SUNMASK_PARALLEL_SCRIPT,
            "time series": paths.QGIS_SUNMASK_TIME_SERIES_SCRIPT,
            "webcams": paths.QGIS_WEBCAMS_LAST15_SCRIPT,
            "anagram": REPO_ROOT / "Utils" / "anagram.py",
        }

        for label, target in wired_targets.items():
            with self.subTest(target=label):
                self.assertTrue(Path(target).is_file(), f"Missing workflow target: {target}")


class QgisLauncherTests(unittest.TestCase):
    def test_run_with_qgis_bat_returns_error_for_missing_script(self) -> None:
        with patch.object(main.paths, "QGIS_LTR_BAT", str(REPO_ROOT / "fake-qgis.bat")):
            result = main.run_with_qgis_bat(str(REPO_ROOT / "missing-script.py"))

        self.assertEqual(result, 1)

    def test_run_with_qgis_bat_returns_error_for_missing_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            script_path = Path(temp_dir) / "script.py"
            script_path.write_text("print('ok')\n", encoding="utf-8")

            with patch.object(main.paths, "QGIS_LTR_BAT", str(Path(temp_dir) / "missing-qgis.bat")):
                result = main.run_with_qgis_bat(str(script_path))

        self.assertEqual(result, 1)

    def test_run_with_qgis_bat_invokes_launcher_with_repo_root_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            launcher_path = Path(temp_dir) / "python-qgis-ltr.bat"
            script_path = Path(temp_dir) / "workflow.py"
            launcher_path.write_text("@echo off\n", encoding="utf-8")
            script_path.write_text("print('workflow')\n", encoding="utf-8")

            with (
                patch.object(main.paths, "QGIS_LTR_BAT", str(launcher_path)),
                patch.object(main.subprocess, "call", return_value=0) as mocked_call,
            ):
                result = main.run_with_qgis_bat(str(script_path))

        self.assertEqual(result, 0)
        mocked_call.assert_called_once()
        command = mocked_call.call_args.args[0]
        self.assertIn(f'"{launcher_path}"', command)
        self.assertIn(f'"{script_path.resolve()}"', command)
        self.assertEqual(mocked_call.call_args.kwargs["shell"], True)
        self.assertEqual(Path(mocked_call.call_args.kwargs["cwd"]), REPO_ROOT)

    def test_run_with_qgis_bat_puts_the_repo_root_on_pythonpath(self) -> None:
        # Scripts under Qgis/ are launched as files, so sys.path[0] is Qgis/. Without an
        # explicit PYTHONPATH they can only import first-party packages by accident.
        with tempfile.TemporaryDirectory() as temp_dir:
            launcher_path = Path(temp_dir) / "python-qgis-ltr.bat"
            script_path = Path(temp_dir) / "workflow.py"
            launcher_path.write_text("@echo off\n", encoding="utf-8")
            script_path.write_text("print('workflow')\n", encoding="utf-8")

            with (
                patch.object(main.paths, "QGIS_LTR_BAT", str(launcher_path)),
                patch.object(main.subprocess, "call", return_value=0) as mocked_call,
            ):
                main.run_with_qgis_bat(str(script_path))

        pythonpath = mocked_call.call_args.kwargs["env"]["PYTHONPATH"]
        self.assertEqual(Path(pythonpath.split(os.pathsep)[0]), REPO_ROOT)


class AircraftLauncherTests(unittest.TestCase):
    def test_run_aircraft_surveillance_defaults_to_the_current_interpreter(self) -> None:
        with (
            patch.dict(os.environ, {}, clear=False),
            patch.object(main.subprocess, "run") as mocked_run,
        ):
            os.environ.pop("FALKEBLIKK_PYTHON", None)
            mocked_run.return_value.returncode = 0

            result = main.run_aircraft_surveillance()

        self.assertEqual(result, 0)
        cmd = mocked_run.call_args.args[0]
        self.assertEqual(cmd[0], main.sys.executable)
        self.assertEqual(Path(cmd[2]), Path(paths.AIRCRAFT_MAIN_SCRIPT))
        self.assertEqual(Path(mocked_run.call_args.kwargs["cwd"]), REPO_ROOT)

    def test_run_aircraft_surveillance_honours_falkeblikk_python(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            interpreter = Path(temp_dir) / "python.exe"
            interpreter.write_text("", encoding="utf-8")

            with (
                patch.dict(os.environ, {"FALKEBLIKK_PYTHON": str(interpreter)}, clear=False),
                patch.object(main.subprocess, "run") as mocked_run,
            ):
                mocked_run.return_value.returncode = 0
                main.run_aircraft_surveillance()

        self.assertEqual(mocked_run.call_args.args[0][0], str(interpreter))

    def test_run_aircraft_surveillance_falls_back_when_override_is_missing(self) -> None:
        missing = str(REPO_ROOT / "no-such-python.exe")

        with (
            patch.dict(os.environ, {"FALKEBLIKK_PYTHON": missing}, clear=False),
            patch.object(main.subprocess, "run") as mocked_run,
        ):
            mocked_run.return_value.returncode = 0
            main.run_aircraft_surveillance()

        self.assertEqual(mocked_run.call_args.args[0][0], main.sys.executable)

    def test_run_aircraft_snapshot_passes_the_snap_flag(self) -> None:
        with (
            patch.dict(os.environ, {}, clear=False),
            patch.object(main.subprocess, "run") as mocked_run,
        ):
            os.environ.pop("FALKEBLIKK_PYTHON", None)
            mocked_run.return_value.returncode = 0

            result = main.run_aircraft_snapshot()

        self.assertEqual(result, 0)
        cmd = mocked_run.call_args.args[0]
        self.assertEqual(cmd[0], main.sys.executable)
        self.assertEqual(Path(cmd[2]), Path(paths.AIRCRAFT_SNAPSHOT_SCRIPT))
        self.assertEqual(cmd[3], "--snap")

    def test_run_aircraft_snapshot_honours_falkeblikk_python(self) -> None:
        # The snapshot needs the same third-party stack as the tracker, so it must not
        # silently inherit whichever interpreter started the CLI.
        with tempfile.TemporaryDirectory() as temp_dir:
            interpreter = Path(temp_dir) / "python.exe"
            interpreter.write_text("", encoding="utf-8")

            with (
                patch.dict(os.environ, {"FALKEBLIKK_PYTHON": str(interpreter)}, clear=False),
                patch.object(main.subprocess, "run") as mocked_run,
            ):
                mocked_run.return_value.returncode = 0
                main.run_aircraft_snapshot()

        self.assertEqual(mocked_run.call_args.args[0][0], str(interpreter))


class TestSuiteRunnerTests(unittest.TestCase):
    def test_run_test_suite_invokes_unittest_discovery_from_repo_root(self) -> None:
        with patch.object(main.subprocess, "run") as mocked_run:
            mocked_run.return_value.returncode = 0

            result = main.run_test_suite()

        self.assertEqual(result, 0)
        mocked_run.assert_called_once_with(
            [main.sys.executable, "-m", "unittest", "discover", "-s", "Tests"],
            cwd=str(REPO_ROOT),
        )


class MenuDispatchTests(unittest.TestCase):
    def test_cabins_menu_opens_airbnb_submenu(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["1", None]),
            patch.object(main, "airbnb_cabins_menu") as mocked_airbnb_menu,
        ):
            main.cabins_menu()

        mocked_airbnb_menu.assert_called_once_with()

    def test_cabins_menu_opens_inatur_submenu(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["3", None]),
            patch.object(main, "inatur_menu") as mocked_inatur_menu,
        ):
            main.cabins_menu()

        mocked_inatur_menu.assert_called_once_with()

    def test_cabins_menu_opens_dnt_submenu(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["2", None]),
            patch.object(main, "dnt_menu") as mocked_dnt_menu,
        ):
            main.cabins_menu()

        mocked_dnt_menu.assert_called_once_with()

    def test_airbnb_cabins_menu_launches_extractor(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["1", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.airbnb_cabins_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(mocked_launch.call_args.args[:2], ("Airbnb extractor", "Cabins\\airbnb.py calendar"))

    def test_airbnb_cabins_menu_launches_qgis_layer(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["2", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.airbnb_cabins_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(mocked_launch.call_args.args[:2], ("Airbnb QGIS layer", "Qgis\\airbnb_cabins.py"))

    def test_inatur_menu_launches_extractor(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["1", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.inatur_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(mocked_launch.call_args.args[:2], ("Inatur extractor", "Cabins\\inatur.py"))

    def test_inatur_menu_launches_qgis_layer(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["2", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.inatur_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(mocked_launch.call_args.args[:2], ("Inatur QGIS layer", "Qgis\\inatur_cabins.py"))

    def test_dnt_menu_launches_extractor(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["1", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.dnt_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(mocked_launch.call_args.args[:2], ("DNT extractor", "Cabins\\dnt.py"))

    def test_dnt_menu_launches_qgis_layer(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["2", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.dnt_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(mocked_launch.call_args.args[:2], ("DNT QGIS layer", "Qgis\\dnt_cabins.py"))

    def test_weather_menu_opens_netatmo_submenu(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["4", None]),
            patch.object(main, "netatmo_menu") as mocked_netatmo_menu,
        ):
            main.weather_menu()

        mocked_netatmo_menu.assert_called_once_with()

    def test_netatmo_menu_launches_precipitation_export(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["1", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.netatmo_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(
            mocked_launch.call_args.args[:2],
            ("Netatmo extractor", "Weather\\netatmo_precipitation.py"),
        )

    def test_netatmo_menu_launches_qgis_layer(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["2", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.netatmo_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(
            mocked_launch.call_args.args[:2],
            ("Netatmo QGIS layer", "Qgis\\netatmo_precipitation.py"),
        )

    def test_sun_analysis_menu_launches_county_workflow(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["1", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.sun_analysis_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(
            mocked_launch.call_args.args[:2],
            ("County sunrise and sunset", "Qgis\sunmask_parallel.py"),
        )

    def test_sun_analysis_menu_launches_time_series_workflow(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["2", None]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            main.sun_analysis_menu()

        self.assertEqual(mocked_launch.call_count, 1)
        self.assertEqual(
            mocked_launch.call_args.args[:2],
            ("Time series processor", "Qgis\sunmask_time_series_processor.py"),
        )

    def test_sun_analysis_menu_uses_the_shared_menu_renderer(self) -> None:
        with patch.object(main, "select_menu_item", side_effect=[None]) as mocked_select:
            main.sun_analysis_menu()

        mocked_select.assert_called_once_with(main.SUN_MENU)

    def test_home_menu_opens_the_sun_analysis_submenu(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["3", SystemExit(0)]),
            patch.object(main, "sun_analysis_menu") as mocked_sun_menu,
        ):
            with self.assertRaises(SystemExit):
                main.menu()

        mocked_sun_menu.assert_called_once_with()

    def test_home_menu_launches_the_webcams_workflow(self) -> None:
        with (
            patch.object(main, "select_menu_item", side_effect=["4", SystemExit(0)]),
            patch.object(main, "launch_task") as mocked_launch,
        ):
            with self.assertRaises(SystemExit):
                main.menu()

        self.assertEqual(
            mocked_launch.call_args.args[:2],
            ("Webcams extractor", "Qgis\webcams_last15.py"),
        )
