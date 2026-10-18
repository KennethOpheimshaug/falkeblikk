"""Round-trip tests for the QGIS project write path.

Unlike ``Tests/test_qgis_project.py`` (which inspects the live project as XML), these
run the real PyQGIS code — ``setup_layer_group``, ``ensure_group_path``, the
``create_permanent_*_layer`` writers, ``add_temporal_rasters_to_project`` and the
``update_netatmo_qgis_layer`` orchestrator — inside the QGIS-bundled Python, against a
throwaway project in a temp directory. The live ``geosint.qgz`` is never touched.

The QGIS runtime is expensive to start, so each helper script runs once per class and
the individual tests assert on the captured payload. Everything skips when
``paths.QGIS_LTR_BAT`` is not installed.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest

from Qgis import add_temporal_props, airbnb_cabins, dnt_cabins, inatur_cabins
from Qgis import netatmo_precipitation, statskog_cabins
from Tests.qgis_runtime import HAS_QGIS_LAUNCHER, run_qgis_script


CABIN_GROUP_PATH = "/".join(dnt_cabins.DNT_GROUP_PATH)
RADAR_GROUP_PATH = add_temporal_props.RADAR_GROUP_PATH


def tree_layers_in(payload_saved: dict, group_path: str) -> list[str]:
    return [
        entry["name"]
        for entry in payload_saved["tree_layers"]
        if entry["group"] == group_path
    ]


@unittest.skipUnless(HAS_QGIS_LAUNCHER, "QGIS launcher not available")
class QgisProjectWriteRoundTripTests(unittest.TestCase):
    """Build a project from scratch, save it, and read the saved file back."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.work_dir = tempfile.mkdtemp(prefix="falkeblikk-qgis-")
        cls.payload = run_qgis_script("build_layers.py", cls.work_dir)
        if not cls.payload.get("ok"):
            raise AssertionError(
                f"build_layers.py failed: {cls.payload.get('error')}\n{cls.payload.get('traceback')}"
            )
        cls.saved = cls.payload["saved"]

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work_dir, ignore_errors=True)

    def test_project_is_saved_with_the_expected_identity(self) -> None:
        self.assertTrue(self.payload["project_written"])
        self.assertEqual(self.saved["title"], "Geosint")
        self.assertEqual(self.saved["project_authid"], "EPSG:25832")

    def test_setup_layer_group_creates_every_missing_level(self) -> None:
        self.assertTrue(self.payload["nested_group_created"])
        self.assertEqual(
            self.payload["group_paths_after_nested"],
            ["Prod", "Prod/Weather", "Prod/Weather/Radar", "Prod/Weather/Radar/Radar-last-3-hours"],
        )

    def test_setup_layer_group_reuses_an_existing_group(self) -> None:
        self.assertTrue(
            self.payload["nested_group_is_same_object"],
            "A second setup_layer_group call created a duplicate group",
        )

    def test_ensure_group_path_shares_one_group_across_cabin_modules(self) -> None:
        self.assertTrue(
            self.payload["shared_cabin_group_is_same_object"],
            "DNT and Airbnb resolved different Prod/Fritidsboliger groups",
        )

    def test_remove_existing_layers_from_group_removes_the_matching_layer(self) -> None:
        self.assertEqual(self.payload["statskog_layers_removed"], 1)

    def test_cabin_layers_are_registered_under_the_declared_group(self) -> None:
        registered = tree_layers_in(self.saved, CABIN_GROUP_PATH)

        for layer_name in (
            dnt_cabins.DNT_LAYER_NAME,
            airbnb_cabins.AIRBNB_LAYER_NAME,
            inatur_cabins.INATUR_LAYER_NAME,
            statskog_cabins.STATSKOG_LAYER_NAME,
        ):
            with self.subTest(layer=layer_name):
                self.assertIn(layer_name, registered)

    def test_cabin_layers_reference_their_own_geopackage(self) -> None:
        for layer_name in (
            dnt_cabins.DNT_LAYER_NAME,
            airbnb_cabins.AIRBNB_LAYER_NAME,
            inatur_cabins.INATUR_LAYER_NAME,
            statskog_cabins.STATSKOG_LAYER_NAME,
        ):
            with self.subTest(layer=layer_name):
                datasource = self.saved["map_layers"][layer_name]["datasource"]
                self.assertIn(f"{layer_name}.gpkg", datasource)
                self.assertIn(f"layername={layer_name}", datasource)

    def test_written_geopackages_hold_the_extracted_features(self) -> None:
        for layer_name in (
            dnt_cabins.DNT_LAYER_NAME,
            airbnb_cabins.AIRBNB_LAYER_NAME,
            inatur_cabins.INATUR_LAYER_NAME,
            statskog_cabins.STATSKOG_LAYER_NAME,
        ):
            with self.subTest(layer=layer_name):
                summary = self.payload["gpkg"][layer_name]
                self.assertTrue(summary["valid"], f"{layer_name} GeoPackage is not readable")
                self.assertEqual(summary["feature_count"], 1)

    def test_layers_are_reprojected_into_the_project_crs(self) -> None:
        for layer_name in self.payload["gpkg"]:
            with self.subTest(layer=layer_name):
                self.assertEqual(self.payload["gpkg"][layer_name]["authid"], "EPSG:25832")

    def test_wgs84_source_coordinates_are_transformed_not_copied(self) -> None:
        # DNT ships lon/lat degrees; UTM32 easting/northing are six- and seven-digit metres.
        easting, northing = self.payload["gpkg"][dnt_cabins.DNT_LAYER_NAME]["points"][0]

        self.assertAlmostEqual(easting, 471529.748, places=2)
        self.assertAlmostEqual(northing, 7010061.504, places=2)

    def test_layer_schema_matches_the_extracted_row_fields(self) -> None:
        dnt_fields = self.payload["gpkg"][dnt_cabins.DNT_LAYER_NAME]["fields"]

        for field_name in ("cabin_id", "name", "service_level", "booking_url", "latitude", "longitude"):
            with self.subTest(field=field_name):
                self.assertIn(field_name, dnt_fields)

    def test_radar_rasters_are_added_to_the_radar_group(self) -> None:
        self.assertEqual(self.payload["radar_layers_added"], 2)
        self.assertEqual(
            sorted(tree_layers_in(self.saved, RADAR_GROUP_PATH)),
            ["Radar 0513_1020", "Radar 0513_1025_01"],
        )

    def test_radar_temporal_range_survives_save_and_reload(self) -> None:
        radar = self.saved["map_layers"]["Radar 0513_1020"]

        self.assertEqual(radar["temporal_enabled"], "1")
        # Named 10:20 UTC, shifted +2h for Oslo local time, stored back as UTC.
        self.assertEqual(radar["temporal_start"], "2026-05-13T10:20:00Z")
        self.assertEqual(radar["temporal_end"], "2026-05-13T10:25:00Z")

    def test_radar_filename_suffix_variant_is_not_skipped(self) -> None:
        radar = self.saved["map_layers"]["Radar 0513_1025_01"]

        self.assertEqual(radar["temporal_start"], "2026-05-13T10:25:00Z")


