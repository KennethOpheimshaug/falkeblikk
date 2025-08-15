r"""
Complete Windy Webcam to QGIS Integration Workflow

This script:
1. Downloads webcam images from Windy API
2. Creates CSV with coordinates and image paths
3. Integrates with QGIS project to create group and layer

Must be run with QGIS Python environment for QGIS integration.

Usage: C:\OSGeo4W\bin\python-qgis-ltr.bat webcam.py
"""

import os
import sys
import requests
import json
from datetime import datetime, timedelta
# concurrent.futures not needed in minimal mode
import concurrent.futures  # noqa: F401
import threading
from typing import List, Dict, Tuple, Optional  # Tuple only needed in commented section
from dotenv import load_dotenv
from collections import defaultdict

# QGIS integration imports disabled in minimal mode
# sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# from Utils.gis_tools import initialize_qgis_application, load_project, setup_layer_group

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
print_lock = threading.Lock()

def thread_safe_print(message):
    """Thread-safe printing for concurrent operations"""
    with print_lock:
        print(message)

def parse_timestamp(timestamp_str):
    """Parse timestamp strings consistently"""
    if not timestamp_str:
        return None
    try:
        return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00')).replace(tzinfo=None)
    except ValueError:
        return None

def format_last_updated(timestamp_str: str, hour_offset: int = 2) -> str:
    """Format ISO timestamp to 'Day Mon - HHMM' adding hour_offset hours.

    Args:
        timestamp_str: ISO 8601 string (e.g., '2025-08-15T07:00:34.000Z')
        hour_offset: Hours to add to UTC (default 2)

    Returns:
        Formatted string or 'Unknown'
    """
    dt = parse_timestamp(timestamp_str)
    if not dt:
        return 'Unknown'
    dt_local = dt + timedelta(hours=hour_offset)
    return dt_local.strftime('%d %b - %H%M')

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

