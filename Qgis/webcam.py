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
import requests
import json
from datetime import datetime
import concurrent.futures
import threading
from typing import List, Dict, Tuple
from dotenv import load_dotenv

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

def download_single_thumbnail(webcam_data: Tuple[int, Dict, str]) -> Dict:
    """Download a single preview image (designed for concurrent execution)"""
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

def download_webcam_images(webcam_data, max_workers=10):
    """Download webcam images concurrently"""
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

def create_webcam_csv():
    """Create CSV file with webcam metadata"""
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

# =============================================================================
# QGIS INTEGRATION FUNCTIONS (from simple_webcam_qgis.py)
# =============================================================================

def find_qgis_installation():
    """Find QGIS installation following geosint best practices."""
    potential_paths = [
        r"C:\OSGeo4W\apps\qgis-ltr",
        r"C:\OSGeo4W\apps\qgis",
        r"C:\Program Files\QGIS 3.40.6",
        r"C:\Program Files\QGIS 3.40.4",
    ]
    
    for path in potential_paths:
        if os.path.exists(path):
            print(f"🔍 Found QGIS installation at: {path}")
            return path
    
    return None

def initialize_qgis_application():
    """Initialize QGIS application."""
    try:
        from qgis.core import QgsApplication
        
        qgis_prefix = find_qgis_installation()
        if qgis_prefix:
            QgsApplication.setPrefixPath(qgis_prefix, True)
        
        qgs = QgsApplication([], False)
        qgs.initQgis()
        
        print(f"✅ QGIS initialized successfully!")
        print(f"   Version: {QgsApplication.applicationVersion()}")
        
        return qgs
        
    except Exception as e:
        print(f"❌ Failed to initialize QGIS: {e}")
        return None

def load_project(project_path):
    """Load QGIS project."""
    try:
        from qgis.core import QgsProject
        
        project = QgsProject.instance()
        project_path = os.path.abspath(project_path)
        
        if not os.path.exists(project_path):
            print(f"❌ Project file not found at: {project_path}")
            return None
        
        project_path_qgis = project_path.replace('\\', '/')
        
        if not project.read(project_path_qgis):
            print(f"❌ Failed to load project")
            return None
        
        print("✅ Project loaded successfully")
        print(f"   Title: {project.title()}")
        
        return project
        
    except Exception as e:
        print(f"❌ Error loading project: {e}")
        return None

def create_permanent_layer_from_csv(csv_path, layer_name="webcams"):
    """Create a permanent GeoPackage layer from CSV data."""
    try:
        from qgis.core import QgsVectorLayer, QgsField, QgsFeature, QgsPointXY, QgsGeometry, QgsVectorFileWriter, QgsCoordinateReferenceSystem
        from PyQt5.QtCore import QVariant
        import csv
        
        # Create output path for permanent layer
        output_dir = os.path.dirname(csv_path)
        gpkg_path = os.path.join(output_dir, f"{layer_name}.gpkg")
        
        # Create temporary memory layer first
        temp_layer = QgsVectorLayer("Point?crs=EPSG:4326", layer_name, "memory")
        
        if not temp_layer.isValid():
            print("❌ Failed to create temporary layer")
            return None
        
        # Add fields  
        temp_layer.dataProvider().addAttributes([
            QgsField("latitude", QVariant.Double),
            QgsField("longitude", QVariant.Double),
            QgsField("filename", QVariant.String),
            QgsField("image_path", QVariant.String)
        ])
        temp_layer.updateFields()
        
        # Read CSV and add features
        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            features = []
            
            for row in reader:
                try:
                    lat = float(row['latitude'])
                    lon = float(row['longitude'])
                    
                    feature = QgsFeature()
                    feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(lon, lat)))
                    feature.setAttributes([
                        lat,
                        lon,
                        row['filename'],
                        row['image_path']
                    ])
                    features.append(feature)
                except (ValueError, KeyError) as e:
                    print(f"⚠️ Skipping invalid row: {e}")
                    continue
            
            temp_layer.dataProvider().addFeatures(features)
            temp_layer.updateExtents()
        
        # Save temporary layer as permanent GeoPackage
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.fileEncoding = "UTF-8"
        options.layerName = layer_name
        options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer  # ← critical line
        error = QgsVectorFileWriter.writeAsVectorFormatV3(
            temp_layer,
            gpkg_path,
            temp_layer.transformContext(),
            options
        )
        options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer

        
        # Load the permanent layer
        permanent_layer = QgsVectorLayer(gpkg_path, layer_name, "ogr")
        
        if not permanent_layer.isValid():
            print("❌ Failed to load permanent layer")
            return None
        
        print(f"✅ Permanent layer created successfully: {layer_name}")
        print(f"   File: {gpkg_path}")
        print(f"   Features: {permanent_layer.featureCount()}")
        
        return permanent_layer
        
    except Exception as e:
        print(f"❌ Error creating permanent layer: {e}")
        import traceback
        traceback.print_exc()
        return None

