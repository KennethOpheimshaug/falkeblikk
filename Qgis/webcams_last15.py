r"""
Complete Windy Webcam to QGIS Integration Workflow

This script:
1. Downloads webcam images from Windy API, Vegvesenet, Kamerakartet.no + Diverse
2. Creates CSV with coordinates and image paths
3. Integrates with QGIS project to create group and layer

Must be run with QGIS Python environment for QGIS integration.

Usage: C:\OSGeo4W\bin\python-qgis-ltr.bat webcams_last15.py
"""

import os
import sys
import requests
import json
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional
from dotenv import load_dotenv
from collections import defaultdict

from kamerakartet.download_all_images import vegvesen_images, collect_kamerakartet_links, kamerakartet_images, jpg_images
from DATEX.datex_CCTV_links import percipitation, update_data, download_datex_images


sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Utils.gis_tools import (
    initialize_qgis_application,
    load_project,
    setup_layer_group
)

from Utils.utils import (
    parse_timestamp,
    format_last_updated
)

# Load environment variables from .env file
load_dotenv()

# =============================================================================
# WEBCAM DOWNLOAD FUNCTIONS
# =============================================================================

# Global session for connection reuse
session = requests.Session()
session.headers.update({
    'accept': 'application/json',
    'x-windy-api-key': os.getenv('WINDY_KEY')
})

def get_all_webcams_data():
    """Retrieve all webcam data from Windy API by paginating through all pages"""
    url = 'https://api.windy.com/webcams/api/v3/webcams'
    all_webcams = []
    limit = 50
    total_pages = 25  # Full dataset - all available webcams
    
    for page in range(total_pages):
        params = {
            'lang': 'en',
            'limit': limit,
            'offset': page * limit,
            'bbox': '63.91,12.72,57.95,4.72',  # Norway bounding box
            'continents': 'EU',
            'countries': 'NO',
            'include': 'images,location'
        }
        
        try:
            print(f"Fetching page {page + 1}/{total_pages} (offset: {page * limit})")
            response = session.get(url, params=params)
            response.raise_for_status()
            
            data = response.json()
            
            if 'webcams' in data and data['webcams']:
                all_webcams.extend(data['webcams'])
                print(f"Retrieved {len(data['webcams'])} webcams from page {page + 1}")
            else:
                print(f"No webcams found on page {page + 1}")
                break
                
        except requests.exceptions.RequestException as e:
            print(f"Error retrieving page {page + 1}: {e}")
            break
        except json.JSONDecodeError as e:
            print(f"Error parsing JSON for page {page + 1}: {e}")
            break
    
    print(f"Total webcams retrieved: {len(all_webcams)}")
    return {'webcams': all_webcams}

def filtered_cams(webcam_data: Dict | List[Dict], max_age_minutes: int = 15) -> List[Dict]:
    """Return webcams updated within the last `max_age_minutes` minutes.

    Accepts either the full response dict from get_all_webcams_data() or a list of webcam dicts.
    Webcams lacking a valid 'lastUpdatedOn' timestamp are excluded.

    Args:
        webcam_data: Dict with key 'webcams' or a direct list of webcam dicts.
        max_age_minutes: Age threshold in minutes (default 15).

    Returns:
        List of webcam dicts passing the freshness check.
    """
    # Normalize input to a list of webcams
    if isinstance(webcam_data, dict) and 'webcams' in webcam_data:
        webcams_list = webcam_data['webcams']
    elif isinstance(webcam_data, list):
        webcams_list = webcam_data
    else:
        return []

    fresh_webcams: List[Dict] = []
    now = datetime.now(timezone.utc)

    for cam in webcams_list:
        ts_str = cam.get('lastUpdatedOn') or cam.get('lastUpdated')  # fallback key
        dt = parse_timestamp(ts_str) if ts_str else None
        if not dt:
            continue  # skip if no valid timestamp
        # If parse_timestamp returns naive dt, assume UTC and make it aware
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_minutes = (now - dt).total_seconds() / 60.0
        if 0 <= age_minutes <= max_age_minutes:
            fresh_webcams.append(cam)

    return fresh_webcams

def get_current_webcam_image_url(cam: Dict) -> Optional[str]:
    """Return the best available current image URL from a Windy webcam payload."""
    current_images = ((cam.get('images') or {}).get('current') or {})

    for key in ('preview', 'thumbnail', 'icon'):
        url = current_images.get(key)
        if isinstance(url, str) and url:
            return url

    for value in current_images.values():
        if isinstance(value, str) and value.startswith(('http://', 'https://')):
            return value

    return None

def fylkesgrenser(output_path: str = "fylker.geojson", *, crs: str = "EPSG:4326", overwrite: bool = True, timeout: int = 60) -> Optional[str]: 
    """Download Norwegian county (fylke) boundaries as GeoJSON from Geonorge WFS.

    Args:
        output_path: File path to write the GeoJSON (default 'fylker.geojson').
        crs: Target CRS expressed as an EPSG code (default 'EPSG:4326').
        overwrite: If False and file exists, skip download.
        timeout: Request timeout in seconds (default 60).

    Returns:
        Path to written GeoJSON file on success, otherwise None.
    """
    if (not overwrite) and os.path.exists(output_path):
        print(f"ℹ️ File exists and overwrite disabled: {output_path}")
        return output_path

    # WFS base endpoint (no GetCapabilities query appended)
    wfs_url = "https://wfs.geonorge.no/skwms1/wfs.administrative_enheter"
    params = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": "administrative_enheter:Fylke",
        "srsName": crs,
        "outputFormat": "application/json",
    }

    try:
        print(f"🌐 Henter fylkesgrenser fra Geonorge WFS ({crs}) ...")

        gml_params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": "app:Fylke",  # from capabilities Name element
            "srsName": crs,
        }
        resp = requests.get(wfs_url, params=gml_params, timeout=timeout)
        if resp.status_code != 200:
            print(f"❌ HTTP {resp.status_code} fra WFS (kunne ikke hente fylker).")
            return None
        head_lower = resp.text[:400].lower()
        if "exception" in head_lower and "serviceexception" in head_lower:
            print("❌ WFS Exception i svar (kontroller layer-navn og parametre).")
            return None

        # Attempt conversion to GeoJSON if geopandas is installed
        converted = False
        feature_count = None
        try:
            import geopandas as gpd  # type: ignore
            from io import BytesIO
            gdf = gpd.read_file(BytesIO(resp.content))
            feature_count = len(gdf)
            target_geojson = output_path if output_path.lower().endswith('.geojson') else f"{output_path}.geojson"
            gdf.to_file(target_geojson, driver="GeoJSON")
            print(f"✅ Konvertert GML -> GeoJSON: {target_geojson} (features: {feature_count})")
            gml_path = target_geojson.replace('.geojson', '.gml')
            with open(gml_path, 'wb') as f:
                f.write(resp.content)
            print(f"ℹ️ Original GML lagret: {gml_path}")
            converted = True
            return target_geojson
        except ImportError:
            print("ℹ️ geopandas ikke installert – lagrer GML uten konvertering. (pip install geopandas for GeoJSON)")
        except Exception as conv_err:
            print(f"⚠️ Konvertering til GeoJSON feilet: {conv_err} – lagrer GML i stedet.")

        # Save raw GML
        gml_output = output_path
        if gml_output.lower().endswith('.geojson'):
            gml_output = gml_output.rsplit('.', 1)[0] + '.gml'
        with open(gml_output, 'wb') as f:
            f.write(resp.content)
        print(f"✅ Lagret GML fylkesgrenser til: {gml_output}")
        return gml_output
    except requests.RequestException as e:
        print(f"❌ Feil ved nedlasting av fylkesgrenser: {e}")
        return None

