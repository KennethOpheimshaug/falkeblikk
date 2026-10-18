r"""Exercise the QGIS project write path end to end, inside the QGIS runtime.

Run by ``Tests/test_qgis_integration.py`` via ``Tests/qgis_runtime.run_qgis_script``.
Everything happens against a throwaway project in the work directory given as argv[1];
nothing here touches the real ``geosint.qgz``.

Usage: python-qgis.bat build_layers.py <work_dir>
"""

from __future__ import annotations

import os
import sys
import traceback
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Qgis import airbnb_cabins, dnt_cabins, inatur_cabins, statskog_cabins
from Qgis import add_temporal_props
from Tests.qgis_runtime import emit_payload
from Utils.gis_tools import setup_layer_group


PROJECT_CRS = "EPSG:25832"


def make_radar_tif(path):
    """Write a tiny EPSG:25832 GeoTIFF the temporal parser will accept."""
    from osgeo import gdal, osr

    dataset = gdal.GetDriverByName("GTiff").Create(path, 4, 4, 1, gdal.GDT_Byte)
    dataset.SetGeoTransform((100000.0, 1000.0, 0.0, 6600000.0, 0.0, -1000.0))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(25832)
    dataset.SetProjection(srs.ExportToWkt())
    dataset.GetRasterBand(1).Fill(1)
    dataset = None


def group_paths(node, prefix=()):
    """Return every group path in a layer tree, as '/'-joined strings."""
    from qgis.core import QgsLayerTreeGroup

    found = []
    for child in node.children():
        if isinstance(child, QgsLayerTreeGroup):
            path = prefix + (child.name(),)
            found.append("/".join(path))
            found.extend(group_paths(child, path))
    return found


def describe_saved_project(project_path):
    """Read the saved .qgz back as XML — independent of the in-memory objects."""
    with zipfile.ZipFile(project_path) as archive:
        qgs_name = next(name for name in archive.namelist() if name.endswith(".qgs"))
        root = ET.fromstring(archive.read(qgs_name))

    def walk(node, prefix=()):
        groups = []
        layers = []
        for child in node:
            if child.tag == "layer-tree-group":
                name = child.attrib.get("name") or ""
                path = prefix + (name,) if name else prefix
                if name:
                    groups.append("/".join(path))
                child_groups, child_layers = walk(child, path)
                groups.extend(child_groups)
                layers.extend(child_layers)
            elif child.tag == "layer-tree-layer":
                layers.append({"group": "/".join(prefix), "name": child.attrib.get("name")})
        return groups, layers

    tree_root = root.find("layer-tree-group")
    groups, layers = walk(tree_root if tree_root is not None else root)

    map_layers = {}
    for map_layer in root.iter("maplayer"):
        layer_name = map_layer.findtext("layername")
        if not layer_name:
            continue
        map_layers[layer_name] = {
            "datasource": map_layer.findtext("datasource") or "",
            "authid": (map_layer.findtext("./srs/spatialrefsys/authid") or "").strip(),
            "temporal_mode": (map_layer.find("temporal").attrib.get("mode") if map_layer.find("temporal") is not None else None),
            "temporal_enabled": (map_layer.find("temporal").attrib.get("enabled") if map_layer.find("temporal") is not None else None),
            "temporal_start": (
                map_layer.find("temporal/fixedRange/start").text
                if map_layer.find("temporal/fixedRange/start") is not None
                else None
            ),
            "temporal_end": (
                map_layer.find("temporal/fixedRange/end").text
                if map_layer.find("temporal/fixedRange/end") is not None
                else None
            ),
        }

    return {
        "title": root.findtext("title"),
        "project_authid": (root.findtext("./projectCrs/spatialrefsys/authid") or "").strip(),
        "groups": groups,
        "tree_layers": layers,
        "map_layers": map_layers,
    }


