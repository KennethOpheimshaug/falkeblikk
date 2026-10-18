r"""
Parallel Sunmask Processing Script
=================================

This script processes multiple DEM files concurrently using threading to calculate sunmasks.
It's designed to work with the QGIS Python environment and GRASS GIS.

Key Features:
- Uses ThreadPoolExecutor instead of multiprocessing for better QGIS compatibility
- Creates unique GRASS locations for each thread to avoid conflicts
- Limits concurrent threads to 4 for GRASS GIS stability
- Provides real-time progress feedback
- Handles errors gracefully with notifications

Usage:
    C:\\OSGeo4W\\bin\\python-qgis-ltr.bat .\\sunmask_parallel.py

Requirements:
- QGIS with GRASS GIS integration
- sunmaskV2.py module with all dependencies
- DEM files accessible via import_dem() function

Threading vs Multiprocessing:
- Threading chosen over multiprocessing due to QGIS Python environment limitations
- Each thread gets a unique GRASS location to prevent database conflicts
- Limited to 3 concurrent threads to avoid overwhelming GRASS GIS
"""

import os
import sys
import time
import uuid
import threading
import datetime
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from sunmaskV2 import (
    import_dem,
    grass_setUp,
    import_dem_to_grass,
    sunmask,
    send_error_notification,
    cleanup_on_error,
    cleanup_grass_location,
)
repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)
utils_path = os.path.join(repo_root, 'Utils')
if utils_path not in sys.path:
    sys.path.append(utils_path)
from Utils import utils
from Utils.gis_tools import initialize_qgis_application, load_project, setup_layer_group
from Utils.email_sender import send_email
from Utils.paths import QGIS_PROJECT_FILE, QGIS_SUNMASK_RESULTS_DIR


DEFAULT_DEM_DIRECTORY = r"C:\Users\Kenne\Downloads\DTM10 UTM32"
DEFAULT_SUNMASK_OUTPUT_DIR = QGIS_SUNMASK_RESULTS_DIR
DEFAULT_QGIS_PROJECT_PATH = QGIS_PROJECT_FILE
DEFAULT_QGIS_GROUP_NAME = "Sunmask Layers"
DEFAULT_SUNMASK_YEAR = 2026
DEFAULT_SUNMASK_DATE = date(DEFAULT_SUNMASK_YEAR, 5, 7)
DEFAULT_SUNMASK_HOUR = 5
DEFAULT_SUNMASK_MINUTE = 45
DEFAULT_SUNMASK_SECOND = 0
DEFAULT_SUNMASK_TIMEZONE = 2
DEFAULT_SUNMASK_RESOLUTION = 100
DEFAULT_SUNMASK_CONFIG = {
    'year': DEFAULT_SUNMASK_YEAR,
    'month': DEFAULT_SUNMASK_DATE.month,
    'day': DEFAULT_SUNMASK_DATE.day,
    'hour': DEFAULT_SUNMASK_HOUR,
    'minute': DEFAULT_SUNMASK_MINUTE,
    'second': DEFAULT_SUNMASK_SECOND,
    'timezone': DEFAULT_SUNMASK_TIMEZONE,
    'resolution': DEFAULT_SUNMASK_RESOLUTION,
}


def build_default_sunmask_config() -> dict:
    """Return the default sunmask configuration used by the interactive picker."""
    return DEFAULT_SUNMASK_CONFIG.copy()


def prompt_for_sunmask_time(input_func=input, print_func=print, *, default_config: dict | None = None) -> tuple[int, int, int]:
    """Prompt for the sunmask time using a 24-hour clock including seconds."""
    resolved_default = default_config or build_default_sunmask_config()
    print_func("Sunmask time picker (24-hour clock)")
    hour = utils.prompt_for_numeric_choice(
        "Hour",
        minimum=0,
        maximum=23,
        default=resolved_default['hour'],
        input_func=input_func,
        print_func=print_func,
    )
    minute = utils.prompt_for_numeric_choice(
        "Minute",
        minimum=0,
        maximum=59,
        default=resolved_default['minute'],
        input_func=input_func,
        print_func=print_func,
    )
    second = utils.prompt_for_numeric_choice(
        "Second",
        minimum=0,
        maximum=59,
        default=resolved_default['second'],
        input_func=input_func,
        print_func=print_func,
    )
    return hour, minute, second


