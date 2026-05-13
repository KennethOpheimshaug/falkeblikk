from __future__ import annotations

import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Qgis import webcams_last15


class WebcamArtifactTests(unittest.TestCase):
    def test_next_available_filepath_never_reuses_existing_name(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            (directory / "59.00000_10.00000 - 1530.jpg").write_bytes(b"first")
            (directory / "59.00000_10.00000 - 1530_cam123.jpg").write_bytes(b"second")

            next_path = webcams_last15._next_available_filepath(
                str(directory),
                "59.00000_10.00000 - 1530.jpg",
                preferred_suffix="cam123",
            )

        self.assertTrue(next_path.endswith("59.00000_10.00000 - 1530_cam123_2.jpg"))

    def test_create_webcam_csv_keeps_newest_duplicate_per_source_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_like_root = Path(temp_dir)
            filtered_root = repo_like_root / "Filtered webcams"
            older_dir = filtered_root / "20260513_090000" / "Oslo"
            newer_dir = filtered_root / "20260513_100000" / "Oslo"
            older_dir.mkdir(parents=True)
            newer_dir.mkdir(parents=True)

            older_file = older_dir / "59.91390_10.75220 - 0900.jpg"
            newer_file = newer_dir / "59.91390_10.75220 - 1000.jpg"
            older_file.write_bytes(b"old")
            newer_file.write_bytes(b"new")
            os.utime(older_file, (100, 100))
            os.utime(newer_file, (200, 200))

            with patch.object(webcams_last15, "get_script_directory", return_value=str(repo_like_root)):
                csv_path = webcams_last15.create_webcam_csv(artifact_dir_name="20260513_153212")

            self.assertEqual(
                Path(csv_path),
                repo_like_root / "webcams15" / "20260513_153212" / "preview15.csv",
            )

            with open(csv_path, newline="", encoding="utf-8") as csv_file:
                rows = list(csv.DictReader(csv_file))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["filename"], newer_file.name)
        self.assertTrue(rows[0]["image_path"].endswith("Filtered webcams/20260513_100000/Oslo/59.91390_10.75220 - 1000.jpg"))


if __name__ == "__main__":
    unittest.main()
