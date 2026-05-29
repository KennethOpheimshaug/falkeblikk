from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Cabins import dnt
from Utils import paths
from Utils.gis_tools import initialize_qgis_application, load_project
from Qgis.airbnb_cabins import ensure_group_path, remove_existing_layers_from_group


DNT_LAYER_NAME = "dnt_cabins"
UNAVAILABLE_DNT_LAYER_NAME = "unavailable_dnt"
DNT_GROUP_PATH = ("Prod", "Fritidsboliger")
DNT_LAYER_GPKG = paths.repo_path("Qgis", f"{DNT_LAYER_NAME}.gpkg")
UNAVAILABLE_DNT_LAYER_GPKG = paths.repo_path("Qgis", f"{UNAVAILABLE_DNT_LAYER_NAME}.gpkg")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _load_records(source_path: str) -> Any:
    with open(source_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def extract_dnt_feature_rows(records: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not isinstance(records, list):
        raise ValueError(f"Expected a list of DNT cabin records, got {type(records).__name__}")

    rows: list[dict[str, Any]] = []
    seen_cabin_ids: set[str] = set()
    skipped_count = 0
    duplicate_cabin_ids = 0

    for entry in records:
        if not isinstance(entry, dict):
            skipped_count += 1
            continue

        cabin_id_value = entry.get("cabin_id")
        if cabin_id_value is None:
            skipped_count += 1
            continue

        coordinates = entry.get("coordinates")
        if not isinstance(coordinates, dict):
            skipped_count += 1
            continue

        latitude = _to_float(coordinates.get("latitude"))
        longitude = _to_float(coordinates.get("longitude"))
        if latitude is None or longitude is None:
            skipped_count += 1
            continue

        cabin_id = str(cabin_id_value)
        if cabin_id in seen_cabin_ids:
            duplicate_cabin_ids += 1
            continue
        seen_cabin_ids.add(cabin_id)

        rows.append(
            {
                "cabin_id": cabin_id,
                "name": _as_text(entry.get("name")).strip(),
                "service_level": _as_text(entry.get("service_level")).strip(),
                "booking_url": _as_text(entry.get("booking_url")).strip(),
                "ut_url": _as_text(entry.get("ut_url")).strip(),
                "latitude": latitude,
                "longitude": longitude,
                "elevation": _to_float(coordinates.get("elevation")),
            }
        )

    return rows, {
        "input_count": len(records),
        "feature_count": len(rows),
        "skipped_count": skipped_count,
        "duplicate_cabin_ids": duplicate_cabin_ids,
    }


def extract_unavailable_dnt_feature_rows(records: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not isinstance(records, list):
        raise ValueError(f"Expected a list of unavailable DNT cabin records, got {type(records).__name__}")

    rows: list[dict[str, Any]] = []
    seen_cabin_ids: set[str] = set()
    skipped_count = 0
    duplicate_cabin_ids = 0

    for entry in records:
        if not isinstance(entry, dict):
            skipped_count += 1
            continue

        cabin_id_value = entry.get("cabin_id")
        if cabin_id_value is None:
            skipped_count += 1
            continue

        coordinates = entry.get("coordinates")
        if not isinstance(coordinates, dict):
            skipped_count += 1
            continue

        latitude = _to_float(coordinates.get("latitude"))
        longitude = _to_float(coordinates.get("longitude"))
        if latitude is None or longitude is None:
            skipped_count += 1
            continue

        cabin_id = str(cabin_id_value)
        if cabin_id in seen_cabin_ids:
            duplicate_cabin_ids += 1
            continue
        seen_cabin_ids.add(cabin_id)

        rows.append(
            {
                "cabin_id": cabin_id,
                "name": _as_text(entry.get("name")).strip(),
                "service_level": _as_text(entry.get("service_level")).strip(),
                "booking_url": _as_text(entry.get("booking_url")).strip(),
                "ut_url": _as_text(entry.get("ut_url")).strip(),
                "latitude": latitude,
                "longitude": longitude,
                "elevation": _to_float(coordinates.get("elevation")),
                "unit_name": _as_text(entry.get("unit_name")).strip(),
                "reason": _as_text(entry.get("reason")).strip(),
                "availability_source": _as_text(entry.get("availability_source")).strip(),
                "response_status_code": _to_float(entry.get("response_status_code")),
                "total_unit_count": _to_float(entry.get("total_unit_count")),
                "available_unit_count": _to_float(entry.get("available_unit_count")),
                "unavailable_unit_count": _to_float(entry.get("unavailable_unit_count")),
                "from_date": _as_text(entry.get("from_date")).strip(),
                "to_date": _as_text(entry.get("to_date")).strip(),
            }
        )

    return rows, {
        "input_count": len(records),
        "feature_count": len(rows),
        "skipped_count": skipped_count,
        "duplicate_cabin_ids": duplicate_cabin_ids,
    }


def load_dnt_feature_rows(source_path: str = dnt.DNT_RESULTS_JSON) -> tuple[list[dict[str, Any]], dict[str, int]]:
    return extract_dnt_feature_rows(_load_records(source_path))


def load_unavailable_dnt_feature_rows(
    source_path: str = dnt.DNT_UNAVAILABLE_RESULTS_JSON,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    return extract_unavailable_dnt_feature_rows(_load_records(source_path))


def _create_permanent_point_layer(
    rows: list[dict[str, Any]],
    *,
    gpkg_path: str,
    layer_name: str,
    field_specs: list[tuple[str, str]],
    attribute_builder,
    target_crs=None,
):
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

        type_map = {
            "string": QVariant.String,
            "double": QVariant.Double,
        }

        if not rows:
            print(f"⚠️ No rows available for {layer_name}; skipping layer creation.")
            return None

        os.makedirs(os.path.dirname(gpkg_path), exist_ok=True)

        source_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        layer_crs = target_crs if target_crs and target_crs.isValid() else source_crs

        temp_layer = QgsVectorLayer("Point", layer_name, "memory")
        if not temp_layer.isValid():
            print(f"❌ Failed to create temporary memory layer for {layer_name}.")
            return None
        temp_layer.setCrs(layer_crs)

        transformer = None
        if layer_crs != source_crs:
            transformer = QgsCoordinateTransform(source_crs, layer_crs, QgsProject.instance())

        provider = temp_layer.dataProvider()
        provider.addAttributes([QgsField(name, type_map[field_type]) for name, field_type in field_specs])
        temp_layer.updateFields()

        features = []
        for row in rows:
            point = QgsPointXY(row["longitude"], row["latitude"])
            if transformer is not None:
                point = transformer.transform(point)
            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromPointXY(point))
            feature.setAttributes(attribute_builder(row))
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
            print(f"❌ Failed to write GeoPackage for {layer_name}: {result[1]}")
            return None

        uri = f"{gpkg_path}|layername={layer_name}"
        permanent_layer = QgsVectorLayer(uri, layer_name, "ogr")
        if not permanent_layer.isValid():
            permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        if not permanent_layer.isValid():
            print(f"❌ Failed to load persistent layer '{layer_name}' from {gpkg_path}")
            return None

        if permanent_layer.crs() != layer_crs:
            permanent_layer.setCrs(layer_crs)

        print(f"✅ Persistent layer ready: {layer_name} ({permanent_layer.featureCount()} features)")
        return permanent_layer
    except Exception as error:
        print(f"❌ Error creating layer '{layer_name}': {error}")
        import traceback

        traceback.print_exc()
        return None


def create_permanent_dnt_layer(rows: list[dict[str, Any]], gpkg_path: str, layer_name: str, target_crs=None):
    return _create_permanent_point_layer(
        rows,
        gpkg_path=gpkg_path,
        layer_name=layer_name,
        field_specs=[
            ("cabin_id", "string"),
            ("name", "string"),
            ("service_level", "string"),
            ("booking_url", "string"),
            ("ut_url", "string"),
            ("latitude", "double"),
            ("longitude", "double"),
            ("elevation", "double"),
        ],
        attribute_builder=lambda row: [
            row["cabin_id"],
            row["name"],
            row["service_level"],
            row["booking_url"],
            row["ut_url"],
            row["latitude"],
            row["longitude"],
            row["elevation"],
        ],
        target_crs=target_crs,
    )


def create_permanent_unavailable_dnt_layer(
    rows: list[dict[str, Any]],
    gpkg_path: str,
    layer_name: str,
    target_crs=None,
):
    return _create_permanent_point_layer(
        rows,
        gpkg_path=gpkg_path,
        layer_name=layer_name,
        field_specs=[
            ("cabin_id", "string"),
            ("name", "string"),
            ("service_level", "string"),
            ("booking_url", "string"),
            ("ut_url", "string"),
            ("latitude", "double"),
            ("longitude", "double"),
            ("elevation", "double"),
            ("unit_name", "string"),
            ("reason", "string"),
            ("availability_source", "string"),
            ("response_status_code", "double"),
            ("total_unit_count", "double"),
            ("available_unit_count", "double"),
            ("unavailable_unit_count", "double"),
            ("from_date", "string"),
            ("to_date", "string"),
        ],
        attribute_builder=lambda row: [
            row["cabin_id"],
            row["name"],
            row["service_level"],
            row["booking_url"],
            row["ut_url"],
            row["latitude"],
            row["longitude"],
            row["elevation"],
            row["unit_name"],
            row["reason"],
            row["availability_source"],
            row["response_status_code"],
            row["total_unit_count"],
            row["available_unit_count"],
            row["unavailable_unit_count"],
            row["from_date"],
            row["to_date"],
        ],
        target_crs=target_crs,
    )


def update_dnt_qgis_layer(
    *,
    source_path: str = dnt.DNT_RESULTS_JSON,
    project_path: str = paths.QGIS_PROJECT_FILE,
    gpkg_path: str = DNT_LAYER_GPKG,
    unavailable_source_path: str = dnt.DNT_UNAVAILABLE_RESULTS_JSON,
    unavailable_gpkg_path: str = UNAVAILABLE_DNT_LAYER_GPKG,
) -> int:
    if not os.path.isfile(source_path):
        print(f"❌ DNT source file not found: {source_path}")
        return 1

    availability_result = dnt.fetch_unavailable_dnt_cabins(
        source_path=source_path,
        output_path=unavailable_source_path,
        metadata_path=dnt.DNT_UNAVAILABLE_RESULTS_METADATA_JSON,
    )
    if availability_result != 0:
        return 1

    layer_jobs = (
        (
            DNT_LAYER_NAME,
            gpkg_path,
            lambda: load_dnt_feature_rows(source_path),
            create_permanent_dnt_layer,
            "verified coordinates",
        ),
        (
            UNAVAILABLE_DNT_LAYER_NAME,
            unavailable_gpkg_path,
            lambda: load_unavailable_dnt_feature_rows(unavailable_source_path),
            create_permanent_unavailable_dnt_layer,
            "unavailable cabins",
        ),
    )

    qgs = initialize_qgis_application()
    if qgs is None:
        return 1

    try:
        project = load_project(project_path)
        if project is None:
            return 1

        target_group = ensure_group_path(project, DNT_GROUP_PATH)
        print(f"🗂️ Using group path: {'/'.join(DNT_GROUP_PATH)}")
        target_crs = project.crs() if project.crs().isValid() else None

        for layer_name, layer_gpkg_path, load_rows, create_layer, description in layer_jobs:
            rows, stats = load_rows()
            print(
                f"Loaded {layer_name}: "
                f"{stats['input_count']} entries, "
                f"{stats['feature_count']} {description}, "
                f"{stats['duplicate_cabin_ids']} duplicates skipped, "
                f"{stats['skipped_count']} invalid rows skipped."
            )

            removed_count = remove_existing_layers_from_group(project, target_group, layer_gpkg_path, layer_name)
            if removed_count:
                print(f"🧹 Removed {removed_count} existing '{layer_name}' layer(s).")

            if not rows:
                print(f"ℹ️ No valid rows were found for '{layer_name}'. Existing layer was removed if present.")
                continue

            layer = create_layer(rows, layer_gpkg_path, layer_name, target_crs=target_crs)
            if layer is None:
                return 1

            project.addMapLayer(layer, False)
            target_group.addLayer(layer)

        if not project.write():
            print(f"❌ Failed to save project: {project.error()}")
            return 1

        print(f"✅ Added DNT layers to {'/'.join(DNT_GROUP_PATH)} and saved the project.")
        return 0
    finally:
        qgs.exitQgis()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or update the DNT cabin layers in the QGIS project.")
    parser.add_argument("--source", dest="source_path", default=dnt.DNT_RESULTS_JSON)
    parser.add_argument("--project", dest="project_path", default=paths.QGIS_PROJECT_FILE)
    parser.add_argument("--gpkg", dest="gpkg_path", default=DNT_LAYER_GPKG)
    parser.add_argument("--unavailable-source", dest="unavailable_source_path", default=dnt.DNT_UNAVAILABLE_RESULTS_JSON)
    parser.add_argument("--unavailable-gpkg", dest="unavailable_gpkg_path", default=UNAVAILABLE_DNT_LAYER_GPKG)
    args = parser.parse_args(argv)

    return update_dnt_qgis_layer(
        source_path=args.source_path,
        project_path=args.project_path,
        gpkg_path=args.gpkg_path,
        unavailable_source_path=args.unavailable_source_path,
        unavailable_gpkg_path=args.unavailable_gpkg_path,
    )


if __name__ == "__main__":
    raise SystemExit(main())