def layer_feature_summary(gpkg_path, layer_name):
    from qgis.core import QgsVectorLayer

    uri = f"{gpkg_path.replace(os.sep, '/')}|layername={layer_name}"
    layer = QgsVectorLayer(uri, layer_name, "ogr")
    if not layer.isValid():
        return {"valid": False}

    points = []
    for feature in layer.getFeatures():
        geometry = feature.geometry()
        if geometry and not geometry.isEmpty():
            point = geometry.asPoint()
            points.append([round(point.x(), 3), round(point.y(), 3)])

    return {
        "valid": True,
        "authid": layer.crs().authid(),
        "feature_count": layer.featureCount(),
        "fields": [field.name() for field in layer.fields()],
        "points": points,
    }


def main(work_dir):
    from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsProject

    os.makedirs(work_dir, exist_ok=True)
    qgs = QgsApplication([], False)
    qgs.initQgis()

    result = {"ok": False}
    try:
        project_path = os.path.join(work_dir, "roundtrip.qgz")
        base_path = os.path.join(work_dir, "base.qgz")

        project = QgsProject.instance()
        project.clear()
        project.setTitle("Geosint")
        project.setCrs(QgsCoordinateReferenceSystem(PROJECT_CRS))
        # A pristine copy the orchestrator round-trip reuses as its starting point.
        project.write(base_path)

        target_crs = project.crs()

        # --- setup_layer_group: nested creation and idempotency -------------------
        nested = setup_layer_group(project, add_temporal_props.RADAR_GROUP_PATH)
        nested_again = setup_layer_group(project, add_temporal_props.RADAR_GROUP_PATH)
        result["nested_group_created"] = nested is not None
        result["nested_group_is_same_object"] = nested is nested_again
        result["group_paths_after_nested"] = group_paths(project.layerTreeRoot())

        # --- DNT: rows -> GeoPackage -> project group ----------------------------
        dnt_rows, dnt_stats = dnt_cabins.extract_dnt_feature_rows(
            [
                {
                    "cabin_id": 1099,
                    "name": "Nersetra",
                    "service_level": "SELF-SERVICE",
                    "booking_url": "https://hyttebestilling.dnt.no/hytte/1099",
                    "ut_url": "https://ut.no/hytte/1099",
                    "coordinates": {"longitude": 8.433688, "latitude": 63.218515, "elevation": 182},
                }
            ]
        )
        dnt_gpkg = os.path.join(work_dir, f"{dnt_cabins.DNT_LAYER_NAME}.gpkg")
        dnt_group = airbnb_cabins.ensure_group_path(project, dnt_cabins.DNT_GROUP_PATH)
        dnt_layer = dnt_cabins.create_permanent_dnt_layer(
            dnt_rows, dnt_gpkg, dnt_cabins.DNT_LAYER_NAME, target_crs=target_crs
        )
        project.addMapLayer(dnt_layer, False)
        dnt_group.addLayer(dnt_layer)
        result["dnt_stats"] = dnt_stats

        # --- Airbnb: shares the Prod/Fritidsboliger group -------------------------
        airbnb_rows, _ = airbnb_cabins.extract_airbnb_feature_rows(
            [
                {
                    "room_id": 101,
                    "name": "Cabin one",
                    "title": "Hytte i fjellet",
                    "body": ["2 soverom"],
                    "images": [{"url": "https://example.com/one.jpg"}],
                    "coordinates": {"latitude": 62.1, "longitude": 5.2},
                }
            ]
        )
        airbnb_gpkg = os.path.join(work_dir, f"{airbnb_cabins.AIRBNB_LAYER_NAME}.gpkg")
        airbnb_group = airbnb_cabins.ensure_group_path(project, airbnb_cabins.AIRBNB_GROUP_PATH)
        airbnb_layer = airbnb_cabins.create_permanent_airbnb_layer(
            airbnb_rows, airbnb_gpkg, airbnb_cabins.AIRBNB_LAYER_NAME, target_crs=target_crs
        )
        project.addMapLayer(airbnb_layer, False)
        airbnb_group.addLayer(airbnb_layer)
        result["shared_cabin_group_is_same_object"] = dnt_group is airbnb_group

        # --- Inatur: source coordinates are already in the project CRS ------------
        inatur_rows, _ = inatur_cabins.extract_inatur_feature_rows(
            [
                {
                    "id": "1",
                    "tittel": "Cabin one",
                    "fylker": ["Innlandet"],
                    "url": "/hytte/1",
                    "antallSenger": 4,
                    "coordinates": {"northing": 6915848.2, "easting": 268606.5},
                }
            ]
        )
        inatur_gpkg = os.path.join(work_dir, f"{inatur_cabins.INATUR_LAYER_NAME}.gpkg")
        inatur_layer = inatur_cabins.create_permanent_inatur_layer(
            inatur_rows, inatur_gpkg, inatur_cabins.INATUR_LAYER_NAME, target_crs=target_crs
        )
        project.addMapLayer(inatur_layer, False)
        airbnb_group.addLayer(inatur_layer)

        # --- Statskog ------------------------------------------------------------
        statskog_rows = [
            {
                "cabin_id": "15",
                "ref": "20",
                "name": "100-årsbua",
                "category": "Åpen bu",
                "county": "Nordland",
                "municipality": "Narvik",
                "source": "statskog",
                "details_url": "https://www.statskog.no/vis-20",
                "image_url": "https://example.test/100arsbua.jpg",
                "price_label": "Pris",
                "price_value": 0.0,
                "specs": "Pris: Fri bruk",
                "ingress": "",
                "body": "",
                "layer_id": "apen_bu_og_gamme",
                "easting": 613973.2339,
                "northing": 7602483.3638,
                "driftstatus": "",
            }
        ]
        statskog_gpkg = os.path.join(work_dir, f"{statskog_cabins.STATSKOG_LAYER_NAME}.gpkg")
        statskog_layer = statskog_cabins.create_permanent_statskog_layer(
            statskog_rows, statskog_gpkg, statskog_cabins.STATSKOG_LAYER_NAME, target_crs=target_crs
        )
        project.addMapLayer(statskog_layer, False)
        airbnb_group.addLayer(statskog_layer)

        # --- remove_existing_layers_from_group -----------------------------------
        removed = airbnb_cabins.remove_existing_layers_from_group(
            project, airbnb_group, statskog_gpkg, statskog_cabins.STATSKOG_LAYER_NAME
        )
        result["statskog_layers_removed"] = removed
        # Put it back so the saved project keeps a Statskog layer to assert on.
        statskog_layer = statskog_cabins.create_permanent_statskog_layer(
            statskog_rows, statskog_gpkg, statskog_cabins.STATSKOG_LAYER_NAME, target_crs=target_crs
        )
        project.addMapLayer(statskog_layer, False)
        airbnb_group.addLayer(statskog_layer)

        # --- Radar rasters with temporal properties -------------------------------
        radar_dir = os.path.join(work_dir, "radar")
        os.makedirs(radar_dir, exist_ok=True)
        make_radar_tif(os.path.join(radar_dir, "0513_1020.tif"))
        make_radar_tif(os.path.join(radar_dir, "0513_1025_01.tif"))
        result["radar_layers_added"] = add_temporal_props.add_temporal_rasters_to_project(
            project,
            add_temporal_props.RADAR_GROUP_PATH,
            raster_directory=radar_dir,
        )

        result["project_written"] = bool(project.write(project_path))
        result["saved"] = describe_saved_project(project_path)
        result["gpkg"] = {
            dnt_cabins.DNT_LAYER_NAME: layer_feature_summary(dnt_gpkg, dnt_cabins.DNT_LAYER_NAME),
            airbnb_cabins.AIRBNB_LAYER_NAME: layer_feature_summary(
                airbnb_gpkg, airbnb_cabins.AIRBNB_LAYER_NAME
            ),
            inatur_cabins.INATUR_LAYER_NAME: layer_feature_summary(
                inatur_gpkg, inatur_cabins.INATUR_LAYER_NAME
            ),
            statskog_cabins.STATSKOG_LAYER_NAME: layer_feature_summary(
                statskog_gpkg, statskog_cabins.STATSKOG_LAYER_NAME
            ),
        }
        result["base_project"] = base_path
        result["ok"] = True
    except Exception as error:  # pragma: no cover - surfaced through the payload
        result["error"] = f"{type(error).__name__}: {error}"
        result["traceback"] = traceback.format_exc()
    finally:
        emit_payload(result)
        qgs.exitQgis()


if __name__ == "__main__":
    main(sys.argv[1])
