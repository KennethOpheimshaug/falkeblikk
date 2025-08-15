r"""
Complete Windy Webcam to QGIS Integration Workflow

This script:
1. Downloads webcam images from Windy API
2. Creates CSV with coordinates and image paths
3. Integrates with QGIS project to create group and layer

Must be run with QGIS Python environment for QGIS integration.

Usage: C:\OSGeo4W\bin\python-qgis-ltr.bat webcams_last15.py
"""

import os
import sys
import requests
import json
from datetime import datetime, timedelta
import threading
from typing import List, Dict, Tuple, Optional  # Tuple only needed in commented section
from dotenv import load_dotenv
from collections import defaultdict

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

# Thread-safe print lock
# print_lock = threading.Lock()

# def thread_safe_print(message):
#     """Thread-safe printing for concurrent operations"""
#     with print_lock:
#         print(message)

# def parse_timestamp(timestamp_str):
#     """Parse timestamp strings consistently"""
#     if not timestamp_str:
#         return None
#     try:
#         return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00')).replace(tzinfo=None)
#     except ValueError:
#         return None

# def format_last_updated(timestamp_str: str, hour_offset: int = 2) -> str:
#     """Format ISO timestamp to 'Day Mon - HHMM' adding hour_offset hours.

#     Args:
#         timestamp_str: ISO 8601 string (e.g., '2025-08-15T07:00:34.000Z')
#         hour_offset: Hours to add to UTC (default 2)

#     Returns:
#         Formatted string or 'Unknown'
#     """
#     dt = parse_timestamp(timestamp_str)
#     if not dt:
#         return 'Unknown'
#     dt_local = dt + timedelta(hours=hour_offset)
#     return dt_local.strftime('%d %b - %H%M')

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

# def calculate_time_since_update(timestamp_str):
#     """Calculate time since last update and minutes for filename"""
#     if not timestamp_str or timestamp_str == 'N/A':
#         return 'N/A', 0
    
#     last_updated = parse_timestamp(timestamp_str)
#     if not last_updated:
#         return 'N/A', 0
    
#     now = datetime.utcnow()
#     time_diff = (now - last_updated).total_seconds()
#     minutes = int(time_diff // 60)
#     seconds = int(time_diff % 60)
#     time_str = f"updated {minutes} minutes and {seconds} seconds ago"
    
#     return time_str, minutes

# def filter_valid_webcams(webcam_data: Dict) -> List[Dict]:
#     """Pre-filter webcam data to only include webcams with valid preview and location data"""
#     if not webcam_data or 'webcams' not in webcam_data:
#         return []
    
#     valid_webcams = []
#     for webcam in webcam_data['webcams']:
#         has_thumbnail = False
        
#         if 'images' in webcam and 'current' in webcam['images']:
#             current_images = webcam['images']['current']
            
#             if 'preview' in current_images and current_images['preview']:
#                 has_thumbnail = True
#             elif 'thumbnail' in current_images and current_images['thumbnail']:
#                 has_thumbnail = True
        
#         has_location = (
#             'location' in webcam and
#             webcam['location'].get('latitude') is not None and
#             webcam['location'].get('longitude') is not None
#         )
        
#         if has_thumbnail and has_location:
#             valid_webcams.append(webcam)
    
#     return valid_webcams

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
    now = datetime.utcnow()

    for cam in webcams_list:
        ts_str = cam.get('lastUpdatedOn') or cam.get('lastUpdated')  # fallback key
        dt = parse_timestamp(ts_str) if ts_str else None
        if not dt:
            continue  # skip if no valid timestamp
        age_minutes = (now - dt).total_seconds() / 60.0
        if 0 <= age_minutes <= max_age_minutes:
            fresh_webcams.append(cam)

    return fresh_webcams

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
        # According to capabilities, namespace prefix often 'app' or layer is advertised under 'administrative_enheter'.
        # Empirically, 'administrative_enheter:Fylke' works for this service.
        "typeNames": "administrative_enheter:Fylke",
        "srsName": crs,
        # GeoJSON sometimes requires 'outputFormat=application/json' or 'json'. We'll try application/json first.
        "outputFormat": "application/json",
    }

    # Use a fresh session to avoid Windy-specific headers
    try:
        print(f"🌐 Henter fylkesgrenser fra Geonorge WFS ({crs}) ...")
        # Service capabilities indicate only GML output is officially supported.
        # We'll request GML and, if geopandas is available, convert to GeoJSON.

        gml_params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": "app:Fylke",  # from capabilities Name element
            "srsName": crs,
            # Leave outputFormat unspecified to get default GML 3.2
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
            # If user specified .geojson keep; else write .geojson alongside
            target_geojson = output_path if output_path.lower().endswith('.geojson') else f"{output_path}.geojson"
            gdf.to_file(target_geojson, driver="GeoJSON")
            print(f"✅ Konvertert GML -> GeoJSON: {target_geojson} (features: {feature_count})")
            # Also optionally keep original GML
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
        # Fallback when __file__ is not available (e.g., when running through QGIS)
        # Use explicit path to the Qgis folder
        script_dir = r"c:\Users\KennethOpheimshaug\Dev\geosint\Qgis"
    
    print(f"🔍 Script directory detected as: {script_dir}")
    return script_dir

