from __future__ import annotations

import html
import json
import unittest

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


if __name__ == "__main__":
    unittest.main()