def setup_layer_group(project, group_name):
    """Set up layer group."""
    try:
        root = project.layerTreeRoot()
        
        webcam_group = root.findGroup(group_name)
        if not webcam_group:
            webcam_group = root.addGroup(group_name)
            print(f"✅ Created new group: {group_name}")
        else:
            print(f"✅ Found existing group: {group_name}")
        
        return webcam_group
        
    except Exception as e:
        print(f"❌ Error managing group: {e}")
        return None

def get_webcams_layer_information(project, layer_name="webcams", group_name="Windy Webcams"):
    """
    Get basic information about the webcams layer.
    
    Args:
        project: QgsProject instance
        layer_name: Name of the webcams layer
        group_name: Name of the layer group containing webcams
        
    Returns:
        dict: Basic layer information
    """
    try:
        # Find the webcams layer
        layers = project.mapLayersByName(layer_name)
        if not layers:
            print(f"❌ Layer '{layer_name}' not found")
            return {'layer_found': False}
        
        webcams_layer = layers[0]
        
        if not webcams_layer.isValid():
            print(f"❌ Layer '{layer_name}' is not valid")
            return {'layer_found': True, 'layer_valid': False}
        
        print(f"✅ Found layer '{layer_name}' with {webcams_layer.featureCount()} features")
        
        return {
            'layer_found': True,
            'layer_valid': True,
            'feature_count': webcams_layer.featureCount(),
            'layer_name': webcams_layer.name(),
            'crs': webcams_layer.crs().authid()
        }
        
    except Exception as e:
        print(f"❌ Error analyzing layer: {e}")
        return {'layer_found': False, 'error': str(e)}