def calculate_time_since_update(timestamp_str):
    """Calculate time since last update and minutes for filename"""
    if not timestamp_str or timestamp_str == 'N/A':
        return 'N/A', 0
    
    last_updated = parse_timestamp(timestamp_str)
    if not last_updated:
        return 'N/A', 0
    
    now = datetime.utcnow()
    time_diff = (now - last_updated).total_seconds()
    minutes = int(time_diff // 60)
    seconds = int(time_diff % 60)
    time_str = f"updated {minutes} minutes and {seconds} seconds ago"
    
    return time_str, minutes

def filter_valid_webcams(webcam_data: Dict) -> List[Dict]:
    """Pre-filter webcam data to only include webcams with valid preview and location data"""
    if not webcam_data or 'webcams' not in webcam_data:
        return []
    
    valid_webcams = []
    for webcam in webcam_data['webcams']:
        has_thumbnail = False
        
        if 'images' in webcam and 'current' in webcam['images']:
            current_images = webcam['images']['current']
            
            if 'preview' in current_images and current_images['preview']:
                has_thumbnail = True
            elif 'thumbnail' in current_images and current_images['thumbnail']:
                has_thumbnail = True
        
        has_location = (
            'location' in webcam and
            webcam['location'].get('latitude') is not None and
            webcam['location'].get('longitude') is not None
        )
        
        if has_thumbnail and has_location:
            valid_webcams.append(webcam)
    
    return valid_webcams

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

"""===== BEGIN COMMENTED OUT FULL WORKFLOW FUNCTIONS (MINIMAL MODE) ====="""

def download_single_thumbnail(webcam_data: Tuple[int, Dict, str]) -> Dict:  # pragma: no cover
    """(Disabled) Download a single preview image"""
    index, webcam, preview_folder = webcam_data
    
    webcam_id = webcam.get('webcamId')
    title = webcam.get('title', 'Unknown')
    last_updated_str = webcam.get('lastUpdatedOn', 'N/A')
    
    current_images = webcam['images']['current']
    
    if 'preview' in current_images and current_images['preview']:
        thumbnail_url = current_images['preview']
        image_type = "preview"
    elif 'thumbnail' in current_images and current_images['thumbnail']:
        thumbnail_url = current_images['thumbnail']
        image_type = "thumbnail"
    else:
        return {
            'status': 'error',
            'index': index,
            'title': title,
            'error': 'No valid image URL found'
        }
    
    location = webcam['location']
    latitude = location['latitude']
    longitude = location['longitude']
    
    time_str, minutes = calculate_time_since_update(last_updated_str)
    
    thumbnail_item = {
        'webcamId': webcam_id,
        'title': title,
        'thumbnail_url': thumbnail_url,
        'image_type': image_type,
        'latitude': latitude,
        'longitude': longitude,
        'lastUpdatedOn': last_updated_str
    }
    
    metadata_string = f"{title}. Location: {latitude}, {longitude}. {time_str}. ImageType: {image_type}. WebcamID: {webcam_id}. LastUpdated: {last_updated_str}: {thumbnail_url}"
    
    # Create filename
    filename = f"{latitude}_{longitude}___{minutes}_minutes_ago.jpg"
    filepath = os.path.join(preview_folder, filename)
    
    # Download the image (no need to check if exists since we cleaned up old images)
    try:
        img_response = session.get(thumbnail_url)
        img_response.raise_for_status()
        
        with open(filepath, 'wb') as img_file:
            img_file.write(img_response.content)
        
        return {
            'status': 'downloaded',
            'index': index,
            'title': title,
            'thumbnail_item': thumbnail_item,
            'metadata_string': metadata_string,
            'filename': filename,
            'filepath': filepath
        }
        
    except requests.exceptions.RequestException as e:
        return {
            'status': 'error',
            'index': index,
            'title': title,
            'thumbnail_item': thumbnail_item,
            'metadata_string': metadata_string,
            'error': str(e)
        }

def get_script_directory():  # pragma: no cover
    """(Disabled) Get script directory"""
    if '__file__' in globals():
        script_dir = os.path.dirname(os.path.abspath(__file__))
    else:
        # Fallback when __file__ is not available (e.g., when running through QGIS)
        # Use explicit path to the Qgis folder
        script_dir = r"c:\Users\KennethOpheimshaug\Dev\geosint\Qgis"
    
    print(f"🔍 Script directory detected as: {script_dir}")
    return script_dir

def download_webcam_images(webcam_data, max_workers=10):  # pragma: no cover
    """(Disabled) Download webcam images"""
    valid_webcams = filter_valid_webcams(webcam_data)
    
    if not valid_webcams:
        print("No valid webcams found with preview and location data")
        return []
    
    print(f"Processing {len(valid_webcams)} valid webcams with {max_workers} concurrent workers...")
    
    # Create output directory
    script_dir = get_script_directory()
    # Create preview_folder in the same directory as the script
    preview_folder = os.path.join(script_dir, "preview_folder")
    
    print(f"📂 Target preview folder: {preview_folder}")
    
    if not os.path.exists(preview_folder):
        os.makedirs(preview_folder)
        print(f"✅ Created folder: {preview_folder}")
    else:
        # Delete all existing images in the folder
        print("🧹 Cleaning up old images...")
        print(f"   Looking in: {preview_folder}")
        
        if not os.path.exists(preview_folder):
            print(f"⚠️ Preview folder does not exist: {preview_folder}")
            os.makedirs(preview_folder)
            print(f"✅ Created folder: {preview_folder}")
        else:
            deleted_count = 0
            files_in_folder = os.listdir(preview_folder)
            print(f"   Found {len(files_in_folder)} items in folder")
            
            for filename in files_in_folder:
                if filename.lower().endswith(('.jpg', '.jpeg', '.png')):
                    file_path = os.path.join(preview_folder, filename)
                    try:
                        os.remove(file_path)
                        deleted_count += 1
                        print(f"   🗑️ Deleted: {filename}")
                    except Exception as e:
                        print(f"   ⚠️ Could not delete {filename}: {e}")
            
            if deleted_count > 0:
                print(f"✅ Deleted {deleted_count} old images from preview folder")
            else:
                print("📂 No old images found to delete")
    
    # Prepare data for concurrent processing
    webcam_tasks = [(i, webcam, preview_folder) for i, webcam in enumerate(valid_webcams)]
    
    # Process downloads concurrently
    thumbnails = []
    downloaded_count = 0
    error_count = 0
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_webcam = {executor.submit(download_single_thumbnail, task): task for task in webcam_tasks}
        
        for future in concurrent.futures.as_completed(future_to_webcam):
            result = future.result()
            
            thumbnails.append(result['thumbnail_item'])
            
            if result['status'] == 'downloaded':
                downloaded_count += 1
                thread_safe_print(f"  ✓ Downloaded {result['index']+1}/{len(valid_webcams)}: {result['filename']}")
            elif result['status'] == 'error':
                error_count += 1
                thread_safe_print(f"  ❌ Error {result['index']+1}/{len(valid_webcams)}: {result['title']} - {result['error']}")
    
    print(f"\n📊 Download Summary:")
    print(f"   Total processed: {len(thumbnails)}")
    print(f"   Downloaded: {downloaded_count}")
    print(f"   Errors: {error_count}")
    
    return thumbnails

def create_webcam_csv():  # pragma: no cover
    """(Disabled) Create CSV metadata"""
    script_dir = get_script_directory()
    # Create files in the same directory as the script
    image_folder = os.path.join(script_dir, "preview_folder")
    output_csv = os.path.join(script_dir, "preview.csv")
    
    if not os.path.exists(image_folder):
        print(f"❌ Image folder not found: {image_folder}")
        return None
    
    rows = ["latitude,longitude,filename,image_path"]
    
    for fname in os.listdir(image_folder):
        if fname.lower().endswith(".jpg"):
            try:
                # Parse filename format: lat_lon___minutes_minutes_ago.jpg
                parts = fname.replace(".jpg", "").split("___")
                if len(parts) >= 2:
                    coord_part = parts[0]
                    lat_str, lon_str = coord_part.split("_")
                    
                    lat = float(lat_str)
                    lon = float(lon_str)
                    
                    full_image_path = os.path.join(image_folder, fname).replace("\\", "/")
                    rows.append(f"{lat},{lon},{fname},{full_image_path}")
                    
            except Exception as e:
                print(f"⚠️ Skipping: {fname} — Error: {e}")
    
    with open(output_csv, "w") as f:
        f.write("\n".join(rows))
    
    print(f"✅ CSV created: {output_csv}")
    print(f"   Records: {len(rows) - 1}")
    
    return output_csv

def create_permanent_layer_from_csv(csv_path, layer_name="webcams"):  # pragma: no cover
    """Disabled placeholder (QGIS-dependent)."""
    return None

def setup_layer_group(project, group_name):  # pragma: no cover
    """Disabled placeholder (QGIS-dependent)."""
    return None

def main():  # minimal main
    print("🚀 Minimal Windy Webcam Freshness Check")
    webcam_data = get_all_webcams_data()
    if not webcam_data or not webcam_data.get('webcams'):
        print("❌ No webcam data retrieved")
        return
    recent_webcams = filtered_cams(webcam_data, 15)
    print(f"\n🕒 Webcams updated within last 15 minutes: {len(recent_webcams)}")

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

if __name__ == "__main__":
    main()
