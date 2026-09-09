from __future__ import annotations

import unittest

from Qgis import airbnb_cabins


class AirbnbQgisLayerTests(unittest.TestCase):
    def test_resolve_airbnb_layer_name_uses_metadata_override(self) -> None:
        self.assertEqual(
            airbnb_cabins.resolve_airbnb_layer_name({"layer_name": "all_entries"}),
            "all_entries",
        )

    def test_format_airbnb_subgroup_name_uses_selected_area_label(self) -> None:
        subgroup_name = airbnb_cabins.format_airbnb_subgroup_name(
            {"selected_area": "rogaland", "selected_area_label": "Rogaland"}
        )
        self.assertEqual(subgroup_name, "Rogaland-airbnb")

        grouped_subgroup_name = airbnb_cabins.format_airbnb_subgroup_name(
            {
                "selected_area": "osloAkershusVestfoldOstfold",
                "selected_area_label": "Oslo/Akershus/Vestfold/Østfold",
            }
        )
        self.assertEqual(grouped_subgroup_name, "Oslo-Akershus-Vestfold-Østfold-airbnb")

    def test_build_airbnb_gpkg_path_uses_selected_area_key(self) -> None:
        gpkg_path = airbnb_cabins.build_airbnb_gpkg_path({"selected_area": "rogaland"})
        self.assertTrue(gpkg_path.endswith("Qgis\\airbnb-cabins-rogaland.gpkg"))

    def test_build_airbnb_gpkg_path_uses_custom_layer_name_for_all_entries(self) -> None:
        gpkg_path = airbnb_cabins.build_airbnb_gpkg_path(
            {"selected_area": "rogaland", "layer_name": "all_entries"}
        )
        self.assertTrue(gpkg_path.endswith("Qgis\\all_entries-rogaland.gpkg"))

    def test_build_airbnb_gpkg_path_uses_custom_layer_name_for_check_in_homes(self) -> None:
        gpkg_path = airbnb_cabins.build_airbnb_gpkg_path(
            {"selected_area": "rogaland", "layer_name": "check_in_homes"}
        )
        self.assertTrue(gpkg_path.endswith("Qgis\\check_in_homes-rogaland.gpkg"))

    def test_build_airbnb_gpkg_path_uses_custom_layer_name_for_unavailable_check_in_homes(self) -> None:
        gpkg_path = airbnb_cabins.build_airbnb_gpkg_path(
            {"selected_area": "rogaland", "layer_name": "check_in_homes_not_available"}
        )
        self.assertTrue(gpkg_path.endswith("Qgis\\check_in_homes_not_available-rogaland.gpkg"))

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
