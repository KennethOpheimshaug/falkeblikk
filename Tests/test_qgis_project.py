from __future__ import annotations

from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
import zipfile

from Tests import REPO_ROOT


PROJECT_ARCHIVE = REPO_ROOT / "geosint.qgz"
PROJECT_XML_NAME = "geosint.qgs"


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
