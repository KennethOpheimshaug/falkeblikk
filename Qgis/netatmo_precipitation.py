from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Utils import paths
from Utils.gis_tools import initialize_qgis_application, load_project
from Qgis.airbnb_cabins import ensure_group_path, remove_existing_layers_from_group


NETATMO_LAYER_NAME = "netatmo_precipitation"
NETATMO_GROUP_PATH = ("Prod", "Weather")
NETATMO_RESULTS_JSON = paths.repo_path("netatmo_results.json")
NETATMO_LAYER_GPKG = paths.repo_path("Qgis", f"{NETATMO_LAYER_NAME}.gpkg")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def extract_netatmo_feature_rows(records: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not isinstance(records, list):
        raise ValueError(f"Expected a JSON array of Netatmo precipitation records, got {type(records).__name__}")

    rows: list[dict[str, Any]] = []
    skipped_count = 0

    for index, entry in enumerate(records):
        if not isinstance(entry, dict):
            skipped_count += 1
            continue

        coordinates = entry.get("coordinates")
        if not isinstance(coordinates, dict):
            skipped_count += 1
            continue

        latitude = _to_float(coordinates.get("lat"))
        longitude = _to_float(coordinates.get("lon"))
        precipitation_mm = _to_float(entry.get("precipitation_mm"))
        rain_1h = _to_float(entry.get("rain_1h"))
        rain_today = _to_float(entry.get("rain_today"))
        if rain_1h is None:
            rain_1h = precipitation_mm
        if rain_today is None:
            rain_today = _to_float(entry.get("rain_24h"))
        timestamp = _as_text(entry.get("timestamp")).strip()

        if latitude is None or longitude is None or precipitation_mm is None or not timestamp:
            skipped_count += 1
            continue

        station_id = _as_text(entry.get("station_id")).strip()
        module_id = _as_text(entry.get("module_id")).strip()
        source = _as_text(entry.get("source")).strip()
        station_scope = _as_text(entry.get("station_scope")).strip()
        discovery_endpoint = _as_text(entry.get("discovery_endpoint")).strip()
        measurement_endpoint = _as_text(entry.get("measurement_endpoint")).strip()
        station_name = _as_text(entry.get("station_name")).strip()
        module_name = _as_text(entry.get("module_name")).strip()
        entry_id = f"{station_id}|{module_id}|{timestamp}|{index}"

        rows.append(
            {
                "entry_id": entry_id,
                "source": source,
                "station_scope": station_scope,
                "discovery_endpoint": discovery_endpoint,
                "measurement_endpoint": measurement_endpoint,
                "station_id": station_id,
                "module_id": module_id,
                "station_name": station_name,
                "module_name": module_name,
                "timestamp": timestamp,
                "precipitation_mm": precipitation_mm,
                "rain_1h": rain_1h,
                "rain_today": rain_today,
                "latitude": latitude,
                "longitude": longitude,
            }
        )

    return rows, {
        "input_count": len(records),
        "feature_count": len(rows),
        "skipped_count": skipped_count,
    }


def load_netatmo_feature_rows(results_path: str = NETATMO_RESULTS_JSON) -> tuple[list[dict[str, Any]], dict[str, int]]:
    with open(results_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return extract_netatmo_feature_rows(data)


def create_permanent_netatmo_layer(rows: list[dict[str, Any]], gpkg_path: str, layer_name: str, target_crs=None):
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
            print("⚠️ No Netatmo rows available; skipping layer creation.")
            return None

        os.makedirs(os.path.dirname(gpkg_path), exist_ok=True)
        if os.path.exists(gpkg_path):
            os.remove(gpkg_path)

        source_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        layer_crs = target_crs if target_crs and target_crs.isValid() else source_crs

        temp_layer = QgsVectorLayer("Point", layer_name, "memory")
        if not temp_layer.isValid():
            print("❌ Failed to create temporary Netatmo memory layer.")
            return None
        temp_layer.setCrs(layer_crs)

        transformer = None
        if layer_crs != source_crs:
            transformer = QgsCoordinateTransform(source_crs, layer_crs, QgsProject.instance())

        provider = temp_layer.dataProvider()
        provider.addAttributes(
            [
                QgsField("entry_id", QVariant.String),
                QgsField("source", QVariant.String),
                QgsField("station_scope", QVariant.String),
                QgsField("discovery_endpoint", QVariant.String),
                QgsField("measurement_endpoint", QVariant.String),
                QgsField("station_id", QVariant.String),
                QgsField("module_id", QVariant.String),
                QgsField("station_name", QVariant.String),
                QgsField("module_name", QVariant.String),
                QgsField("timestamp", QVariant.String),
                QgsField("precipitation_mm", QVariant.Double),
                QgsField("rain_1h", QVariant.Double),
                QgsField("rain_today", QVariant.Double),
                QgsField("latitude", QVariant.Double),
                QgsField("longitude", QVariant.Double),
            ]
        )
        temp_layer.updateFields()

        features = []
        for row in rows:
            point = QgsPointXY(row["longitude"], row["latitude"])
            if transformer is not None:
                point = transformer.transform(point)

            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromPointXY(point))
            feature.setAttributes(
                [
                    row["entry_id"],
                    row["source"],
                    row["station_scope"],
                    row["discovery_endpoint"],
                    row["measurement_endpoint"],
                    row["station_id"],
                    row["module_id"],
                    row["station_name"],
                    row["module_name"],
                    row["timestamp"],
                    row["precipitation_mm"],
                    row["rain_1h"],
                    row["rain_today"],
                    row["latitude"],
                    row["longitude"],
                ]
            )
            features.append(feature)

        provider.addFeatures(features)
        temp_layer.updateExtents()

        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.fileEncoding = "UTF-8"
        options.layerName = layer_name
        options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile

        result = QgsVectorFileWriter.writeAsVectorFormatV3(
            temp_layer,
            gpkg_path,
            temp_layer.transformContext(),
            options,
        )
        if isinstance(result, tuple) and result and result[0] != QgsVectorFileWriter.NoError:
            print(f"❌ Failed to write Netatmo GeoPackage: {result[1]}")
            return None

        uri = f"{gpkg_path}|layername={layer_name}"
        permanent_layer = QgsVectorLayer(uri, layer_name, "ogr")
        if not permanent_layer.isValid():
            permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        if not permanent_layer.isValid():
            print(f"❌ Failed to load persistent Netatmo layer from {gpkg_path}")
            return None

        if permanent_layer.crs() != layer_crs:
            permanent_layer.setCrs(layer_crs)

        print(f"✅ Persistent Netatmo layer ready: {layer_name} ({permanent_layer.featureCount()} features)")
        return permanent_layer
    except Exception as error:
        print(f"❌ Error creating Netatmo layer: {error}")
        import traceback

        traceback.print_exc()
        return None


def update_netatmo_qgis_layer(
    *,
    project_path: str = paths.QGIS_PROJECT_FILE,
    results_path: str = NETATMO_RESULTS_JSON,
    gpkg_path: str = NETATMO_LAYER_GPKG,
) -> int:
    qgs = initialize_qgis_application()
    if qgs is None:
        return 1

    try:
        project = load_project(project_path)
        if project is None:
            return 1

        rows, stats = load_netatmo_feature_rows(results_path)
        print(
            f"Loaded Netatmo rows: {stats['input_count']} entries, "
            f"{stats['feature_count']} with coordinates and precipitation, "
            f"{stats['skipped_count']} invalid rows skipped."
        )

        target_group = ensure_group_path(project, NETATMO_GROUP_PATH)
        print(f"🗂️ Using group path: {'/'.join(NETATMO_GROUP_PATH)}")
        target_crs = project.crs() if project.crs().isValid() else None

        removed_count = remove_existing_layers_from_group(project, target_group, gpkg_path, NETATMO_LAYER_NAME)
        if removed_count:
            print(f"🧹 Removed {removed_count} existing '{NETATMO_LAYER_NAME}' layer(s).")

        if not rows:
            print("ℹ️ No valid Netatmo rows found. Existing layer was removed if present.")
        else:
            layer = create_permanent_netatmo_layer(rows, gpkg_path, NETATMO_LAYER_NAME, target_crs=target_crs)
            if layer is None:
                return 1
            project.addMapLayer(layer, False)
            target_group.addLayer(layer)

        if not project.write():
            print(f"❌ Failed to save project: {project.error()}")
            return 1

        print(f"✅ Added Netatmo layer to {'/'.join(NETATMO_GROUP_PATH)} and saved the project.")
        return 0
    finally:
        qgs.exitQgis()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or update the Netatmo precipitation layer in the QGIS project.")
    parser.add_argument("--project", dest="project_path", default=paths.QGIS_PROJECT_FILE)
    parser.add_argument("--results", dest="results_path", default=NETATMO_RESULTS_JSON)
    parser.add_argument("--gpkg", dest="gpkg_path", default=NETATMO_LAYER_GPKG)
    args = parser.parse_args(argv)

    return update_netatmo_qgis_layer(
        project_path=args.project_path,
        results_path=args.results_path,
        gpkg_path=args.gpkg_path,
    )


if __name__ == "__main__":
    raise SystemExit(main())
