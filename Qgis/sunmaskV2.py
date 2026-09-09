#!/usr/bin/env python3
# THIS IS THE MAIN SUNMASK FILE TO USE
# Sunmask calculation script for GRASS GIS using Norwegian UTM DEM files.

# 50 x 50 takes about 18-20 minutes per DEM.
# 100 x 100 uses 4-6 minutes per DEM. 

# USAGE:
#    C:\OSGeo4W\bin\python-qgis-ltr.bat sunmaskV2.py

# This script performs automated sunmask (shadow) calculation using:
# - Interactive area selection from Norwegian regions
# - Source directory: C:\Users\Kenne\Downloads\DTM10 UTM32
# - Date/Time: 2024-05-07 05:45:00 (timezone +2)
# - Resolution: 50m (configurable)
# - Output: C:\Users\Kenne\Dev\falkeblikk\Qgis\sunmaskRes\sunmask_*.tif

# Available regions: vestland, rogaland, agder, telemark, buskerud, 
#                   osloAkershusVestfoldOstfold, moreOgRomsdal, trondelag, innlandet
# - Output: C:\Users\Kenne\Dev\falkeblikk\Qgis\sunmaskRes\sunmask_*.tif

# Features:
# - Automated GRASS location/mapset setup
# - Real-time progress bar during calculation
# - Proper shadow visualization (black shadows, white sunlight)
# - Compressed GeoTIFF export

import os
import glob
import subprocess
from osgeo import gdal, osr
import shutil
import time
import datetime
import threading
import sys
import traceback
import importlib.util


def _first_existing_directory(paths):
    """Return the first directory from paths that exists."""
    for path in paths:
        if path and os.path.isdir(path):
            return os.path.normpath(path)
    return None


def _resolve_osgeo4w_root():
    """Locate the active OSGeo4W root on this machine."""
    candidates = []

    for env_var in ("OSGEO4W_ROOT", "OSGEO4W_HOME", "OSGeo4W_ROOT"):
        value = os.environ.get(env_var)
        if value:
            candidates.append(value)

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(os.path.join(local_app_data, "Programs", "OSGeo4W"))

    candidates.append(r"C:\OSGeo4W")

    for root in candidates:
        grass_executable = os.path.join(root, "bin", "grass84.bat")
        grass_gisbase = os.path.join(root, "apps", "grass", "grass84")
        if os.path.isfile(grass_executable) and os.path.isdir(grass_gisbase):
            return os.path.normpath(root)

    return None


OSGEO4W_ROOT = _resolve_osgeo4w_root()
GRASS_EXECUTABLE = os.path.join(OSGEO4W_ROOT, "bin", "grass84.bat") if OSGEO4W_ROOT else None
GRASS_GISBASE = os.path.join(OSGEO4W_ROOT, "apps", "grass", "grass84") if OSGEO4W_ROOT else None
GDAL_DATA_DIR = _first_existing_directory([
    os.path.join(OSGEO4W_ROOT, "share", "gdal") if OSGEO4W_ROOT else None,
    os.path.join(OSGEO4W_ROOT, "apps", "gdal", "share", "gdal") if OSGEO4W_ROOT else None,
])
PROJ_SHARE_DIR = _first_existing_directory([
    os.path.join(OSGEO4W_ROOT, "share", "proj") if OSGEO4W_ROOT else None,
    os.path.join(OSGEO4W_ROOT, "apps", "proj", "share", "proj") if OSGEO4W_ROOT else None,
])
PROJ_DATABASE_PATH = os.path.join(PROJ_SHARE_DIR, "proj.db") if PROJ_SHARE_DIR else None


try:
    import keyboard
    KEYBOARD_AVAILABLE = True
except ImportError:
    KEYBOARD_AVAILABLE = False

# Windows-safe fallback for arrow keys without admin (keyboard hook often needs admin)
MSVCRT_AVAILABLE = False
try:
    import os  # ensure available here
    if os.name == 'nt':
        import msvcrt  # built-in, no admin required
        MSVCRT_AVAILABLE = True
except Exception:
    MSVCRT_AVAILABLE = False

# Import colorama for Windows terminal compatibility
try:
    from colorama import init, Cursor
    init()  # Initialize colorama
    COLORAMA_AVAILABLE = True
except ImportError:
    COLORAMA_AVAILABLE = False
    
# Import email functionality from Utils
# try:
utils_path = os.path.join(os.path.dirname(__file__), '..', 'Utils')
sys.path.append(utils_path)
    
    # Import the modules
try:
    from email_sender import send_email
    EMAIL_SENDER_AVAILABLE = True
except ImportError as e:
    print(f"⚠️ Email sender not available: {e}")
    EMAIL_SENDER_AVAILABLE = False
    def send_email(*args, **kwargs):
        print("📧 Email sending skipped (email_sender not available)")

try:
    from gis_tools import initialize_qgis_application, load_project, setup_layer_group
    GIS_TOOLS_AVAILABLE = True
except ImportError as e:
    print(f"⚠️ GIS tools not available: {e}")
    GIS_TOOLS_AVAILABLE = False


def load_dem_lists():
    """
    Load DEM file lists from fylkeslister_dem_oversikt.py
    
    Returns:
        dict: Dictionary with area names as keys and DEM file lists as values
    """
    # Get the path to fylkeslister_dem_oversikt.py
    current_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(current_dir, '..', 'Data')
    fylkeslister_path = os.path.join(data_dir, 'fylkeslister_dem_oversikt.py')
    
    if not os.path.exists(fylkeslister_path):
        print(f"❌ Could not find fylkeslister_dem_oversikt.py at: {fylkeslister_path}")
        return {}
    
    try:
        # Load the module
        spec = importlib.util.spec_from_file_location("fylkeslister_dem_oversikt", fylkeslister_path)
        fylkeslister_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fylkeslister_module)
        
        # Extract the DEM lists
        dem_lists = {
            'vestland': fylkeslister_module.vestland,
            'rogaland': fylkeslister_module.rogaland,
            'agder': fylkeslister_module.agder,
            'telemark': fylkeslister_module.telemark,
            'buskerud': fylkeslister_module.buskerud,
            'osloAkershusVestfoldOstfold': fylkeslister_module.osloAkershusVestfoldOstfold,
            'moreOgRomsdal': fylkeslister_module.moreOgRomsdal,
            'trondelag': fylkeslister_module.trondelag,
            'innlandet': fylkeslister_module.innlandet
        }
        
        print(f"✅ Successfully loaded DEM lists from fylkeslister_dem_oversikt.py")
        return dem_lists
        
    except Exception as e:
        print(f"❌ Error loading fylkeslister_dem_oversikt.py: {e}")
        return {}


def display_menu(options, selected_index):
    """
    Display the menu with current selection highlighted
    
    Args:
        options (list): List of menu options
        selected_index (int): Currently selected option index
    """
    # Clear screen (works on both Windows and Unix)
    os.system('cls' if os.name == 'nt' else 'clear')
    
    print("🗺️  Falke+Blikk Sunmask Analysis")
    print("=" * 50)
    print("Choose an area of interest for performing sunmask analysis on:")
    print()
    
    for i, option in enumerate(options):
        if i == selected_index:
            print(f"  ► {option} ◄")  # Highlighted option
        else:
            print(f"    {option}")
    
    print()
    if (os.name == 'nt' and MSVCRT_AVAILABLE) or KEYBOARD_AVAILABLE:
        print("Use ↑/↓ arrow keys to navigate, Enter to confirm")
    else:
        print("Type the number (0-{}) and press Enter to select".format(len(options)-1))


def interactive_menu_keyboard(options):
    """
    Interactive menu using keyboard module for arrow key navigation
    
    Args:
        options (list): List of menu options
        
    Returns:
        str: Selected option
    """
    selected_index = 0
    
    while True:
        display_menu(options, selected_index)

        # Wait for key press (may require admin on Windows)
        try:
            event = keyboard.read_event()
        except Exception:
            # If keyboard hook fails (permissions), fall back to msvcrt on Windows
            if os.name == 'nt' and MSVCRT_AVAILABLE:
                return interactive_menu_msvcrt(options, selected_index)
            else:
                return interactive_menu_fallback(options)

        if event.event_type == keyboard.KEY_DOWN:
            if event.name == 'up':
                selected_index = (selected_index - 1) % len(options)
            elif event.name == 'down':
                selected_index = (selected_index + 1) % len(options)
            elif event.name == 'enter':
                return options[selected_index]
            elif event.name == 'esc':
                print("\n❌ Menu cancelled by user")
                sys.exit(0)


def interactive_menu_msvcrt(options, start_index=0):
    """
    Interactive menu using Windows msvcrt (no admin required).

    Args:
        options (list): List of menu options
        start_index (int): Starting selection index
    Returns:
        str: Selected option
    """
    selected_index = start_index
    while True:
        display_menu(options, selected_index)
        # Blocking read of a single key
        ch = msvcrt.getch()
        # Arrow keys come as two-byte sequences: 0x00/0xE0 then the code
        if ch in (b'\x00', b'\xe0'):
            ch2 = msvcrt.getch()
            if ch2 == b'H':  # Up
                selected_index = (selected_index - 1) % len(options)
            elif ch2 == b'P':  # Down
                selected_index = (selected_index + 1) % len(options)
            # Ignore Left (K) / Right (M)
            continue
        if ch in (b'\r', b'\n'):  # Enter
            return options[selected_index]
        if ch == b'\x1b':  # Esc
            print("\n❌ Menu cancelled by user")
            sys.exit(0)


