from __future__ import annotations

import html
import json
import unittest
from datetime import date
from unittest.mock import MagicMock, patch

from Cabins import statskog


def _build_sample_html() -> str:
    payload = {
        "api": "/arcgis",
        "layers": [
            {
                "id": "apen_bu_og_gamme",
                "type": "FeatureLayer",
                "spatialReference": {"wkid": 25833},
                "source": [
                    {
                        "attributes": {
                            "id": 15,
                            "ref": "20",
                            "category": "Åpen bu",
                            "name": "100-årsbua",
                            "county": "Nordland",
                            "municipality": "Narvik",
                            "source": "esri",
                            "specs": [{"label": "Pris", "value": "Fri bruk"}],
                            "price": {"label": "Pris", "value": 0},
                            "imageLarge": "https://example.test/100arsbua-large.jpg",
                            "ingress": "Kort ingress",
                            "body": "Lang beskrivelse",
                        },
                        "geometry": {"x": 613973.2339, "y": 7602483.3638},
                    },
                    {
                        "attributes": {
                            "id": 15,
                            "ref": "20",
                            "category": "Åpen bu",
                            "name": "100-årsbua duplikat",
                        },
                        "geometry": {"x": 613973.2339, "y": 7602483.3638},
                    },
                    {
                        "attributes": {
                            "id": 122,
                            "category": "Hytteutleie",
                            "name": "Øyarvassbu",
                            "county": "Agder",
                            "municipality": "Sirdal",
                            "source": "inatur",
                            "url": "https://www.inatur.no/tilbud/123",
                            "specs": [],
                            "price": {"label": "Døgnpris fra", "value": 800},
                            "imageSmall": "https://example.test/oyarvassbu-small.jpg",
                        },
                        "geometry": {"x": 338933.7, "y": 6547610.2},
                    },
                    {
                        "attributes": {
                            "id": 999,
                            "category": "Åremål",
                            "name": "Manglende geometri",
                        },
                        "geometry": {"x": None, "y": 6547610.2},
                    },
                ],
            }
        ],
    }
    encoded_map = "{" + html.escape(json.dumps(payload, ensure_ascii=False), quote=True) + "}"
    return f'<cabins-component map="{encoded_map}"></cabins-component>'


class StatskogExtractionTests(unittest.TestCase):
    def test_extract_statskog_map_payload_decodes_double_braced_map_json(self) -> None:
        payload = statskog.extract_statskog_map_payload(_build_sample_html())

        self.assertEqual(payload["api"], "/arcgis")
        self.assertEqual(len(payload["layers"]), 1)
        self.assertEqual(payload["layers"][0]["id"], "apen_bu_og_gamme")

    def test_extract_statskog_feature_rows_normalizes_fields_and_stats(self) -> None:
        payload = statskog.extract_statskog_map_payload(_build_sample_html())

        rows, stats = statskog.extract_statskog_feature_rows(payload)

        self.assertEqual(stats["input_count"], 4)
        self.assertEqual(stats["feature_count"], 2)
        self.assertEqual(stats["duplicate_cabin_ids"], 1)
        self.assertEqual(stats["skipped_count"], 1)

        first_row = rows[0]
        second_row = rows[1]

        self.assertEqual(first_row["cabin_id"], "15")
        self.assertEqual(first_row["name"], "100-årsbua")
        self.assertEqual(first_row["category"], "Åpen bu")
        self.assertEqual(first_row["county"], "Nordland")
        self.assertEqual(first_row["municipality"], "Narvik")
        self.assertEqual(first_row["details_url"], "https://www.statskog.no/hytter-og-friluftsliv/hytter-koier-og-aremal/vis-20")
        self.assertEqual(first_row["image_url"], "https://example.test/100arsbua-large.jpg")
        self.assertEqual(first_row["price_label"], "Pris")
        self.assertEqual(first_row["price_value"], 0.0)
        self.assertEqual(first_row["specs"], "Pris: Fri bruk")
        self.assertEqual(first_row["layer_id"], "apen_bu_og_gamme")
        self.assertAlmostEqual(first_row["easting"], 613973.2339)
        self.assertAlmostEqual(first_row["northing"], 7602483.3638)

        self.assertEqual(second_row["cabin_id"], "122")
        self.assertEqual(second_row["details_url"], "https://www.inatur.no/tilbud/123")
        self.assertEqual(second_row["image_url"], "https://example.test/oyarvassbu-small.jpg")
        self.assertEqual(second_row["price_label"], "Døgnpris fra")
        self.assertEqual(second_row["price_value"], 800.0)


