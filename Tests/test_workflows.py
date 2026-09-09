from __future__ import annotations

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

    def test_wired_workflow_scripts_exist(self) -> None:
        wired_targets = {
            "aircraft": paths.AIRCRAFT_MAIN_SCRIPT,
            "weather": paths.WEATHER_SCRIPT,
            "weather netatmo precipitation": paths.WEATHER_NETATMO_PRECIPITATION_SCRIPT,
            "weather netatmo qgis": paths.QGIS_NETATMO_PRECIPITATION_SCRIPT,
            "airbnb": paths.CABINS_AIRBNB_SCRIPT,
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
