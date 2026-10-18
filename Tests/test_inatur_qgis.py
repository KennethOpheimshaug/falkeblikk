from __future__ import annotations

from datetime import date
import unittest
from unittest.mock import patch

from Qgis import inatur_cabins


class InaturQgisLayerTests(unittest.TestCase):
    def test_extract_inatur_feature_rows_skips_missing_coordinates_and_deduplicates_ids(self) -> None:
        rows, stats = inatur_cabins.extract_inatur_feature_rows(
            [
                {
                    "id": "1",
                    "tittel": "Cabin one",
                    "fylker": ["Innlandet"],
                    "url": "/hytte/1",
                    "antallSenger": 4,
                    "coordinates": {"northing": 6915848.2, "easting": 268606.5},
                },
                {
                    "id": "1",
                    "tittel": "Duplicate cabin one",
                    "coordinates": {"northing": 6915848.2, "easting": 268606.5},
                },
                {
                    "id": "2",
                    "tittel": "Cabin two",
                    "coordinates": None,
                },
            ]
        )

        self.assertEqual(stats["feature_count"], 1)
        self.assertEqual(stats["duplicate_offer_ids"], 1)
        self.assertEqual(stats["skipped_count"], 1)
        self.assertEqual(rows[0]["offer_id"], "1")
        self.assertEqual(rows[0]["inatur_url"], "https://www.inatur.no/hytte/1")

    def test_fetch_inatur_feature_rows_uses_inatur_all_cabins_workflow(self) -> None:
        cabins = [
            {
                "id": "1",
                "tittel": "Cabin one",
                "fylker": ["Innlandet"],
                "url": "/hytte/1",
                "coordinates": {"northing": 6915848.2, "easting": 268606.5},
            }
        ]

        with (
            patch.object(inatur_cabins.inatur, "fetch_inatur_all_cabins", return_value=[{"id": "1"}]) as mocked_fetch,
            patch.object(inatur_cabins.inatur, "_attach_inatur_coordinates", return_value=cabins) as mocked_attach,
        ):
            rows, stats = inatur_cabins.fetch_inatur_feature_rows(date(2026, 5, 27), date(2026, 5, 28))

        mocked_fetch.assert_called_once_with(
            start_date=date(2026, 5, 27),
            end_date=date(2026, 5, 28),
            include_coordinates=False,
        )
        mocked_attach.assert_called_once_with([{"id": "1"}])
        self.assertEqual(stats["feature_count"], 1)
        self.assertEqual(rows[0]["offer_id"], "1")

    def test_fetch_inatur_difference_feature_rows_uses_difference_workflow(self) -> None:
        cabins = [
            {
                "id": "2",
                "tittel": "Cabin two",
                "fylker": ["Innlandet"],
                "url": "/hytte/2",
                "coordinates": {"northing": 6915849.2, "easting": 268607.5},
            }
        ]

        with (
            patch.object(inatur_cabins.inatur, "fetch_inatur_cabins_difference", return_value=[{"id": "2"}]) as mocked_fetch,
            patch.object(inatur_cabins.inatur, "_attach_inatur_coordinates", return_value=cabins) as mocked_attach,
        ):
            rows, stats = inatur_cabins.fetch_inatur_difference_feature_rows(date(2026, 5, 27), date(2026, 5, 28))

        mocked_fetch.assert_called_once_with(
            start_date=date(2026, 5, 27),
            end_date=date(2026, 5, 28),
            include_coordinates=False,
        )
        mocked_attach.assert_called_once_with([{"id": "2"}])
        self.assertEqual(stats["feature_count"], 1)
        self.assertEqual(rows[0]["offer_id"], "2")


if __name__ == "__main__":
    unittest.main()
