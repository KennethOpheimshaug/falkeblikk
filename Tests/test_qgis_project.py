from __future__ import annotations

from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
import zipfile

from Tests import REPO_ROOT


PROJECT_ARCHIVE = REPO_ROOT / "geosint.qgz"
PROJECT_XML_NAME = "geosint.qgs"
AIRBNB_LAYER_FILE = REPO_ROOT / "Qgis" / "airbnb-cabins.gpkg"
DNT_LAYER_FILE = REPO_ROOT / "Qgis" / "dnt_cabins.gpkg"
UNAVAILABLE_DNT_LAYER_FILE = REPO_ROOT / "Qgis" / "unavailable_dnt.gpkg"
INATUR_LAYER_FILE = REPO_ROOT / "Qgis" / "inatur-cabins.gpkg"
INATUR_DIFFERENCE_LAYER_FILE = REPO_ROOT / "Qgis" / "inatur-cabins-not-available.gpkg"
STATSKOG_LAYER_FILE = REPO_ROOT / "Qgis" / "statskog_cabins.gpkg"


class QgisProjectTests(unittest.TestCase):
    def test_project_archive_exists(self) -> None:
        self.assertTrue(PROJECT_ARCHIVE.exists(), f"Missing QGIS project archive: {PROJECT_ARCHIVE}")

    def test_project_archive_contains_qgs_document(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            self.assertIn(PROJECT_XML_NAME, archive.namelist())

    def test_project_xml_has_expected_identity(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        self.assertEqual(root.tag, "qgis")
        self.assertEqual(root.findtext("title"), "Geosint")
        self.assertIsNotNone(root.find("./projectCrs/spatialrefsys"))
        authids = {
            (element.text or "").strip()
            for element in root.findall(".//srs/spatialrefsys/authid")
            if (element.text or "").strip()
        }
        self.assertIn("EPSG:25832", authids)

    def test_project_contains_prod_and_webcam_groups(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        group_names = {element.attrib.get("name") for element in root.iter("layer-tree-group")}
        self.assertIn("Prod", group_names)
        self.assertIn("Webcams last 15", group_names)

    def test_project_contains_airbnb_cabins_layer(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        layer_tree_names = {element.attrib.get("name") for element in root.iter("layer-tree-layer")}
        self.assertIn("airbnb-cabins", layer_tree_names)

        map_layers = {
            map_layer.findtext("layername"): map_layer.findtext("datasource")
            for map_layer in root.iter("maplayer")
            if map_layer.findtext("layername")
        }
        self.assertIn("airbnb-cabins", map_layers)
        self.assertIn("airbnb-cabins", map_layers["airbnb-cabins"] or "")
        self.assertIn(".gpkg", map_layers["airbnb-cabins"] or "")
        self.assertTrue(any((REPO_ROOT / "Qgis").glob("airbnb-cabins*.gpkg")), "Missing Airbnb layer GeoPackage")

    def test_project_contains_dnt_cabins_layer(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        layer_tree_names = {element.attrib.get("name") for element in root.iter("layer-tree-layer")}
        self.assertIn("dnt_cabins", layer_tree_names)

        map_layers = {
            map_layer.findtext("layername"): map_layer.findtext("datasource")
            for map_layer in root.iter("maplayer")
            if map_layer.findtext("layername")
        }
        self.assertIn("dnt_cabins", map_layers)
        self.assertIn("dnt_cabins.gpkg", map_layers["dnt_cabins"] or "")
        self.assertTrue(DNT_LAYER_FILE.exists(), f"Missing DNT layer GeoPackage: {DNT_LAYER_FILE}")

    def test_project_contains_unavailable_dnt_layer(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        layer_tree_names = {element.attrib.get("name") for element in root.iter("layer-tree-layer")}
        self.assertIn("unavailable_dnt", layer_tree_names)

        map_layers = {
            map_layer.findtext("layername"): map_layer.findtext("datasource")
            for map_layer in root.iter("maplayer")
            if map_layer.findtext("layername")
        }
        self.assertIn("unavailable_dnt", map_layers)
        self.assertIn("unavailable_dnt.gpkg", map_layers["unavailable_dnt"] or "")
        self.assertTrue(
            UNAVAILABLE_DNT_LAYER_FILE.exists(),
            f"Missing unavailable DNT layer GeoPackage: {UNAVAILABLE_DNT_LAYER_FILE}",
        )

    def test_project_contains_inatur_cabins_layer(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        layer_tree_names = {element.attrib.get("name") for element in root.iter("layer-tree-layer")}
        self.assertIn("inatur-cabins", layer_tree_names)

        map_layers = {
            map_layer.findtext("layername"): map_layer.findtext("datasource")
            for map_layer in root.iter("maplayer")
            if map_layer.findtext("layername")
        }
        self.assertIn("inatur-cabins", map_layers)
        self.assertIn("inatur-cabins.gpkg", map_layers["inatur-cabins"] or "")
        self.assertTrue(INATUR_LAYER_FILE.exists(), f"Missing Inatur layer GeoPackage: {INATUR_LAYER_FILE}")

    def test_project_contains_inatur_unavailable_layer(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        layer_tree_names = {element.attrib.get("name") for element in root.iter("layer-tree-layer")}
        self.assertIn("inatur-cabins-not-available", layer_tree_names)

        map_layers = {
            map_layer.findtext("layername"): map_layer.findtext("datasource")
            for map_layer in root.iter("maplayer")
            if map_layer.findtext("layername")
        }
        self.assertIn("inatur-cabins-not-available", map_layers)
        self.assertIn("inatur-cabins-not-available.gpkg", map_layers["inatur-cabins-not-available"] or "")
        self.assertTrue(
            INATUR_DIFFERENCE_LAYER_FILE.exists(),
            f"Missing Inatur unavailable layer GeoPackage: {INATUR_DIFFERENCE_LAYER_FILE}",
        )

    def test_project_contains_statskog_cabins_layer(self) -> None:
        with zipfile.ZipFile(PROJECT_ARCHIVE) as archive:
            root = ET.fromstring(archive.read(PROJECT_XML_NAME))

        layer_tree_names = {element.attrib.get("name") for element in root.iter("layer-tree-layer")}
        self.assertIn("statskog_cabins", layer_tree_names)

        map_layers = {
            map_layer.findtext("layername"): map_layer.findtext("datasource")
            for map_layer in root.iter("maplayer")
            if map_layer.findtext("layername")
        }
        self.assertIn("statskog_cabins", map_layers)
        self.assertIn("statskog_cabins.gpkg", map_layers["statskog_cabins"] or "")
        self.assertTrue(STATSKOG_LAYER_FILE.exists(), f"Missing Statskog layer GeoPackage: {STATSKOG_LAYER_FILE}")