@unittest.skipUnless(HAS_QGIS_LAUNCHER, "QGIS launcher not available")
class NetatmoOrchestratorRoundTripTests(unittest.TestCase):
    """Run update_netatmo_qgis_layer end to end, twice, against a throwaway project."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.work_dir = tempfile.mkdtemp(prefix="falkeblikk-netatmo-")
        base_payload = run_qgis_script("build_layers.py", os.path.join(cls.work_dir, "base"))
        if not base_payload.get("ok"):
            raise AssertionError(
                f"build_layers.py failed: {base_payload.get('error')}\n{base_payload.get('traceback')}"
            )
        base_project = base_payload["base_project"]
        run_dir = os.path.join(cls.work_dir, "run")

        # update_netatmo_qgis_layer calls exitQgis(), so each run needs its own process.
        cls.first = run_qgis_script("netatmo_roundtrip.py", run_dir, base_project, "first")
        cls.second = run_qgis_script("netatmo_roundtrip.py", run_dir, base_project, "again")
        for label, payload in (("first", cls.first), ("second", cls.second)):
            if not payload.get("ok"):
                raise AssertionError(
                    f"netatmo_roundtrip.py ({label}) failed: {payload.get('error')}\n{payload.get('traceback')}"
                )

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work_dir, ignore_errors=True)

    def test_orchestrator_reports_success(self) -> None:
        self.assertEqual(self.first["exit_code"], 0)

    def test_layer_lands_in_the_declared_group(self) -> None:
        group_path = "/".join(netatmo_precipitation.NETATMO_GROUP_PATH)

        self.assertEqual(self.first["group_path"], group_path)
        self.assertIn(group_path, self.first["saved"]["groups"])
        self.assertEqual(
            tree_layers_in(self.first["saved"], group_path),
            [self.first["expected_layer_name"]],
        )

    def test_layer_name_is_derived_from_the_export_metadata(self) -> None:
        self.assertEqual(self.first["expected_layer_name"], "trondelag-20260529_0915")

    def test_layer_reads_the_geopackage_the_run_wrote(self) -> None:
        layer_name = self.first["expected_layer_name"]
        datasource = self.first["saved"]["map_layers"][layer_name]["datasource"]

        self.assertIn(f"{layer_name}.gpkg", datasource)
        self.assertIn(f"layername={layer_name}", datasource)
        self.assertEqual(self.first["written_gpkgs"], [f"{layer_name}.gpkg"])

    def test_layer_is_stored_in_the_project_crs(self) -> None:
        layer_name = self.first["expected_layer_name"]

        self.assertEqual(self.first["saved"]["map_layers"][layer_name]["authid"], "EPSG:25832")

    def test_second_run_does_not_overwrite_the_first_geopackage(self) -> None:
        layer_name = self.first["expected_layer_name"]

        self.assertEqual(self.second["exit_code"], 0)
        self.assertEqual(
            self.second["written_gpkgs"],
            [f"{layer_name}-2.gpkg", f"{layer_name}.gpkg"],
        )

    def test_second_run_appends_a_second_layer_to_the_group(self) -> None:
        group_path = "/".join(netatmo_precipitation.NETATMO_GROUP_PATH)

        self.assertEqual(len(tree_layers_in(self.second["saved"], group_path)), 2)


if __name__ == "__main__":
    unittest.main()