def prompt_for_sunmask_parameters(
    input_func=input,
    print_func=print,
    key_reader=None,
    clear_func=None,
    *,
    default_config: dict | None = None,
) -> dict | None:
    """Prompt for the sunmask date and time configuration."""
    resolved_default = default_config or build_default_sunmask_config()
    selected_date = utils.prompt_for_date(
        input_func=input_func,
        print_func=print_func,
        key_reader=key_reader,
        clear_func=clear_func,
        year=DEFAULT_SUNMASK_YEAR,
        title="Sunmask date picker",
        result_label="Using sunmask date",
        default_date=date(
            DEFAULT_SUNMASK_YEAR,
            resolved_default['month'],
            resolved_default['day'],
        ),
    )
    if not selected_date:
        return None

    hour, minute, second = prompt_for_sunmask_time(
        input_func=input_func,
        print_func=print_func,
        default_config=resolved_default,
    )

    selected_date_value = datetime.datetime.strptime(selected_date, "%d.%m.%Y")
    return {
        'year': selected_date_value.year,
        'month': selected_date_value.month,
        'day': selected_date_value.day,
        'hour': hour,
        'minute': minute,
        'second': second,
        'timezone': DEFAULT_SUNMASK_TIMEZONE,
        'resolution': resolved_default.get('resolution', DEFAULT_SUNMASK_RESOLUTION),
    }


def build_sunmask_output_filename(dem_path: str, sunmask_config: dict) -> str:
    """Build a deterministic output filename for a configurable sunmask result."""
    dem_basename = os.path.splitext(os.path.basename(dem_path))[0]
    timestamp = (
        f"{sunmask_config['month']:02d}{sunmask_config['day']:02d}_"
        f"{sunmask_config['hour']:02d}{sunmask_config['minute']:02d}{sunmask_config['second']:02d}"
    )
    return f"{dem_basename}_{timestamp}.tif"


def format_county_group_name(selected_area: str | None) -> str:
    """Convert the selected area key into a display-friendly county subgroup name."""
    area_name = (selected_area or "Unknown area").strip()
    if not area_name:
        return "Unknown area"
    return area_name.replace("_", " ").title()


def build_sunmask_layer_name(sunmask_config: dict) -> str:
    """Build the requested daymonth_hourminute layer name."""
    return (
        f"{sunmask_config['day']:02d}{sunmask_config['month']:02d}_"
        f"{sunmask_config['hour']:02d}{sunmask_config['minute']:02d}"
    )


def get_or_create_subgroup(parent_group, subgroup_name: str):
    """Return an existing child group or create it under the parent group."""
    for child in parent_group.children():
        child_name = child.name() if hasattr(child, "name") else None
        if child_name == subgroup_name:
            return child
    return parent_group.addGroup(subgroup_name)


def layer_group_contains_source(layer_group, raster_path: str) -> bool:
    """Return True if a layer group already contains the same raster source path."""
    normalized_raster_path = os.path.abspath(raster_path)
    for child in layer_group.children():
        layer = child.layer() if hasattr(child, "layer") else None
        if not layer:
            continue
        source = layer.source() if hasattr(layer, "source") else ""
        source_path = (source or "").split("|", 1)[0]
        if source_path and os.path.abspath(source_path) == normalized_raster_path:
            return True
    return False