def _build_inatur_html_with_kort(kort_ids: list[str]) -> str:
    kort_list = [{"id": k, "tittel": "Hytte", "type": "hyttekort"} for k in kort_ids]
    payload = {"kort": kort_list, "title": "Test Hytte"}
    return f'<script>var json = JSON.parse(JSON.stringify({json.dumps(payload)}));</script>'


def _make_urlopen_side_effect(byte_responses: list[bytes]):
    """Return a urlopen side_effect that yields pre-canned byte responses in order."""
    call_index = [0]

    def side_effect(request, timeout=None):
        idx = call_index[0]
        call_index[0] += 1
        if idx >= len(byte_responses):
            raise AssertionError(f"Unexpected urlopen call #{idx + 1}")
        mock_resp = MagicMock()
        mock_resp.read.return_value = byte_responses[idx]
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        return mock_resp

    return side_effect


class StatskogTilbudIdTests(unittest.TestCase):
    def test_extract_tilbud_id_from_valid_url(self) -> None:
        result = statskog._extract_tilbud_id("https://www.inatur.no/tilbud/575e985ae4b0756cc774b6dc")
        self.assertEqual(result, "575e985ae4b0756cc774b6dc")

    def test_extract_tilbud_id_returns_none_for_invalid_url(self) -> None:
        self.assertIsNone(statskog._extract_tilbud_id("https://www.statskog.no/vis-123"))
        self.assertIsNone(statskog._extract_tilbud_id(""))
        self.assertIsNone(statskog._extract_tilbud_id(None))  # type: ignore[arg-type]

    def test_extract_tilbud_id_handles_ids_with_hyphens(self) -> None:
        result = statskog._extract_tilbud_id("https://www.inatur.no/tilbud/abc-123-def")
        self.assertEqual(result, "abc-123-def")

    def test_extract_tilbud_id_ignores_query_and_fragment(self) -> None:
        result = statskog._extract_tilbud_id("https://www.inatur.no/tilbud/abc123?tab=info#section")
        self.assertEqual(result, "abc123")


class StatskogKortIdTests(unittest.TestCase):
    def test_extract_kort_ids_from_html_returns_ids(self) -> None:
        html_page = _build_inatur_html_with_kort(["kort-id-001", "kort-id-002"])
        result = statskog.extract_kort_ids_from_html(html_page)
        self.assertEqual(result, ["kort-id-001", "kort-id-002"])

    def test_extract_kort_ids_from_html_returns_empty_when_no_kort(self) -> None:
        html_page = '<script>var json = JSON.parse(JSON.stringify({"title": "No kort here"}));</script>'
        result = statskog.extract_kort_ids_from_html(html_page)
        self.assertEqual(result, [])

    def test_extract_kort_ids_from_html_returns_empty_for_missing_pattern(self) -> None:
        result = statskog.extract_kort_ids_from_html("<html><body>nothing here</body></html>")
        self.assertEqual(result, [])

    def test_extract_kort_ids_from_html_handles_empty_input(self) -> None:
        self.assertEqual(statskog.extract_kort_ids_from_html(""), [])


class StatskogAvailabilityTests(unittest.TestCase):
    def _avail_response(self, check_date: date, antall: int) -> bytes:
        dato_streng = f"{check_date.day}/{check_date.month}/{check_date.year}"
        return json.dumps([{"antall": antall, "dato": 1748725200000, "datoStreng": dato_streng}]).encode()

    def test_fetch_cabin_availability_returns_true_when_available(self) -> None:
        check_date = date(2026, 6, 1)
        with patch("Cabins.statskog.urlopen", side_effect=_make_urlopen_side_effect([self._avail_response(check_date, 1)])):
            result = statskog.fetch_cabin_availability_for_date("tilbud-id", "kort-id", check_date, timeout=5)
        self.assertTrue(result)

    def test_fetch_cabin_availability_returns_false_when_unavailable(self) -> None:
        check_date = date(2026, 6, 1)
        with patch("Cabins.statskog.urlopen", side_effect=_make_urlopen_side_effect([self._avail_response(check_date, 0)])):
            result = statskog.fetch_cabin_availability_for_date("tilbud-id", "kort-id", check_date, timeout=5)
        self.assertFalse(result)

    def test_fetch_cabin_availability_returns_none_on_error(self) -> None:
        check_date = date(2026, 6, 1)
        with patch("Cabins.statskog.urlopen", side_effect=Exception("network error")):
            result = statskog.fetch_cabin_availability_for_date("tilbud-id", "kort-id", check_date, timeout=5)
        self.assertIsNone(result)


