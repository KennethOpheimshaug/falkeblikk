from __future__ import annotations

from pathlib import Path
import subprocess
import unittest

from Qgis import add_temporal_props
from Tests import REPO_ROOT
from Utils import paths


HAS_QGIS_LAUNCHER = bool(paths.QGIS_LTR_BAT) and Path(paths.QGIS_LTR_BAT).is_file()


class AddTemporalPropsTests(unittest.TestCase):
    def test_module_targets_radar_last_3_hours_prod_group(self) -> None:
        self.assertEqual(add_temporal_props.RADAR_GROUP_PATH, "Prod/Weather/Radar/Radar-last-3-hours")
        self.assertEqual(add_temporal_props.RADAR_LAST_3_HOURS_DIR, paths.RADAR_LAST_3_HOURS_DIR)

    def test_parse_timestamp_accepts_suffix_variant_files(self) -> None:
        timestamp_info = add_temporal_props.parse_timestamp_from_filename("0513_0800_01.tif")

        self.assertIsNotNone(timestamp_info)
        self.assertEqual(timestamp_info["timestamp_str"], "0513_0800_01")
        self.assertEqual(timestamp_info["month"], 5)
        self.assertEqual(timestamp_info["day"], 13)
        self.assertEqual(timestamp_info["hour"], 8)
        self.assertEqual(timestamp_info["minute"], 0)

    def _run_temporal_case(
        self,
        timestamp_info: dict[str, int | str],
        expected_start: str,
        expected_end: str,
    ) -> subprocess.CompletedProcess[str]:
        code = (
            "import sys;"
            f"sys.path.insert(0, r'{REPO_ROOT}');"
            "from Qgis.add_temporal_props import create_temporal_range;"
            f"payload = {timestamp_info!r};"
            "result = create_temporal_range(payload);"
            "start = result.begin().toString('yyyy-MM-dd HH:mm:ss') if result and not result.isEmpty() else 'NONE';"
            "end = result.end().toString('yyyy-MM-dd HH:mm:ss') if result and not result.isEmpty() else 'NONE';"
            f"print('temporal-ok' if result and not result.isEmpty() and start == '{expected_start}' and end == '{expected_end}' else 'temporal-bad')"
        )

        return subprocess.run(
            ["cmd", "/c", str(Path(paths.QGIS_LTR_BAT)), "-c", code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    @unittest.skipUnless(HAS_QGIS_LAUNCHER, "QGIS launcher not available")
    def test_create_temporal_range_works_in_qgis_runtime(self) -> None:
        result = self._run_temporal_case(
            {'year': 2026, 'month': 5, 'day': 13, 'hour': 10, 'minute': 20, 'timestamp_str': '0513_1020'},
            "2026-05-13 12:20:00",
            "2026-05-13 12:25:00",
        )

        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertIn("temporal-ok", result.stdout)

    @unittest.skipUnless(HAS_QGIS_LAUNCHER, "QGIS launcher not available")
    def test_create_temporal_range_rolls_over_midnight_in_qgis_runtime(self) -> None:
        result = self._run_temporal_case(
            {'year': 2026, 'month': 5, 'day': 13, 'hour': 23, 'minute': 58, 'timestamp_str': '0513_2358'},
            "2026-05-14 01:58:00",
            "2026-05-14 02:03:00",
        )

        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertIn("temporal-ok", result.stdout)
