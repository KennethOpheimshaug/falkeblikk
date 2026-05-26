from __future__ import annotations

import json
import os
import sys
from typing import Any

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Utils import paths
from Utils.gis_tools import initialize_qgis_application, load_project


AIRBNB_LAYER_NAME = "airbnb-cabins"
AIRBNB_GROUP_PATH = ("Prod", "Fritidsboliger")
AIRBNB_RESULTS_JSON = paths.repo_path("search_results_all.json")
AIRBNB_LAYER_GPKG = paths.repo_path("Qgis", f"{AIRBNB_LAYER_NAME}.gpkg")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalize_body(value: Any) -> str:
    if isinstance(value, list):
        parts = [_as_text(part).strip() for part in value]
        return " | ".join(part for part in parts if part)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return _as_text(value).strip()


def _extract_image_url(images: Any) -> str:
    if isinstance(images, list):
        for image in images:
            if isinstance(image, dict):
                for key in ("url", "picture_url", "pictureUrl"):
                    url = image.get(key)
                    if url:
                        return _as_text(url).strip()
            elif isinstance(image, str) and image.strip():
                return image.strip()
    elif isinstance(images, dict):
        for key in ("url", "picture_url", "pictureUrl"):
            url = images.get(key)
            if url:
                return _as_text(url).strip()
    elif isinstance(images, str):
        return images.strip()
    return ""


def _extract_coordinates(entry: dict[str, Any]) -> tuple[float | None, float | None]:
    coords = entry.get("coordinates")
    if not isinstance(coords, dict):
        return None, None
    latitude = _to_float(coords.get("latitude", coords.get("lat")))
    longitude = _to_float(coords.get("longitude", coords.get("longitud", coords.get("lng"))))
    return latitude, longitude


