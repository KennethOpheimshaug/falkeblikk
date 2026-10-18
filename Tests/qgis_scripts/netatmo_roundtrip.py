r"""Drive the full Netatmo QGIS orchestrator against a throwaway project.

``update_netatmo_qgis_layer`` owns its own QgsApplication lifecycle (it calls
``exitQgis()`` when it finishes), and re-initialising QGIS in the same process
segfaults — so this script performs exactly one orchestrator call per invocation.
It does no PyQGIS work of its own: it hands the orchestrator a project plus a
fixture JSON, then inspects the saved ``.qgz`` as plain XML.

Usage: python-qgis.bat netatmo_roundtrip.py <work_dir> <base_project.qgz> [first|again]
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import traceback
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Qgis import netatmo_precipitation
from Tests.qgis_runtime import emit_payload


FIXTURE_RECORDS = [
    {
        "source": "netatmo",
        "station_scope": "public",
        "discovery_endpoint": "getpublicdata",
        "measurement_endpoint": "getmeasure",
        "station_id": "station-1",
        "module_id": "module-1",
        "station_name": "Public station",
        "module_name": "Rain gauge",
        "precipitation_mm": 3.4,
        "rain_1h": 3.4,
        "rain_today": 6.8,
        "timestamp": "2026-05-29T09:00:00Z",
        "coordinates": {"lat": 60.1, "lon": 10.2},
    },
    {
        "source": "netatmo",
        "station_scope": "public",
        "station_id": "station-2",
        "module_id": "module-2",
        "precipitation_mm": 1.2,
        "timestamp": "2026-05-29T09:00:00Z",
        "coordinates": {"lat": 61.0, "lon": 11.0},
    },
]

# Pinned so the derived layer name is deterministic instead of "now"-based.
FIXTURE_METADATA = {"selected_area": "Trondelag", "exported_at": "2026-05-29T09:15:00Z"}


def describe_saved_project(project_path):
    with zipfile.ZipFile(project_path) as archive:
        qgs_name = next(name for name in archive.namelist() if name.endswith(".qgs"))
        root = ET.fromstring(archive.read(qgs_name))

    def walk(node, prefix=()):
        groups, layers = [], []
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

    return {
        "groups": groups,
        "tree_layers": layers,
        "map_layers": {
            map_layer.findtext("layername"): {
                "datasource": map_layer.findtext("datasource") or "",
                "authid": (map_layer.findtext("./srs/spatialrefsys/authid") or "").strip(),
            }
            for map_layer in root.iter("maplayer")
            if map_layer.findtext("layername")
        },
    }


def main(work_dir, base_project, mode):
    result = {"ok": False, "mode": mode}
    try:
        os.makedirs(work_dir, exist_ok=True)
        project_path = os.path.join(work_dir, "netatmo.qgz")
        results_path = os.path.join(work_dir, "netatmo_results.json")
        output_dir = os.path.join(work_dir, "netatmo_layers")

        if mode == "first":
            shutil.copyfile(base_project, project_path)
            with open(results_path, "w", encoding="utf-8") as handle:
                json.dump(FIXTURE_RECORDS, handle)
            with open(os.path.join(work_dir, "netatmo_results.meta.json"), "w", encoding="utf-8") as handle:
                json.dump(FIXTURE_METADATA, handle)
            os.makedirs(output_dir, exist_ok=True)

        result["expected_layer_name"] = netatmo_precipitation._layer_name_from_metadata(results_path)
        result["group_path"] = "/".join(netatmo_precipitation.NETATMO_GROUP_PATH)
        result["exit_code"] = netatmo_precipitation.update_netatmo_qgis_layer(
            project_path=project_path,
            results_path=results_path,
            gpkg_path=output_dir,
        )
        result["saved"] = describe_saved_project(project_path)
        result["written_gpkgs"] = sorted(
            name for name in os.listdir(output_dir) if name.endswith(".gpkg")
        )
        result["ok"] = True
    except Exception as error:  # pragma: no cover - surfaced through the payload
        result["error"] = f"{type(error).__name__}: {error}"
        result["traceback"] = traceback.format_exc()
    finally:
        emit_payload(result)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "first")
