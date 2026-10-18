"""Integrity checks against the live QGIS project the workflows write into.

These read ``paths.QGIS_PROJECT_FILE`` as a zip archive, so they need no PyQGIS.
They assert that the project is *healthy* — right CRS, the group scaffolding the
workflow modules target, no dangling data sources — rather than that any specific
workflow has been run. The precise structure a workflow produces is pinned by
``Tests/test_qgis_integration.py``, which drives the real write path.
"""

from __future__ import annotations

from pathlib import Path
import os
import unittest
import xml.etree.ElementTree as ET
import zipfile

from Qgis import add_temporal_props, airbnb_cabins, dnt_cabins, inatur_cabins
from Qgis import netatmo_precipitation, statskog_cabins
from Utils import paths


PROJECT_PATH = Path(paths.QGIS_PROJECT_FILE)
PROJECT_EXISTS = PROJECT_PATH.is_file()
EXPECTED_PROJECT_AUTHID = "EPSG:25832"

# Group paths the workflow modules create. Sourced from the modules themselves so a
# rename there shows up here instead of silently splitting the project tree.
DECLARED_GROUP_PATHS = (
    "/".join(airbnb_cabins.AIRBNB_GROUP_PATH),
    "/".join(dnt_cabins.DNT_GROUP_PATH),
    "/".join(inatur_cabins.INATUR_GROUP_PATH),
    "/".join(statskog_cabins.STATSKOG_GROUP_PATH),
    "/".join(netatmo_precipitation.NETATMO_GROUP_PATH),
    add_temporal_props.RADAR_GROUP_PATH,
)

# layer name -> the GeoPackage file name the owning module writes.
DECLARED_LAYER_FILES = {
    airbnb_cabins.AIRBNB_LAYER_NAME: os.path.basename(airbnb_cabins.AIRBNB_LAYER_GPKG),
    dnt_cabins.DNT_LAYER_NAME: os.path.basename(dnt_cabins.DNT_LAYER_GPKG),
    dnt_cabins.UNAVAILABLE_DNT_LAYER_NAME: os.path.basename(dnt_cabins.UNAVAILABLE_DNT_LAYER_GPKG),
    inatur_cabins.INATUR_LAYER_NAME: os.path.basename(inatur_cabins.INATUR_LAYER_GPKG),
    inatur_cabins.INATUR_DIFFERENCE_LAYER_NAME: os.path.basename(inatur_cabins.INATUR_DIFFERENCE_LAYER_GPKG),
    statskog_cabins.STATSKOG_LAYER_NAME: os.path.basename(statskog_cabins.STATSKOG_LAYER_GPKG),
    statskog_cabins.UNAVAILABLE_STATSKOG_LAYER_NAME: os.path.basename(
        statskog_cabins.UNAVAILABLE_STATSKOG_LAYER_GPKG
    ),
}

# Datasources that are not file paths (services, in-memory, database connections).
NON_FILE_PREFIXES = ("dbname=", "service=", "type=", "crs=", "url=", "memory", "layerid=")


def read_project_xml() -> ET.Element:
    with zipfile.ZipFile(PROJECT_PATH) as archive:
        qgs_name = next(name for name in archive.namelist() if name.endswith(".qgs"))
        return ET.fromstring(archive.read(qgs_name))


def collect_group_paths(node: ET.Element, prefix: tuple[str, ...] = ()) -> set[str]:
    found: set[str] = set()
    for child in node:
        if child.tag != "layer-tree-group":
            continue
        name = child.attrib.get("name") or ""
        path = prefix + (name,) if name else prefix
        if name:
            found.add("/".join(path))
        found |= collect_group_paths(child, path)
    return found


