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
        run_tests_item = next((item for item in main.MAIN_MENU.items if item.key == "7"), None)

        self.assertIsNotNone(run_tests_item)
        self.assertEqual(run_tests_item.label, "Run tests")
        self.assertEqual(run_tests_item.target, "python -m unittest discover -s Tests")

    def test_cabins_menu_exposes_inatur_entry(self) -> None:
        inatur_item = next((item for item in main.CABINS_MENU.items if item.label == "Inatur"), None)

        self.assertIsNotNone(inatur_item)
        self.assertEqual(inatur_item.target, "Cabins\\inatur.py")

    def test_cabins_menu_exposes_inatur_qgis_entry(self) -> None:
        inatur_qgis_item = next((item for item in main.CABINS_MENU.items if item.label == "Inatur QGIS layer"), None)

        self.assertIsNotNone(inatur_qgis_item)
        self.assertEqual(inatur_qgis_item.target, "Qgis\\inatur_cabins.py")

    def test_cabins_menu_exposes_dnt_qgis_entry(self) -> None:
        dnt_qgis_item = next((item for item in main.CABINS_MENU.items if item.label == "DNT QGIS layer"), None)

        self.assertIsNotNone(dnt_qgis_item)
        self.assertEqual(dnt_qgis_item.target, "Qgis\\dnt_cabins.py")

    def test_menu_keys_are_unique_within_each_menu(self) -> None:
        for menu in (main.MAIN_MENU, main.AIRCRAFT_MENU, main.WEATHER_MENU, main.SUN_MENU, main.CABINS_MENU):
            with self.subTest(menu=menu.title):
                keys = [item.key for item in menu.items]
                self.assertEqual(len(keys), len(set(keys)))

    def test_wired_workflow_scripts_exist(self) -> None:
        wired_targets = {
            "aircraft": paths.AIRCRAFT_MAIN_SCRIPT,
            "weather": paths.WEATHER_SCRIPT,
            "inatur": paths.CABINS_INATUR_SCRIPT,
            "dnt qgis": paths.QGIS_DNT_CABINS_SCRIPT,
            "inatur qgis": paths.QGIS_INATUR_CABINS_SCRIPT,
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
