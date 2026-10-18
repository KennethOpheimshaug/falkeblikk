from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, timedelta
from typing import Any

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Cabins import inatur
from Utils import paths
from Utils.gis_tools import initialize_qgis_application, load_project
from Qgis.airbnb_cabins import ensure_group_path, remove_existing_layers_from_group


INATUR_LAYER_NAME = "inatur-cabins"
INATUR_DIFFERENCE_LAYER_NAME = "inatur-cabins-not-available"
INATUR_GROUP_PATH = ("Prod", "Fritidsboliger")
INATUR_LAYER_GPKG = paths.repo_path("Qgis", f"{INATUR_LAYER_NAME}.gpkg")
INATUR_DIFFERENCE_LAYER_GPKG = paths.repo_path("Qgis", f"{INATUR_DIFFERENCE_LAYER_NAME}.gpkg")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def extract_inatur_feature_rows(records: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not isinstance(records, list):
        raise ValueError(f"Expected a list of Inatur cabin records, got {type(records).__name__}")

    rows: list[dict[str, Any]] = []
    seen_offer_ids: set[str] = set()
    skipped_count = 0
    duplicate_offer_ids = 0

    for entry in records:
        if not isinstance(entry, dict):
            skipped_count += 1
            continue

        offer_id_value = entry.get("id")
        if offer_id_value is None:
            skipped_count += 1
            continue

        coordinates = entry.get("coordinates")
        if not isinstance(coordinates, dict):
            skipped_count += 1
            continue

        northing = _to_float(coordinates.get("northing"))
        easting = _to_float(coordinates.get("easting"))
        if northing is None or easting is None:
            skipped_count += 1
            continue

        offer_id = str(offer_id_value)
        if offer_id in seen_offer_ids:
            duplicate_offer_ids += 1
            continue
        seen_offer_ids.add(offer_id)

        rows.append(
            {
                "offer_id": offer_id,
                "title": _as_text(entry.get("tittel")).strip(),
                "fylker": " | ".join(_as_text(value).strip() for value in entry.get("fylker") or [] if _as_text(value).strip()),
                "inatur_url": inatur.urljoin(inatur.INATUR_BASE_URL, _as_text(entry.get("url")).strip()),
                "bed_count": _to_float(entry.get("antallSenger")),
                "easting": easting,
                "northing": northing,
            }
        )

    return rows, {
        "input_count": len(records),
        "feature_count": len(rows),
        "skipped_count": skipped_count,
        "duplicate_offer_ids": duplicate_offer_ids,
    }


def fetch_inatur_feature_rows(start_date: date, end_date: date) -> tuple[list[dict[str, Any]], dict[str, int]]:
    cabins = inatur.fetch_inatur_all_cabins(start_date=start_date, end_date=end_date, include_coordinates=False)
    cabins_with_coordinates = inatur._attach_inatur_coordinates(cabins)
    return extract_inatur_feature_rows(cabins_with_coordinates)


def fetch_inatur_difference_feature_rows(start_date: date, end_date: date) -> tuple[list[dict[str, Any]], dict[str, int]]:
    cabins = inatur.fetch_inatur_cabins_difference(start_date=start_date, end_date=end_date, include_coordinates=False)
    cabins_with_coordinates = inatur._attach_inatur_coordinates(cabins)
    return extract_inatur_feature_rows(cabins_with_coordinates)


def _build_difference_gpkg_path(gpkg_path: str) -> str:
    directory, filename = os.path.split(gpkg_path)
    if filename.casefold() == f"{INATUR_LAYER_NAME}.gpkg":
        return os.path.join(directory, f"{INATUR_DIFFERENCE_LAYER_NAME}.gpkg")
    stem, extension = os.path.splitext(filename)
    return os.path.join(directory, f"{stem}-not-available{extension or '.gpkg'}")


def create_permanent_inatur_layer(rows: list[dict[str, Any]], gpkg_path: str, layer_name: str, target_crs=None):
    try:
        from qgis.PyQt.QtCore import QVariant
        from qgis.core import (
            QgsCoordinateReferenceSystem,
            QgsCoordinateTransform,
            QgsFeature,
            QgsField,
            QgsGeometry,
            QgsPointXY,
            QgsProject,
            QgsVectorFileWriter,
            QgsVectorLayer,
        )

        if not rows:
            print("⚠️ No Inatur rows available; skipping layer creation.")
            return None

        os.makedirs(os.path.dirname(gpkg_path), exist_ok=True)

        source_crs = QgsCoordinateReferenceSystem(f"EPSG:{inatur.INATUR_MAP_SOURCE_WKID}")
        if target_crs and target_crs.isValid():
            layer_crs = target_crs
        else:
            layer_crs = source_crs

        temp_layer = QgsVectorLayer("Point", layer_name, "memory")
        if not temp_layer.isValid():
            print("❌ Failed to create temporary Inatur memory layer.")
            return None
        temp_layer.setCrs(layer_crs)

        transformer = None
        if layer_crs != source_crs:
            transformer = QgsCoordinateTransform(source_crs, layer_crs, QgsProject.instance())

        provider = temp_layer.dataProvider()
        provider.addAttributes(
            [
                QgsField("offer_id", QVariant.String),
                QgsField("title", QVariant.String),
                QgsField("fylker", QVariant.String),
                QgsField("inatur_url", QVariant.String),
                QgsField("bed_count", QVariant.Double),
                QgsField("easting", QVariant.Double),
                QgsField("northing", QVariant.Double),
            ]
        )
        temp_layer.updateFields()

        features = []
        for row in rows:
            point = QgsPointXY(row["easting"], row["northing"])
            if transformer is not None:
                point = transformer.transform(point)
            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromPointXY(point))
            feature.setAttributes(
                [
                    row["offer_id"],
                    row["title"],
                    row["fylker"],
                    row["inatur_url"],
                    row["bed_count"],
                    row["easting"],
                    row["northing"],
                ]
            )
            features.append(feature)

        provider.addFeatures(features)
        temp_layer.updateExtents()

        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.fileEncoding = "UTF-8"
        options.layerName = layer_name
        if os.path.exists(gpkg_path):
            options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
        else:
            options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile

        result = QgsVectorFileWriter.writeAsVectorFormatV3(
            temp_layer,
            gpkg_path,
            temp_layer.transformContext(),
            options,
        )
        if isinstance(result, tuple) and result and result[0] != QgsVectorFileWriter.NoError:
            print(f"❌ Failed to write Inatur GeoPackage: {result[1]}")
            return None

        uri = f"{gpkg_path}|layername={layer_name}"
        permanent_layer = QgsVectorLayer(uri, layer_name, "ogr")
        if not permanent_layer.isValid():
            permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        if not permanent_layer.isValid():
            print(f"❌ Failed to load persistent Inatur layer from {gpkg_path}")
            return None

        if permanent_layer.crs() != layer_crs:
            permanent_layer.setCrs(layer_crs)

        print(f"✅ Persistent Inatur layer ready: {layer_name} ({permanent_layer.featureCount()} features)")
        return permanent_layer
    except Exception as error:
        print(f"❌ Error creating Inatur layer: {error}")
        import traceback

        traceback.print_exc()
        return None