class StatskogUnavailableCabinsTests(unittest.TestCase):
    def _make_inatur_row(self, cabin_id: str = "122", tilbud_id: str = "abc123") -> dict:
        return {
            "cabin_id": cabin_id,
            "ref": "",
            "name": f"Test Hytte {cabin_id}",
            "category": "Hytteutleie",
            "county": "Oslo",
            "municipality": "Oslo",
            "source": "inatur",
            "details_url": f"https://www.inatur.no/tilbud/{tilbud_id}",
            "image_url": "",
            "price_label": "Pris",
            "price_value": 1000.0,
            "specs": "",
            "ingress": "",
            "body": "",
            "layer_id": "hytteutleie",
            "easting": 263122.0,
            "northing": 6651099.0,
        }

    def test_fetch_unavailable_returns_empty_for_non_inatur_rows(self) -> None:
        rows = [{"source": "esri", "details_url": "https://www.statskog.no/vis-1", "cabin_id": "1"}]
        result = statskog.fetch_unavailable_statskog_cabins(rows, date(2026, 6, 1), sleep_between=0.0, print_func=lambda *a: None)
        self.assertEqual(result, [])

    def test_fetch_unavailable_marks_cabin_as_unavailable(self) -> None:
        check_date = date(2026, 6, 1)
        kort_id = "kort-aaa"
        dato_streng = f"{check_date.day}/{check_date.month}/{check_date.year}"

        page_html = _build_inatur_html_with_kort([kort_id]).encode()
        avail_json = json.dumps([{"antall": 0, "dato": 0, "datoStreng": dato_streng}]).encode()

        row = self._make_inatur_row()
        with patch(
            "Cabins.statskog.urlopen",
            side_effect=_make_urlopen_side_effect([page_html, avail_json]),
        ):
            result = statskog.fetch_unavailable_statskog_cabins([row], check_date, sleep_between=0.0, print_func=lambda *a: None)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["cabin_id"], "122")
        self.assertEqual(result[0]["kort_id"], kort_id)
        self.assertEqual(result[0]["check_date"], check_date.strftime(statskog.STATSKOG_PICKER_FORMAT))

    def test_fetch_unavailable_excludes_available_cabin(self) -> None:
        check_date = date(2026, 6, 1)
        kort_id = "kort-bbb"
        dato_streng = f"{check_date.day}/{check_date.month}/{check_date.year}"

        page_html = _build_inatur_html_with_kort([kort_id]).encode()
        avail_json = json.dumps([{"antall": 1, "dato": 0, "datoStreng": dato_streng}]).encode()

        row = self._make_inatur_row()
        with patch(
            "Cabins.statskog.urlopen",
            side_effect=_make_urlopen_side_effect([page_html, avail_json]),
        ):
            result = statskog.fetch_unavailable_statskog_cabins([row], check_date, sleep_between=0.0, print_func=lambda *a: None)

        self.assertEqual(result, [])

    def test_fetch_unavailable_cabin_with_multiple_kort_all_unavailable(self) -> None:
        """Cabin is unavailable only when ALL kort are unavailable."""
        check_date = date(2026, 6, 1)
        kort_ids = ["kort-ccc", "kort-ddd"]
        dato_streng = f"{check_date.day}/{check_date.month}/{check_date.year}"

        page_html = _build_inatur_html_with_kort(kort_ids).encode()
        avail_0 = json.dumps([{"antall": 0, "dato": 0, "datoStreng": dato_streng}]).encode()
        avail_1 = json.dumps([{"antall": 0, "dato": 0, "datoStreng": dato_streng}]).encode()

        row = self._make_inatur_row()
        with patch(
            "Cabins.statskog.urlopen",
            side_effect=_make_urlopen_side_effect([page_html, avail_0, avail_1]),
        ):
            result = statskog.fetch_unavailable_statskog_cabins([row], check_date, sleep_between=0.0, print_func=lambda *a: None)

        self.assertEqual(len(result), 1)

    def test_fetch_unavailable_cabin_with_one_available_kort_is_available(self) -> None:
        """Cabin is available if any kort is available."""
        check_date = date(2026, 6, 1)
        kort_ids = ["kort-eee", "kort-fff"]
        dato_streng = f"{check_date.day}/{check_date.month}/{check_date.year}"

        page_html = _build_inatur_html_with_kort(kort_ids).encode()
        avail_0 = json.dumps([{"antall": 0, "dato": 0, "datoStreng": dato_streng}]).encode()
        avail_1 = json.dumps([{"antall": 1, "dato": 0, "datoStreng": dato_streng}]).encode()

        row = self._make_inatur_row()
        with patch(
            "Cabins.statskog.urlopen",
            side_effect=_make_urlopen_side_effect([page_html, avail_0, avail_1]),
        ):
            result = statskog.fetch_unavailable_statskog_cabins([row], check_date, sleep_between=0.0, print_func=lambda *a: None)

        self.assertEqual(result, [])