def extract_sunmask_parameters():
    """
    Extract sunmask calculation parameters from the sunmaskV2.py sunmask function.
    This dynamically reads the actual parameters used in the r.sunmask command.
    
    Returns:
        dict: Dictionary containing sunmask parameters (year, month, day, hour, minute, second, timezone)
    """
    try:
        # Read the sunmaskV2.py file to extract the sunmask_cmd parameters
        current_dir = os.path.dirname(os.path.abspath(__file__))
        sunmask_v2_path = os.path.join(current_dir, 'sunmaskV2.py')
        
        if not os.path.exists(sunmask_v2_path):
            print(f"⚠️  Warning: Could not find sunmaskV2.py at {sunmask_v2_path}")
            # Return default values as fallback
            return {
                'year': DEFAULT_SUNMASK_YEAR, 'month': 5, 'day': 7,
                'hour': DEFAULT_SUNMASK_HOUR, 'minute': DEFAULT_SUNMASK_MINUTE,
                'second': DEFAULT_SUNMASK_SECOND, 'timezone': DEFAULT_SUNMASK_TIMEZONE
            }
        
        # Read the file and extract sunmask_cmd parameters
        with open(sunmask_v2_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find the sunmask_cmd construction
        import re
        
        # Extract each parameter using regex patterns
        patterns = {
            'year': r'"year=(\d+)"',
            'month': r'"month=(\d+)"',
            'day': r'"day=(\d+)"',
            'hour': r'"hour=(\d+)"',
            'minute': r'"minute=(\d+)"',
            'second': r'"second=(\d+)"',
            'timezone': r'"timezone=(\d+)"'
        }
        
        params = {}
        for param_name, pattern in patterns.items():
            match = re.search(pattern, content)
            if match:
                params[param_name] = int(match.group(1))
            else:
                print(f"⚠️  Warning: Could not extract {param_name} from sunmaskV2.py")
                # Set default values
                defaults = {
                    'year': DEFAULT_SUNMASK_YEAR,
                    'month': 5,
                    'day': 7,
                    'hour': DEFAULT_SUNMASK_HOUR,
                    'minute': DEFAULT_SUNMASK_MINUTE,
                    'second': DEFAULT_SUNMASK_SECOND,
                    'timezone': DEFAULT_SUNMASK_TIMEZONE,
                }
                params[param_name] = defaults.get(param_name, 0)
        
        print(f"📅 Extracted sunmask parameters: {params['year']}-{params['month']:02d}-{params['day']:02d} {params['hour']:02d}:{params['minute']:02d}:{params['second']:02d} (timezone +{params['timezone']})")
        return params
        
    except Exception as e:
        print(f"⚠️  Warning: Error extracting sunmask parameters: {e}")
        # Return default values as fallback
        return {
            'year': DEFAULT_SUNMASK_YEAR, 'month': 5, 'day': 7,
            'hour': DEFAULT_SUNMASK_HOUR, 'minute': DEFAULT_SUNMASK_MINUTE,
            'second': DEFAULT_SUNMASK_SECOND, 'timezone': DEFAULT_SUNMASK_TIMEZONE
        }

try:
    from dotenv import load_dotenv
    
    # Load .env file from the project root
    env_file_path = os.path.join(os.path.dirname(__file__), '..', '.env')
    env_file_path = os.path.abspath(env_file_path)
    
    if os.path.exists(env_file_path):
        load_dotenv(env_file_path)
        print(f"✅ Loading environment variables from: {env_file_path}")
    else:
        print(f"⚠️  .env file not found at: {env_file_path}")
        print("   Trying to load from current directory...")
        load_dotenv()  # Try to load from current directory
    
    email_user = os.getenv('EMAIL_USER')
    email_pass = os.getenv('EMAIL_PASS')
    
    if not email_user or not email_pass:
        print("⚠️  Warning: EMAIL_USER or EMAIL_PASS not found in environment variables")
        print("   Email functionality may not work properly without proper credentials")
        print(f"   EMAIL_USER: {'✅ Found' if email_user else '❌ Missing'}")
        print(f"   EMAIL_PASS: {'✅ Found' if email_pass else '❌ Missing'}")
        
        # If .env variables are missing, check if they might have quotes that need stripping
        if not email_user:
            raw_user = os.getenv('EMAIL_USER')
            if raw_user:
                # Try stripping quotes
                email_user = raw_user.strip("'\"")
                
        if not email_pass:
            raw_pass = os.getenv('EMAIL_PASS')
            if raw_pass:
                # Try stripping quotes
                email_pass = raw_pass.strip("'\"")
                
        # Final check after cleaning
        if email_user and email_pass:
            print("✅ Email credentials found after cleaning quotes")
            
    else:
        print("✅ Email credentials found in environment variables")
        # Clean any potential quotes from the values
        email_user = email_user.strip("'\"") if email_user else email_user
        email_pass = email_pass.strip("'\"") if email_pass else email_pass
        
except ImportError as e:
    print(f"⚠️  Warning: python-dotenv not available: {e}")
    print("   Using system environment variables only")
    
    # Try to get from system environment variables as fallback
    email_user = os.getenv('EMAIL_USER')
    email_pass = os.getenv('EMAIL_PASS')
    
    # Clean quotes if present
    if email_user:
        email_user = email_user.strip("'\"")
    if email_pass:
        email_pass = email_pass.strip("'\"")
    
    if email_user and email_pass:
        print("✅ Found email credentials in system environment variables")
    else:
        print("❌ No email credentials found in system environment variables")

def import_dem_with_area():
    """
    Import DEM files and capture the selected area name.
    
    Returns:
        tuple: (dem_files, selected_area) where dem_files is a list of DEM file paths
               and selected_area is the name of the selected geographic area
    """
    # Import the select_area_interactive function from sunmaskV2
    from sunmaskV2 import select_area_interactive
    
    print("🚀 Loading DEM area options...")
    area_name, dem_filenames = select_area_interactive()
    
    if dem_filenames is None:
        print("❌ No area selected. Exiting.")
        return [], None
    
    print(f"📁 Processing {area_name} area with {len(dem_filenames)} DEM files")
    
    # Now call the regular import_dem with the selected filenames
    dem_files = import_dem(dem_filenames)
    
    return dem_files, area_name

def send_success_notification(successful_count, total_count, elapsed_time, successful_results, sunmask_params):
    """
    Send email notification when all sunmask processing is completed successfully.
    
    Args:
        successful_count (int): Number of successfully processed DEMs
        total_count (int): Total number of DEMs attempted
        elapsed_time (float): Total processing time in seconds
        successful_results (list): List of successful result dictionaries
        sunmask_params (dict): Sunmask calculation parameters
    """
    try:
        subject = f"✅ Sunmask Processing Completed - {successful_count}/{total_count} files processed"
        
        body = f"""Sunmask processing has completed successfully:

✅ Success Rate: {successful_count}/{total_count} files ({(successful_count/total_count)*100:.1f}%)
⏱️  Total Processing Time: {elapsed_time:.2f} seconds (~{elapsed_time/60:.2f} minutes)
🧠 Processing Method: Parallel threading with {min(3, os.cpu_count() - 1 if os.cpu_count() > 1 else 1)} worker threads

📁 Output Directory: {DEFAULT_SUNMASK_OUTPUT_DIR}

Generated Sunmask Files:
"""
        
        for i, result in enumerate(successful_results, 1):
            dem_basename = os.path.splitext(os.path.basename(result['dem_file']))[0]
            output_filename = os.path.basename(result['output_file'])
            body += f"{i:2d}. {dem_basename} → {output_filename}\n"
        
        body += f"""
📊 Processing Details:
- Date/Time Used for Shadow Calculation: {sunmask_params['year']}-{sunmask_params['month']:02d}-{sunmask_params['day']:02d} {sunmask_params['hour']:02d}:{sunmask_params['minute']:02d}:{sunmask_params['second']:02d} (timezone +{sunmask_params['timezone']})
- Resolution: 100m grid
- Shadow Representation: Black = shadows, White = sunlight areas
- Output Format: Compressed GeoTIFF

🗺️  QGIS Integration:
- All successful sunmask layers have been added to the QGIS project
- Layers organized in "Sunmask layers" group
- Project automatically saved with new layers

⏰ Completion Timestamp: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
💻 Computer: {os.environ.get('COMPUTERNAME', 'Unknown computer')}

This is an automated success notification from the Falke+Blikk Sunmask Processing System.

Best regards,
Falke+Blikk Parallel Processing System
"""
        
        # Send the success notification email
        email_result = send_email(
            to_email='kennetholsen87@gmail.com',
            subject=subject,
            body=body
        )
        
        if email_result:
            print(f"📧 Success notification email sent successfully")
        else:
            print(f"❌ Failed to send success notification email")
        
    except Exception as email_error:
        print(f"⚠️  Could not send success notification email: {email_error}")
        print("   Processing completed successfully, but email notification failed")


def run_configurable_sunmask(grass_session, dem_layer_name, sunmask_config, output_name, output_filename):
    """
    Run r.sunmask with explicit time/date settings for a single DEM workflow.

    Args:
        grass_session (dict): GRASS session info from grass_setUp()
        dem_layer_name (str): Imported DEM raster name in GRASS
        sunmask_config (dict): Date, time, timezone and resolution configuration
        output_name (str): GRASS raster output name
        output_filename (str): GeoTIFF file name to write in the output directory

    Returns:
        dict | None: Sunmask result info, or None on failure
    """
    grass_exec = grass_session.get('grass_executable')
    mapset_path = os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset'])
    elevation_layer = dem_layer_name.split('@')[0] if '@' in dem_layer_name else dem_layer_name
    resolution = sunmask_config['resolution']
    calculation_seconds = None

    try:
        region_cmd = [
            grass_exec,
            mapset_path,
            "--exec", "g.region",
            f"raster={elevation_layer}",
            f"res={resolution}",
            "-a",
            "-p",
        ]
        subprocess.run(
            region_cmd,
            capture_output=True,
            text=True,
            env=grass_session['env'],
            timeout=60,
        )

        sunmask_cmd = [
            grass_exec,
            mapset_path,
            "--exec", "r.sunmask",
            f"elevation={elevation_layer}",
            f"year={sunmask_config['year']:04d}",
            f"month={sunmask_config['month']:02d}",
            f"day={sunmask_config['day']:02d}",
            f"hour={sunmask_config['hour']:02d}",
            f"minute={sunmask_config['minute']:02d}",
            f"second={sunmask_config['second']:02d}",
            f"timezone={sunmask_config['timezone']}",
            f"output={output_name}",
            "--overwrite",
        ]

        print(
            "☀️ Running configurable r.sunmask: "
            f"{sunmask_config['year']:04d}-{sunmask_config['month']:02d}-{sunmask_config['day']:02d} "
            f"{sunmask_config['hour']:02d}:{sunmask_config['minute']:02d}:{sunmask_config['second']:02d} "
            f"(timezone {sunmask_config['timezone']:+}) at {resolution}m resolution"
        )

        calculation_start = time.time()
        result = subprocess.run(
            sunmask_cmd,
            capture_output=True,
            text=True,
            env=grass_session['env'],
            timeout=1200,
        )
        calculation_seconds = time.time() - calculation_start

        print(
            "⏱️ Sunmask calculation time: "
            f"{calculation_seconds:.2f} seconds (~{calculation_seconds / 60:.2f} minutes)"
        )

        if result.returncode != 0:
            stderr_msg = result.stderr.strip() if result.stderr else ""
            stdout_msg = result.stdout.strip() if result.stdout else ""
            print(f"❌ r.sunmask failed for single DEM test")
            if stdout_msg:
                print(f"   stdout: {stdout_msg}")
            if stderr_msg:
                print(f"   stderr: {stderr_msg}")
            cleanup_on_error(grass_session, "Configurable r.sunmask failed")
            return None

        os.makedirs(DEFAULT_SUNMASK_OUTPUT_DIR, exist_ok=True)
        output_path = os.path.join(DEFAULT_SUNMASK_OUTPUT_DIR, output_filename)
        scaled_output_name = f"{output_name}_scaled"

        mapcalc_cmd = [
            grass_exec,
            mapset_path,
            "--exec", "r.mapcalc",
            f"expression={scaled_output_name} = if({output_name} == 0, 0, 255)",
            "--overwrite",
        ]
        subprocess.run(
            mapcalc_cmd,
            capture_output=True,
            text=True,
            env=grass_session['env'],
            timeout=60,
        )

        export_cmd = [
            grass_exec,
            mapset_path,
            "--exec", "r.out.gdal",
            f"input={scaled_output_name}",
            f"output={output_path}",
            "format=GTiff",
            "type=Byte",
            "createopt=COMPRESS=LZW,TILED=YES,NBITS=8,PHOTOMETRIC=MINISBLACK",
            "--overwrite",
        ]
        export_result = subprocess.run(
            export_cmd,
            capture_output=True,
            text=True,
            env=grass_session['env'],
            timeout=120,
        )

        if export_result.returncode != 0 or not os.path.exists(output_path):
            fallback_cmd = [
                grass_exec,
                mapset_path,
                "--exec", "r.out.gdal",
                f"input={output_name}",
                f"output={output_path}",
                "format=GTiff",
                "type=Byte",
                "createopt=PHOTOMETRIC=MINISBLACK",
                "--overwrite",
            ]
            fallback_result = subprocess.run(
                fallback_cmd,
                capture_output=True,
                text=True,
                env=grass_session['env'],
                timeout=120,
            )
            if fallback_result.returncode != 0 or not os.path.exists(output_path):
                print("❌ Failed to export configurable sunmask result to GeoTIFF")
                cleanup_on_error(grass_session, "Configurable sunmask export failed")
                return None

        cleanup_grass_location(grass_session, output_path)
        return {
            'grass_layer': f"{output_name}@{grass_session['mapset']}",
            'output_file': output_path,
            'calculation_seconds': calculation_seconds,
        }

    except subprocess.TimeoutExpired:
        print("❌ Configurable r.sunmask timed out")
        cleanup_on_error(grass_session, "Configurable r.sunmask timed out")
        return None
    except Exception as error:
        print(f"❌ Error running configurable r.sunmask: {error}")
        cleanup_on_error(grass_session, f"Configurable r.sunmask error: {error}")
        return None


def add_named_sunmask_layer_to_project(raster_file, layer_name, group_name=DEFAULT_QGIS_GROUP_NAME):
    """
    Add or replace a raster layer in the QGIS project using a fixed display name.

    Args:
        raster_file (str): Path to the raster file to load
        layer_name (str): Layer name to use in the QGIS project
        group_name (str): Layer tree group name

    Returns:
        bool: True when the layer was added and the project was saved
    """
    qgs = None

    try:
        if not os.path.exists(raster_file):
            print(f"❌ Raster file not found: {raster_file}")
            return False

        qgs = initialize_qgis_application()
        if not qgs:
            print("❌ Cannot initialize QGIS environment for test layer insertion")
            return False

        project = load_project(DEFAULT_QGIS_PROJECT_PATH)
        if not project:
            print("❌ Cannot load QGIS project for test layer insertion")
            return False

        group = setup_layer_group(project, group_name)
        if group is None:  # empty QgsLayerTreeGroup is falsy
            print(f"❌ Cannot create or find QGIS group: {group_name}")
            return False

        from qgis.core import QgsRasterLayer, QgsSingleBandGrayRenderer, QgsContrastEnhancement

        existing_layers = [layer for layer in project.mapLayers().values() if layer.name() == layer_name]
        for existing_layer in existing_layers:
            project.removeMapLayer(existing_layer.id())
            print(f"🗑️ Removed existing project layer named '{layer_name}'")

        raster_layer = QgsRasterLayer(raster_file, layer_name)
        if not raster_layer.isValid():
            print(f"❌ Could not create valid raster layer from: {raster_file}")
            return False

        provider = raster_layer.dataProvider()
        band = 1
        renderer = QgsSingleBandGrayRenderer(provider, band)
        renderer.setGradient(QgsSingleBandGrayRenderer.WhiteToBlack)

        contrast = QgsContrastEnhancement(provider.dataType(band))
        contrast.setMinimumValue(0)
        contrast.setMaximumValue(255)
        contrast.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)

        renderer.setContrastEnhancement(contrast)
        raster_layer.setRenderer(renderer)
        raster_layer.triggerRepaint()

        project.addMapLayer(raster_layer, False)
        group.addLayer(raster_layer)

        if project.write():
            print(f"✅ Added layer '{layer_name}' to the QGIS project")
            return True

        print(f"❌ Failed to save QGIS project after adding '{layer_name}'")
        return False

    except ImportError as error:
        print(f"❌ Could not import QGIS classes for test layer insertion: {error}")
        return False
    except Exception as error:
        print(f"❌ Error while adding '{layer_name}' to the QGIS project: {error}")
        return False
    finally:
        if qgs:
            try:
                qgs.exitQgis()
            except Exception as cleanup_error:
                print(f"⚠️  Warning during QGIS cleanup: {cleanup_error}")


