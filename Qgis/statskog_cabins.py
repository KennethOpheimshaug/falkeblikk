from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Cabins import statskog
from Utils import paths
from Utils.gis_tools import initialize_qgis_application, load_project
from Qgis.airbnb_cabins import ensure_group_path, remove_existing_layers_from_group
from Utils.utils import prompt_for_date


STATSKOG_LAYER_NAME = "statskog_cabins"
UNAVAILABLE_STATSKOG_LAYER_NAME = "unavailable_statskog_cabins"
STATSKOG_GROUP_PATH = ("Prod", "Fritidsboliger")
STATSKOG_LAYER_GPKG = paths.repo_path("Qgis", f"{STATSKOG_LAYER_NAME}.gpkg")
UNAVAILABLE_STATSKOG_LAYER_GPKG = paths.repo_path("Qgis", f"{UNAVAILABLE_STATSKOG_LAYER_NAME}.gpkg")
STATSKOG_SOURCE_WKID = 25833


def create_permanent_statskog_layer(rows: list[dict[str, object]], gpkg_path: str, layer_name: str, target_crs=None):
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
            print("⚠️ No Statskog rows available; skipping layer creation.")
            return None

        os.makedirs(os.path.dirname(gpkg_path), exist_ok=True)

        source_crs = QgsCoordinateReferenceSystem(f"EPSG:{STATSKOG_SOURCE_WKID}")
        layer_crs = target_crs if target_crs and target_crs.isValid() else source_crs

        temp_layer = QgsVectorLayer("Point", layer_name, "memory")
        if not temp_layer.isValid():
            print("❌ Failed to create temporary Statskog memory layer.")
            return None
        temp_layer.setCrs(layer_crs)

        transformer = None
        if layer_crs != source_crs:
            transformer = QgsCoordinateTransform(source_crs, layer_crs, QgsProject.instance())

        provider = temp_layer.dataProvider()
        provider.addAttributes(
            [
                QgsField("cabin_id", QVariant.String),
                QgsField("ref", QVariant.String),
                QgsField("name", QVariant.String),
                QgsField("category", QVariant.String),
                QgsField("county", QVariant.String),
                QgsField("municipality", QVariant.String),
                QgsField("source", QVariant.String),
                QgsField("details_url", QVariant.String),
                QgsField("image_url", QVariant.String),
                QgsField("price_label", QVariant.String),
                QgsField("price_value", QVariant.Double),
                QgsField("specs", QVariant.String),
                QgsField("ingress", QVariant.String),
                QgsField("body", QVariant.String),
                QgsField("layer_id", QVariant.String),
                QgsField("easting", QVariant.Double),
                QgsField("northing", QVariant.Double),
                QgsField("driftstatus", QVariant.String),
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
                    row["cabin_id"],
                    row["ref"],
                    row["name"],
                    row["category"],
                    row["county"],
                    row["municipality"],
                    row["source"],
                    row["details_url"],
                    row["image_url"],
                    row["price_label"],
                    row["price_value"],
                    row["specs"],
                    row["ingress"],
                    row["body"],
                    row["layer_id"],
                    row["easting"],
                    row["northing"],
                    row.get("driftstatus", ""),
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
            print(f"❌ Failed to write Statskog GeoPackage: {result[1]}")
            return None

        uri = f"{gpkg_path}|layername={layer_name}"
        permanent_layer = QgsVectorLayer(uri, layer_name, "ogr")
        if not permanent_layer.isValid():
            permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        if not permanent_layer.isValid():
            print(f"❌ Failed to load persistent Statskog layer from {gpkg_path}")
            return None

        if permanent_layer.crs() != layer_crs:
            permanent_layer.setCrs(layer_crs)

        print(f"✅ Persistent Statskog layer ready: {layer_name} ({permanent_layer.featureCount()} features)")
        return permanent_layer
    except Exception as error:
        print(f"❌ Error creating Statskog layer: {error}")
        import traceback

        traceback.print_exc()
        return None


def create_permanent_unavailable_statskog_layer(
    rows: list[dict[str, object]], gpkg_path: str, layer_name: str, target_crs=None
):
    """Create a GeoPackage layer for unavailable cabins; extends base schema with check_date and kort_id."""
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
            print("⚠️ No unavailable Statskog rows; skipping layer creation.")
            return None

        os.makedirs(os.path.dirname(gpkg_path), exist_ok=True)

        source_crs = QgsCoordinateReferenceSystem(f"EPSG:{STATSKOG_SOURCE_WKID}")
        layer_crs = target_crs if target_crs and target_crs.isValid() else source_crs

        temp_layer = QgsVectorLayer("Point", layer_name, "memory")
        if not temp_layer.isValid():
            print("❌ Failed to create temporary unavailable Statskog memory layer.")
            return None
        temp_layer.setCrs(layer_crs)

        transformer = None
        if layer_crs != source_crs:
            transformer = QgsCoordinateTransform(source_crs, layer_crs, QgsProject.instance())

        provider = temp_layer.dataProvider()
        provider.addAttributes(
            [
                QgsField("cabin_id", QVariant.String),
                QgsField("ref", QVariant.String),
                QgsField("name", QVariant.String),
                QgsField("category", QVariant.String),
                QgsField("county", QVariant.String),
                QgsField("municipality", QVariant.String),
                QgsField("source", QVariant.String),
                QgsField("details_url", QVariant.String),
                QgsField("image_url", QVariant.String),
                QgsField("price_label", QVariant.String),
                QgsField("price_value", QVariant.Double),
                QgsField("specs", QVariant.String),
                QgsField("ingress", QVariant.String),
                QgsField("body", QVariant.String),
                QgsField("layer_id", QVariant.String),
                QgsField("easting", QVariant.Double),
                QgsField("northing", QVariant.Double),
                QgsField("check_date", QVariant.String),
                QgsField("kort_id", QVariant.String),
                QgsField("driftstatus", QVariant.String),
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
                    row["cabin_id"],
                    row["ref"],
                    row["name"],
                    row["category"],
                    row["county"],
                    row["municipality"],
                    row["source"],
                    row["details_url"],
                    row["image_url"],
                    row["price_label"],
                    row["price_value"],
                    row["specs"],
                    row["ingress"],
                    row["body"],
                    row["layer_id"],
                    row["easting"],
                    row["northing"],
                    row.get("check_date", ""),
                    row.get("kort_id", ""),
                    row.get("driftstatus", ""),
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
            print(f"❌ Failed to write unavailable Statskog GeoPackage: {result[1]}")
            return None

        uri = f"{gpkg_path}|layername={layer_name}"
        permanent_layer = QgsVectorLayer(uri, layer_name, "ogr")
        if not permanent_layer.isValid():
            permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        if not permanent_layer.isValid():
            print(f"❌ Failed to load persistent unavailable Statskog layer from {gpkg_path}")
            return None

        if permanent_layer.crs() != layer_crs:
            permanent_layer.setCrs(layer_crs)

        print(f"✅ Persistent unavailable Statskog layer ready: {layer_name} ({permanent_layer.featureCount()} features)")
        return permanent_layer
    except Exception as error:
        print(f"❌ Error creating unavailable Statskog layer: {error}")
        import traceback

        traceback.print_exc()
        return None


def update_statskog_qgis_layer(
    *,
    url: str = statskog.STATSKOG_URL,
    project_path: str = paths.QGIS_PROJECT_FILE,
    gpkg_path: str = STATSKOG_LAYER_GPKG,
    check_date: date | None = None,
    unavailable_gpkg_path: str = UNAVAILABLE_STATSKOG_LAYER_GPKG,
) -> int:
    rows, stats = statskog.fetch_statskog_feature_rows(url=url)
    print(
        "Loaded Statskog cabins: "
        f"{stats['input_count']} entries, "
        f"{stats['feature_count']} unique coordinate rows, "
        f"{stats['duplicate_cabin_ids']} duplicates skipped, "
        f"{stats['skipped_count']} invalid rows skipped."
    )

    unavailable_rows: list[dict] = []
    if check_date is not None:
        print(f"Checking Statskog cabin availability for {check_date}...")
        unavailable_rows, availability_stats = statskog.fetch_unavailable_statskog_rows(rows, check_date)
        print(
            f"Found {availability_stats['unavailable_rows']} unavailable cabin(s) "
            f"after processing {availability_stats['total_rows']} Statskog entries."
        )

    qgs = initialize_qgis_application()
    if qgs is None:
        return 1

    try:
        project = load_project(project_path)
        if project is None:
            return 1

        target_group = ensure_group_path(project, STATSKOG_GROUP_PATH)
        print(f"🗂️ Using group path: {'/'.join(STATSKOG_GROUP_PATH)}")

        removed_count = remove_existing_layers_from_group(project, target_group, gpkg_path, STATSKOG_LAYER_NAME)
        if removed_count:
            print(f"🧹 Removed {removed_count} existing '{STATSKOG_LAYER_NAME}' layer(s).")

        if check_date is not None:
            removed_unavail = remove_existing_layers_from_group(
                project, target_group, unavailable_gpkg_path, UNAVAILABLE_STATSKOG_LAYER_NAME
            )
            if removed_unavail:
                print(f"🧹 Removed {removed_unavail} existing '{UNAVAILABLE_STATSKOG_LAYER_NAME}' layer(s).")

        if not rows:
            if not project.write():
                print(f"❌ Failed to save project: {project.error()}")
                return 1
            print(f"ℹ️ No valid Statskog coordinates were found for '{STATSKOG_LAYER_NAME}'.")
            return 0

        target_crs = project.crs() if project.crs().isValid() else None
        layer = create_permanent_statskog_layer(rows, gpkg_path, STATSKOG_LAYER_NAME, target_crs=target_crs)
        if layer is None:
            return 1

        project.addMapLayer(layer, False)
        target_group.addLayer(layer)

        if check_date is not None:
            if unavailable_rows:
                unavail_layer = create_permanent_unavailable_statskog_layer(
                    unavailable_rows, unavailable_gpkg_path, UNAVAILABLE_STATSKOG_LAYER_NAME, target_crs=target_crs
                )
                if unavail_layer is not None:
                    project.addMapLayer(unavail_layer, False)
                    target_group.addLayer(unavail_layer)
                else:
                    print(f"⚠️ Could not create '{UNAVAILABLE_STATSKOG_LAYER_NAME}' layer.")
            else:
                print(f"ℹ️ No unavailable cabins found for {check_date}; skipping '{UNAVAILABLE_STATSKOG_LAYER_NAME}' layer.")

        if not project.write():
            print(f"❌ Failed to save project: {project.error()}")
            return 1

        print(f"✅ Added layer(s) to {'/'.join(STATSKOG_GROUP_PATH)} and saved the project.")
        return 0
    finally:
        qgs.exitQgis()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or update the Statskog cabins layer in the QGIS project.")
    parser.add_argument("--url", default=statskog.STATSKOG_URL)
    parser.add_argument("--project", dest="project_path", default=paths.QGIS_PROJECT_FILE)
    parser.add_argument("--gpkg", dest="gpkg_path", default=STATSKOG_LAYER_GPKG)
    parser.add_argument("--date", help=f"Check availability for this date ({statskog.STATSKOG_PICKER_DISPLAY})")
    args = parser.parse_args(argv)

    check_date: date | None = None
    if args.date:
        try:
            check_date = datetime.strptime(args.date, statskog.STATSKOG_PICKER_FORMAT).date()
        except ValueError:
            print(f"❌ Invalid date format: {args.date!r}. Expected {statskog.STATSKOG_PICKER_FORMAT}")
            return 1
    else:
        selected = prompt_for_date(title="Statskog date picker", result_label="Checking availability for")
        if selected:
            check_date = datetime.strptime(selected, statskog.STATSKOG_PICKER_FORMAT).date()

    return update_statskog_qgis_layer(
        url=args.url,
        project_path=args.project_path,
        gpkg_path=args.gpkg_path,
        check_date=check_date,
    )


if __name__ == "__main__":
    raise SystemExit(main())