def _build_statskog_cabin_html(driftstatus: str | None = "Tilgjengelig") -> str:
    if driftstatus is None:
        return "<html><body><div>No status here</div></body></html>"
    return (
        '<div class="label">Driftstatus</div>\n'
        f'<div class="value">{driftstatus}</div>'
    )


def _build_statskog_detail_html() -> str:
    return """
<div class="label">Pris</div>
<div class="value">Fri bruk</div>
<div class="label">Antall soveplasser</div>
<div class="value">2</div>
<div class="label">Areal</div>
<div class="value">6 m<sup>2</sup></div>
<div class="label">Driftstatus</div>
<div class="value">Tilgjengelig</div>
<div class="label">Veibeskrivelse</div>
<div class="value">Gå 2 km<br />fra parkeringen.</div>
<div class="label">Buvettregler</div>
<div class="value"><a href="/buvettregler">Regler for bruk</a></div>
"""


class StatskogDriftstatusTests(unittest.TestCase):
    def test_extract_driftstatus_returns_tilgjengelig(self) -> None:
        html_page = _build_statskog_cabin_html("Tilgjengelig")
        result = statskog.extract_driftstatus_from_html(html_page)
        self.assertEqual(result, "Tilgjengelig")

    def test_extract_driftstatus_returns_stengt(self) -> None:
        html_page = _build_statskog_cabin_html("Stengt")
        result = statskog.extract_driftstatus_from_html(html_page)
        self.assertEqual(result, "Stengt")

    def test_extract_driftstatus_returns_none_when_absent(self) -> None:
        html_page = _build_statskog_cabin_html(None)
        result = statskog.extract_driftstatus_from_html(html_page)
        self.assertIsNone(result)

    def test_extract_driftstatus_returns_none_for_empty_html(self) -> None:
        self.assertIsNone(statskog.extract_driftstatus_from_html(""))

    def test_extract_driftstatus_strips_whitespace(self) -> None:
        html_page = (
            '<div class="label">Driftstatus</div>\n'
            '<div class="value">  Tilgjengelig  </div>'
        )
        result = statskog.extract_driftstatus_from_html(html_page)
        self.assertEqual(result, "Tilgjengelig")


class StatskogDirectDetailsTests(unittest.TestCase):
    def test_extract_direct_details_from_html_returns_all_pairs(self) -> None:
        details = statskog.extract_direct_statskog_details_from_html(_build_statskog_detail_html())

        self.assertEqual(details["Pris"], "Fri bruk")
        self.assertEqual(details["Antall soveplasser"], "2")
        self.assertEqual(details["Areal"], "6 m2")
        self.assertEqual(details["Driftstatus"], "Tilgjengelig")
        self.assertEqual(details["Veibeskrivelse"], "Gå 2 km fra parkeringen.")
        self.assertEqual(details["Buvettregler"], "Regler for bruk")

    def test_enrich_direct_statskog_row_merges_specs_and_body(self) -> None:
        row = {
            "name": "Barlinddalshytta",
            "specs": "Pris: Fri bruk",
            "body": "Kort beskrivelse",
        }

        enriched = statskog.enrich_direct_statskog_row(row, _build_statskog_detail_html())

        self.assertEqual(enriched["driftstatus"], "Tilgjengelig")
        self.assertIn("Antall soveplasser: 2", enriched["specs"])
        self.assertIn("Areal: 6 m2", enriched["specs"])
        self.assertEqual(enriched["specs"].count("Pris: Fri bruk"), 1)
        self.assertIn("Veibeskrivelse: Gå 2 km fra parkeringen.", enriched["body"])
        self.assertIn("Buvettregler: Regler for bruk", enriched["body"])