def test_1_dem():
    """
    Run a single configurable sunmask test for one DEM and add it to the QGIS project.
    """
    config = build_default_sunmask_config()
    config.update({
        'dem_filename': '6403_1_10m_z32.tif',
        'layer_name': 'test_1_dem',
    })

    grass_info = None
    dem_path = None

    print("\n🧪 Running test_1_dem")
    print(f"   DEM: {config['dem_filename']}")
    print(
        "   Date/Time: "
        f"{config['year']:04d}-{config['month']:02d}-{config['day']:02d} "
        f"{config['hour']:02d}:{config['minute']:02d}:{config['second']:02d} "
        f"(timezone {config['timezone']:+})"
    )
    print(f"   Resolution: {config['resolution']}m")
    print(f"   DEM directory: {DEFAULT_DEM_DIRECTORY}")

    try:
        dem_files = import_dem([config['dem_filename']])
        if not dem_files:
            raise FileNotFoundError(f"DEM not found: {config['dem_filename']}")

        dem_path = dem_files[0]
        location_name = f"sunmask_test_{uuid.uuid4().hex[:8]}"
        grass_info = grass_setUp(
            dem_path,
            location_name=location_name,
            resolution=config['resolution'],
        )
        if not grass_info:
            raise RuntimeError("Failed to set up GRASS GIS for test_1_dem")

        dem_layer = import_dem_to_grass(dem_path, grass_info)
        if not dem_layer:
            raise RuntimeError("Failed to import DEM to GRASS for test_1_dem")

        result = run_configurable_sunmask(
            grass_info,
            dem_layer,
            config,
            output_name='sunmask_test_1_dem',
            output_filename='test_1_dem.tif',
        )
        if not result:
            raise RuntimeError("Sunmask calculation failed for test_1_dem")

        if not add_named_sunmask_layer_to_project(result['output_file'], config['layer_name']):
            raise RuntimeError("Sunmask output was created, but the QGIS layer could not be added")

        print("✅ test_1_dem completed successfully")
        print(f"   Output file: {result['output_file']}")
        if result.get('calculation_seconds') is not None:
            print(
                "   Sunmask calculation only: "
                f"{result['calculation_seconds']:.2f} seconds "
                f"(~{result['calculation_seconds'] / 60:.2f} minutes)"
            )
        return True

    except Exception as error:
        print(f"❌ test_1_dem failed: {error}")
        send_error_notification(
            str(error),
            dem_file=dem_path or os.path.join(DEFAULT_DEM_DIRECTORY, config['dem_filename']),
            context='test_1_dem',
        )
        if grass_info:
            cleanup_on_error(grass_info, f"test_1_dem failed: {error}")
        return False

