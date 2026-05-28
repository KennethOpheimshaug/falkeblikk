from __future__ import annotations

from datetime import date, datetime, time as datetime_time
import unittest
from unittest.mock import ANY, MagicMock, patch

from Cabins import inatur


class InaturTests(unittest.TestCase):
    def test_extract_inatur_detail_payload_skips_non_detail_blob(self) -> None:
        page_html = """
        <script>
        json = JSON.parse(JSON.stringify({"totalpris": 0, "antall": 0}));
        json = JSON.parse(JSON.stringify({
          "class": "hyttetilbud",
          "id": "6811bdfdce26fe306d6bbb19",
          "hyttedetaljer": {"address": {"adresselinje1": "Testveien 1"}}
        }));
        </script>
        """

        payload = inatur._extract_inatur_detail_payload(page_html)

        self.assertEqual(payload["class"], "hyttetilbud")
        self.assertEqual(payload["id"], "6811bdfdce26fe306d6bbb19")

    def test_extract_inatur_coordinates_from_html_reads_northing_and_easting(self) -> None:
        page_html = """
        <script>
        json = JSON.parse(JSON.stringify({
          "veibeskrivelse": {
            "tekst": "<p>Gps koordinatorer:</p><p>Nord 6859847.05 Øst 194986.48</p>"
          }
        }));
        </script>
        """

        coordinates = inatur.extract_inatur_coordinates_from_html(page_html)

        self.assertEqual(
            coordinates,
            {"northing": 6859847.05, "easting": 194986.48},
        )

    def test_extract_inatur_coordinates_from_html_falls_back_to_map_service(self) -> None:
        page_html = """
        <script>
        json = JSON.parse(JSON.stringify({"totalpris": 0, "antall": 0}));
        json = JSON.parse(JSON.stringify({
          "class": "hyttetilbud",
          "id": "63864d5225d3e026d18f0cbc",
          "kartId": "63864d5225d3e026d18f0cbc",
          "veibeskrivelse": null,
          "hyttedetaljer": {
            "address": {
              "adresselinje1": "Nabben 41",
              "postnummer": "2500",
              "poststed": "Tynset"
            }
          }
        }));
        </script>
        """

        with patch.object(
            inatur,
            "_query_inatur_map_service_coordinates",
            return_value={"northing": 6915848.2, "easting": 268606.5},
        ) as mocked_query:
            coordinates = inatur.extract_inatur_coordinates_from_html(
                page_html,
                detail_url="/hytte/63864d5225d3e026d18f0cbc/test",
            )

        self.assertEqual(coordinates, {"northing": 6915848.2, "easting": 268606.5})
        mocked_query.assert_called_once_with("63864d5225d3e026d18f0cbc", session=None)

    def test_fetch_inatur_coordinates_resolves_relative_detail_url(self) -> None:
        response = MagicMock()
        response.text = """
        <script>
        json = JSON.parse(JSON.stringify({
          "veibeskrivelse": {
            "tekst": "<p>Nord 6859847.05 Øst 194986.48</p>"
          }
        }));
        </script>
        """

        with patch.object(inatur.requests, "get", return_value=response) as mocked_get:
            coordinates = inatur.fetch_inatur_coordinates("/hytte/6811bdfdce26fe306d6bbb19")

        self.assertEqual(coordinates, {"northing": 6859847.05, "easting": 194986.48})
        mocked_get.assert_called_once_with(
            "https://www.inatur.no/hytte/6811bdfdce26fe306d6bbb19",
            timeout=30,
        )

    def test_geometry_to_inatur_coordinates_uses_bbox_center_for_rings(self) -> None:
        coordinates = inatur._geometry_to_inatur_coordinates(
            {
                "rings": [
                    [
                        [10.0, 59.0],
                        [12.0, 59.0],
                        [12.0, 61.0],
                        [10.0, 61.0],
                        [10.0, 59.0],
                    ]
                ]
            }
        )

        self.assertEqual(coordinates, {"northing": 60.0, "easting": 11.0})

    def test_query_inatur_map_service_coordinates_returns_point_geometry(self) -> None:
        response_empty = MagicMock()
        response_empty.json.return_value = {"features": []}
        response_hit = MagicMock()
        response_hit.json.return_value = {
            "features": [
                {
                    "attributes": {"tilbudsid": "63864d5225d3e026d18f0cbc"},
                    "geometry": {
                        "x": 268606.5,
                        "y": 6915848.2,
                    }
                }
            ]
        }

        with patch.object(inatur.requests, "Session") as mocked_session:
            mocked_session.return_value.get.side_effect = [response_empty, response_hit]
            coordinates = inatur._query_inatur_map_service_coordinates("63864d5225d3e026d18f0cbc")

        self.assertEqual(coordinates, {"northing": 6915848.2, "easting": 268606.5})
        self.assertEqual(mocked_session.return_value.get.call_args_list[0].args[0], f"{inatur.INATUR_MAP_SERVICE_URL}/0/query")
        self.assertEqual(mocked_session.return_value.get.call_args_list[1].args[0], f"{inatur.INATUR_MAP_SERVICE_URL}/5/query")

    def test_fetch_inatur_map_coordinates_by_offer_ids_batches_and_matches_ids(self) -> None:
        response = MagicMock()
        response.json.return_value = {
            "features": [
                {
                    "attributes": {"tilbudsid": "offer-1"},
                    "geometry": {"x": 10.0, "y": 20.0},
                }
            ]
        }

        with patch.object(inatur.requests, "Session") as mocked_session:
            mocked_session.return_value.get.return_value = response

            coordinates = inatur.fetch_inatur_map_coordinates_by_offer_ids(["offer-1", "offer-2"])

        self.assertEqual(coordinates["offer-1"], {"northing": 20.0, "easting": 10.0})
        self.assertEqual(len(mocked_session.return_value.get.call_args_list), len(inatur.INATUR_MAP_LAYER_IDS))

    def test_build_inatur_params_matches_site_style_request(self) -> None:
        start_date = date(2026, 5, 13)
        end_date = date(2026, 5, 14)

        params = inatur._build_inatur_params(
            start_date=start_date,
            end_date=end_date,
            available=True,
            page=3,
        )

        self.assertEqual(params["ledig"], "true")
        self.assertEqual(params["p"], 3)
        self.assertNotIn("fra", params)
        self.assertNotIn("til", params)
        self.assertIn('"felt":"antallSenger","fra":1,"til":"*"', params["f"])
        self.assertIn('"electricity":true', params["f"])
        self.assertIn('"cellularCoverage":true', params["f"])
        self.assertNotIn('"parking":true', params["f"])

    def test_fetch_inatur_cabins_uses_selected_window_for_requests(self) -> None:
        response_page = MagicMock()
        response_page.json.return_value = {"resultat": [{"id": "123", "tittel": "Cabin"}]}
        response_empty = MagicMock()
        response_empty.json.return_value = {"resultat": []}

        with patch.object(inatur.requests, "get", side_effect=[response_page, response_empty]) as mocked_get:
            results = inatur.fetch_inatur_cabins(
                start_date=date(2026, 5, 13),
                end_date=date(2026, 5, 14),
                available=False,
            )

        self.assertEqual(results, [{"id": "123", "type": None, "tittel": "Cabin", "url": None, "fylker": None, "antallSenger": None, "winterDistanceFromRoadInKilometers": None, "summerDistanceFromRoadInKilometers": None, "thumbnailImageSrc": None}])
        self.assertEqual(mocked_get.call_count, 2)
        first_call = mocked_get.call_args_list[0]
        self.assertEqual(first_call.args[0], inatur.INATUR_SEARCH_URL)
        self.assertEqual(first_call.kwargs["params"]["ledig"], "false")
        self.assertEqual(first_call.kwargs["params"]["p"], 0)
        self.assertNotIn("fra", first_call.kwargs["params"])
        self.assertNotIn("til", first_call.kwargs["params"])

    def test_fetch_inatur_cabins_continues_past_previous_page_cap(self) -> None:
        pages = [MagicMock() for _ in range(60)]
        for page_number, response in enumerate(pages):
            response.json.return_value = {"resultat": [{"id": f"cabin-{page_number}", "tittel": f"Cabin {page_number}"}]}
        response_empty = MagicMock()
        response_empty.json.return_value = {"resultat": []}

        with patch.object(inatur.requests, "get", side_effect=[*pages, response_empty]) as mocked_get:
            results = inatur.fetch_inatur_cabins(
                start_date=date(2026, 5, 13),
                end_date=date(2026, 5, 14),
                available=False,
            )

        self.assertEqual(len(results), 60)
        self.assertEqual(mocked_get.call_args_list[58].kwargs["params"]["p"], 58)
        self.assertEqual(mocked_get.call_args_list[59].kwargs["params"]["p"], 59)
        self.assertEqual(mocked_get.call_args_list[60].kwargs["params"]["p"], 60)

    def test_prompt_inatur_start_date_uses_shared_datepicker(self) -> None:
        with patch.object(inatur, "prompt_for_date", return_value="13.05.2026"):
            selected_date = inatur._prompt_inatur_start_date()

        self.assertEqual(selected_date, date(2026, 5, 13))

    def test_fetch_inatur_cabins_booked_attaches_coordinates_only_to_booked_cabins(self) -> None:
        with (
            patch.object(
                inatur,
                "fetch_inatur_all_cabins",
                return_value=[
                    {"id": "booked", "url": "/hytte/booked"},
                    {"id": "vacant", "url": "/hytte/vacant"},
                ],
            ),
            patch.object(
                inatur,
                "fetch_inatur_cabins_vacant",
                return_value=[{"id": "vacant", "url": "/hytte/vacant"}],
            ),
            patch.object(
                inatur,
                "fetch_inatur_map_coordinates_by_offer_ids",
                return_value={"booked": {"northing": 1.0, "easting": 2.0}},
            ),
            patch.object(
                inatur,
                "fetch_inatur_coordinates",
                return_value={"northing": 1.0, "easting": 2.0},
            ) as mocked_coordinates,
        ):
            booked = inatur.fetch_inatur_cabins_booked(
                start_date=date(2026, 5, 13),
                end_date=date(2026, 5, 14),
                include_coordinates=True,
            )

        self.assertEqual(
            booked,
            [{"id": "booked", "url": "/hytte/booked", "coordinates": {"northing": 1.0, "easting": 2.0}}],
        )
        mocked_coordinates.assert_not_called()

    def test_fetch_inatur_cabins_difference_returns_only_non_vacant_cabins(self) -> None:
        with (
            patch.object(
                inatur,
                "fetch_inatur_all_cabins",
                return_value=[
                    {"id": "unavailable", "url": "/hytte/unavailable"},
                    {"id": "available", "url": "/hytte/available"},
                ],
            ),
            patch.object(
                inatur,
                "fetch_inatur_cabins_vacant",
                return_value=[{"id": "available", "url": "/hytte/available"}],
            ),
        ):
            difference = inatur.fetch_inatur_cabins_difference(
                start_date=date(2026, 5, 13),
                end_date=date(2026, 5, 14),
                include_coordinates=False,
            )

        self.assertEqual(difference, [{"id": "unavailable", "url": "/hytte/unavailable"}])

    def test_main_uses_selected_date_and_next_day(self) -> None:
        with (
            patch.object(inatur, "_prompt_inatur_start_date", return_value=date(2026, 5, 13)),
            patch.object(inatur, "fetch_inatur_cabins_booked") as mocked_fetch,
        ):
            inatur.main()

        mocked_fetch.assert_called_once_with(
            start_date=date(2026, 5, 13),
            end_date=date(2026, 5, 14),
            include_coordinates=True,
        )


if __name__ == "__main__":
    unittest.main()