def create_webcam_csv():
    """Create CSV file with webcam metadata"""
    script_dir = get_script_directory()
    image_root = os.path.join(script_dir, "Filtered webcams")
    # All temporary CSV/layer artifacts go into dedicated webcams15 folder
    temp_dir = os.path.join(script_dir, "webcams15")
    os.makedirs(temp_dir, exist_ok=True)
    output_csv = os.path.join(temp_dir, "preview15.csv")

    if not os.path.isdir(image_root):
        print(f"❌ Image root folder not found: {image_root}")
        return None

    rows = ["latitude,longitude,filename,image_path"]
    allowed_ext = {".jpg", ".jpeg", ".png"}

    # Walk all county subfolders (Agder, Akershus, ...). Images can also exist directly under root.
    for root, _dirs, files in os.walk(image_root):
        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in allowed_ext:
                continue
            try:
                name_no_ext = os.path.splitext(fname)[0]
                # Expected pattern: <lat>_<lon> - HHMM[optional_suffix]
                if " - " not in name_no_ext:
                    raise ValueError("filename missing ' - ' separator")
                coord_part, _time_part = name_no_ext.split(" - ", 1)
                # coord_part: <lat>_<lon>
                if "_" not in coord_part:
                    raise ValueError("coord part missing underscore")
                lat_str, lon_str = coord_part.split("_", 1)
                lat = float(lat_str)
                lon = float(lon_str)
                full_image_path = os.path.join(root, fname).replace("\\", "/")
                rows.append(f"{lat},{lon},{fname},{full_image_path}")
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