def get_script_directory():
    """Get the directory where this script is located."""
    if '__file__' in globals():
        script_dir = os.path.dirname(os.path.abspath(__file__))
    else:
        # Use explicit path to the Qgis folder
        script_dir = r"c:\Users\Kenne\Dev\oggeosint\Qgis"
    
    print(f"🔍 Script directory detected as: {script_dir}")
    return script_dir

def sort_existing_images_into_counties(
    image_root: str,
    fylker_path: str,
    *,
    move: bool = True,
    create_unknown_groups: bool = True,
    dry_run: bool = False,
    verbose: bool = True
) -> dict:
    """Sort already-downloaded images into county subfolders using coordinates in filename.

    Expected filename format: "<lat>_<lon> - HHMM[...].(jpg|jpeg|png)"

    The sorting happens IN-PLACE under `image_root` by creating subfolders per county name.

    Returns a stats dict with counts.
    """
    import re
    import shutil
    from pathlib import Path

    # Helper: sanitize county folder names
    def _safe_name(text: str) -> str:
        cleaned = re.sub(r"[^0-9A-Za-zæøåÆØÅ _\-]", "", text)
        cleaned = cleaned.strip().replace(" ", "_")
        return cleaned or "unnamed"

    image_root_path = Path(image_root)
    if not image_root_path.exists():
        print(f"❌ Image root not found: {image_root}")
        return {}

    # Try to load polygons via GeoPandas; fall back to json+shapely if needed
    polygons: list[tuple[object, str]] = []
    name_field: Optional[str] = None
    gdf = None
    try:
        import geopandas as gpd  # type: ignore
        gdf = gpd.read_file(fylker_path)
        for cand in ["fylkesnavn", "Fylkesnavn", "navn", "NAME"]:
            if cand in gdf.columns:
                name_field = cand
                break
        if name_field is None:
            raise ValueError("Fant ikke navn-felt i fylker GeoJSON.")
        polygons = list(zip(gdf.geometry, gdf[name_field].astype(str)))
    except Exception:
        # Fallback
        try:
            import json as _json
            from shapely.geometry import shape, Point  # type: ignore
            data = None
            with open(fylker_path, 'r', encoding='utf-8') as f:
                data = _json.load(f)
            feats = data.get('features') if isinstance(data, dict) else None
            if not feats:
                raise ValueError("Ugyldig GeoJSON uten features.")
            # Guess name field from first feature
            cand_props = feats[0].get('properties', {})
            for cand in ["fylkesnavn", "Fylkesnavn", "navn", "NAME"]:
                if cand in cand_props:
                    name_field = cand
                    break
            if name_field is None:
                raise ValueError("Fant ikke navn-felt i fylker GeoJSON (fallback).")
            for feat in feats:
                geom = shape(feat.get('geometry'))
                nm = str(feat.get('properties', {}).get(name_field, "Uten navn"))
                polygons.append((geom, nm))
        except Exception as e:
            print(f"⚠️ Klarte ikke å laste fylker for sortering: {e}")
            return {}

    # Build regex once
    # Primary (strict) pattern: "<lat>_<lon> - HHMM[...].ext"
    pattern = re.compile(r'^(-?\d+(?:\.\d+)?)_(-?\d+(?:\.\d+)?) - \d{4}(?:[\_\-].+)?\.(jpg|jpeg|png)$', re.IGNORECASE)

    # Collect files
    allowed_ext = {".jpg", ".jpeg", ".png"}
    files = [p for p in image_root_path.rglob('*') if p.is_file() and p.suffix.lower() in allowed_ext]

    stats = {
        "total_files": len(files),
        "parsed": 0,
        "moved": 0,
        "copied": 0,
        "no_match_polygon": 0,
        "invalid_name": 0,
        "errors": 0,
    }

    # Lazy import for point ops depending on loader used
    try:
        from shapely.geometry import Point  # type: ignore
    except Exception:
        Point = None  # type: ignore

    # Cache: (lat, lon) -> county
    cache: dict[tuple[float, float], Optional[str]] = {}

    for fpath in files:
        fname = fpath.name
        m = pattern.match(fname)
        if not m:
            stats["invalid_name"] += 1
            if verbose:
                print(f"⚠️  Ignorerer (mangler mønster): {fpath.relative_to(image_root_path)}")
            if create_unknown_groups and not dry_run:
                try:
                    target_dir = image_root_path / _safe_name("Ugyldig navn")
                    target_dir.mkdir(exist_ok=True)
                    target = target_dir / fname
                    if move:
                        shutil.move(str(fpath), str(target))
                        stats["moved"] += 1
                    else:
                        shutil.copy2(str(fpath), str(target))
                        stats["copied"] += 1
                except Exception:
                    stats["errors"] += 1
            continue
        lat_str, lon_str = m.group(1), m.group(2)

        try:
            lat = float(lat_str); lon = float(lon_str)
        except Exception:
            stats["invalid_name"] += 1
            continue

        stats["parsed"] += 1

        key = (lat, lon)
        county = cache.get(key)
        if county is None and key not in cache:
            # Determine county via intersects
            if Point is None:
                print("⚠️ shapely mangler – kan ikke gjøre punkt-i-polygon.")
                return stats
            pt = Point(lon, lat)
            found = None
            for geom, nm in polygons:
                try:
                    if geom.intersects(pt):
                        found = nm
                        break
                except Exception:
                    continue
            cache[key] = found
            county = found

        if county is None:
            stats["no_match_polygon"] += 1
            if not create_unknown_groups:
                continue
            county_folder = _safe_name("Uten fylke")
        else:
            county_folder = _safe_name(county)

        dest_dir = image_root_path / county_folder
        target_path = dest_dir / fname
        if dry_run:
            if verbose:
                print(f"→ Ville flyttet: {fname} -> {county_folder}/")
            continue
        try:
            dest_dir.mkdir(exist_ok=True)
            if move:
                shutil.move(str(fpath), str(target_path))
                stats["moved"] += 1
            else:
                shutil.copy2(str(fpath), str(target_path))
                stats["copied"] += 1
        except Exception as e:
            stats["errors"] += 1
            print(f"❌ Feil ved flytting/kopiering av {fname}: {e}")

    if verbose:
        print("\n📊 Sorteringsresultat:")
        for k, v in stats.items():
            print(f"  {k}: {v}")
        if dry_run:
            print("ℹ️ dry_run=True: Ingen faktiske filer ble flyttet/kopiert.")
    return stats