class StatskogDirectUnavailableTests(unittest.TestCase):
    def _make_esri_row(self, cabin_id: str = "20", name: str = "Test Bu") -> dict:
        return {
            "cabin_id": cabin_id,
            "ref": cabin_id,
            "name": name,
            "category": "Åpen bu",
            "county": "Nordland",
            "municipality": "Narvik",
            "source": "esri",
            "details_url": f"https://www.statskog.no/hytter-og-friluftsliv/hytter-koier-og-aremal/vis-{cabin_id}",
            "image_url": "",
            "price_label": "Pris",
            "price_value": 0.0,
            "specs": "Pris: Fri bruk",
            "ingress": "",
            "body": "",
            "layer_id": "apen_bu_og_gamme",
            "easting": 613973.0,
            "northing": 7602483.0,
        }

    def _make_aremal_row(self) -> dict:
        return {**self._make_esri_row("99"), "source": "aremal"}

    def test_skips_aremal_rows(self) -> None:
        rows = [self._make_aremal_row()]
        result = statskog.fetch_unavailable_statskog_direct_cabins(
            rows, sleep_between=0.0, print_func=lambda *a: None
        )
        self.assertEqual(result, [])

    def test_available_cabin_not_returned(self) -> None:
        row = self._make_esri_row()
        html_bytes = _build_statskog_detail_html().encode()
        with patch(
            "Cabins.statskog.urlopen",
            side_effect=_make_urlopen_side_effect([html_bytes]),
        ):
            result = statskog.fetch_unavailable_statskog_direct_cabins(
                [row], sleep_between=0.0, print_func=lambda *a: None
            )
        self.assertEqual(result, [])
        self.assertEqual(row["driftstatus"], "Tilgjengelig")
        self.assertIn("Antall soveplasser: 2", row["specs"])
        self.assertIn("Veibeskrivelse: Gå 2 km fra parkeringen.", row["body"])

    def test_cabin_with_no_driftstatus_not_returned(self) -> None:
        row = self._make_esri_row()
        html_bytes = _build_statskog_cabin_html(None).encode()
        with patch(
            "Cabins.statskog.urlopen",
            side_effect=_make_urlopen_side_effect([html_bytes]),
        ):
            result = statskog.fetch_unavailable_statskog_direct_cabins(
                [row], sleep_between=0.0, print_func=lambda *a: None
            )
        self.assertEqual(result, [])

    def test_stengt_cabin_returned_as_unavailable(self) -> None:
        row = self._make_esri_row("42", "Barlinddalshytta")
        html_bytes = _build_statskog_cabin_html("Stengt").encode()
        with patch(
            "Cabins.statskog.urlopen",
            side_effect=_make_urlopen_side_effect([html_bytes]),
        ):
            result = statskog.fetch_unavailable_statskog_direct_cabins(
                [row], sleep_between=0.0, print_func=lambda *a: None
            )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["cabin_id"], "42")
        self.assertEqual(result[0]["driftstatus"], "Stengt")
        self.assertEqual(row["driftstatus"], "Stengt")

    def test_fetch_error_skips_cabin(self) -> None:
        row = self._make_esri_row()
        with patch("Cabins.statskog.urlopen", side_effect=Exception("connection refused")):
            result = statskog.fetch_unavailable_statskog_direct_cabins(
                [row], sleep_between=0.0, print_func=lambda *a: None
            )
        self.assertEqual(result, [])

    def test_only_esri_rows_are_checked(self) -> None:
        """inatur rows should not be passed to the direct checker."""
        inatur_row = {
            **self._make_esri_row("122"),
            "source": "inatur",
            "details_url": "https://www.inatur.no/tilbud/abc",
        }
        with patch("Cabins.statskog.urlopen") as mock_urlopen:
            statskog.fetch_unavailable_statskog_direct_cabins(
                [inatur_row], sleep_between=0.0, print_func=lambda *a: None
            )
        mock_urlopen.assert_not_called()