def create_permanent_layer_from_csv(csv_path, layer_name="webcams"):
    """Create a permanent GeoPackage layer from CSV data."""
    try:
        from qgis.core import (
            QgsVectorLayer, QgsField, QgsFeature, QgsPointXY, QgsGeometry,
            QgsVectorFileWriter
        )
        from PyQt5.QtCore import QVariant
        import csv, re

        output_dir = os.path.dirname(csv_path)
        file_slug = re.sub(r"[^0-9A-Za-z_\-]+", "_", layer_name.replace(" ", "_")) or "layer"
        gpkg_path = os.path.join(output_dir, f"{file_slug}.gpkg")

        temp_layer = QgsVectorLayer("Point?crs=EPSG:4326", layer_name, "memory")
        if not temp_layer.isValid():
            print("❌ Failed to create temporary memory layer")
            return None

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
                f = QgsFeature()
                f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(lon, lat)))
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

        print(f"✅ Persistent layer created: {permanent_layer.name()} (features: {permanent_layer.featureCount()})")
        return permanent_layer
    except Exception as e:
        print(f"❌ Error creating permanent layer: {e}")
        import traceback; traceback.print_exc()
        return None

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
        webcams15_dir = os.path.join(os.path.dirname(__file__), 'webcams15') if '__file__' in globals() else 'webcams15'
        if os.path.exists(webcams15_dir):
            import shutil
            shutil.rmtree(webcams15_dir)
            print(f"🧹 Fjernet gammel katalog: {webcams15_dir}")
    except Exception as e:
        print(f"⚠️ Klarte ikke å rydde 'webcams15' katalog: {e}")
    webcam_data = get_all_webcams_data()
    if not webcam_data or not webcam_data.get('webcams'):
        print("❌ No webcam data retrieved")
        return
    recent_webcams = filtered_cams(webcam_data, 15)
    print(f"\n🕒 Webcams updated within last 15 minutes: {len(recent_webcams)}")
    
    # (CSV creation will happen AFTER downloading fresh images to avoid stale entries)

    # Ensure fylker geojson exists (download if missing)
    fylker_path = os.path.join(os.path.dirname(__file__), 'fylker.geojson') if '__file__' in globals() else 'fylker.geojson'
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

    # Only create folders for real counties (exclude special groups)
    for group_name in sorted_group_names:
        if group_name in special_order:
            continue
        county_folder_name = safe_filename(group_name)
        county_folder = os.path.join(base_folder, county_folder_name)
        os.makedirs(county_folder, exist_ok=True)
        for cam in groups[group_name]:
            images = (cam.get('images') or {}).get('current') or {}
            img_url = images.get('preview') or images.get('thumbnail')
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
            # Time part HHMM (local +2h)
            dt = parse_timestamp(cam.get('lastUpdatedOn') or '')
            if dt:
                dt_local = dt + timedelta(hours=2)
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

    # Step 4: QGIS Integration (dynamic subgroups & per-county layers)
    print("\n🗺️ Step 4: QGIS Integration (per county)...")
    print("\n📄 Rebuilding master CSV from freshly downloaded images ...")
    csv_path = create_webcam_csv()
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
        project_path = r"C:\Users\KennethOpheimshaug\Dev\geosint\geosint.qgz"
        main_group_name = "Webcams last 15"

        # Load project
        project = load_project(project_path)
        if not project:
            print("❌ Cannot proceed without valid project")
            return

        # Set up / fetch main layer group
        main_group = setup_layer_group(project, main_group_name)
        if not main_group:
            print("❌ Cannot proceed without valid main group")
            return

        from qgis.core import QgsProject, QgsLayerTreeGroup
        import csv as _csv

    # Read the master CSV rows (master CSV is now inside webcams15 directory)
        county_rows: dict[str, list[dict]] = {}
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = _csv.DictReader(f)
                for row in reader:
                    img_path = row.get('image_path') or ''
                    # Derive county name from first directory inside base_folder
                    try:
                        rel_path = os.path.relpath(img_path.replace('/', os.sep), base_folder)
                        parts = rel_path.split(os.sep)
                        if len(parts) < 2:  # Expect <County>/<file>
                            continue
                        county = parts[0]
                        county_rows.setdefault(county, []).append(row)
                    except Exception:
                        continue
        except Exception as e:
            print(f"❌ Could not read master CSV for per-county layers: {e}")
            return

        if not county_rows:
            print("⚠️ Ingen fylkesmapper funnet for lagopprettelse.")
            return

        # Helper to find or create subgroup
        def get_or_create_subgroup(parent_group, name: str):
            for child in parent_group.children():
                if isinstance(child, QgsLayerTreeGroup) and child.name() == name:
                    return child
            return parent_group.addGroup(name)

        # Remove any old per-county layers (pattern 'webcams for <County>')
        existing = list(project.mapLayers().values())
        for lyr in existing:
            lname = lyr.name()
            if lname.startswith('webcams for '):
                print(f"🗑️ Removing old layer: {lname}")
                project.removeMapLayer(lyr.id())

        created_layers = 0
        total_features = 0
        temp_csv_paths: list[str] = []

        for county, rows_list in sorted(county_rows.items()):
                if not rows_list:
                    continue
                subgroup = get_or_create_subgroup(main_group, county)
                layer_name = f"webcams for {county}"
                # Write a temporary per-county CSV
                # Store per-county CSVs alongside master CSV inside webcams15
                county_csv = os.path.join(os.path.dirname(csv_path), f"preview15_{county}.csv")
                temp_csv_paths.append(county_csv)
                try:
                    with open(county_csv, 'w', encoding='utf-8') as cf:
                        cf.write('latitude,longitude,filename,image_path\n')
                        for r in rows_list:
                            cf.write(f"{r['latitude']},{r['longitude']},{r['filename']},{r['image_path']}\n")
                except Exception as e:
                    print(f"⚠️ Skipping county {county} (could not write CSV: {e})")
                    continue

                layer = create_permanent_layer_from_csv(county_csv, layer_name)
                if not layer:
                    print(f"⚠️ Skipping county {county} (layer creation failed)")
                    continue

                project.addMapLayer(layer, False)
                subgroup.addLayer(layer)
                created_layers += 1
                total_features += layer.featureCount()
                print(f"✅ Added layer '{layer_name}' with {layer.featureCount()} features to subgroup '{county}'")

                # Optional: apply symbology
                # Determine county image directory
                county_image_dir = os.path.join(base_folder, county)
                setup_raster_marker_symbology(layer, county_image_dir)

        # Save project if at least one layer created
        if created_layers:
            project.write()
            print(f"\n✅ Project saved with {created_layers} per-county layer(s). Total features: {total_features}")
        else:
            print("⚠️ No layers created; project not saved.")

        print("\n" + "=" * 60)
        print("🎉 Per-county integration completed!")
        print(f"📍 Main Group: {main_group_name}")
        print(f"🗂️ Subgroups created: {len(county_rows)}")
        print(f"📊 Layers added: {created_layers}")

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