def setup_raster_marker_symbology(layer):
    """
    Set up raster marker symbology for the webcams layer with data-defined properties.
    
    Args:
        layer: QgsVectorLayer to configure
        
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
        
        # Set up required data-defined properties
        required_properties = {
            2: {  # ANGLE property - using for dynamic image path
                'name': 'ANGLE',
                'expression': "'C:/Users/KennethOpheimshaug/Dev/geosint/Qgis/preview_folder/' || \"filename\"",
                'description': 'Dynamic image path expression'
            },
            9: {  # SIZE_SCALE property 
                'name': 'SIZE_SCALE',
                'expression': 'clamp(100000 / @scale, 100, 800)',
                'description': 'Scale-dependent sizing'
            }
        }
        
        # Apply each required property
        for prop_key, prop_config in required_properties.items():
            try:
                # Create property from expression
                property_obj = QgsProperty.fromExpression(prop_config['expression'])
                
                # Set the property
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

# =============================================================================
# MAIN WORKFLOW FUNCTION
# =============================================================================

def main():
    """Complete workflow: Download webcams → Create CSV → Integrate with QGIS"""
    print("🚀 Starting Complete Windy Webcam to QGIS Workflow")
    print("=" * 60)
    
    # Step 1: Download webcam data and images
    print("\n📡 Step 1: Downloading webcam data...")
    try:
        webcam_data = get_all_webcams_data()
        if not webcam_data:
            print("❌ Failed to retrieve webcam data")
            return
        
        print("\n⚡ Step 2: Downloading webcam images...")
        thumbnails = download_webcam_images(webcam_data, max_workers=10)
        
        print("\n📄 Step 3: Creating CSV file...")
        csv_path = create_webcam_csv()
        if not csv_path:
            print("❌ Failed to create CSV")
            return
        
    except ImportError:
        print("⚠️ Webcam download modules not available in QGIS environment")
        print("   Using existing CSV file...")
        script_dir = get_script_directory()
        csv_path = os.path.join(script_dir, "preview.csv")
        if not os.path.exists(csv_path):
            print(f"❌ CSV file not found: {csv_path}")
            return
    
    # Step 4: QGIS Integration
    print("\n🗺️ Step 4: QGIS Integration...")
    qgs = None
    
    try:
        qgs = initialize_qgis_application()
        if not qgs:
            print("❌ Cannot proceed without QGIS environment")
            return
        
        # Configuration
        project_path = r"C:\Users\KennethOpheimshaug\Dev\geosint\geosint.qgz"
        group_name = "Windy Webcams"
        layer_name = "webcams"
        
        # Load project
        project = load_project(project_path)
        if not project:
            print("❌ Cannot proceed without valid project")
            return
        
        # Set up layer group
        group = setup_layer_group(project, group_name)
        if not group:
            print("❌ Cannot proceed without valid group")
            return
        
        # Create permanent layer from CSV
        layer = create_permanent_layer_from_csv(csv_path, layer_name)
        if not layer:
            print("❌ Failed to create layer")
            return
        
        # Remove any existing 'webcams' layer from the group and project before adding the new one
        from qgis.core import QgsProject
        existing_layers = project.mapLayersByName(layer_name)
        for existing_layer in existing_layers:
            print(f"🗑️ Removing old layer: {existing_layer.name()}")
            
            # Commit any pending edits before removal
            if existing_layer.isEditable():
                print(f"   📝 Committing pending edits for layer: {existing_layer.name()}")
                existing_layer.commitChanges()
            
            # Store layer ID for removal (since object may be deleted)
            layer_id = existing_layer.id()
            
            # Remove from group if present
            for child in group.children():
                if hasattr(child, 'layer') and child.layer() and child.layer().id() == layer_id:
                    group.removeChildNode(child)
                    print(f"   🗂️ Removed from group: {group.name()}")
            
            # Remove from project using layer ID (safer method)
            project.removeMapLayer(layer_id)
            print(f"   🗑️ Removed from project")
            
            # Clean up memory
            del existing_layer
            import gc
            gc.collect()
            print(f"   🧹 Memory cleanup completed")

        # Add layer to project and group
        project.addMapLayer(layer, False)
        group.addLayer(layer)
        print(f"✅ Added layer to project and group: {layer_name}")
        
        # Step 4.5: Set up Raster Image Marker symbology
        print(f"\n🎨 Step 4.5: Setting up Raster Image Marker symbology...")
        setup_raster_marker_symbology(layer)
        
        # Step 4.6: Debug layer setup
        debug_layer_setup(layer)
        
        # Debug layer setup
        debug_layer_setup(layer)
        
        # Step 5: Analyze layer information
        print(f"\n🔍 Step 5: Analyzing webcams layer information...")
        layer_info = get_webcams_layer_information(project, layer_name, group_name)
        
        # Save project
        project.write()
        print(f"✅ Project saved successfully")
        
        print("\n" + "=" * 60)
        print("🎉 Complete workflow completed successfully!")
        print(f"📍 Group: {group_name}")
        print(f"🗺️ Layer: {layer_name}")
        print(f"📊 Features: {layer.featureCount()}")
        
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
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