class StatskogAllRowsAvailabilityTests(unittest.TestCase):
    def test_combined_checker_processes_all_row_groups_in_one_pass(self) -> None:
        rows = [
            {"cabin_id": "1", "source": "inatur", "details_url": "https://www.inatur.no/tilbud/a", "name": "Inatur"},
            {"cabin_id": "2", "source": "esri", "details_url": "https://www.statskog.no/vis-2", "name": "Esri"},
            {"cabin_id": "3", "source": "aremal", "details_url": "https://www.statskog.no/kattleikasen", "name": "Aremal"},
        ]
        check_date = date(2026, 6, 1)
        inatur_unavailable = {**rows[0], "check_date": "01.06.2026", "kort_id": "kort-1"}
        direct_enriched = {**rows[1], "driftstatus": "Stengt", "specs": "Pris: Fri bruk"}
        messages: list[str] = []

        with (
            patch(
                "Cabins.statskog._check_inatur_statskog_row",
                return_value=inatur_unavailable,
            ) as mock_inatur,
            patch(
                "Cabins.statskog._check_direct_statskog_row",
                return_value=(direct_enriched, direct_enriched),
            ) as mock_direct,
        ):
            result, stats = statskog.fetch_unavailable_statskog_rows(
                rows,
                check_date,
                sleep_between=0.0,
                print_func=lambda msg: messages.append(msg),
            )

        mock_inatur.assert_called_once()
        mock_direct.assert_called_once()
        self.assertEqual(result, [inatur_unavailable, direct_enriched])
        self.assertEqual(rows[1]["driftstatus"], "Stengt")
        self.assertEqual(
            stats,
            {
                "total_rows": 3,
                "inatur_rows": 1,
                "esri_rows": 1,
                "aremal_rows": 1,
                "other_rows": 0,
                "checked_rows": 2,
                "unavailable_rows": 2,
            },
        )
        self.assertTrue(any(msg.startswith("[3/3]") for msg in messages))
        self.assertIn("Checking Statskog cabins: 1 inatur, 1 direct statskog.no, 1 åremål, 0 other.", messages[0])

    def test_combined_checker_counts_unknown_sources(self) -> None:
        rows = [{"cabin_id": "9", "source": "mystery", "details_url": "", "name": "Unknown"}]

        with (
            patch("Cabins.statskog._check_inatur_statskog_row"),
            patch("Cabins.statskog._check_direct_statskog_row"),
        ):
            result, stats = statskog.fetch_unavailable_statskog_rows(
                rows,
                date(2026, 6, 1),
                sleep_between=0.0,
                print_func=lambda *a: None,
            )

        self.assertEqual(result, [])
        self.assertEqual(stats["total_rows"], 1)
        self.assertEqual(stats["other_rows"], 1)
        self.assertEqual(stats["checked_rows"], 0)


class StatskogMainTests(unittest.TestCase):
    def test_main_accepts_date_argument_and_runs_combined_checker(self) -> None:
        rows = [{"cabin_id": "1", "source": "inatur", "details_url": "https://www.inatur.no/tilbud/a"}]
        row_stats = {
            "input_count": 1,
            "feature_count": 1,
            "duplicate_cabin_ids": 0,
            "skipped_count": 0,
        }
        availability_stats = {
            "total_rows": 1,
            "inatur_rows": 1,
            "esri_rows": 0,
            "aremal_rows": 0,
            "other_rows": 0,
            "checked_rows": 1,
            "unavailable_rows": 0,
        }

        with (
            patch("Cabins.statskog.fetch_statskog_feature_rows", return_value=(rows, row_stats)),
            patch(
                "Cabins.statskog.fetch_unavailable_statskog_rows",
                return_value=([], availability_stats),
            ) as mock_combined,
            patch("builtins.print"),
        ):
            exit_code = statskog.main(["--date", "01.06.2026"])

        self.assertEqual(exit_code, 0)
        mock_combined.assert_called_once_with(rows, date(2026, 6, 1), timeout=statskog.DEFAULT_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
