from __future__ import annotations

import importlib
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from Tests import REPO_ROOT
from Utils import paths


class PathTests(unittest.TestCase):
    def tearDown(self) -> None:
        importlib.reload(paths)

    def test_base_dir_points_to_repo_root(self) -> None:
        self.assertEqual(Path(paths.BASE_DIR), REPO_ROOT)

    def test_repo_path_builds_expected_locations(self) -> None:
        self.assertEqual(
            Path(paths.repo_path("Qgis", "webcams_last15.py")),
            REPO_ROOT / "Qgis" / "webcams_last15.py",
        )
        self.assertEqual(
            Path(paths.repo_path("database.ini")),
            REPO_ROOT / "database.ini",
        )

    def test_core_project_paths_exist(self) -> None:
        expected_paths = {
            "project file": paths.QGIS_PROJECT_FILE,
            "database config": REPO_ROOT / "database.ini",
            "root launcher": REPO_ROOT / "main.py",
            "aircraft workflow": paths.AIRCRAFT_MAIN_SCRIPT,
            "weather workflow": paths.WEATHER_SCRIPT,
            "inatur workflow": paths.CABINS_INATUR_SCRIPT,
            "dnt qgis workflow": paths.QGIS_DNT_CABINS_SCRIPT,
            "inatur qgis workflow": paths.QGIS_INATUR_CABINS_SCRIPT,
            "radar conversion": paths.QGIS_CONVERTION_SCRIPT,
            "temporal props": paths.QGIS_ADD_TEMPORAL_PROPS_SCRIPT,
            "sunmask workflow": paths.QGIS_SUNMASK_PARALLEL_SCRIPT,
            "time series workflow": paths.QGIS_SUNMASK_TIME_SERIES_SCRIPT,
            "webcams workflow": paths.QGIS_WEBCAMS_LAST15_SCRIPT,
            "shared qgis dir": paths.QGIS_DIR,
        }

        for label, path_value in expected_paths.items():
            with self.subTest(path=label):
                self.assertTrue(Path(path_value).exists(), f"Missing expected {label}: {path_value}")

    def test_base_dir_can_be_overridden_from_environment(self) -> None:
        override_root = REPO_ROOT / "Tests" / "override-root"

        with patch.dict(os.environ, {"FALKEBLIKK_BASE_DIR": str(override_root)}, clear=False):
            reloaded_paths = importlib.reload(paths)
            self.assertEqual(Path(reloaded_paths.BASE_DIR), override_root)
            self.assertEqual(
                Path(reloaded_paths.repo_path("Data", "fylker.geojson")),
                override_root / "Data" / "fylker.geojson",
            )

        importlib.reload(paths)
        self.assertEqual(Path(paths.BASE_DIR), REPO_ROOT)
