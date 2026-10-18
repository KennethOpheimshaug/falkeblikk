from __future__ import annotations

import unittest

from Qgis.netatmo_precipitation import extract_netatmo_feature_rows


class NetatmoQgisLayerTests(unittest.TestCase):
    def test_extract_netatmo_feature_rows_keeps_coordinates_and_precipitation(self) -> None:
        rows, stats = extract_netatmo_feature_rows(
            [
                {
                    "source": "netatmo",
                    "station_scope": "public",
                    "discovery_endpoint": "getpublicdata",
                    "measurement_endpoint": "getmeasure",
                    "station_id": "station-1",
                    "module_id": "module-1",
                    "station_name": "Public station",
                    "module_name": "Rain gauge",
                    "precipitation_mm": 3.4,
                    "rain_1h": 3.4,
                    "rain_today": 6.8,
                    "timestamp": "2025-05-29T09:00:00Z",
                    "coordinates": {"lat": 60.1, "lon": 10.2},
                }
            ]
        )

        self.assertEqual(stats["input_count"], 1)
        self.assertEqual(stats["feature_count"], 1)
        self.assertEqual(stats["skipped_count"], 0)
        self.assertEqual(rows[0]["source"], "netatmo")
        self.assertEqual(rows[0]["station_scope"], "public")
        self.assertEqual(rows[0]["discovery_endpoint"], "getpublicdata")
        self.assertEqual(rows[0]["measurement_endpoint"], "getmeasure")
        self.assertEqual(rows[0]["station_id"], "station-1")
        self.assertEqual(rows[0]["module_id"], "module-1")
        self.assertEqual(rows[0]["station_name"], "Public station")
        self.assertEqual(rows[0]["module_name"], "Rain gauge")
        self.assertEqual(rows[0]["precipitation_mm"], 3.4)
        self.assertEqual(rows[0]["rain_1h"], 3.4)
        self.assertEqual(rows[0]["rain_today"], 6.8)
        self.assertEqual(rows[0]["timestamp"], "2025-05-29T09:00:00Z")
        self.assertEqual(rows[0]["latitude"], 60.1)
        self.assertEqual(rows[0]["longitude"], 10.2)

    def test_extract_netatmo_feature_rows_skips_invalid_records(self) -> None:
        rows, stats = extract_netatmo_feature_rows(
            [
                {
                    "source": "netatmo",
                    "station_id": "station-1",
                    "module_id": "module-1",
                    "precipitation_mm": 3.4,
                    "timestamp": "2025-05-29T09:00:00Z",
                    "coordinates": {"lat": 60.1, "lon": 10.2},
                },
                {
                    "source": "netatmo",
                    "station_id": "station-2",
                    "module_id": "module-2",
                    "timestamp": "2025-05-29T09:00:00Z",
                    "coordinates": {"lat": 61.0, "lon": 11.0},
                },
                {
                    "source": "netatmo",
                    "station_id": "station-3",
                    "module_id": "module-3",
                    "precipitation_mm": 1.0,
                    "timestamp": "2025-05-29T09:00:00Z",
                    "coordinates": {"lat": "bad", "lon": 11.0},
                },
            ]
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(stats["input_count"], 3)
        self.assertEqual(stats["feature_count"], 1)
        self.assertEqual(stats["skipped_count"], 2)

    def test_extract_netatmo_feature_rows_requires_array_input(self) -> None:
        with self.assertRaisesRegex(ValueError, "Expected a JSON array"):
            extract_netatmo_feature_rows({"not": "a list"})


if __name__ == "__main__":
    unittest.main()