def process_single_dem(dem_path_info, sunmask_config):
    dem_path, index, total = dem_path_info
    process_id = str(uuid.uuid4())[:8]  # Unique identifier for this process
    thread_id = threading.current_thread().name
    print(f"\n🚀 Processing {os.path.basename(dem_path)} ({index}/{total}) [Thread: {thread_id}, ID: {process_id}]")
    
    try:
        # Create a unique GRASS location for this thread to avoid conflicts
        unique_location_name = f"sunmask_loc_{process_id}"
        
        # Modify the GRASS setup to use unique location
        grass_info = grass_setUp(dem_path, location_name=unique_location_name)
        if not grass_info:
            raise RuntimeError("Failed to set up GRASS GIS.")

        dem_layer = import_dem_to_grass(dem_path, grass_info)
        if not dem_layer:
            raise RuntimeError("Failed to import DEM to GRASS.")

        result = run_configurable_sunmask(
            grass_info,
            dem_layer,
            sunmask_config,
            output_name=f"sunmask_{process_id}",
            output_filename=build_sunmask_output_filename(dem_path, sunmask_config),
        )
        if result is None:
            raise RuntimeError("Sunmask calculation failed.")

        print(f"✅ Done with {os.path.basename(dem_path)} [Thread: {thread_id}, ID: {process_id}]")
        return result

    except Exception as e:
        print(f"❌ Error processing {dem_path} [Thread: {thread_id}, ID: {process_id}]: {e}")
        send_error_notification(str(e), dem_file=dem_path, context="Parallel Threading Pipeline")
        return None