def update_inatur_qgis_layer(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    project_path: str = paths.QGIS_PROJECT_FILE,
    gpkg_path: str = INATUR_LAYER_GPKG,
) -> int:
    resolved_start_date = start_date or date.today()
    resolved_end_date = end_date or (resolved_start_date + timedelta(days=1))
    difference_gpkg_path = _build_difference_gpkg_path(gpkg_path)
    layer_jobs = (
        (INATUR_LAYER_NAME, gpkg_path, fetch_inatur_feature_rows),
        (INATUR_DIFFERENCE_LAYER_NAME, difference_gpkg_path, fetch_inatur_difference_feature_rows),
    )

    qgs = initialize_qgis_application()
    if qgs is None:
        return 1

    try:
        project = load_project(project_path)
        if project is None:
            return 1

        target_group = ensure_group_path(project, INATUR_GROUP_PATH)
        print(f"🗂️ Using group path: {'/'.join(INATUR_GROUP_PATH)}")
        target_crs = project.crs() if project.crs().isValid() else None
        for layer_name, layer_gpkg_path, fetch_rows in layer_jobs:
            rows, stats = fetch_rows(resolved_start_date, resolved_end_date)
            print(
                f"Loaded {layer_name}: "
                f"{stats['input_count']} entries, "
                f"{stats['feature_count']} with map coordinates, "
                f"{stats['duplicate_offer_ids']} duplicates skipped, "
                f"{stats['skipped_count']} invalid rows skipped."
            )

            removed_count = remove_existing_layers_from_group(project, target_group, layer_gpkg_path, layer_name)
            if removed_count:
                print(f"🧹 Removed {removed_count} existing '{layer_name}' layer(s).")

            if not rows:
                print(f"ℹ️ No valid Inatur coordinates were found for '{layer_name}'. Existing layer was removed if present.")
                continue

            layer = create_permanent_inatur_layer(rows, layer_gpkg_path, layer_name, target_crs=target_crs)
            if layer is None:
                return 1

            project.addMapLayer(layer, False)
            target_group.addLayer(layer)

        if not project.write():
            print(f"❌ Failed to save project: {project.error()}")
            return 1

        print(f"✅ Added Inatur layers to {'/'.join(INATUR_GROUP_PATH)} and saved the project.")
        return 0
    finally:
        qgs.exitQgis()


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or update the Inatur cabins layer in the QGIS project.")
    parser.add_argument("--start-date", dest="start_date")
    parser.add_argument("--end-date", dest="end_date")
    parser.add_argument("--project", dest="project_path", default=paths.QGIS_PROJECT_FILE)
    parser.add_argument("--gpkg", dest="gpkg_path", default=INATUR_LAYER_GPKG)
    args = parser.parse_args(argv)

    start_date = _parse_iso_date(args.start_date)
    end_date = _parse_iso_date(args.end_date)

    return update_inatur_qgis_layer(
        start_date=start_date,
        end_date=end_date,
        project_path=args.project_path,
        gpkg_path=args.gpkg_path,
    )


if __name__ == "__main__":
    raise SystemExit(main())