def create_webcam_csv(extra_dirs: Optional[List[str] | str] = None):
    """Create CSV file with webcam metadata.

    Scans the default 'Filtered webcams' folder and optionally additional directories.
    extra_dirs can be a single path (str) or a list of paths.
    """

    script_dir = get_script_directory()
    default_root = os.path.join(script_dir, "Filtered webcams")
    roots_to_scan = [default_root]

    # Normalize extra_dirs to a list
    extra_list: List[str] = []
    if isinstance(extra_dirs, str):
        extra_list = [extra_dirs]
    elif isinstance(extra_dirs, list):
        extra_list = extra_dirs

    for d in extra_list:
        if d and os.path.isdir(d):
            roots_to_scan.append(d)

    # All temporary CSV/layer artifacts go into dedicated webcams15 folder
    temp_dir = os.path.join(script_dir, "webcams15")
    os.makedirs(temp_dir, exist_ok=True)
    output_csv = os.path.join(temp_dir, "preview15.csv")

    # Write longitude before latitude so direct CSV imports default to x/y order.
    rows = ["longitude,latitude,filename,image_path"]
    allowed_ext = {".jpg", ".jpeg", ".png"}
    # Track seen coordinate pairs per source root to avoid duplicates within the same source only
    seen_coords: dict[tuple[float, float], set[str]] = {}

    for image_root in roots_to_scan:
        if not os.path.isdir(image_root):
            print(f"⚠️ Image root folder not found: {image_root}")
            continue

        for root, _dirs, files in os.walk(image_root):
            for fname in files:
                ext = os.path.splitext(fname)[1].lower()
                if ext not in allowed_ext:
                    continue
                try:
                    name_no_ext = os.path.splitext(fname)[0]
                    # Strict pattern: require " - " separator after coordinates
                    if " - " not in name_no_ext:
                        raise ValueError("missing ' - ' separator")
                    coord_part, _time_part = name_no_ext.split(" - ", 1)
                    if "_" not in coord_part:
                        raise ValueError("missing '_' in coordinate part")
                    lat_str, lon_str = coord_part.split("_", 1)
                    lat = float(lat_str)
                    lon = float(lon_str)
                    key = (round(lat, 5), round(lon, 5))
                    source_tag = os.path.abspath(image_root)
                    coord_sources = seen_coords.setdefault(key, set())
                    if source_tag in coord_sources:
                        # Duplicate coordinate pair already recorded for this source root
                        continue
                    coord_sources.add(source_tag)
                    full_image_path = os.path.join(root, fname).replace("\\", "/")
                    rows.append(f"{lon},{lat},{fname},{full_image_path}")
                except Exception as e:
                    print(f"⚠️ Skipping: {fname} — Error: {e}")

    # Write CSV
    try:
        with open(output_csv, "w", encoding="utf-8") as f:
            f.write("\n".join(rows))
        print(f"✅ CSV created: {output_csv}")
        print(f"   Records: {len(rows) - 1}")
    except Exception as e:
        print(f"❌ Failed to write CSV '{output_csv}': {e}")
        return None

    return output_csv

def find_numbered_suffix_images(root_dir: str, *, suffixes: Optional[List[int]] = None,
                                extensions: tuple[str, ...] = ('.jpg', '.jpeg', '.png')) -> dict:
    """Scan `root_dir` recursively for image files ending with _<n> where n is in suffixes (default 1-7).

    Returns a dict with:
      total: total matching files
      by_suffix: {suffix: [paths]}
      examples: up to first 10 example paths
    """
    import re
    from pathlib import Path
    if suffixes is None:
        suffixes = list(range(1, 8))  # 1..7
    suffix_set = set(str(s) for s in suffixes)
    pattern = re.compile(rf"^(.*)_({'|'.join(suffix_set)})\.(jpg|jpeg|png)$", re.IGNORECASE)

    root_path = Path(root_dir)
    report: dict[str, object] = {"total": 0, "by_suffix": {s: [] for s in suffix_set}, "examples": []}
    if not root_path.exists():
        return report
    for f in root_path.rglob('*'):
        if not f.is_file():
            continue
        if f.suffix.lower() not in extensions:
            continue
        m = pattern.match(f.name)
        if not m:
            continue
        suf = m.group(2)
        report["total"] += 1
        report["by_suffix"][suf].append(str(f))  # type: ignore
        if len(report["examples"]) < 10:
            report["examples"].append(str(f))  # type: ignore
    return report

def create_permanent_layer_from_csv(csv_path, layer_name="webcams", target_crs=None):
    """Create a permanent GeoPackage layer from CSV data."""
    try:
        from qgis.core import (
            QgsVectorLayer, QgsField, QgsFeature, QgsPointXY, QgsGeometry,
            QgsVectorFileWriter, QgsCoordinateReferenceSystem,
            QgsCoordinateTransform, QgsProject
        )
        from PyQt5.QtCore import QVariant
        import csv, re

        output_dir = os.path.dirname(csv_path)
        file_slug = re.sub(r"[^0-9A-Za-z_\-]+", "_", layer_name.replace(" ", "_")) or "layer"
        gpkg_path = os.path.join(output_dir, f"{file_slug}.gpkg")

        source_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        if isinstance(target_crs, QgsCoordinateReferenceSystem):
            layer_crs = target_crs
            target_crs_label = layer_crs.authid() or layer_crs.description() or "custom CRS"
        elif target_crs:
            layer_crs = QgsCoordinateReferenceSystem(target_crs)
            target_crs_label = str(target_crs)
        else:
            layer_crs = source_crs
            target_crs_label = source_crs.authid()
        if not layer_crs.isValid():
            print(f"⚠️ Invalid target CRS '{target_crs_label}', falling back to EPSG:4326")
            layer_crs = source_crs

        temp_layer = QgsVectorLayer("Point", layer_name, "memory")
        if not temp_layer.isValid():
            print("❌ Failed to create temporary memory layer")
            return None
        temp_layer.setCrs(layer_crs)

        transformer = None
        if layer_crs != source_crs:
            transformer = QgsCoordinateTransform(source_crs, layer_crs, QgsProject.instance())

        provider = temp_layer.dataProvider()
        provider.addAttributes([
            QgsField("latitude", QVariant.Double),
            QgsField("longitude", QVariant.Double),
            QgsField("filename", QVariant.String),
            QgsField("image_path", QVariant.String)
        ])
        temp_layer.updateFields()

        feats = []
        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                try:
                    lat = float(row['latitude']); lon = float(row['longitude'])
                except (ValueError, KeyError):
                    continue
                point = QgsPointXY(lon, lat)
                if transformer is not None:
                    point = transformer.transform(point)
                f = QgsFeature()
                f.setGeometry(QgsGeometry.fromPointXY(point))
                f.setAttributes([lat, lon, row.get('filename', ''), row.get('image_path', '')])
                feats.append(f)
        provider.addFeatures(feats)
        temp_layer.updateExtents()
        feat_count = len(feats)
        if feat_count == 0:
            print("⚠️ No features in CSV; skipping layer creation")
            return None
        print(f"📄 CSV '{os.path.basename(csv_path)}' -> {feat_count} feature(s)")

        # Decide overwrite action
        exists = os.path.exists(gpkg_path)
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.fileEncoding = "UTF-8"
        options.layerName = layer_name
        if exists:
            options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
        else:
            options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile

        result = QgsVectorFileWriter.writeAsVectorFormatV3(
            temp_layer,
            gpkg_path,
            temp_layer.transformContext(),
            options
        )

        if isinstance(result, tuple) and len(result) >= 2:
            err_code, err_msg = result[0], result[1]
            if err_code != QgsVectorFileWriter.NoError:
                print(f"❌ Writer error {err_code}: {err_msg}")
                print("   ↪️ Falling back to memory layer (not persistent).")
                return temp_layer

        if not os.path.exists(gpkg_path):
            print(f"❌ Expected GPKG not found: {gpkg_path}; using memory layer.")
            return temp_layer

        permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        if not permanent_layer.isValid():
            fallback_name = os.path.splitext(os.path.basename(gpkg_path))[0]
            permanent_layer = QgsVectorLayer(gpkg_path, fallback_name, "ogr")
        if not permanent_layer.isValid():
            print("❌ Could not load GPKG layer even after fallback; using memory layer.")
            return temp_layer

        if permanent_layer.crs() != layer_crs:
            permanent_layer.setCrs(layer_crs)

        print(f"✅ Persistent layer created: {permanent_layer.name()} (features: {permanent_layer.featureCount()})")
        return permanent_layer
    except Exception as e:
        print(f"❌ Error creating permanent layer: {e}")
        import traceback; traceback.print_exc()
        return None

