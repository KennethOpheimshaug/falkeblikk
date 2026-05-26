from __future__ import annotations

import unittest

from Qgis import airbnb_cabins


class AirbnbQgisLayerTests(unittest.TestCase):
    def test_extract_airbnb_feature_rows_deduplicates_room_ids_and_handles_longitud(self) -> None:
        rows, stats = airbnb_cabins.extract_airbnb_feature_rows(
            [
                {
                    "room_id": 101,
                    "name": "Cabin one",
                    "title": "Hytte i fjellet",
                    "body": ["2 soverom", "4 senger"],
                    "images": [{"url": "https://example.com/one.jpg"}],
                    "coordinates": {"latitude": 62.1, "longitud": 5.2},
                },
                {
                    "room_id": 101,
                    "name": "Duplicate cabin one",
                    "title": "Should be skipped",
                    "coordinates": {"latitude": 62.1, "longitude": 5.2},
                },
                {
                    "room_id": "202",
                    "name": "Cabin two",
                    "title": "Hytte ved sjøen",
                    "body": "Koselig sted",
                    "images": ["https://example.com/two.jpg"],
                    "coordinates": {"latitude": "63.0", "longitude": "6.0"},
                },
            ]
        )

        self.assertEqual(stats["feature_count"], 2)
        self.assertEqual(stats["duplicate_room_ids"], 1)
        self.assertEqual(stats["skipped_count"], 0)
        self.assertEqual([row["room_id"] for row in rows], ["101", "202"])
        self.assertEqual(rows[0]["longitude"], 5.2)
        self.assertEqual(rows[0]["body"], "2 soverom | 4 senger")
        self.assertEqual(rows[0]["image_url"], "https://example.com/one.jpg")
        self.assertEqual(rows[0]["airbnb_url"], "https://www.airbnb.no/rooms/101")

    def test_extract_airbnb_feature_rows_skips_invalid_entries(self) -> None:
        rows, stats = airbnb_cabins.extract_airbnb_feature_rows(
            [
                "not-a-dict",
                {"room_id": None, "coordinates": {"latitude": 62.0, "longitude": 5.0}},
                {"room_id": "303", "coordinates": {"latitude": "bad", "longitude": 5.0}},
                {"room_id": "404"},
            ]
        )

        self.assertEqual(rows, [])
        self.assertEqual(stats["feature_count"], 0)
        self.assertEqual(stats["skipped_count"], 4)