def collect_tree_layers(node: ET.Element, prefix: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """Return (group path, layer name) for every layer node in the tree."""
    found: list[tuple[str, str]] = []
    for child in node:
        if child.tag == "layer-tree-group":
            name = child.attrib.get("name") or ""
            path = prefix + (name,) if name else prefix
            found.extend(collect_tree_layers(child, path))
        elif child.tag == "layer-tree-layer":
            found.append(("/".join(prefix), child.attrib.get("name") or ""))
    return found


def datasource_file(datasource: str) -> str | None:
    """Return the on-disk path a datasource points at, or None if it is not a file."""
    datasource = (datasource or "").strip()
    if not datasource or "://" in datasource or datasource.startswith(NON_FILE_PREFIXES):
        return None
    head = datasource.split("|", 1)[0]
    if "=" in head:  # provider-style connection string
        return None
    if os.path.isabs(head):
        return head
    return os.path.normpath(os.path.join(str(PROJECT_PATH.parent), head))


@unittest.skipUnless(PROJECT_EXISTS, f"QGIS project not available: {PROJECT_PATH}")
class QgisProjectIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = read_project_xml()
        tree_root = cls.root.find("layer-tree-group")
        cls.tree_root = tree_root if tree_root is not None else cls.root
        cls.group_paths = collect_group_paths(cls.tree_root)
        cls.tree_layers = collect_tree_layers(cls.tree_root)

    def test_project_archive_contains_a_qgs_document(self) -> None:
        with zipfile.ZipFile(PROJECT_PATH) as archive:
            qgs_names = [name for name in archive.namelist() if name.endswith(".qgs")]

        self.assertEqual(len(qgs_names), 1, f"Expected exactly one .qgs in {PROJECT_PATH}")

    def test_project_identity_and_crs(self) -> None:
        self.assertEqual(self.root.tag, "qgis")
        self.assertEqual(self.root.findtext("title"), "Geosint")
        self.assertEqual(
            (self.root.findtext("./projectCrs/spatialrefsys/authid") or "").strip(),
            EXPECTED_PROJECT_AUTHID,
        )

    def test_prod_group_is_present(self) -> None:
        self.assertIn("Prod", self.group_paths)

    def test_every_declared_group_path_exists(self) -> None:
        for group_path in DECLARED_GROUP_PATHS:
            with self.subTest(group=group_path):
                self.assertIn(
                    group_path,
                    self.group_paths,
                    f"Workflow group path missing from the project: {group_path}",
                )

    def test_declared_layers_point_at_their_own_geopackage(self) -> None:
        registered = {
            map_layer.findtext("layername"): (map_layer.findtext("datasource") or "")
            for map_layer in self.root.iter("maplayer")
            if map_layer.findtext("layername")
        }

        for layer_name, gpkg_name in DECLARED_LAYER_FILES.items():
            datasource = registered.get(layer_name)
            if datasource is None:
                continue  # that workflow has not been run against this project yet
            with self.subTest(layer=layer_name):
                self.assertIn(".gpkg", datasource)
                self.assertIn(
                    f"layername={layer_name}",
                    datasource,
                    f"{layer_name} does not read its own GeoPackage layer",
                )
                # Airbnb writes per-county files (airbnb-cabins-rogaland.gpkg), so match the stem.
                stem = os.path.splitext(gpkg_name)[0]
                self.assertIn(stem, datasource)

    def test_declared_layers_live_under_prod(self) -> None:
        for group_path, layer_name in self.tree_layers:
            if layer_name not in DECLARED_LAYER_FILES:
                continue
            with self.subTest(layer=layer_name, group=group_path):
                self.assertTrue(
                    group_path == "Prod" or group_path.startswith("Prod/"),
                    f"{layer_name} sits outside Prod, at {group_path!r}",
                )

    def test_no_layer_points_at_a_missing_file(self) -> None:
        missing: list[str] = []
        for map_layer in self.root.iter("maplayer"):
            resolved = datasource_file(map_layer.findtext("datasource") or "")
            if resolved and not os.path.exists(resolved):
                missing.append(f"{map_layer.findtext('layername')} -> {resolved}")

        self.assertEqual(missing, [], "Project references data files that no longer exist")

    def test_radar_layers_carry_an_active_temporal_range(self) -> None:
        radar_layer_names = {
            layer_name
            for group_path, layer_name in self.tree_layers
            if group_path == add_temporal_props.RADAR_GROUP_PATH
        }
        if not radar_layer_names:
            self.skipTest("No radar layers in the project yet")

        for map_layer in self.root.iter("maplayer"):
            layer_name = map_layer.findtext("layername")
            if layer_name not in radar_layer_names:
                continue
            temporal = map_layer.find("temporal")
            with self.subTest(layer=layer_name):
                self.assertIsNotNone(temporal, f"{layer_name} has no temporal element")
                self.assertEqual(temporal.attrib.get("enabled"), "1")
                self.assertIsNotNone(map_layer.find("temporal/fixedRange/start"))


if __name__ == "__main__":
    unittest.main()