def resolve_project_layer_crs(project):
    """Return a usable target CRS for generated webcam layers.

    Prefer the project CRS when it is valid. If the project file has no valid CRS,
    fall back to the most common valid CRS among the existing non-webcam layers and
    apply that back to the project before saving.
    """
    from qgis.core import QgsCoordinateReferenceSystem

    project_crs = project.crs()
    if project_crs.isValid():
        return project_crs

    crs_counts: dict[str, int] = {}
    for layer in project.mapLayers().values():
        layer_name = layer.name() or ""
        if layer_name.startswith("webcams for "):
            continue
        layer_crs = layer.crs()
        authid = layer_crs.authid()
        if not layer_crs.isValid() or not authid:
            continue
        crs_counts[authid] = crs_counts.get(authid, 0) + 1

    if not crs_counts:
        return None

    fallback_authid = max(crs_counts.items(), key=lambda item: item[1])[0]
    fallback_crs = QgsCoordinateReferenceSystem(fallback_authid)
    if not fallback_crs.isValid():
        return None

    project.setCrs(fallback_crs)
    print(f"🧭 Project CRS was invalid; using dominant layer CRS instead: {fallback_authid}")
    return fallback_crs

def setup_raster_marker_symbology(layer, image_dir: str | None = None):
    """Configure raster marker symbology with a data-defined image path per county.

    Args:
        layer: QgsVectorLayer to configure
        image_dir: Directory containing images for this layer. If None, fallback legacy path is used.

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        from qgis.core import (
            QgsMarkerSymbol, QgsRasterMarkerSymbolLayer, QgsProperty,
            QgsSingleSymbolRenderer, QgsUnitTypes
        )
        
        print(f"🎨 Setting up raster marker symbology...")
        
        # Create a raster marker symbol layer
        raster_marker = QgsRasterMarkerSymbolLayer()
        
        # Set basic properties
        raster_marker.setSize(5000)  # Size in map units
        raster_marker.setSizeUnit(QgsUnitTypes.RenderMapUnits)
        raster_marker.setOpacity(1.0)
        raster_marker.setAngle(0.0)
        
        # No static path - will be handled by data-defined properties
        raster_marker.setPath("")
        
        print(f"   📝 Configuring data-defined properties...")
        
        # Get the data-defined properties collection
        dd_properties = raster_marker.dataDefinedProperties()
        
        # We now use the 'image_path' attribute directly for the raster path.
        required_properties = {
            2: {  # ANGLE property repurposed for dynamic image path
                'name': 'ANGLE',
                'expression': '"image_path"',
                'description': 'Dynamic image path from attribute image_path'
            },
            9: {  # SIZE_SCALE property for scale based sizing
                'name': 'SIZE_SCALE',
                'expression': 'clamp(100000 / @scale, 100, 800)',
                'description': 'Scale-dependent sizing'
            }
        }

        # Apply each required property
        for prop_key, prop_config in required_properties.items():
            try:
                property_obj = QgsProperty.fromExpression(prop_config['expression'])
                dd_properties.setProperty(prop_key, property_obj)
                print(f"      ✅ Added {prop_config['name']} (Key: {prop_key})")
                print(f"         Expression: '{prop_config['expression']}'")
            except Exception as prop_error:
                print(f"      ❌ Failed to add {prop_config['name']}: {prop_error}")
                return False
        
        # Apply the data-defined properties back to the symbol layer
        raster_marker.setDataDefinedProperties(dd_properties)
        
        # Create a marker symbol and add our raster marker layer
        marker_symbol = QgsMarkerSymbol()
        marker_symbol.deleteSymbolLayer(0)  # Remove default simple marker
        marker_symbol.appendSymbolLayer(raster_marker)
        
        # Create a single symbol renderer
        renderer = QgsSingleSymbolRenderer(marker_symbol)
        
        # Apply the renderer to the layer
        layer.setRenderer(renderer)
        
        # Trigger layer repaint and refresh
        layer.triggerRepaint()
        layer.reload()
        
        # Also refresh the map canvas if available
        try:
            from qgis.utils import iface
            if iface:
                iface.mapCanvas().refresh()
                iface.layerTreeView().refreshLayerSymbology(layer.id())
        except:
            pass  # iface not available in standalone mode
        
        print(f"   ✅ Raster marker symbology configured successfully")
        print(f"      - Symbol type: Raster Image Marker")
        print(f"      - Dynamic image path: ANGLE property")
        print(f"      - Scale-dependent sizing: SIZE_SCALE property")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to setup raster marker symbology: {e}")
        import traceback
        traceback.print_exc()
        return False

def debug_layer_setup(layer):
    """Debug function to verify layer setup and image paths"""
    try:
        print(f"\n🔍 Debug: Layer Setup Verification")
        print(f"   Layer name: {layer.name()}")
        print(f"   Layer valid: {layer.isValid()}")
        print(f"   Feature count: {layer.featureCount()}")
        
        # Check first few features
        features = list(layer.getFeatures())[:3]
        for i, feature in enumerate(features):
            attrs = feature.attributes()
            print(f"   Feature {i+1}: {attrs}")
            if len(attrs) >= 4:
                image_path = attrs[3]  # image_path field
                if os.path.exists(image_path):
                    print(f"     ✅ Image exists: {image_path}")
                else:
                    print(f"     ❌ Image missing: {image_path}")
        
        # Check renderer
        renderer = layer.renderer()
        if renderer:
            print(f"   Renderer type: {type(renderer).__name__}")
            symbol = renderer.symbol()
            if symbol:
                print(f"   Symbol layers: {symbol.symbolLayerCount()}")
                for i in range(symbol.symbolLayerCount()):
                    layer_obj = symbol.symbolLayer(i)
                    print(f"     Layer {i}: {type(layer_obj).__name__}")
                    if hasattr(layer_obj, 'dataDefinedProperties'):
                        dd_props = layer_obj.dataDefinedProperties()
                        print(f"     Data-defined properties: {dd_props.propertyKeys()}")
        
    except Exception as e:
        print(f"❌ Debug error: {e}")
        
def main(): 
    print("🚀 Windy Webcam Check")

    # ------------------------------------------------------------------
    # Early cleanup: remove old 'webcams15' folder if it exists so no stale
    # images linger between runs (user request). Keep behavior for existing
    # 'Filtered webcams' cleanup later. This runs before any downloads.
    # ------------------------------------------------------------------
    try:
        import shutil
        # 1) Clean temporary artifacts folder
        webcams15_dir = os.path.join(os.path.dirname(__file__), 'webcams15') if '__file__' in globals() else 'webcams15'
        if os.path.exists(webcams15_dir):
            shutil.rmtree(webcams15_dir)
            print(f"🧹 Fjernet gammel katalog: {webcams15_dir}")

        # 2) Clean external Vegvesen + Kamerakartet images folder so we always fetch fresh images
        if '__file__' in globals():
            _project_root_early = os.path.dirname(os.path.dirname(__file__))
        else:
            _project_root_early = os.getcwd()
        vegvesen_dir_early = os.path.join(_project_root_early, 'kamerakartet', 'vegvesen_images')
        if os.path.exists(vegvesen_dir_early):
            shutil.rmtree(vegvesen_dir_early)
            print(f"🧹 Fjernet gammel katalog: {vegvesen_dir_early}")
        vegvesen_2_dir_early = os.path.join(_project_root_early, 'kamerakartet', 'nedbørsbilder_datex')
        if os.path.exists(vegvesen_2_dir_early):
            shutil.rmtree(vegvesen_2_dir_early)
            print(f"🧹 Fjernet gammel katalog: {vegvesen_2_dir_early}")
        kamerakartet_dir_early = os.path.join(_project_root_early, 'kamerakartet', 'kamerakartet_images')
        if os.path.exists(kamerakartet_dir_early):
            shutil.rmtree(kamerakartet_dir_early)
            print(f"🧹 Fjernet gammel katalog: {kamerakartet_dir_early}")
        jpg_dir_early = os.path.join(_project_root_early, 'kamerakartet', 'jpg_images')
        if os.path.exists(jpg_dir_early):
            shutil.rmtree(jpg_dir_early)
            print(f"🧹 Fjernet gammel katalog: {jpg_dir_early}")
    except Exception as e:
        print(f"⚠️ Klarte ikke å rydde tidlige kataloger: {e}")
        
    webcam_data = get_all_webcams_data()
    if not webcam_data or not webcam_data.get('webcams'):
        print("❌ No webcam data retrieved")
        return
    recent_webcams = filtered_cams(webcam_data, 15)
    print(f"\n🕒 Webcams updated within last 15 minutes: {len(recent_webcams)}")
    
    # Ensure fylker geojson exists (download if missing)
    # Resolve fylker.geojson in the project root Data directory (one level above Qgis)
    if '__file__' in globals():
        _project_root = os.path.dirname(os.path.dirname(__file__))  # geosint/
        fylker_path = os.path.join(_project_root, 'Data', 'fylker.geojson')
    else:
        fylker_path = os.path.join('Data', 'fylker.geojson')
    if not os.path.exists(fylker_path):
        fylker_result = fylkesgrenser(fylker_path)
        if not fylker_result:
            print("⚠️ Kunne ikke hente fylkesgrenser – skriver uten gruppering.")
            for cam in recent_webcams:
                raw_ts = cam.get('lastUpdatedOn')
                formatted_ts = format_last_updated(raw_ts, 2) if raw_ts else 'Unknown'
                print(f"  • {cam.get('title', 'Unknown')} (ID: {cam.get('webcamId')}) LastUpdated: {formatted_ts}")
            return

    # Try spatial grouping with geopandas
    groups: dict[str, list[Dict]] = defaultdict(list)
    used_spatial = False
    try:
        import geopandas as gpd  # type: ignore
        from shapely.geometry import Point  # type: ignore
        gdf = gpd.read_file(fylker_path)
        # Normalize fylkesnavn field
        name_field = None
        for cand in ["fylkesnavn", "Fylkesnavn", "navn", "NAME"]:
            if cand in gdf.columns:
                name_field = cand
                break
        if name_field is None:
            raise ValueError("Fant ikke navn-felt i fylker GeoJSON.")
        # Build spatial index automatically via GeoPandas
        for cam in recent_webcams:
            loc = cam.get('location') or {}
            lat = loc.get('latitude')
            lon = loc.get('longitude')
            if lat is None or lon is None:
                groups['Uten koordinater'].append(cam)
                continue
            pt = Point(lon, lat)
            # Spatial filter with bounding boxes first
            matches = gdf[gdf.geometry.intersects(pt)]
            if not matches.empty:
                fylke_name = matches.iloc[0][name_field]
                groups[str(fylke_name)].append(cam)
            else:
                groups['Uten fylke'].append(cam)
        used_spatial = True
    except Exception as e:
        print(f"⚠️ Klarte ikke å gruppere etter fylke (feil: {e}). Viser flat liste.")

    if not used_spatial:
        for cam in recent_webcams:
            groups['Alle webcams'].append(cam)

    # Sort groups alphabetically (except special groups at end)
    special_order = ["Uten koordinater", "Uten fylke", "Alle webcams"]
    sorted_group_names = sorted([g for g in groups.keys() if g not in special_order]) + [g for g in special_order if g in groups]

    for group_name in sorted_group_names:
        cams = groups[group_name]
        print(f"\n{group_name}: ({len(cams)})")
        # Sort cams inside a county by last updated (newest first)
        def cam_time(c):
            ts = parse_timestamp(c.get('lastUpdatedOn'))
            return ts or datetime.min
        cams_sorted = sorted(cams, key=cam_time, reverse=True)
        for cam in cams_sorted:
            raw_ts = cam.get('lastUpdatedOn')
            formatted_ts = format_last_updated(raw_ts, 2) if raw_ts else 'Unknown'
            print(f"  • {cam.get('title', 'Unknown')} (ID: {cam.get('webcamId')}) {formatted_ts}")

    # ------------------------------------------------------------------
    # Save preview images for filtered webcams grouped by fylke
    # ------------------------------------------------------------------
    def safe_filename(text: str) -> str:
        import re
        # Keep letters, numbers, selected Scandinavian chars, space, dash, underscore
        cleaned = re.sub(r"[^0-9A-Za-zæøåÆØÅ _\-]", "", text)
        cleaned = cleaned.strip().replace(" ", "_")
        return cleaned or "unnamed"

    base_folder = os.path.join(os.path.dirname(__file__), "Filtered webcams") if '__file__' in globals() else "Filtered webcams"
    # Clean out any previous images to ensure only fresh set exists
    try:
        if os.path.exists(base_folder):
            import shutil
            shutil.rmtree(base_folder)
            print(f"🧹 Slettet tidligere bildekatalog: {base_folder}")
    except Exception as cleanup_err:
        print(f"⚠️ Klarte ikke å slette gammel katalog '{base_folder}': {cleanup_err}")
    os.makedirs(base_folder, exist_ok=True)

    download_count = 0
    skip_count = 0
    error_count = 0

    # Also persist fallback groups like "Alle webcams" when county grouping is unavailable,
    # otherwise Windy downloads are silently skipped when spatial grouping fails.
    for group_name in sorted_group_names:
        county_folder_name = safe_filename(group_name)
        county_folder = os.path.join(base_folder, county_folder_name)
        os.makedirs(county_folder, exist_ok=True)
        for cam in groups[group_name]:
            img_url = get_current_webcam_image_url(cam)
            if not img_url:
                skip_count += 1
                continue
            # Determine extension
            ext = os.path.splitext(img_url.split('?')[0])[1].lower()
            if ext not in {'.jpg', '.jpeg', '.png'}:
                ext = '.jpg'
            # Build filename: "<lat>_<lon> - HHMM.ext" (lat/lon to 5 decimals). If collision, append _<webcamId>
            loc = cam.get('location') or {}
            lat = loc.get('latitude')
            lon = loc.get('longitude')
            if lat is None or lon is None:
                skip_count += 1
                continue
            try:
                lat_str = f"{float(lat):.5f}"
                lon_str = f"{float(lon):.5f}"
            except Exception:
                lat_str = str(lat)
                lon_str = str(lon)
            # Time part HHMM (local +1h)
            dt = parse_timestamp(cam.get('lastUpdatedOn') or '')
            if dt:
                dt_local = dt + timedelta(hours=1)
                time_part = dt_local.strftime('%H%M')
            else:
                time_part = '0000'
            filename = f"{lat_str}_{lon_str} - {time_part}{ext}"
            if os.path.exists(os.path.join(county_folder, filename)):
                filename = f"{lat_str}_{lon_str} - {time_part}_{cam.get('webcamId')}{ext}"
            filepath = os.path.join(county_folder, filename)
            try:
                resp = session.get(img_url, timeout=20)
                resp.raise_for_status()
                with open(filepath, 'wb') as f:
                    f.write(resp.content)
                download_count += 1
            except Exception as e:
                error_count += 1
                # Minimal logging to avoid huge console spam
                print(f"⚠️  Kunne ikke laste ned bilde for {cam.get('webcamId')} ({group_name}): {e}")

    print(f"\n🖼️ Lagret bilder: {download_count} | Hoppet over (ingen URL): {skip_count} | Feil: {error_count} i '{base_folder}'")

    # (Optional) ensure fylker file exists for later reuse
    if os.path.exists(fylker_path):
        print(f"\n🗺️ Fylkesgrenser brukt: {fylker_path}")
    print("\n✅ Done.")

    # ------------------------------------------------------------------
    # Optional: Download Vegvesen images and sort an external folder by county
    # before rebuilding the CSV, so external images are included as well.
    # ------------------------------------------------------------------
    external_sorted_dirs: List[str] = []
    try:
        # Kick off Vegvesen download (synchronous wrapper of async function)
        print("\n📥 Laster ned Vegvesen-bilder...")
        try:
            # asyncio.run(vegvesen_images()) ### DEPRECATED ###
            # Need to update data before downloading: takes 2 seconds
            update_data()
            # Best approach - directly from DATEX API @ vegvesen.no
            download_datex_images()
            print("✅ Vegvesen-bilder ferdig/oppdatert.")
        except Exception as e:
            print(f"⚠️ Vegvesen-nedlasting feilet: {e}")

        print("\n📥 Laster ned Vegvesen-bilder med bekreftet nedbør...")
        try:
            # Best approach - directly from DATEX API @ vegvesen.no. percipitation version
            percipitation()
            print("✅ Vegvesen-bilder med bekreftet nedbør ferdig/oppdatert.")
        except Exception as e:
            print(f"⚠️ Vegvesen-nedlasting med bekreftet nedbør feilet: {e}")

        # Collect Kamerakartet links and download images if available
        print("\n📥 Laster ned kamerakartet-bilder...")
        try:
            links = collect_kamerakartet_links()
            print(f"Collected {len(links)} kamerakartet links.")
            if links:
                kamerakartet_images(links)
        except Exception as e:
            print(f"⚠️ Kamerakartet innhenting/lasting feilet: {e}")
        print("\n📥 Laster ned diverse jpg-bilder...")
        try:
            jpg_images()
        except Exception as e:
            print(f"⚠️ Diverse jpg-nedlasting feilet: {e}")
        # If you have folders with correctly named images that are not sorted,
        # sort them into county folders here. Adjust the paths as needed.
        project_root = os.path.dirname(os.path.dirname(__file__)) if '__file__' in globals() else os.getcwd()
        vegvesen_unsorted = os.path.join(project_root, 'kamerakartet', 'vegvesen_images')
        if os.path.isdir(vegvesen_unsorted):
            print(f"\n🧭 Sorterer Vegvesen-bilder til fylker i: {vegvesen_unsorted}")
            sort_stats = sort_existing_images_into_counties(
                image_root=vegvesen_unsorted,
                fylker_path=fylker_path,
                move=True,
                create_unknown_groups=True,
                dry_run=False,
                verbose=True,
            )
            external_sorted_dirs.append(vegvesen_unsorted)
        else:
            print(f"ℹ️ Vegvesen bildekatalog finnes ikke: {vegvesen_unsorted} (hopper over sortering)")

        vegvesen_2_unsorted = os.path.join(project_root, 'kamerakartet', 'nedbørsbilder_datex')
        if os.path.isdir(vegvesen_2_unsorted):
            print(f"\n🧭 Sorterer Vegvesen-bilder med bekreftet nedbør til fylker i: {vegvesen_2_unsorted}")
            sort_stats = sort_existing_images_into_counties(
                image_root=vegvesen_2_unsorted,
                fylker_path=fylker_path,
                move=True,
                create_unknown_groups=True,
                dry_run=False,
                verbose=True,
            )
            external_sorted_dirs.append(vegvesen_2_unsorted)
        else:
            print(f"ℹ️ Vegvesen_2 bildekatalog finnes ikke: {vegvesen_2_unsorted} (hopper over sortering)")

        kamerakartet_unsorted = os.path.join(project_root, 'kamerakartet')
        # Only sort the dedicated images subfolder if it exists
        kamerakartet_images_dir = os.path.join(kamerakartet_unsorted, 'kamerakartet_images')
        if os.path.isdir(kamerakartet_images_dir):
            print(f"\n🧭 Sorterer Kamerakartet-bilder til fylker i: {kamerakartet_images_dir}")
            sort_stats = sort_existing_images_into_counties(
                image_root=kamerakartet_images_dir,
                fylker_path=fylker_path,
                move=True,
                create_unknown_groups=True,
                dry_run=False,
                verbose=True,
            )
            external_sorted_dirs.append(kamerakartet_images_dir)
        else:
            print(f"ℹ️ Kamerakartet bildekatalog finnes ikke: {kamerakartet_images_dir} (hopper over sortering)")

        # JPG images (diverse direct links) – now treated like vegvesen/kamerakartet
        jpg_unsorted = os.path.join(project_root, 'kamerakartet', 'jpg_images')
        if os.path.isdir(jpg_unsorted):
            print(f"\n🧭 Sorterer JPG-bilder til fylker i: {jpg_unsorted}")
            try:
                sort_stats = sort_existing_images_into_counties(
                    image_root=jpg_unsorted,
                    fylker_path=fylker_path,
                    move=True,
                    create_unknown_groups=True,
                    dry_run=False,
                    verbose=True,
                )
                external_sorted_dirs.append(jpg_unsorted)
            except Exception as e:
                print(f"⚠️ Sortering av JPG-bilder feilet: {e}")
        else:
            print(f"ℹ️ JPG bildekatalog finnes ikke: {jpg_unsorted} (hopper over sortering)")

        # Also include the kamerakartet root directory for CSV scanning (recursive)
        if os.path.isdir(kamerakartet_unsorted):
            external_sorted_dirs.append(kamerakartet_unsorted)
    except Exception as e:
        print(f"⚠️ Ekstra trinn (Vegvesen/sortering) feilet: {e}")

    # Step 4: QGIS Integration (dynamic subgroups & per-county layers)
    print("\n🗺️ Step 4: QGIS Integration (per county)...")
    # # ------------------------------------------------------------------
    # # New: Scan kamerakartet_images for numbered suffix variants (_1.._7)
    # # ------------------------------------------------------------------
    # try:
    #     project_root_for_scan = os.path.dirname(os.path.dirname(__file__)) if '__file__' in globals() else os.getcwd()
    #     kk_scan_dir = os.path.join(project_root_for_scan, 'kamerakartet', 'kamerakartet_images')
    #     if os.path.isdir(kk_scan_dir):
    #         scan_report = find_numbered_suffix_images(kk_scan_dir)
    #         if scan_report.get('total'):
    #             print(f"\n🔎 Funn: {scan_report['total']} bilder med suffix (_1.._7) i {kk_scan_dir}")
    #             by_suffix = scan_report.get('by_suffix', {})
    #             for suf, lst in sorted(by_suffix.items(), key=lambda x: int(x[0])):
    #                 if lst:
    #                     print(f"  • _{suf}: {len(lst)} filer")
    #             if scan_report.get('examples'):
    #                 print("  Eksempler:")
    #                 for ex in scan_report['examples']:
    #                     print(f"    - {ex}")
    #         else:
    #             print(f"🔎 Ingen filer med suffix (_1.._7) funnet i {kk_scan_dir}")
    #     else:
    #         print(f"🔎 Hopper over suffix-scan – katalog finnes ikke: {kk_scan_dir}")
    # except Exception as e:
    #     print(f"⚠️ Klarte ikke å skanne etter suffix-bilder: {e}")

    # print("\n📄 Rebuilding master CSV from freshly downloaded images ...")
    # Include any external_sorted_dirs if present so those images are included too
    csv_path = create_webcam_csv(external_sorted_dirs if external_sorted_dirs else None)
    # csv_path = create_webcam_csv(r"C:\Users\KennethOpheimshaug\Dev\geosint\kamerakartet\vegvesen_images") 
    if not csv_path:
        print("❌ Failed to create CSV after downloads – aborting QGIS integration")
        return
    qgs = None

    try:
        qgs = initialize_qgis_application()
        if not qgs:
            print("❌ Cannot proceed without QGIS environment")
            return

        # Configuration
        project_path = r"C:\Users\Kenne\Dev\oggeosint\geosint.qgz"
        main_group_name = "Webcams last 15"

        # Load project
        project = load_project(project_path)
        if not project:
            print("❌ Cannot proceed without valid project")
            return

        project_crs = resolve_project_layer_crs(project)
        if project_crs:
            project_crs_label = project_crs.authid() or project_crs.description() or "custom CRS"
            print(f"🧭 Using project CRS for webcam layers: {project_crs_label}")
        else:
            print("⚠️ Project CRS is invalid; webcam layers will stay in EPSG:4326")

        try:
            from qgis.core import QgsLayerTreeGroup

            root = project.layerTreeRoot()
            prod_group = None
            for child in root.children():
                if isinstance(child, QgsLayerTreeGroup) and child.name() == "Prod":
                    prod_group = child
                    break
            if prod_group is None:
                prod_group = root.addGroup("Prod")
                print("ℹ️ Created missing 'Prod' group at root level")

            def get_or_create_subgroup(parent_group, name: str):
                for child in parent_group.children():
                    if isinstance(child, QgsLayerTreeGroup) and child.name() == name:
                        return child
                return parent_group.addGroup(name)

            main_group = get_or_create_subgroup(prod_group, main_group_name)
            print(f"🗂️ Using group path: Prod/{main_group_name}")
        except Exception as group_err:
            print(f"❌ Cannot set up group hierarchy Prod/{main_group_name}: {group_err}")
            return

        import csv as _csv

        county_source_rows: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = _csv.DictReader(f)
                for row in reader:
                    img_path = (row.get('image_path') or '').replace('/', os.sep)
                    if not img_path:
                        continue
                    abs_img = os.path.abspath(img_path)
                    county = None
                    source = "unknown"
                    try:
                        if os.path.commonpath([abs_img, os.path.abspath(base_folder)]) == os.path.abspath(base_folder):
                            rel = os.path.relpath(abs_img, base_folder)
                            parts = rel.split(os.sep)
                            if len(parts) >= 2:
                                county = parts[0]
                                source = "filtered_cams"
                        # 2) Vegvesen images
                        elif 'vegvesen_unsorted' in locals() and os.path.isdir(vegvesen_unsorted) and os.path.commonpath([abs_img, os.path.abspath(vegvesen_unsorted)]) == os.path.abspath(vegvesen_unsorted):
                            rel = os.path.relpath(abs_img, vegvesen_unsorted)
                            parts = rel.split(os.sep)
                            if len(parts) >= 2:
                                county = parts[0]
                                source = "vegvesen"
                        # 2) Vegvesen percipitation images
                        elif 'vegvesen_2_unsorted' in locals() and os.path.isdir(vegvesen_2_unsorted) and os.path.commonpath([abs_img, os.path.abspath(vegvesen_2_unsorted)]) == os.path.abspath(vegvesen_2_unsorted):
                            rel = os.path.relpath(abs_img, vegvesen_2_unsorted)
                            parts = rel.split(os.sep)
                            if len(parts) >= 2:
                                county = parts[0]
                                source = "vegvesen percipitation"
                        # 3) Kamerakartet images
                        elif 'kamerakartet_images_dir' in locals() and os.path.isdir(kamerakartet_images_dir) and os.path.commonpath([abs_img, os.path.abspath(kamerakartet_images_dir)]) == os.path.abspath(kamerakartet_images_dir):
                            rel = os.path.relpath(abs_img, kamerakartet_images_dir)
                            parts = rel.split(os.sep)
                            if len(parts) >= 2:
                                county = parts[0]
                                source = "kamerakartet"
                        # 4) Diverse JPG images
                        elif 'jpg_unsorted' in locals() and os.path.isdir(jpg_unsorted) and os.path.commonpath([abs_img, os.path.abspath(jpg_unsorted)]) == os.path.abspath(jpg_unsorted):
                            rel = os.path.relpath(abs_img, jpg_unsorted)
                            parts = rel.split(os.sep)
                            if len(parts) >= 2:
                                county = parts[0]
                                source = "jpg"
                        else:
                            # Fallback: attempt any external sorted dirs
                            if 'external_sorted_dirs' in locals() and external_sorted_dirs:
                                for ext_dir in external_sorted_dirs:
                                    if not os.path.isdir(ext_dir):
                                        continue
                                    try:
                                        if os.path.commonpath([abs_img, os.path.abspath(ext_dir)]) == os.path.abspath(ext_dir):
                                            rel2 = os.path.relpath(abs_img, ext_dir)
                                            parts2 = rel2.split(os.sep)
                                            if len(parts2) >= 2:
                                                county = parts2[0]
                                                break
                                    except Exception:
                                        continue
                    except Exception:
                        pass
                    if county:
                        county_source_rows[county][source].append(row)
        except Exception as e:
            print(f"❌ Could not read master CSV for county layers: {e}")
            return

        if not county_source_rows:
            print("⚠️ Ingen fylkesmapper funnet for lagopprettelse.")
            return

        webcams15_dir = os.path.dirname(csv_path)
        webcams15_root = os.path.abspath(webcams15_dir)

        for layer in list(project.mapLayers().values()):
            src = getattr(layer, 'source', lambda: '')() or ''
            normalized_src = src.replace('/', os.sep)
            if webcams15_root in os.path.abspath(normalized_src):
                print(f"🗑️ Removing old layer: {layer.name()}")
                project.removeMapLayer(layer.id())

        for child in list(main_group.children()):
            main_group.removeChildNode(child)

        # # Also remove any obsolete source subgroups (filtered_cams, kamerakartet, vegvesen, jpg, unknown)
        # try:
        #     obsolete_names = {"filtered_cams", "kamerakartet", "vegvesen", "jpg", "unknown"}
        #     from qgis.core import QgsLayerTreeGroup
        #     # Traverse only within our main group to avoid touching unrelated groups
        #     def _prune_subgroups(group: QgsLayerTreeGroup):
        #         # Collect to remove after iteration
        #         to_remove = []
        #         for child in group.children():
        #             if isinstance(child, QgsLayerTreeGroup):
        #                 if child.name() in obsolete_names:
        #                     to_remove.append(child)
        #                 else:
        #                     _prune_subgroups(child)
        #         for ch in to_remove:
        #             parent = ch.parent()
        #             if parent:
        #                 parent.removeChildNode(ch)
        #                 print(f"🧹 Removed obsolete subgroup '{ch.name()}'")
        #     _prune_subgroups(main_group)
        # except Exception as cleanup_err:
        #     print(f"⚠️ Unable to prune obsolete subgroups: {cleanup_err}")

        created_layers = 0
        total_features = 0
        temp_csv_paths: list[str] = []

        # Iterate counties then sources (flatten: layers directly under county group)
        for county, source_map in sorted(county_source_rows.items()):
            if not source_map:
                continue
            county_group = get_or_create_subgroup(main_group, county)

            for source, rows_list in sorted(source_map.items()):
                if not rows_list:
                    continue
                layer_name = f"webcams for {county} ({source})"
                county_source_csv = os.path.join(os.path.dirname(csv_path), f"preview15_{county}_{source}.csv")
                temp_csv_paths.append(county_source_csv)
                try:
                    with open(county_source_csv, 'w', encoding='utf-8') as cf:
                        cf.write('latitude,longitude,filename,image_path\n')
                        for r in rows_list:
                            cf.write(f"{r['latitude']},{r['longitude']},{r['filename']},{r['image_path']}\n")
                except Exception as e:
                    print(f"⚠️ Skipping county/source {county}/{source} (could not write CSV: {e})")
                    continue

                layer = create_permanent_layer_from_csv(county_source_csv, layer_name)
                if not layer:
                    print(f"⚠️ Skipping county/source {county}/{source} (layer creation failed)")
                    continue

                project.addMapLayer(layer, False)
                county_group.addLayer(layer)
                created_layers += 1
                total_features += layer.featureCount()
                print(f"✅ Added layer '{layer_name}' with {layer.featureCount()} features to county group '{county}'")

                # Apply symbology with correct image directory per source
                if source == 'filtered_cams':
                    county_image_dir = os.path.join(base_folder, county)
                elif source == 'vegvesen' and 'vegvesen_unsorted' in locals():
                    county_image_dir = os.path.join(vegvesen_unsorted, county)
                elif source == 'vegvesen percipitation' and 'vegvesen_2_unsorted' in locals():
                    county_image_dir = os.path.join(vegvesen_2_unsorted, county)
                elif source == 'kamerakartet' and 'kamerakartet_images_dir' in locals():
                    county_image_dir = os.path.join(kamerakartet_images_dir, county)
                elif source == 'jpg' and 'jpg_unsorted' in locals():
                    county_image_dir = os.path.join(jpg_unsorted, county)
                else:
                    county_image_dir = os.path.join(base_folder, county)
                setup_raster_marker_symbology(layer, county_image_dir)

        # Save project if at least one layer created
        if created_layers:
            project.write()
            print(f"\n✅ Project saved with {created_layers} county layer(s). Total features: {total_features}")
        else:
            print("⚠️ No layers created; project not saved.")

        print("\n" + "=" * 60)
        print("🎉 Per-county integration completed!")
        print(f"📍 Main Group: {main_group_name}")
        print(f"🗂️ County groups: {len(county_source_rows)}")
        print(f"📊 Layers added (flattened): {created_layers}")

    except Exception as e:
        print(f"\n❌ Unexpected error during per-county integration: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if qgs:
            try:
                qgs.exitQgis()
                print("✅ QGIS resources cleaned up")
            except Exception as e:
                print(f"⚠️ Error during QGIS cleanup: {e}")

if __name__ == "__main__":
    main()