def interactive_menu_fallback(options):
    """
    Fallback interactive menu using standard input (no arrow keys)
    
    Args:
        options (list): List of menu options
        
    Returns:
        str: Selected option
    """
    while True:
        display_menu(options, -1)  # No highlighting
        
        print("\nAvailable options:")
        for i, option in enumerate(options):
            print(f"  {i}: {option}")
        
        try:
            choice = input(f"\nEnter your choice (0-{len(options)-1}): ").strip()
            choice_index = int(choice)
            
            if 0 <= choice_index < len(options):
                return options[choice_index]
            else:
                print(f"❌ Invalid choice. Please enter a number between 0 and {len(options)-1}")
                input("Press Enter to continue...")
                
        except ValueError:
            print("❌ Invalid input. Please enter a number.")
            input("Press Enter to continue...")
        except KeyboardInterrupt:
            print("\n❌ Menu cancelled by user")
            sys.exit(0)


def select_area_interactive():
    """
    Interactive area selection menu
    
    Returns:
        tuple: (area_name, dem_file_list) or (None, None) if cancelled
    """
    print("🚀 Loading DEM area options...")
    
    # Load DEM lists from fylkeslister_dem_oversikt.py
    dem_lists = load_dem_lists()
    
    if not dem_lists:
        print("❌ Could not load DEM lists. Exiting.")
        return None, None
    
    # Get list of available areas
    options = list(dem_lists.keys())
    
    # Show interactive menu
    try:
        # Prefer msvcrt on Windows (no admin required). Use 'keyboard' elsewhere.
        if os.name == 'nt' and MSVCRT_AVAILABLE:
            selected_area = interactive_menu_msvcrt(options)
        elif KEYBOARD_AVAILABLE:
            selected_area = interactive_menu_keyboard(options)
        else:
            selected_area = interactive_menu_fallback(options)
            
        selected_dem_list = dem_lists[selected_area]
        
        # Clear screen and show selection
        os.system('cls' if os.name == 'nt' else 'clear')
        print("✅ Area Selection Confirmed")
        print("=" * 50)
        print(f"Selected area: {selected_area}")
        print(f"Number of DEM files: {len(selected_dem_list)}")
        print()
        
        # Show first few DEM files as preview
        print("DEM files to process:")
        for i, dem_file in enumerate(selected_dem_list[:5]):
            print(f"  • {dem_file}")
        
        if len(selected_dem_list) > 5:
            print(f"  ... and {len(selected_dem_list) - 5} more files")
        
        print()
        confirm = input("Continue with this selection? (y/N): ").strip().lower()
        
        if confirm in ['y', 'yes']:
            return selected_area, selected_dem_list
        else:
            print("❌ Selection cancelled by user")
            return None, None
            
    except Exception as e:
        print(f"❌ Error in menu selection: {e}")
        return None, None


def import_dem(dem_filenames=None):
    """
    Import multiple DEM files from "C:\\Users\\Kenne\\Downloads\\DTM10 UTM32"
    Import multiple DEM files from "C:\\Users\\Kenne\\Downloads\\DTM10 UTM32"
    and print out info (CRS, pixel size, etc) for each.
    
    Args:
        dem_filenames (list, optional): List of DEM filenames to process. 
                                      If None, will use interactive menu to select.
    
    Returns:
        list: List of paths to found DEM files, empty list if none found
    """
    print("🔍 Importing multiple DEM files...")
    
    # Directory containing DEM files
    dem_directory = r"C:\Users\Kenne\Downloads\DTM10 UTM32"
    dem_directory = r"C:\Users\Kenne\Downloads\DTM10 UTM32"
    
    if not os.path.exists(dem_directory):
        print(f"❌ DEM directory not found: {dem_directory}")
        return []
    
    # Get DEM filenames from interactive menu if not provided
    if dem_filenames is None:
        print("No DEM list provided. Starting interactive area selection...")
        area_name, dem_filenames = select_area_interactive()
        
        if dem_filenames is None:
            print("❌ No area selected. Exiting.")
            return []
        
        print(f"📁 Processing {area_name} area with {len(dem_filenames)} DEM files")
    
    print(f"📁 Searching for {len(dem_filenames)} DEM files in: {dem_directory}")
    
    # Look for each DEM file with raster extensions
    raster_extensions = ['.tif', '.tiff', '.img', '.bil', '.hgt', '.dem']
    found_dem_files = []
    
    for dem_filename in dem_filenames:
        dem_file = None
        base_name = os.path.splitext(dem_filename)[0]  # Remove extension for searching
        
        # First try the exact .tif file
        tif_file = os.path.join(dem_directory, dem_filename)
        if os.path.exists(tif_file):
            dem_file = tif_file
        else:
            # Look for other raster formats
            for ext in raster_extensions:
                candidate = os.path.join(dem_directory, f"{base_name}{ext}")
                if os.path.exists(candidate):
                    dem_file = candidate
                    break
        
        if dem_file:
            found_dem_files.append(dem_file)
            print(f"✅ Found: {os.path.basename(dem_file)}")
        else:
            print(f"⚠️  Missing: {dem_filename}")
    
    if not found_dem_files:
        print(f"❌ No DEM files found in {dem_directory}")
        # List available files for debugging
        all_files = os.listdir(dem_directory)
        print(f"📁 Available files in directory:")
        for file in all_files[:10]:  # Show first 10 files
            print(f"   - {file}")
        if len(all_files) > 10:
            print(f"   ... and {len(all_files) - 10} more files")
        return []
    
    print(f"\n📊 Processing {len(found_dem_files)} DEM files...")
    
    # Process each found DEM file and get detailed information
    processed_dem_files = []
    
    for i, dem_file in enumerate(found_dem_files, 1):
        print(f"\n📊 DEM {i}/{len(found_dem_files)}: {os.path.basename(dem_file)}")
        
        # Open the DEM file with GDAL
        try:
            dataset = gdal.Open(dem_file, gdal.GA_ReadOnly)
            if dataset is None:
                print(f"❌ Failed to open DEM file with GDAL: {dem_file}")
                continue
            
            print(f"   File path: {dem_file}")
            print(f"   File size: {os.path.getsize(dem_file) / (1024*1024):.2f} MB")
            
            # Get basic raster information
            width = dataset.RasterXSize
            height = dataset.RasterYSize
            bands = dataset.RasterCount
            
            print(f"   Dimensions: {width} x {height} pixels")
            print(f"   Bands: {bands}")
            
            # Get geotransform (pixel size and origin)
            geotransform = dataset.GetGeoTransform()
            if geotransform:
                origin_x = geotransform[0]
                origin_y = geotransform[3]
                pixel_width = geotransform[1]
                pixel_height = geotransform[5]
                
                print(f"   Origin: ({origin_x:.2f}, {origin_y:.2f})")
                print(f"   Pixel size: {pixel_width:.2f} x {abs(pixel_height):.2f} meters")
                
                # Calculate extent
                max_x = origin_x + width * pixel_width
                min_y = origin_y + height * pixel_height
                print(f"   Extent: {origin_x:.2f}, {min_y:.2f}, {max_x:.2f}, {origin_y:.2f}")
            
            # Get projection information
            projection = dataset.GetProjection()
            if projection:
                srs = osr.SpatialReference(wkt=projection)
                
                # Get EPSG code if available
                epsg_code = srs.GetAttrValue('AUTHORITY', 1) if srs.GetAttrValue('AUTHORITY', 0) == 'EPSG' else None
                
                print(f"   CRS: {srs.GetAttrValue('PROJCS') or srs.GetAttrValue('GEOGCS') or 'Unknown'}")
                if epsg_code:
                    print(f"   EPSG Code: {epsg_code}")
                
                # Get UTM zone if applicable
                utm_zone = srs.GetUTMZone()
                if utm_zone:
                    print(f"   UTM Zone: {utm_zone}")
            
            # Get band statistics
            if bands > 0:
                band = dataset.GetRasterBand(1)
                if band:
                    band_type = gdal.GetDataTypeName(band.DataType)
                    print(f"   Data type: {band_type}")
                    
                    # Get nodata value
                    nodata = band.GetNoDataValue()
                    if nodata is not None:
                        print(f"   NoData value: {nodata}")
                    
                    # Calculate statistics
                    try:
                        stats = band.GetStatistics(True, True)
                        if stats:
                            min_val, max_val, mean_val, std_val = stats
                            print(f"   Elevation range: {min_val:.2f} - {max_val:.2f} meters")
                            print(f"   Mean elevation: {mean_val:.2f} meters")
                            print(f"   Standard deviation: {std_val:.2f} meters")
                    except Exception as e:
                        print(f"   Statistics calculation failed: {str(e)}")
            
            # Close the dataset
            dataset = None
            
            # Add to processed list
            processed_dem_files.append(dem_file)
            print(f"✅ DEM {i} processed successfully!")
            
        except Exception as e:
            print(f"❌ Error reading DEM file: {str(e)}")
            continue
    
    print(f"\n✅ DEM import completed! Successfully processed {len(processed_dem_files)}/{len(found_dem_files)} files")
    return processed_dem_files