def extract_airbnb_feature_rows(records: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not isinstance(records, list):
        raise ValueError(f"Expected a JSON array of Airbnb search results, got {type(records).__name__}")

    rows: list[dict[str, Any]] = []
    seen_room_ids: set[str] = set()
    skipped_count = 0
    duplicate_room_ids = 0

    for entry in records:
        if not isinstance(entry, dict):
            skipped_count += 1
            continue

        room_id_value = entry.get("room_id")
        if room_id_value is None:
            skipped_count += 1
            continue

        latitude, longitude = _extract_coordinates(entry)
        if latitude is None or longitude is None:
            skipped_count += 1
            continue

        room_id = str(room_id_value)
        if room_id in seen_room_ids:
            duplicate_room_ids += 1
            continue
        seen_room_ids.add(room_id)

        rows.append(
            {
                "room_id": room_id,
                "name": _as_text(entry.get("name")).strip(),
                "title": _as_text(entry.get("title")).strip(),
                "body": _normalize_body(entry.get("body")),
                "image_url": _extract_image_url(entry.get("images")),
                "airbnb_url": f"https://www.airbnb.no/rooms/{room_id}",
                "latitude": latitude,
                "longitude": longitude,
            }
        )

    return rows, {
        "input_count": len(records),
        "feature_count": len(rows),
        "skipped_count": skipped_count,
        "duplicate_room_ids": duplicate_room_ids,
    }


def load_airbnb_feature_rows(search_results_path: str = AIRBNB_RESULTS_JSON) -> tuple[list[dict[str, Any]], dict[str, int]]:
    with open(search_results_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return extract_airbnb_feature_rows(data)


def _get_or_create_group(parent_group, name: str):
    from qgis.core import QgsLayerTreeGroup

    for child in parent_group.children():
        if isinstance(child, QgsLayerTreeGroup) and child.name() == name:
            return child
    return parent_group.addGroup(name)


def ensure_group_path(project, group_path: tuple[str, ...] = AIRBNB_GROUP_PATH):
    current_group = project.layerTreeRoot()
    for group_name in group_path:
        current_group = _get_or_create_group(current_group, group_name)
    return current_group


def remove_existing_layer_by_name(project, layer_name: str = AIRBNB_LAYER_NAME) -> int:
    removed_count = 0
    for layer_id, layer in list(project.mapLayers().items()):
        if layer.name() == layer_name:
            project.removeMapLayer(layer_id)
            removed_count += 1
    return removed_count


def create_permanent_airbnb_layer(rows: list[dict[str, Any]], gpkg_path: str, layer_name: str, target_crs=None):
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
            print("⚠️ No Airbnb rows available; skipping layer creation.")
            return None

        os.makedirs(os.path.dirname(gpkg_path), exist_ok=True)

        source_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        if target_crs and target_crs.isValid():
            layer_crs = target_crs
        else:
            layer_crs = source_crs

        temp_layer = QgsVectorLayer("Point", layer_name, "memory")
        if not temp_layer.isValid():
            print("❌ Failed to create temporary Airbnb memory layer.")
            return None
        temp_layer.setCrs(layer_crs)

        transformer = None
        if layer_crs != source_crs:
            transformer = QgsCoordinateTransform(source_crs, layer_crs, QgsProject.instance())

        provider = temp_layer.dataProvider()
        provider.addAttributes(
            [
                QgsField("room_id", QVariant.String),
                QgsField("name", QVariant.String),
                QgsField("title", QVariant.String),
                QgsField("body", QVariant.String),
                QgsField("image_url", QVariant.String),
                QgsField("airbnb_url", QVariant.String),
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
                    row["room_id"],
                    row["name"],
                    row["title"],
                    row["body"],
                    row["image_url"],
                    row["airbnb_url"],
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
            print(f"❌ Failed to write Airbnb GeoPackage: {result[1]}")
            return None

        uri = f"{gpkg_path}|layername={layer_name}"
        permanent_layer = QgsVectorLayer(uri, layer_name, "ogr")
        if not permanent_layer.isValid():
            permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        if not permanent_layer.isValid():
            print(f"❌ Failed to load persistent Airbnb layer from {gpkg_path}")
            return None

        if permanent_layer.crs() != layer_crs:
            permanent_layer.setCrs(layer_crs)

        print(f"✅ Persistent Airbnb layer ready: {layer_name} ({permanent_layer.featureCount()} features)")
        return permanent_layer
    except Exception as error:
        print(f"❌ Error creating Airbnb layer: {error}")
        import traceback

        traceback.print_exc()
        return None


def update_airbnb_qgis_layer(
    search_results_path: str = AIRBNB_RESULTS_JSON,
    project_path: str = paths.QGIS_PROJECT_FILE,
    gpkg_path: str = AIRBNB_LAYER_GPKG,
) -> int:
    if not os.path.isfile(search_results_path):
        print(f"❌ Search results file not found: {search_results_path}")
        return 1

    rows, stats = load_airbnb_feature_rows(search_results_path)
    print(
        "Loaded Airbnb search results: "
        f"{stats['input_count']} entries, "
        f"{stats['feature_count']} unique coordinate rows, "
        f"{stats['duplicate_room_ids']} duplicates skipped, "
        f"{stats['skipped_count']} invalid rows skipped."
    )
    if not rows:
        print("❌ No valid Airbnb coordinates were found in search_results_all.json.")
        return 1

    qgs = initialize_qgis_application()
    if qgs is None:
        return 1

    try:
        project = load_project(project_path)
        if project is None:
            return 1

        target_group = ensure_group_path(project)
        print(f"🗂️ Using group path: {'/'.join(AIRBNB_GROUP_PATH)}")

        removed_count = remove_existing_layer_by_name(project, AIRBNB_LAYER_NAME)
        if removed_count:
            print(f"🧹 Removed {removed_count} existing '{AIRBNB_LAYER_NAME}' layer(s) from the project.")

        target_crs = project.crs() if project.crs().isValid() else None
        layer = create_permanent_airbnb_layer(rows, gpkg_path, AIRBNB_LAYER_NAME, target_crs=target_crs)
        if layer is None:
            return 1

        project.addMapLayer(layer, False)
        target_group.addLayer(layer)

        if not project.write():
            print(f"❌ Failed to save project: {project.error()}")
            return 1

        print(f"✅ Added '{AIRBNB_LAYER_NAME}' to {'/'.join(AIRBNB_GROUP_PATH)} and saved the project.")
        return 0
    finally:
        qgs.exitQgis()


def main() -> int:
    return update_airbnb_qgis_layer()


if __name__ == "__main__":
    raise SystemExit(main())