def main():
    sunmask_params = prompt_for_sunmask_parameters()
    if not sunmask_params:
        print("❌ Sunmask workflow cancelled.")
        return
    
    dem_files, selected_area = import_dem_with_area()
    if not dem_files:
        print("❌ No DEM files found. Exiting.")
        return

    print(f"📍 Selected area: {selected_area}")
    total = len(dem_files)
    indexed_dems = [(dem, i+1, total) for i, dem in enumerate(dem_files)]

    # Limit concurrent threads for GRASS GIS stability (GRASS doesn't handle high concurrency well)
    max_workers = min(4, os.cpu_count() - 1 if os.cpu_count() > 1 else 1)  # Max 4 threads to reduce conflicts
    print(f"🧠 Starting parallel processing with {max_workers} worker threads (limited for GRASS GIS stability)")
    print(f"   Total DEM files to process: {total}")

    start_time = time.time()
    successful_results = []  # Track successful sunmask calculations with details
    
    # Use ThreadPoolExecutor for better compatibility with QGIS Python environment
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_dem = {
            executor.submit(process_single_dem, dem_info, sunmask_params): dem_info
            for dem_info in indexed_dems
        }
        
        # Process completed tasks as they finish
        completed_count = 0
        for future in as_completed(future_to_dem):
            dem_info = future_to_dem[future]
            dem_path = dem_info[0]
            try:
                result = future.result()
                if result:
                    # Create result dictionary with both output file and original DEM info, plus selected area
                    result_info = {
                        'output_file': result['output_file'],
                        'dem_file': dem_path,
                        'selected_area': selected_area,
                        'calculation_seconds': result.get('calculation_seconds'),
                    }
                    successful_results.append(result_info)
                completed_count += 1
                print(f"📊 Progress: {completed_count}/{total} completed ({(completed_count/total)*100:.1f}%)")
            except Exception as exc:
                completed_count += 1
                print(f'❌ DEM {os.path.basename(dem_path)} generated an exception: {exc}')

    elapsed = time.time() - start_time
    successful_count = len(successful_results)
    
    print(f"\n✅ All DEMs processed in {elapsed:.2f} seconds (~{elapsed/60:.2f} minutes)")
    print(f"📊 Success rate: {successful_count}/{total} ({(successful_count/total)*100:.1f}%)")
    print("\n📁 Output files:")
    for result in successful_results:
        print(f" - {result['output_file']}")

    # Step 4: Load all generated sunmasks into QGIS project
    if successful_results and os.path.exists(DEFAULT_SUNMASK_OUTPUT_DIR):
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
                print(f"   {DEFAULT_SUNMASK_OUTPUT_DIR}")
            else:
                print("✅ QGIS environment initialized successfully")
                
                # Configuration paths
                project_path = DEFAULT_QGIS_PROJECT_PATH
                group_name = "Sunmask Layers"
                
                # Verify project file exists
                if not os.path.exists(project_path):
                    print(f"❌ QGIS project file not found: {project_path}")
                    print("💡 Make sure the geosint.qgz project file exists")
                    print("💡 Sunmask files are available at:")
                    print(f"   {DEFAULT_SUNMASK_OUTPUT_DIR}")
                else:
                    # Load the QGIS project
                    project = load_project(project_path)
                    if not project:
                        print("❌ Cannot load QGIS project")
                        print("💡 Sunmask files are available at:")
                        print(f"   {DEFAULT_SUNMASK_OUTPUT_DIR}")
                    else:
                        print(f"✅ QGIS project loaded successfully")
                        
                        # Set up layer group for sunmask layers
                        group = setup_layer_group(project, group_name)
                        if group is None:  # empty QgsLayerTreeGroup is falsy
                            print("❌ Cannot create layer group")
                        else:
                            print(f"✅ Layer group '{group_name}' created/found")
                            
                            # Add only the newly generated sunmask files
                            if successful_results:
                                added_layers = 0
                                try:
                                    from qgis.core import QgsRasterLayer, QgsSingleBandGrayRenderer, QgsContrastEnhancement
                                    
                                    # Add each newly generated sunmask file as a layer
                                    for result in successful_results:
                                        sunmask_file = result['output_file']
                                        
                                        # Skip if file doesn't exist
                                        if not os.path.exists(sunmask_file):
                                            print(f"⚠️  Skipping missing file: {os.path.basename(sunmask_file)}")
                                            continue
                                        
                                        try:
                                            filename = os.path.basename(sunmask_file)
                                            selected_area = result.get('selected_area', 'unknown_area')
                                            county_group_name = format_county_group_name(selected_area)
                                            county_group = get_or_create_subgroup(group, county_group_name)
                                            layer_name = build_sunmask_layer_name(sunmask_params)
                                            
                                            if layer_group_contains_source(county_group, sunmask_file):
                                                print(f"⚠️  Sunmask layer for file '{filename}' already exists in county group '{county_group_name}':")
                                                print(f"     - {sunmask_file}")
                                                print(f"   Skipping duplicate to prevent multiple layers for same DEM...")
                                                continue
                                            
                                            # Create raster layer
                                            raster_layer = QgsRasterLayer(sunmask_file, layer_name)
                                            
                                            if raster_layer.isValid():
                                                # Setting the correct symbology for the raster layer
                                                provider = raster_layer.dataProvider()
                                                band = 1

                                                renderer = QgsSingleBandGrayRenderer(provider, band)
                                                renderer.setGradient(QgsSingleBandGrayRenderer.WhiteToBlack)
                                                
                                                contrast = QgsContrastEnhancement(provider.dataType(band))
                                                contrast.setMinimumValue(0)
                                                contrast.setMaximumValue(1)
                                                contrast.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
                                                
                                                renderer.setContrastEnhancement(contrast)
                                                raster_layer.setRenderer(renderer)
                                                raster_layer.triggerRepaint()
 
                                                # Add layer to the county subgroup
                                                project.addMapLayer(raster_layer, False)
                                                county_group.addLayer(raster_layer)
                                                added_layers += 1
                                                print(f"✅ Added sunmask layer '{layer_name}' to county group '{county_group_name}'")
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
                                    for result in successful_results:
                                        print(f"   {result['output_file']}")
                            else:
                                print("ℹ️  No new sunmask files to add to project")
                            
        except Exception as e:
            print(f"❌ Error during QGIS integration: {e}")
            print("💡 Sunmask calculations completed successfully, but QGIS integration failed")
            print("   You can manually load the sunmask files into QGIS:")
            print(f"   {DEFAULT_SUNMASK_OUTPUT_DIR}")
            
        finally:
            # Clean up QGIS resources
            if qgs:
                try:
                    qgs.exitQgis()
                    print("🧹 QGIS environment cleaned up")
                except Exception as cleanup_e:
                    print(f"⚠️  Warning during QGIS cleanup: {cleanup_e}")
    
    else:
        print(f"\n💡 No successful sunmask calculations to add to QGIS project")
        if not os.path.exists(DEFAULT_SUNMASK_OUTPUT_DIR):
            print("   Also, sunmask output directory doesn't exist")

    # Send success notification email after all processing and QGIS integration is complete
    if successful_results:
        print(f"\n📧 Sending completion notification email...")
        send_success_notification(successful_count, total, elapsed, successful_results, sunmask_params)

if __name__ == "__main__":
    if "--test-1-dem" in sys.argv:
        sys.exit(0 if test_1_dem() else 1)
    main()