def grass_setUp(dem_file_path, location_name=None, resolution=100):
    """
    Set up a new GRASS mapset and configure the region to match the DEM file coordinates.
    Uses GRASS Python API for more reliable initialization.
    
    Args:
        dem_file_path (str): Path to the DEM file to use for region setup
        location_name (str, optional): Custom location name for multiprocessing isolation. 
                                     Defaults to "sunmask_location"
        resolution (int, optional): Resolution in meters for GRASS region. Defaults to 100.
        
    Returns:
        dict: GRASS environment and session info or None if failed
    """
    print("🌱 Setting up GRASS GIS environment...")
    
    if not dem_file_path or not os.path.exists(dem_file_path):
        print(f"❌ DEM file not found: {dem_file_path}")
        return None

    if not GRASS_EXECUTABLE or not os.path.isfile(GRASS_EXECUTABLE):
        print("❌ Could not locate grass84.bat. Checked OSGeo4W environment variables and standard install locations.")
        return None

    if not GRASS_GISBASE or not os.path.isdir(GRASS_GISBASE):
        print("❌ Could not locate the GRASS GIS installation directory.")
        return None
    
    try:
        # Set up GRASS environment first with improved PROJ handling
        grass_env = os.environ.copy()
        gisbase = GRASS_GISBASE
        gisbase = r'C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\apps\grass\grass84'
        grass_env['GISBASE'] = gisbase
        if GDAL_DATA_DIR:
            grass_env['GDAL_DATA'] = GDAL_DATA_DIR
        if PROJ_SHARE_DIR:
            grass_env['PROJ_LIB'] = PROJ_SHARE_DIR
            grass_env['PROJ_DATA'] = PROJ_SHARE_DIR
        grass_env['GDAL_DATA'] = r'C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\share\gdal'
        grass_env['PROJ_LIB'] = r'C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\share\proj'
        grass_env['PROJ_DATA'] = r'C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\share\proj'
        
        # Enhanced PROJ compatibility settings
        grass_env['PROJ_SKIP_READ_USER_WRITABLE_DIRECTORY'] = 'YES'
        grass_env['PROJ_IGNORE_VERSION'] = 'YES'
        grass_env['PROJ_NETWORK'] = 'OFF'
        if PROJ_DATABASE_PATH:
            grass_env['PROJ_DATABASE_PATH'] = PROJ_DATABASE_PATH
        grass_env['PROJ_DATABASE_PATH'] = r'C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\share\proj\proj.db'
        
        # Override any conflicting PROJ paths
        if 'PROJ_LIB' in os.environ and 'OSGeo4W' in os.environ['PROJ_LIB']:
            print("💡 Detected conflicting OSGeo4W PROJ installation, overriding...")
        
        path_entries = [
            os.path.join(OSGEO4W_ROOT, 'bin') if OSGEO4W_ROOT else None,
            os.path.join(gisbase, 'bin'),
            os.path.join(gisbase, 'lib'),
        ]
        grass_env['PATH'] = os.pathsep.join([path for path in path_entries if path] + [grass_env.get('PATH', '')])
        grass_env['PATH'] = r'C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin;C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\apps\grass\grass84\bin;C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\apps\grass\grass84\lib;' + grass_env.get('PATH', '')
        
        # Update current process environment
        os.environ.update(grass_env)
        
        try:
            grass_python_path = subprocess.check_output(
                [GRASS_EXECUTABLE, "--config", "python_path"], 
                [r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat", "--config", "python_path"], 
                text=True,
                timeout=30,
                env=grass_env
            ).strip()
            if grass_python_path and grass_python_path not in sys.path:
                sys.path.insert(0, grass_python_path)
        except Exception:
            # Try adding common GRASS Python paths
            potential_paths = [
                os.path.join(gisbase, 'etc', 'python'),
                os.path.join(gisbase, 'gui', 'wxpython'),
            ]
            for path in potential_paths:
                if os.path.exists(path) and path not in sys.path:
                    sys.path.insert(0, path)
          # Skip GRASS Python API and always use subprocess approach for reliability
        # The API has issues with multi-threading and session management
        use_grass_api = False
        print("💡 Using subprocess approach for GRASS operations (more reliable in multi-threaded environment)")
        
        # Use a simpler GRASS database location to avoid Windows path issues
        gisdb = r"C:\temp\grassdb"
        
        # Create mapset name with auto prefix and timestamp (including microseconds for uniqueness)
        now = datetime.datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        microsecond = now.microsecond // 1000  # Convert to milliseconds
        mapset = f"auto_{timestamp}_{microsecond}"
        
        # Use provided location name or default
        if location_name is None:
            location_name = "sunmask_location"
        
        location_path = os.path.join(gisdb, location_name)
        mapset_path = os.path.join(location_path, mapset)
        
        # Ensure the base directory exists
        os.makedirs(gisdb, exist_ok=True)
        
        # Use subprocess approach with enhanced PROJ handling
        print("🔄 Creating GRASS location using subprocess...")
        
        if not os.path.exists(location_path):
            # Ensure parent directory exists
            os.makedirs(os.path.dirname(location_path), exist_ok=True)
            
            create_location_cmd = [
                GRASS_EXECUTABLE,
                r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
                "-c", dem_file_path,
                "-e", location_path
            ]
            
            print("🔨 Creating GRASS location using subprocess...")
            
            # Try with primary environment first
            try:
                result = subprocess.run(
                    create_location_cmd,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    shell=False,
                    env=grass_env
                )
                
                if result.returncode == 0:
                    print("✅ Location created successfully with primary environment")
                else:
                    stderr_msg = result.stderr.strip() if result.stderr else ""
                    stdout_msg = result.stdout.strip() if result.stdout else ""
                    
                    # Check for PROJ-related errors in both stderr and stdout
                    proj_error_keywords = [
                        "DATABASE.LAYOUT.VERSION.MINOR",
                        "proj_get_authorities_from_database", 
                        "PROJ installation",
                        "proj.db"
                    ]
                    
                    if any(keyword in stderr_msg or keyword in stdout_msg for keyword in proj_error_keywords):
                        print(f"💡 Detected PROJ database error in subprocess, trying alternative environments...")
                        
                        # Try multiple alternative PROJ environment configurations
                        alt_configs = [
                            # Configuration 1: Disable PROJ database completely
                            {
                                'PROJ_SKIP_READ_USER_WRITABLE_DIRECTORY': 'YES',
                                'PROJ_IGNORE_VERSION': 'YES',
                                'PROJ_NETWORK': 'OFF',
                                'PROJ_DATABASE_PATH': ''
                            },
                            # Configuration 3: Force legacy mode
                            {
                                'PROJ_LIB': r'C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\share\proj',
                                'PROJ_NETWORK': 'OFF',
                                'PROJ_IGNORE_VERSION': 'YES',
                                'PROJ_SKIP_READ_USER_WRITABLE_DIRECTORY': 'YES'
                            }
                        ]
                        
                        success = False
                        for i, alt_config in enumerate(alt_configs, 1):
                            print(f"   Trying configuration {i}...")
                            alt_grass_env = grass_env.copy()
                            alt_grass_env.update(alt_config)
                            
                            try:
                                alt_result = subprocess.run(
                                    create_location_cmd,
                                    capture_output=True,
                                    text=True,
                                    timeout=120,
                                    shell=False,
                                    env=alt_grass_env
                                )
                                
                                if alt_result.returncode == 0:
                                    print(f"✅ Location created successfully with configuration {i}")
                                    grass_env = alt_grass_env  # Use this environment going forward
                                    success = True
                                    break
                                else:
                                    print(f"   Configuration {i} failed")
                                    
                            except subprocess.TimeoutExpired:
                                print(f"   Configuration {i} timed out")
                                continue
                            except Exception as e:
                                print(f"   Configuration {i} error: {e}")
                                continue
                        
                        if not success:
                            print(f"❌ All PROJ configurations failed, cannot create location")
                            return None
                            
                    else:
                        print(f"❌ Location creation failed for non-PROJ reason:")
                        print(f"   stdout: {stdout_msg}")
                        print(f"   stderr: {stderr_msg}")
                        return None
                    
            except subprocess.TimeoutExpired:
                print(f"❌ Location creation timed out")
                return None
            except Exception as e:
                print(f"❌ Location creation failed with exception: {e}")
                return None
        
        # Verify location was created properly
        if not os.path.exists(location_path):
            return None
        
        # Check if PERMANENT mapset exists
        permanent_path = os.path.join(location_path, "PERMANENT")
        if not os.path.exists(permanent_path):
            return None
        
        # Create new mapset with enhanced error handling
        print("🔨 Creating GRASS mapset...")
        create_mapset_cmd = [
            GRASS_EXECUTABLE,
            r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
            permanent_path,
            "--exec", "g.mapset",
            "-c", mapset
        ]
        
        try:
            result = subprocess.run(
                create_mapset_cmd,
                capture_output=True,
                text=True,
                timeout=60,
                env=grass_env
            )
            
            if result.returncode == 0:
                print("✅ Mapset created successfully")
            else:
                stderr_msg = result.stderr.strip() if result.stderr else ""
                stdout_msg = result.stdout.strip() if result.stdout else ""
                print(f"❌ Mapset creation failed:")
                print(f"   stdout: {stdout_msg}")
                print(f"   stderr: {stderr_msg}")
                return None
                
        except subprocess.TimeoutExpired:
            print(f"❌ Mapset creation timed out")
            return None
        except Exception as e:
            print(f"❌ Mapset creation failed with exception: {e}")
            return None
        
        # Store session info for subprocess approach
        session_info = {
            'session': None,
            'gisdb': gisdb,
            'location': location_name,
            'mapset': mapset,
            'location_path': location_path,
            'mapset_path': mapset_path,
            'env': grass_env,
            'use_api': False,
            'resolution': resolution,
            'grass_executable': GRASS_EXECUTABLE
        }
        
        # Verify mapset was created
        if not os.path.exists(mapset_path):
            return None
        
        # Set GRASS region to DEM extent with configurable resolution
        dataset = gdal.Open(dem_file_path, gdal.GA_ReadOnly)
        if dataset is None:
            return None
        
        # Get geotransform and calculate extent
        geotransform = dataset.GetGeoTransform()
        width = dataset.RasterXSize
        height = dataset.RasterYSize
        
        if geotransform:
            origin_x = geotransform[0]
            origin_y = geotransform[3]
            pixel_width = geotransform[1]
            pixel_height = geotransform[5]
            
            # Calculate extent
            west = origin_x
            east = origin_x + width * pixel_width
            north = origin_y
            south = origin_y + height * pixel_height
        else:
            return None
        
        dataset = None  # Close dataset
        
        # Set GRASS region using --exec pattern with configurable resolution in the new mapset
        print(f"🗺️ Setting GRASS region to DEM extent with {resolution}m resolution...")
        region_cmd = [
            GRASS_EXECUTABLE,
            r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
            os.path.join(gisdb, location_name, mapset),
            "--exec", "g.region",
            f"w={west}",
            f"e={east}",
            f"s={south}",
            f"n={north}",
            f"res={resolution}",
            "-a",
            "-p"
        ]
        
        try:
            result = subprocess.run(
                region_cmd,
                capture_output=True,
                text=True,
                env=grass_env,
                timeout=60
            )
            
            if result.returncode == 0:
                print("✅ GRASS region set successfully")
            else:
                stderr_msg = result.stderr.strip() if result.stderr else ""
                stdout_msg = result.stdout.strip() if result.stdout else ""
                print(f"⚠️ Warning: Region setting had issues but continuing...")
                if stderr_msg:
                    print(f"   stderr: {stderr_msg}")
                if stdout_msg:
                    print(f"   stdout: {stdout_msg}")
                    
        except subprocess.TimeoutExpired:
            print(f"⚠️ Warning: Region setting timed out but continuing...")
        except Exception as e:
            print(f"⚠️ Warning: Region setting failed ({e}) but continuing...")
        
        print(f"✅ GRASS setup completed successfully!")
        print(f"   📂 Location: {location_path}")
        print(f"   📁 Mapset: {mapset}")
        print(f"   🌍 Environment: {'API' if session_info.get('use_api') else 'Subprocess'}")
        
        return session_info
        
    except subprocess.TimeoutExpired:
        print("❌ GRASS setup timed out")
        return None
    except Exception as e:
        print(f"❌ Error during GRASS setup: {str(e)}")
        traceback.print_exc()
        return None


def verify_grass_region_vs_dem(grass_session, dem_file_path):
    """
    Verify that GRASS region matches DEM coordinates exactly.
    
    Args:
        grass_session (dict): GRASS session info
        dem_file_path (str): Path to DEM file
    """
    print("\n🔍 Verifying GRASS region vs DEM coordinates...")
    
    try:
        grass_exec = grass_session.get('grass_executable', GRASS_EXECUTABLE)

        # Step 1: Get current GRASS region info
        print("\n📍 Current GRASS region:")
        region_cmd = [
            grass_exec,
            r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "g.region", "-p"
        ]
        
        result = subprocess.run(
            region_cmd,
            capture_output=True,
            text=True,
            env=grass_session['env'],
            timeout=30
        )
        
        if result.returncode == 0:
            grass_info = {}
            lines = result.stdout.strip().split('\n')
            for line in lines:
                line = line.strip()
                if ':' in line:
                    key, value = line.split(':', 1)
                    grass_info[key.strip().lower()] = value.strip()
                    print(f"   {line}")
            
            # Step 2: Get DEM coordinates using GDAL
            print("\n📊 DEM file coordinates:")
            dataset = gdal.Open(dem_file_path, gdal.GA_ReadOnly)
            if dataset is None:
                print(f"❌ Failed to open DEM for verification")
                return
            
            # Get geotransform and calculate extent
            geotransform = dataset.GetGeoTransform()
            width = dataset.RasterXSize
            height = dataset.RasterYSize
            
            if geotransform:
                origin_x = geotransform[0]
                origin_y = geotransform[3]
                pixel_width = geotransform[1]
                pixel_height = geotransform[5]
                
                # Calculate extent
                west = origin_x
                east = origin_x + width * pixel_width
                north = origin_y
                south = origin_y + height * pixel_height
                
                print(f"   west: {west}")
                print(f"   east: {east}")
                print(f"   north: {north}")
                print(f"   south: {south}")
                print(f"   rows: {height}")
                print(f"   cols: {width}")
                print(f"   nsres: {abs(pixel_height)}")
                print(f"   ewres: {abs(pixel_width)}")
                
                # Step 3: Compare values
                print("\n🔍 Comparison (GRASS vs DEM):")
                
                # Extract numeric values from GRASS region
                try:
                    grass_west = float(grass_info.get('west', '0'))
                    grass_east = float(grass_info.get('east', '0'))
                    grass_north = float(grass_info.get('north', '0'))
                    grass_south = float(grass_info.get('south', '0'))
                    grass_rows = int(grass_info.get('rows', '0'))
                    grass_cols = int(grass_info.get('cols', '0'))
                    grass_nsres = float(grass_info.get('nsres', '0'))
                    grass_ewres = float(grass_info.get('ewres', '0'))
                    
                    # Tolerance for floating point comparison
                    tolerance = 0.01
                    
                    def compare_values(name, grass_val, dem_val, tolerance=tolerance):
                        diff = abs(grass_val - dem_val)
                        status = "✅" if diff <= tolerance else "❌"
                        print(f"   {name:<8} GRASS: {grass_val:>12.2f} | DEM: {dem_val:>12.2f} | Diff: {diff:>8.2f} {status}")
                        return diff <= tolerance
                    
                    all_match = True
                    all_match &= compare_values("West", grass_west, west)
                    all_match &= compare_values("East", grass_east, east)
                    all_match &= compare_values("North", grass_north, north)
                    all_match &= compare_values("South", grass_south, south)
                    all_match &= compare_values("NSRes", grass_nsres, abs(pixel_height))
                    all_match &= compare_values("EWRes", grass_ewres, abs(pixel_width))
                    
                    # Compare integer values
                    rows_match = grass_rows == height
                    cols_match = grass_cols == width
                    
                    print(f"   {'Rows':<8} GRASS: {grass_rows:>12d} | DEM: {height:>12d} | Match: {'✅' if rows_match else '❌'}")
                    print(f"   {'Cols':<8} GRASS: {grass_cols:>12d} | DEM: {width:>12d} | Match: {'✅' if cols_match else '❌'}")
                    
                    all_match &= rows_match
                    all_match &= cols_match
                    
                    if all_match:
                        print("\n🎉 Perfect match! GRASS region exactly matches DEM coordinates.")
                    else:
                        print("\n⚠️  Mismatch detected between GRASS region and DEM coordinates.")
                        
                except (ValueError, KeyError) as e:
                    print(f"❌ Error parsing GRASS region values: {e}")
                
            else:
                print(f"❌ Could not get DEM geotransform")
            
            dataset = None  # Close dataset
            
        else:
            print(f"❌ Failed to get GRASS region info:")
            if result.stderr:
                print(f"   stderr: {result.stderr}")
            if result.stdout:
                print(f"   stdout: {result.stdout}")
    
    except Exception as e:
        print(f"❌ Error during verification: {str(e)}")
        traceback.print_exc()


def import_dem_to_grass(dem_file_path, grass_session, output_name=None):
    """
    Import DEM raster file into GRASS GIS using r.in.gdal.
    
    Args:
        dem_file_path (str): Path to the DEM file to import
        grass_session (dict): GRASS session info from grass_setUp()
        output_name (str, optional): Name for the imported raster in GRASS. 
                                   If None, will be generated from DEM filename.
        
    Returns:
        str: Full GRASS raster name with mapset (e.g., "dem_6603_2_10m_z32@auto_20250710_0747") or None if failed
    """
    # Generate output name from DEM filename if not provided
    if output_name is None:
        dem_basename = os.path.splitext(os.path.basename(dem_file_path))[0]
        # Replace any problematic characters for GRASS naming
        output_name = f"dem_{dem_basename}".replace('-', '_').replace(' ', '_')
    
    print(f"📥 Importing DEM to GRASS GIS...")
    
    try:
        grass_exec = grass_session.get('grass_executable', GRASS_EXECUTABLE)

        # Ensure DEM file exists and use absolute path
        dem_file_path = os.path.abspath(dem_file_path)
        if not os.path.exists(dem_file_path):
            print(f"❌ DEM file not found: {dem_file_path}")
            return None
        
        # Import DEM to GRASS using r.in.gdal with --exec pattern
        grass_cmd = [
            grass_exec,
            r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.in.gdal",
            f"input={dem_file_path}",
            f"output={output_name}",
            "-o",
            "--overwrite"
        ]
        
        # Execute r.in.gdal with GRASS session
        result = subprocess.run(
            grass_cmd, 
            capture_output=True, 
            text=True, 
            env=grass_session['env'],
            timeout=300
        )
        
        if result.returncode == 0:
            print("✅ DEM imported successfully to GRASS")
            
            # Set region to imported raster extent but maintain configured resolution
            resolution = grass_session.get('resolution', 100)  # Default to 100m if not specified
            region_raster_cmd = [
                grass_exec,
                r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
                os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
                "--exec", "g.region",
                f"raster={output_name}",
                f"res={resolution}",
                "-a",
                "-p"
            ]
            
            subprocess.run(
                region_raster_cmd,
                capture_output=True,
                text=True,
                env=grass_session['env'],
                timeout=30
            )
            
            # Verify the imported raster
            info_cmd = [
                grass_exec,
                r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
                os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
                "--exec", "r.info",
                f"map={output_name}"
            ]
            
            subprocess.run(
                info_cmd,
                capture_output=True,
                text=True,
                env=grass_session['env'],
                timeout=30
            )
            
            # Return full GRASS layer name with mapset
            grass_layer_full = f"{output_name}@{grass_session['mapset']}"
            return grass_layer_full
            
        else:
            print(f"❌ DEM import failed: r.in.gdal error (return code: {result.returncode})")
            return None
            
    except subprocess.TimeoutExpired:
        print("❌ DEM import failed: r.in.gdal timed out")
        return None
    except Exception as e:
        print(f"❌ DEM import error: {str(e)}")
        return None


def sunmask(grass_session, dem_layer_name, output_name=None, file_info=None, custom_output_dir=None):
    """
    Run r.sunmask on the imported DEM layer in GRASS GIS.
    
    Args:
        grass_session (dict): GRASS session info from grass_setUp()
        dem_layer_name (str): Name of the DEM layer in GRASS (e.g., "dem_6603_2_10m_z32@auto_20250710_0747")
        output_name (str, optional): Name for the output sunmask raster in GRASS.
                                   If None, will be generated from DEM layer name.
        file_info (dict, optional): Dictionary with 'current' and 'total' file counts for progress display
        custom_output_dir (str, optional): Custom output directory for the GeoTIFF file.
                                         If None, uses default sunmaskRes directory.
        
    Returns:
        dict: Dictionary with 'grass_layer' (full GRASS layer name) and 'output_file' (path to exported GeoTIFF) or None if failed
    """
    # Generate output name from DEM layer name if not provided
    if output_name is None:
        # Extract base name from DEM layer (remove @mapset if present)
        dem_base = dem_layer_name.split('@')[0] if '@' in dem_layer_name else dem_layer_name
        # Replace 'dem_' with 'sunmask_' to create unique sunmask name
        if dem_base.startswith('dem_'):
            output_name = dem_base.replace('dem_', 'sunmask_', 1)
        else:
            output_name = f"sunmask_{dem_base}"
    
    print(f"☀️ Running r.sunmask on DEM layer...")
    
    try:
        grass_exec = grass_session.get('grass_executable', GRASS_EXECUTABLE)

        # Set region to the imported DEM raster
        if '@' in dem_layer_name:
            elevation_layer = dem_layer_name.split('@')[0]
        else:
            elevation_layer = dem_layer_name
        
        # Set region to the imported DEM raster extent but maintain configured resolution
        resolution = grass_session.get('resolution', 100)  # Default to 100m if not specified
        region_cmd = [
            grass_exec,
            r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "g.region",
            f"raster={elevation_layer}",
            f"res={resolution}",
            "-a",
            "-p"
        ]
        
        subprocess.run(
            region_cmd,
            capture_output=True,
            text=True,
            env=grass_session['env'],
            timeout=30
        )
        
        # Run r.sunmask with specified date and time
        sunmask_cmd = [
            grass_exec,
            r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.sunmask",
            f"elevation={elevation_layer}",
            "year=2024",
            "month=05",
            "day=07",
            "hour=05",
            "minute=45",
            "second=0",
            "timezone=2",
            f"output={output_name}",
            "--overwrite"
        ]
        
        # Start progress bar in background thread
        progress_dict = {'completed': False, 'error': False, 'start_time': time.time()}
        progress_thread = threading.Thread(target=progress_bar_thread, args=(progress_dict, 120, file_info))
        progress_thread.daemon = True
        progress_thread.start()
        
        # Execute r.sunmask with GRASS session
        result = subprocess.run(
            sunmask_cmd, 
            capture_output=True, 
            text=True, 
            env=grass_session['env'],
            timeout=1200
        )
        
        # Stop progress bar
        if result.returncode == 0:
            progress_dict['completed'] = True
        else:
            progress_dict['error'] = True
        
        time.sleep(1)
        print("\r" + " " * 80 + "\r", end="")
        
        if result.returncode == 0:
            print(f"✅ r.sunmask completed successfully")
            
            # Verify the output raster
            info_cmd = [
                grass_exec,
                r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
                os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
                "--exec", "r.info",
                f"map={output_name}"
            ]
            
            subprocess.run(
                info_cmd,
                capture_output=True,
                text=True,
                env=grass_session['env'],
                timeout=30
            )
            
            # Export sunmask to GeoTIFF file
            if custom_output_dir:
                output_dir = custom_output_dir
            else:
                output_dir = r"C:\Users\Kenne\Dev\oggeosint\Qgis\sunmaskRes"
                output_dir = r"C:\Users\Kenne\Dev\falkeblikk\Qgis\sunmaskRes"
            os.makedirs(output_dir, exist_ok=True)
            
            # Generate output filename
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            dem_identifier = output_name.replace('sunmask_', '').replace('_', '')
            output_filename = f"sunmask_{dem_identifier}_2024_05_07_0545_{timestamp}.tif"
            output_path = os.path.join(output_dir, output_filename)
            
            # Create a properly scaled version for visualization
            scaled_output_name = f"{output_name}_scaled"

            # Use r.mapcalc to scale values: shadows=255 (black), sunlight=0 (white)
            mapcalc_cmd = [
                grass_exec,
                r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
                os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
                "--exec", "r.mapcalc",
                f"expression={scaled_output_name} = if({output_name} == 0, 0, 255)",
                "--overwrite"
            ]
            subprocess.run(mapcalc_cmd, capture_output=True, text=True, env=grass_session['env'], timeout=60)

            # Export the scaled version using r.out.gdal
            export_cmd = [
                grass_exec,
                r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
                os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
                "--exec", "r.out.gdal",
                f"input={scaled_output_name}",
                f"output={output_path}",
                "format=GTiff",
                "type=Byte",
                "createopt=COMPRESS=LZW,TILED=YES,NBITS=8,PHOTOMETRIC=MINISBLACK",
                "--overwrite"
            ]

            export_result = subprocess.run(
                export_cmd,
                capture_output=True,
                text=True,
                env=grass_session['env'],
                timeout=120
            )
            
            if export_result.returncode == 0:
                print("✅ Sunmask exported successfully to GeoTIFF")
                
                # Verify the exported file exists
                if os.path.exists(output_path):
                    file_size = os.path.getsize(output_path) / (1024 * 1024)
                    print(f"✅ Exported file verified: {output_path} ({file_size:.2f} MB)")
            else:
                # Try to export the original unscaled version as fallback
                fallback_cmd = [
                    grass_exec,
                    r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\grass84.bat",
                    os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
                    "--exec", "r.out.gdal",
                    f"input={output_name}",
                    f"output={output_path}",
                    "format=GTiff",
                    "type=Byte",
                    "createopt=PHOTOMETRIC=MINISBLACK",
                    "--overwrite"
                ]
                
                fallback_result = subprocess.run(
                    fallback_cmd,
                    capture_output=True,
                    text=True,
                    env=grass_session['env'],
                    timeout=120
                )
                
                if fallback_result.returncode == 0 and os.path.exists(output_path):
                    file_size = os.path.getsize(output_path) / (1024 * 1024)
                    print(f"✅ Fallback export successful: {output_path} ({file_size:.2f} MB)")
            
            # Return both GRASS layer name and output file path
            sunmask_layer_full = f"{output_name}@{grass_session['mapset']}"
            
            # Perform cleanup of GRASS location after successful export
            cleanup_grass_location(grass_session, output_path)
            
            return {
                'grass_layer': sunmask_layer_full,
                'output_file': output_path
            }
            
        else:
            print(f"❌ r.sunmask failed (return code: {result.returncode})")
            cleanup_on_error(grass_session, f"r.sunmask failed with return code: {result.returncode}")
            return None
            
    except subprocess.TimeoutExpired:
        progress_dict['error'] = True
        time.sleep(1)
        print("\r" + " " * 80 + "\r", end="")
        print("❌ r.sunmask failed: calculation timed out")
        cleanup_on_error(grass_session, "r.sunmask calculation timed out")
        return None
    except Exception as e:
        progress_dict['error'] = True
        time.sleep(1)
        print("\r" + " " * 80 + "\r", end="")
        print(f"❌ Sunmask calculation error: {str(e)}")
        cleanup_on_error(grass_session, f"Exception during sunmask calculation: {str(e)}")
        return None
    finally:
        # Ensure progress thread is properly terminated
        if 'progress_thread' in locals() and progress_thread.is_alive():
            progress_dict['completed'] = True
            progress_dict['error'] = True
            progress_thread.join(timeout=1)


def progress_bar_thread(progress_dict, total_seconds, file_info=None):
    """
    Background thread to display progress bar for r.sunmask calculation.
    
    Args:
        progress_dict (dict): Shared dictionary to control progress
        total_seconds (int): Estimated total time in seconds (default: 120 = 2 minutes)
        file_info (dict, optional): Dictionary with 'current' and 'total' file counts
    """
    # Realistic phases for r.sunmask calculation (2-minute estimate)
    phases = [
        ("Initializing sunmask calculation", 5),
        ("Reading elevation data and setting region", 10),
        ("Calculating solar position and parameters", 8),
        ("Computing sun angles and shadow geometry", 12),
        ("Processing terrain shadows (main calculation)", 70),
        ("Generating final shadow mask", 10),
        ("Writing output raster to disk", 5)
    ]
    
    start_time = time.time()
    current_progress = 0
    phase_index = -1
    current_phase = "Starting calculation..."
    last_update_time = start_time
    
    # Print initial phase
    if file_info:
        sys.stdout.write(f"   📊 Files done: {file_info['current'] - 1} / {file_info['total']} | {current_phase}\n")
        sys.stdout.flush()
    else:
        sys.stdout.write(f"   📊 {current_phase}\n")
        sys.stdout.flush()
    
    # Track if we've started showing the progress bar yet
    progress_bar_started = False
    
    while not progress_dict.get('completed', False) and not progress_dict.get('error', False):
        current_time = time.time()
        elapsed = current_time - start_time
        
        # Update only every 0.5 seconds to reduce flickering
        if current_time - last_update_time < 0.5:
            time.sleep(0.1)
            continue
        
        last_update_time = current_time
        
        # Calculate progress based on phases
        cumulative_time = 0
        new_phase_index = phase_index
        
        for i, (phase_name, phase_duration) in enumerate(phases):
            if elapsed >= cumulative_time and elapsed < cumulative_time + phase_duration:
                phase_progress = (elapsed - cumulative_time) / phase_duration
                current_progress = ((cumulative_time + (elapsed - cumulative_time)) / total_seconds) * 100
                current_phase = phase_name
                new_phase_index = i
                break
            cumulative_time += phase_duration
        
        # Print phase change message
        if new_phase_index != phase_index and new_phase_index >= 0:
            phase_index = new_phase_index
            if file_info:
                sys.stdout.write(f"\r\033[K   📊 Files done: {file_info['current'] - 1} / {file_info['total']} | {current_phase}...")
                sys.stdout.flush()
                progress_bar_started = True
            else:
                sys.stdout.write(f"\r\033[K   📊 {current_phase}...")
                sys.stdout.flush()
                progress_bar_started = True
        
        # After all phases, show that we're still working but near completion
        if elapsed >= total_seconds:
            current_progress = 95 + min((elapsed - total_seconds) / 60, 4)  # Slowly increase from 95% to 99% over extra minute
            current_phase = "Finalizing calculation (may take extra time for complex terrain)"
        
        # Cap progress at 99% until actual completion
        current_progress = min(current_progress, 99.0)
        
        # Display progress bar
        bar_width = 40
        filled_width = int(bar_width * current_progress / 100)
        bar = "█" * filled_width + "░" * (bar_width - filled_width)
        
        # Add animated indicator for active processing
        spinner_chars = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        spinner_idx = int(elapsed * 2) % len(spinner_chars)
        spinner = spinner_chars[spinner_idx]
        
        # Show elapsed time
        elapsed_str = f"{int(elapsed//60):02d}:{int(elapsed%60):02d}"
        
        # Estimate remaining time
        if current_progress > 5:
            estimated_total = elapsed / (current_progress / 100)
            remaining = max(0, estimated_total - elapsed)
            remaining_str = f"~{int(remaining//60):02d}:{int(remaining%60):02d}"
        else:
            remaining_str = "??:??"
        
        # Prepare file progress string if available
        file_progress_str = ""
        if file_info:
            file_progress_str = f"Files done: {file_info['current'] - 1} / {file_info['total']} | "
        
        # Clear the line and print progress bar
        sys.stdout.write(f"\r\033[K   {spinner} [{bar}] {current_progress:.1f}% | {file_progress_str}{elapsed_str} elapsed | {remaining_str} remaining")
        sys.stdout.flush()
        
        time.sleep(0.5)
    
    # Final progress update
    elapsed = time.time() - start_time
    elapsed_str = f"{int(elapsed//60):02d}:{int(elapsed%60):02d}"
    
    if progress_dict.get('completed', False):
        bar = "█" * bar_width
        file_progress_str = ""
        if file_info:
            file_progress_str = f"Files done: {file_info['current']} / {file_info['total']} | "
        sys.stdout.write(f"\r\033[K   ✅ [{bar}] 100.0% | {file_progress_str}{elapsed_str} total | Sunmask calculation completed!\n")
        sys.stdout.flush()
    elif progress_dict.get('error', False):
        # Don't overwrite error messages, just add a newline if needed
        if not progress_dict.get('error_printed', False):
            sys.stdout.write(f"\r\033[K   ❌ [{bar[:filled_width]}{'░' * (bar_width-filled_width)}] {current_progress:.1f}% | {elapsed_str} | Calculation failed\n")
            sys.stdout.flush()
    
    # Thread cleanup
    return


def grass_cleanup(grass_session):
    """
    Clean up a GRASS session properly.
    """
    if not grass_session:
        return
    
    try:
        # If using GRASS Python API, call the session finish method
        if grass_session.get('use_api', False) and grass_session.get('session'):
            session = grass_session['session']
            if hasattr(session, 'finish'):
                session.finish()
            elif hasattr(session, '__exit__'):
                session.__exit__(None, None, None)
    except Exception:
        pass


def cleanup_grass_location(grass_session, output_file_path=None):
    """
    Clean up GRASS location directory after successful sunmask creation.
    """
    if not grass_session:
        return False
    
    location_path = grass_session.get('location_path')
    if not location_path:
        return False
    
    # Verify that the output file exists before cleanup (if path provided)
    if output_file_path and not os.path.exists(output_file_path):
        return False
    
    # Check if location directory exists
    if not os.path.exists(location_path):
        return True
    
    try:
        # Use shutil.rmtree to remove the entire directory tree
        shutil.rmtree(location_path)
        
        # Also try to remove the parent grassdb directory if it's empty
        grassdb_path = grass_session.get('gisdb')
        if grassdb_path and os.path.exists(grassdb_path):
            try:
                if not os.listdir(grassdb_path):
                    os.rmdir(grassdb_path)
            except OSError:
                pass
        
        return True
            
    except (PermissionError, Exception):
        return False


def cleanup_on_error(grass_session, error_message=""):
    """
    Clean up GRASS location directory when an error occurs during processing.
    """
    if grass_session:
        location_path = grass_session.get('location_path')
        if location_path and os.path.exists(location_path):
            try:
                shutil.rmtree(location_path)
            except Exception:
                pass


def send_error_notification(error_message, dem_file=None, context="Unknown"):
    """
    Send email notification when an error occurs during sunmask processing.
    
    Args:
        error_message (str): The error message to include
        dem_file (str, optional): Path to the DEM file being processed when error occurred
        context (str): Context where the error occurred (e.g., "GRASS setup", "DEM import", "Sunmask calculation")
    """
    try:
        subject = f"❌ Sunmask Processing Error - {context}"
        
        body = f"""An error occurred during sunmask processing:

❌ Error Context: {context}
🔍 Error Message: {error_message}

"""
        if dem_file:
            body += f"📁 DEM File: {os.path.basename(dem_file)}\n"
            body += f"📍 Full Path: {dem_file}\n\n"
        
        body += f"""⏰ Timestamp: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
💻 Computer: {os.environ.get('COMPUTERNAME', 'Unknown computer')}

This is an automated error notification from the Falke+Blikk Sunmask Processing System.

Best regards,
Falke+Blikk Error Monitoring System
"""
        
        # Send the error notification email (but don't let email errors break the main process)
        send_email(
            to_email='kennetholsen87@gmail.com',
            subject=subject,
            body=body
        )
        print(f"📧 Error notification email sent")
        
    except Exception as email_error:
        print(f"⚠️  Could not send error notification email: {email_error}")



if __name__ == "__main__":
    # Configuration
    DEFAULT_RESOLUTION = 50  # Resolution in meters
    
    # Import all DEM files
    dem_files = import_dem()
    grass_session = None
    successful_sunmasks = []  # Track successful sunmask calculations
    
    try:
        if not dem_files:
            print(f"\n❌ No DEM files found, exiting...")
            send_error_notification(
                error_message="No DEM files found in the specified directory or selected area",
                context="DEM File Discovery"
            )
            sys.exit(1)
        
        print(f"\n🚀 Starting sunmask processing for {len(dem_files)} Vestland DEM files...")
        print(f"⏱️  Estimated processing time: ~{len(dem_files) * 2} minutes (2 min per DEM)")
        print(f"📅 Date/Time for sunmask: 2024-05-07 05:45:00 (timezone +2)")
        print(f"📏 Resolution: {DEFAULT_RESOLUTION}m x {DEFAULT_RESOLUTION}m")
        print(f"💾 Output directory: C:\\Users\\Kenne\\Dev\\falkeblikk\\Qgis\\sunmaskRes")
        
        # Track batch statistics
        batch_start_time = datetime.datetime.now()
        skipped_count = 0
        failed_count = 0
        
        # Process each DEM file
        for i, dem_path in enumerate(dem_files, 1):
            # Calculate overall progress
            progress_percent = ((i-1) / len(dem_files)) * 100
            
            print(f"\n{'='*80}")
            print(f"🗺️  PROCESSING DEM {i}/{len(dem_files)} ({progress_percent:.1f}%): {os.path.basename(dem_path)}")
            print(f"📊 Batch Progress: {len(successful_sunmasks)} completed, {skipped_count} skipped, {failed_count} failed")
            print(f"{'='*80}")
            
            # Check if sunmask already exists for this DEM to prevent duplicates
            dem_basename = os.path.splitext(os.path.basename(dem_path))[0]
            output_dir = r"C:\Users\Kenne\Dev\falkeblikk\Qgis\sunmaskRes"
            
            # Look for existing sunmask files for this DEM
            existing_pattern = os.path.join(output_dir, f"sunmask*{dem_basename}*.tif")
            existing_files = glob.glob(existing_pattern)
            
            if existing_files:
                print(f"⚠️  Sunmask already exists for DEM '{dem_basename}':")
                for existing_file in existing_files:
                    print(f"   - {os.path.basename(existing_file)}")
                
                # Ask user if they want to skip or overwrite
                print(f"🤔 Choose action:")
                print(f"   [s] Skip this DEM (recommended to avoid duplicates)")
                print(f"   [o] Overwrite existing sunmask")
                print(f"   [a] Process anyway (will create additional sunmask)")
                
                # For automated processing, default to skip
                choice = 's'  # Default to skip to prevent duplicates
                print(f"   → Automatically choosing 's' (skip) to prevent duplicates")
                
                if choice.lower() == 's':
                    print(f"⏭️  Skipping DEM {i}/{len(dem_files)}: {os.path.basename(dem_path)}")
                    skipped_count += 1
                    continue
                elif choice.lower() == 'o':
                    print(f"🗑️  Will overwrite existing sunmask files for this DEM")
                    # Remove existing files
                    for existing_file in existing_files:
                        try:
                            os.remove(existing_file)
                            print(f"   Removed: {os.path.basename(existing_file)}")
                        except Exception as e:
                            print(f"   ❌ Could not remove {existing_file}: {e}")
                else:  # choice == 'a'
                    print(f"⚠️  Processing anyway - this will create additional sunmask files")
            
            try:
                # Step 1: Set up GRASS environment for this DEM
                print(f"\n📍 Step 1: Setting up GRASS environment...")
                grass_session = grass_setUp(dem_path, resolution=DEFAULT_RESOLUTION)
                
                if not grass_session:
                    print(f"❌ GRASS setup failed for {os.path.basename(dem_path)}, skipping...")
                    # Note: grass_setUp handles its own cleanup when setup fails
                    send_error_notification(
                        error_message="GRASS GIS environment setup failed",
                        dem_file=dem_path,
                        context="GRASS Setup"
                    )
                    failed_count += 1
                    continue
                
                print(f"✅ GRASS setup successful!")
                print(f"   DEM file: {dem_path}")
                print(f"   GRASS database: {grass_session['gisdb']}")
                print(f"   Location: {grass_session['location']}")
                print(f"   Mapset: {grass_session['mapset']}")
                print(f"   Using API: {grass_session.get('use_api', False)}")
                
                # Verify GRASS region vs DEM coordinates
                verify_grass_region_vs_dem(grass_session, dem_path)
                
                # Step 2: Import DEM to GRASS
                print(f"\n📥 Step 2: Importing DEM to GRASS...")
                grass_dem_layer = import_dem_to_grass(dem_path, grass_session)
                
                if not grass_dem_layer:
                    print(f"❌ DEM import to GRASS failed for {os.path.basename(dem_path)}, skipping...")
                    # Clean up GRASS session on DEM import failure
                    cleanup_on_error(grass_session, "DEM import to GRASS failed")
                    send_error_notification(
                        error_message="Failed to import DEM file into GRASS GIS",
                        dem_file=dem_path,
                        context="DEM Import"
                    )
                    failed_count += 1
                    continue
                
                print(f"✅ DEM imported successfully: {grass_dem_layer}")
                
                # Step 3: Run sunmask calculation
                print(f"\n☀️ Step 3: Running sunmask calculation...")
                file_info = {'current': i, 'total': len(dem_files)}
                sunmask_result = sunmask(grass_session, grass_dem_layer, file_info=file_info)
                
                if sunmask_result:
                    print(f"✅ Sunmask calculation successful!")
                    print(f"   DEM file: {os.path.basename(dem_path)}")
                    print(f"   GRASS DEM layer: {grass_dem_layer}")
                    print(f"   GRASS sunmask layer: {sunmask_result['grass_layer']}")
                    print(f"   Date/Time: 2024-05-07 05:45:00 (timezone +2)")
                    successful_sunmasks.append({
                        'dem_file': dem_path,
                        'grass_dem_layer': grass_dem_layer,
                        'sunmask_layer': sunmask_result['grass_layer'],
                        'output_path': sunmask_result['output_file']  # Track the generated file
                    })
                        
                else:
                    print(f"❌ Sunmask calculation failed for {os.path.basename(dem_path)}")
                    # Increment failed count instead of returning
                    failed_count += 1
                    send_error_notification(
                        error_message='Sunmask calculation failed',
                        dem_file=dem_path,
                        context="Sunmask Calculation"
                    )
    
            except Exception as e:
                print(f"❌ Error processing DEM {os.path.basename(dem_path)}: {e}")
                traceback.print_exc()
                # Clean up GRASS session on general exception
                if 'grass_session' in locals() and grass_session:
                    cleanup_on_error(grass_session, f"Exception during DEM processing: {str(e)}")
                send_error_notification(
                    error_message=f"Unexpected error during processing: {str(e)}",
                    dem_file=dem_path,
                    context="General Processing"
                )
                failed_count += 1
                
            finally:
                # Clean up GRASS session for this DEM
                if grass_session:
                    grass_cleanup(grass_session)
                    grass_session = None
        
        # Summary of results
        print(f"\n{'='*80}")
        print(f"📊 PROCESSING SUMMARY")
        print(f"{'='*80}")
        print(f"   Total DEM files: {len(dem_files)}")
        print(f"   Successful sunmasks: {len(successful_sunmasks)}")
        print(f"   Skipped (duplicates): {skipped_count}")
        print(f"   Failed: {failed_count}")
        print(f"   Success rate: {(len(successful_sunmasks)/len(dem_files))*100:.1f}%")
        
        if successful_sunmasks:
            print(f"\n✅ Successfully processed sunmasks:")
            for i, result in enumerate(successful_sunmasks, 1):
                dem_name = os.path.basename(result['dem_file'])
                print(f"   {i}. {dem_name} → {result['sunmask_layer']}")
                print(f"      Output: {os.path.basename(result['output_file'])}")
        
        if len(successful_sunmasks) < len(dem_files):
            failed_files = [dem for dem in dem_files if not any(os.path.basename(dem) == os.path.basename(result['dem_file']) for result in successful_sunmasks)]
            print(f"\n❌ Failed to process:")
            for dem in failed_files:
                print(f"   - {os.path.basename(dem)}")

    except KeyboardInterrupt:
        print("\n⚠️  Process interrupted by user")
        sys.exit(1)
        
           
    except Exception as e:
        print(f"\n❌ Unexpected error in main workflow: {e}")
        traceback.print_exc()
        sys.exit(1)
    
    finally:
        # Final cleanup
        if grass_session:
            grass_cleanup(grass_session)

    # Step 4: Load all generated sunmasks into QGIS project
    if successful_sunmasks and os.path.exists(r"C:\Users\Kenne\Dev\falkeblikk\Qgis\sunmaskRes"):
        print(f"\n{'='*80}")
        print("📋 Step 4: Loading all sunmasks into QGIS project...")
        print(f"{'='*80}")
        
        qgs = None
        try:
            # Initialize QGIS environment
            print("🔧 Initializing QGIS environment...")
            qgs = initialize_qgis_application()
            if not qgs:
                print("❌ Cannot initialize QGIS environment")
                print("💡 QGIS functionality skipped - sunmask files are available at:")
                print(f"   C:\\Users\\Kenne\\Dev\\falkeblikk\\Qgis\\sunmaskRes")
            else:
                print("✅ QGIS environment initialized successfully")
                
                # Configuration paths
                project_path = r"C:\Users\Kenne\Dev\falkeblikk\geosint.qgz"
                group_name = "Sunmask Layers"
                
                # Verify project file exists
                if not os.path.exists(project_path):
                    print(f"❌ QGIS project file not found: {project_path}")
                    print("💡 Make sure the geosint.qgz project file exists")
                    print("💡 Sunmask files are available at:")
                    print(f"   C:\\Users\\Kenne\\Dev\\falkeblikk\\Qgis\\sunmaskRes")
                else:
                    # Load the QGIS project
                    project = load_project(project_path)
                    if not project:
                        print("❌ Cannot load QGIS project")
                        print("💡 Sunmask files are available at:")
                        print(f"   C:\\Users\\Kenne\\Dev\\falkeblikk\\Qgis\\sunmaskRes")
                    else:
                        print(f"✅ QGIS project loaded successfully")
                        
                        # Set up layer group for sunmask layers
                        group = setup_layer_group(project, group_name)
                        if not group:
                            print("❌ Cannot create layer group")
                        else:
                            print(f"✅ Layer group '{group_name}' created/found")
                            
                            # Add only the newly generated sunmask files
                            if successful_sunmasks:
                                added_layers = 0
                                try:
                                    from qgis.core import QgsRasterLayer
                                    
                                    # Add each newly generated sunmask file as a layer
                                    for result in successful_sunmasks:
                                        sunmask_file = result['output_file']
                                        
                                        # Skip if file doesn't exist
                                        if not os.path.exists(sunmask_file):
                                            print(f"⚠️  Skipping missing file: {os.path.basename(sunmask_file)}")
                                            continue
                                            
                                        try:
                                            # Extract DEM identifier from filename for layer naming
                                            filename = os.path.basename(sunmask_file)
                                            # Create more descriptive layer name
                                            dem_basename = os.path.splitext(os.path.basename(result['dem_file']))[0]
                                            layer_name = f"Sunmask_{dem_basename}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
                                            
                                            # Check if any layer for this DEM already exists in the group (robust duplicate prevention)
                                            existing_layers = [child.layer().name() for child in group.children() if hasattr(child, 'layer') and child.layer()]
                                            dem_pattern = f"Sunmask_{dem_basename}"
                                            
                                            # Check if any existing layer starts with the DEM pattern
                                            existing_for_dem = [layer for layer in existing_layers if layer.startswith(dem_pattern)]
                                            if existing_for_dem:
                                                print(f"⚠️  Sunmask layer for DEM '{dem_basename}' already exists:")
                                                for existing in existing_for_dem:
                                                    print(f"     - {existing}")
                                                print(f"   Skipping duplicate to prevent multiple layers for same DEM...")
                                                continue
                                            
                                            # Create raster layer
                                            raster_layer = QgsRasterLayer(sunmask_file, layer_name)
                                            
                                            if raster_layer.isValid():
                                                # Add layer to the group
                                                project.addMapLayer(raster_layer, False)
                                                group.addLayer(raster_layer)
                                                added_layers += 1
                                                print(f"✅ Added sunmask layer: {layer_name}")
                                                print(f"   File: {os.path.basename(sunmask_file)}")
                                            else:
                                                print(f"❌ Could not create valid raster layer from: {sunmask_file}")
                                                
                                        except Exception as layer_e:
                                            print(f"❌ Error adding layer {sunmask_file}: {layer_e}")
                                    
                                    if added_layers > 0:
                                        # Save project
                                        try:
                                            project.write()
                                            print(f"✅ Project saved with {added_layers} new sunmask layers")
                                        except Exception as e:
                                            print(f"⚠️  Warning: Could not save project: {e}")
                                    else:
                                        print("ℹ️  No new sunmask layers were added (may already exist)")
                                        
                                except ImportError as e:
                                    print(f"❌ Could not import QGIS classes: {e}")
                                    print("💡 Sunmask files are available for manual loading:")
                                    for result in successful_sunmasks:
                                        print(f"   {result['output_file']}")
                            else:
                                print("ℹ️  No new sunmask files to add to project")
                            
        except Exception as e:
            print(f"❌ Error during QGIS integration: {e}")
            print("💡 Sunmask calculations completed successfully, but QGIS integration failed")
            print("   You can manually load the sunmask files into QGIS:")
            print(f"   C:\\Users\\Kenne\\Dev\\falkeblikk\\Qgis\\sunmaskRes")
            
        finally:
            # Clean up QGIS resources
            if qgs:
                try:
                    qgs.exitQgis()
                    print("✅ QGIS resources cleaned up")
                except Exception as e:
                    print(f"⚠️  Error during QGIS cleanup: {e}")

        # Final completion message with batch statistics
        batch_end_time = datetime.datetime.now()
        batch_duration = batch_end_time - batch_start_time
        total_processed = len(successful_sunmasks)
        total_files = len(dem_files)

        print(f"\n🎉 Vestland DEM Sunmask workflow completed!")
        print(f"📊 Batch Statistics:")
        print(f"   Total DEM files: {total_files}")
        print(f"   Successfully processed: {total_processed}")
        print(f"   Skipped (duplicates): {skipped_count}")
        print(f"   Failed: {failed_count}")
        print(f"   Success rate: {(total_processed/total_files)*100:.1f}%")
        print(f"   Total processing time: {batch_duration}")
        print(f"   Average time per DEM: {batch_duration/max(1, total_processed)}")
        print(f"🧹 Cleanup: GRASS temporary locations automatically removed after each successful calculation")
        print(f"💾 Generated files are available at:")
        print(f"   C:\\Users\\Kenne\\Dev\\falkeblikk\\Qgis\\sunmaskRes")
        if successful_sunmasks:
            print(f"🌄 Successfully processed {len(successful_sunmasks)} DEM files:")
            for result in successful_sunmasks:
                print(f"   - {os.path.basename(result['dem_file'])}")

        # Send email notification about completion
        print(f"\n📧 Sending completion notification email...")
        try:
            # Determine the area name from the batch processing 
            area_name = "Norwegian Region"  # Default fallback
            
            # Try to extract area information from DEM files
            if successful_sunmasks:
                # Simple heuristic to determine region from DEM filenames
                first_dem = os.path.basename(successful_sunmasks[0]['dem_file'])
                if any(name in first_dem.lower() for name in ['vestland', 'vest']):
                    area_name = "Vestland"
                elif any(name in first_dem.lower() for name in ['rogaland', 'roga']):
                    area_name = "Rogaland"
                elif any(name in first_dem.lower() for name in ['agder']):
                    area_name = "Agder"
                elif any(name in first_dem.lower() for name in ['telemark', 'tele']):
                    area_name = "Telemark"
                elif any(name in first_dem.lower() for name in ['buskerud', 'busk']):
                    area_name = "Buskerud"
                elif any(name in first_dem.lower() for name in ['oslo', 'akers', 'vestfold', 'ostfold']):
                    area_name = "Oslo/Akershus/Vestfold/Østfold"
                elif any(name in first_dem.lower() for name in ['more', 'romsdal']):
                    area_name = "Møre og Romsdal"
                elif any(name in first_dem.lower() for name in ['trondelag', 'trond']):
                    area_name = "Trøndelag"
                elif any(name in first_dem.lower() for name in ['innlandet', 'innl']):
                    area_name = "Innlandet"
            
            # Create email subject and body
            subject = f"🌄 Sunmask Processing Completed - {area_name}"
            
            body = f"""Sunmask processing has been completed successfully!

📊 Batch Statistics:
• Total DEM files: {total_files}
• Successfully processed: {total_processed}
• Skipped (duplicates): {skipped_count}
• Failed: {failed_count}
• Success rate: {(total_processed/total_files)*100:.1f}%
• Total processing time: {batch_duration}
• Average time per DEM: {batch_duration/max(1, total_processed)}

🌄 Successfully processed DEM files:"""
            
            if successful_sunmasks:
                body += "\n"
                for result in successful_sunmasks:
                    body += f"   • {os.path.basename(result['dem_file'])}\n"
            
            body += f"""
💾 Generated files are available at:
   C:\\Users\\Kenne\\Dev\\falkeblikk\\Qgis\\sunmaskRes

🧹 GRASS temporary locations have been automatically cleaned up.

Date/Time: {batch_end_time.strftime('%Y-%m-%d %H:%M:%S')}
Processing completed on: {os.environ.get('COMPUTERNAME', 'Unknown computer')}

Best regards,
Falke+Blikk Sunmask Processing System
"""
            
            # Send the email
            email_success = send_email(
                to_email='kennetholsen87@gmail.com',
                subject=subject,
                body=body
            )
            
            if email_success:
                print(f"✅ Completion notification email sent successfully!")
            else:
                print(f"⚠️  Failed to send completion notification email")
                
        except Exception as e:
            print(f"⚠️  Error sending completion notification email: {e}")
            print(f"   Processing completed successfully, but email notification failed")

