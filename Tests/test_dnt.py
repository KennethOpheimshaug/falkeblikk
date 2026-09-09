from __future__ import annotations

from datetime import date
import unittest
from unittest.mock import patch

from Cabins import dnt


class DntExtractionTests(unittest.TestCase):
    def test_extract_bootstrap_cabins_from_html_deduplicates_cabin_ids(self) -> None:
        html = (
            '{\\"label\\":\\"Nersetra\\",\\"value\\":1099,\\"type\\":\\"cabin\\",\\"extra\\":1}'
            '{\\"label\\":\\"Nersetra\\",\\"value\\":1099,\\"type\\":\\"cabin\\",\\"extra\\":2}'
            '{\\"label\\":\\"Trollstua\\",\\"value\\":1098,\\"type\\":\\"cabin\\",\\"extra\\":3}'
            '{\\"label\\":\\"Ignored area\\",\\"value\\":77,\\"type\\":\\"area\\",\\"extra\\":1}'
        )

        rows, stats = dnt.extract_bootstrap_cabins_from_html(html)

        self.assertEqual(stats["unique_cabins"], 2)
        self.assertEqual(stats["duplicate_count"], 1)
        self.assertEqual(stats["conflicting_duplicates"], 0)
        self.assertEqual([row["cabin_id"] for row in rows], ["1098", "1099"])
        self.assertEqual(rows[1]["booking_url"], "https://hyttebestilling.dnt.no/hytte/1099")

    def test_extract_current_cabin_from_page_html_prefers_page_specific_ut_id_block(self) -> None:
        html = (
            '...\\"label\\":\\"Nersetra\\",\\"value\\":1099,\\"type\\":\\"cabin\\",'
            '\\"geojson\\":{\\"type\\":\\"Point\\",\\"coordinates\\":[1.0,2.0,3]}...'
            '\\"ut_id\\":1099,\\"title\\":\\"Nersetra\\",\\"status_message\\":null,'
            '\\"geojson\\":{\\"type\\":\\"Point\\",\\"coordinates\\":[8.433688,63.218515,182]},'
            '\\"service_level\\":\\"SELF-SERVICE\\"...'
        )

        row = dnt.extract_current_cabin_from_page_html(html, 1099)

        self.assertIsNotNone(row)
        assert row is not None
        self.assertEqual(row["title"], "Nersetra")
        self.assertEqual(row["service_level"], "SELF-SERVICE")
        self.assertEqual(row["coordinates"]["longitude"], 8.433688)
        self.assertEqual(row["coordinates"]["latitude"], 63.218515)

    def test_extract_current_cabin_from_page_html_rejects_swapped_coordinates(self) -> None:
        html = (
            '...\\"ut_id\\":1099,\\"title\\":\\"Nersetra\\",'
            '\\"geojson\\":{\\"type\\":\\"Point\\",\\"coordinates\\":[63.218515,8.433688,182]},'
            '\\"service_level\\":\\"SELF-SERVICE\\"...'
        )

        row = dnt.extract_current_cabin_from_page_html(html, 1099)

        self.assertIsNone(row)

    def test_classify_availability_payload_marks_all_zero_units_as_unavailable(self) -> None:
        cabin = {
            "cabin_id": "1099",
            "name": "Nersetra",
            "service_level": "SELF-SERVICE",
            "booking_url": "https://hyttebestilling.dnt.no/hytte/1099",
            "ut_url": "https://ut.no/hytte/1099",
            "coordinates": {"longitude": 8.433688, "latitude": 63.218515, "elevation": 182},
        }
        payload = {
            "data": {
                "productsAndPrices": [
                    {"available": 0, "unit_name": "Bed 1", "reason": "Booked"},
                    {"available": 0, "unit_name": "Bed 2", "reason": "Booked"},
                ]
            }
        }

        summary = dnt._classify_availability_payload(
            cabin=cabin,
            status_code=200,
            payload=payload,
            start_date=date(2026, 5, 28),
            end_date=date(2026, 5, 29),
        )

        self.assertEqual(summary["status"], "unavailable")
        self.assertEqual(summary["record"]["unit_name"], "Bed 1")
        self.assertEqual(summary["record"]["reason"], "Booked")
        self.assertEqual(summary["record"]["unavailable_unit_count"], 2)

    def test_classify_availability_payload_marks_mixed_units_as_mixed(self) -> None:
        cabin = {
            "cabin_id": "1098",
            "name": "Trollstua",
            "service_level": "SELF-SERVICE",
            "booking_url": "https://hyttebestilling.dnt.no/hytte/1098",
            "ut_url": "https://ut.no/hytte/1098",
            "coordinates": {"longitude": 8.020495, "latitude": 63.159423, "elevation": 75},
        }
        payload = {
            "data": {
                "productsAndPrices": [
                    {"available": 1, "unit_name": "Bed 1", "reason": ""},
                    {"available": 0, "unit_name": "Bed 2", "reason": "Booked"},
                ]
            }
        }

        summary = dnt._classify_availability_payload(
            cabin=cabin,
            status_code=200,
            payload=payload,
            start_date=date(2026, 5, 28),
            end_date=date(2026, 5, 29),
        )

        self.assertEqual(summary["status"], "mixed")
        self.assertEqual(summary["available_unit_count"], 1)
        self.assertEqual(summary["unavailable_unit_count"], 1)

    def test_classify_availability_payload_treats_positive_counts_as_available(self) -> None:
        cabin = {
            "cabin_id": "10973",
            "name": "Iungsdalshytta",
            "service_level": "SELF-SERVICE",
            "booking_url": "https://hyttebestilling.dnt.no/hytte/10973",
            "ut_url": "https://ut.no/hytte/10973",
            "coordinates": {"longitude": 8.0, "latitude": 60.0, "elevation": 100},
        }
        payload = {
            "data": {
                "productsAndPrices": [
                    {"available": 6, "product_name": "Self service", "reason": ""},
                ]
            }
        }

        summary = dnt._classify_availability_payload(
            cabin=cabin,
            status_code=200,
            payload=payload,
            start_date=date(2026, 5, 28),
            end_date=date(2026, 5, 29),
        )

        self.assertEqual(summary["status"], "available")

    def test_classify_availability_payload_uses_zero_max_total_units_as_unavailable(self) -> None:
        cabin = {
            "cabin_id": "10232",
            "name": "Snippkoia",
            "service_level": "NO-SERVICE",
            "booking_url": "https://hyttebestilling.dnt.no/hytte/10232",
            "ut_url": "https://ut.no/hytte/10232",
            "coordinates": {"longitude": 12.0, "latitude": 61.0, "elevation": 200},
        }
        payload = {
            "data": {
                "productsAndPrices": [],
                "maxTotalUnitsThatCanBeAvailable": 0,
            }
        }

        summary = dnt._classify_availability_payload(
            cabin=cabin,
            status_code=200,
            payload=payload,
            start_date=date(2026, 5, 28),
            end_date=date(2026, 5, 29),
        )

        self.assertEqual(summary["status"], "unavailable")
        self.assertEqual(summary["record"]["availability_source"], "maxTotalUnitsThatCanBeAvailable")
        self.assertIn("selected period", summary["record"]["reason"])

    def test_classify_availability_payload_uses_faultstring_fallback(self) -> None:
        cabin = {
            "cabin_id": "10245",
            "name": "Closed cabin",
            "service_level": "NO-SERVICE",
            "booking_url": "https://hyttebestilling.dnt.no/hytte/10245",
            "ut_url": "https://ut.no/hytte/10245",
            "coordinates": {"longitude": 10.0, "latitude": 60.0, "elevation": 100},
        }

        summary = dnt._classify_availability_payload(
            cabin=cabin,
            status_code=500,
            payload={"error": {"faultstring": "Hytta er stengt i valgt periode."}},
            start_date=date(2026, 5, 28),
            end_date=date(2026, 5, 29),
        )

        self.assertEqual(summary["status"], "unavailable")
        self.assertEqual(summary["record"]["availability_source"], "faultstring")
        self.assertIn("stengt", summary["record"]["reason"])

    def test_fetch_unavailable_dnt_cabins_writes_only_unavailable_rows(self) -> None:
        source_records = [
            {
                "cabin_id": "1099",
                "name": "Nersetra",
                "service_level": "SELF-SERVICE",
                "booking_url": "https://hyttebestilling.dnt.no/hytte/1099",
                "ut_url": "https://ut.no/hytte/1099",
                "coordinates": {"longitude": 8.433688, "latitude": 63.218515, "elevation": 182},
            },
            {
                "cabin_id": "1098",
                "name": "Trollstua",
                "service_level": "SELF-SERVICE",
                "booking_url": "https://hyttebestilling.dnt.no/hytte/1098",
                "ut_url": "https://ut.no/hytte/1098",
                "coordinates": {"longitude": 8.020495, "latitude": 63.159423, "elevation": 75},
            },
        ]
        written_payloads: dict[str, object] = {}

        class FakeResponse:
            def __init__(self, payload: dict[str, object], status_code: int = 200) -> None:
                self._payload = payload
                self.status_code = status_code

            def json(self) -> dict[str, object]:
                return self._payload

        def fake_fetch_response(session, url, *, timeout_seconds, retries):
            if "cabinId=1099" in url:
                return FakeResponse(
                    {
                        "data": {
                            "productsAndPrices": [
                                {"available": 0, "unit_name": "Bed 1", "reason": "Booked"},
                                {"available": 0, "unit_name": "Bed 2", "reason": "Booked"},
                            ]
                        }
                    }
                )
            return FakeResponse(
                {
                    "data": {
                        "productsAndPrices": [
                            {"available": 1, "unit_name": "Bed 1", "reason": ""},
                            {"available": 0, "unit_name": "Bed 2", "reason": "Booked"},
                        ]
                    }
                }
            )

        def fake_write_json(path, payload):
            written_payloads[path] = payload

        with (
            patch.object(dnt.os.path, "isfile", return_value=True),
            patch.object(dnt, "_load_json_records", return_value=source_records),
            patch.object(dnt, "_write_json", side_effect=fake_write_json),
            patch.object(dnt, "_fetch_response", side_effect=fake_fetch_response),
        ):
            result = dnt.fetch_unavailable_dnt_cabins(
                source_path="source.json",
                output_path="unavailable.json",
                metadata_path="unavailable.meta.json",
                start_date=date(2026, 5, 28),
                end_date=date(2026, 5, 29),
                progress_interval=0,
            )

        self.assertEqual(result, 0)
        self.assertEqual(len(written_payloads["unavailable.json"]), 1)
        row = written_payloads["unavailable.json"][0]
        self.assertEqual(row["cabin_id"], "1099")
        self.assertEqual(row["unit_name"], "Bed 1")
        self.assertEqual(written_payloads["unavailable.meta.json"]["unavailable_count"], 1)
        self.assertEqual(written_payloads["unavailable.meta.json"]["mixed_count"], 1)


if __name__ == "__main__":
    unittest.main()
