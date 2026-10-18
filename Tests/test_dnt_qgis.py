from __future__ import annotations

import unittest

from Qgis import dnt_cabins


class DntQgisLayerTests(unittest.TestCase):
    def test_extract_dnt_feature_rows_skips_invalid_entries_and_deduplicates_ids(self) -> None:
        rows, stats = dnt_cabins.extract_dnt_feature_rows(
            [
                {
                    "cabin_id": 1099,
                    "name": "Nersetra",
                    "service_level": "SELF-SERVICE",
                    "booking_url": "https://hyttebestilling.dnt.no/hytte/1099",
                    "ut_url": "https://ut.no/hytte/1099",
                    "coordinates": {"longitude": 8.433688, "latitude": 63.218515, "elevation": 182},
                },
                {
                    "cabin_id": 1099,
                    "name": "Duplicate",
                    "coordinates": {"longitude": 8.433688, "latitude": 63.218515},
                },
                {
                    "cabin_id": 1100,
                    "name": "Invalid",
                    "coordinates": {"longitude": None, "latitude": 63.2},
                },
                "not-a-dict",
            ]
        )

        self.assertEqual(stats["feature_count"], 1)
        self.assertEqual(stats["duplicate_cabin_ids"], 1)
        self.assertEqual(stats["skipped_count"], 2)
        self.assertEqual(rows[0]["cabin_id"], "1099")
        self.assertEqual(rows[0]["name"], "Nersetra")
        self.assertEqual(rows[0]["elevation"], 182.0)

    def test_extract_unavailable_dnt_feature_rows_skips_invalid_entries_and_deduplicates_ids(self) -> None:
        rows, stats = dnt_cabins.extract_unavailable_dnt_feature_rows(
            [
                {
                    "cabin_id": 1099,
                    "name": "Nersetra",
                    "service_level": "SELF-SERVICE",
                    "booking_url": "https://hyttebestilling.dnt.no/hytte/1099",
                    "ut_url": "https://ut.no/hytte/1099",
                    "coordinates": {"longitude": 8.433688, "latitude": 63.218515, "elevation": 182},
                    "unit_name": "Bed 1",
                    "reason": "Booked",
                    "availability_source": "productsAndPrices",
                    "response_status_code": 200,
                    "total_unit_count": 8,
                    "available_unit_count": 0,
                    "unavailable_unit_count": 8,
                    "from_date": "2026-05-28",
                    "to_date": "2026-05-29",
                },
                {
                    "cabin_id": 1099,
                    "name": "Duplicate",
                    "coordinates": {"longitude": 8.433688, "latitude": 63.218515},
                },
                {
                    "cabin_id": 1100,
                    "name": "Invalid",
                    "coordinates": {"longitude": None, "latitude": 63.2},
                },
                "not-a-dict",
            ]
        )

        self.assertEqual(stats["feature_count"], 1)
        self.assertEqual(stats["duplicate_cabin_ids"], 1)
        self.assertEqual(stats["skipped_count"], 2)
        self.assertEqual(rows[0]["cabin_id"], "1099")
        self.assertEqual(rows[0]["reason"], "Booked")
        self.assertEqual(rows[0]["unit_name"], "Bed 1")
        self.assertEqual(rows[0]["unavailable_unit_count"], 8.0)


if __name__ == "__main__":
    unittest.main()
