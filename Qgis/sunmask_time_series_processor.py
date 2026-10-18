#!/usr/bin/env python3

r"""
Sunmask Time Series Processor
============================

C:\OSGeo4W\bin\python-qgis-ltr.bat sunmask_time_series_processor.py

This script processes DEM files to generate time series sunmask analysis:
1. Processes sunmask calculations for multiple time intervals
2. Creates vector representations of sunlit areas
3. Calculates differences between consecutive time periods
4. Integrates all results into QGIS project with organized layer groups
50x50
    ⏱️ Duration: 2:59:14.69
    ⏱️ Duration: 2:32:02.12
100x100
    ⏱️ Duration: 0:28:33.15
"""

import os
import sys
import datetime
import json
import traceback
import subprocess
import threading
import time
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Utils import paths

# =============================================================================
# CONFIGURATION AND CONSTANTS
# =============================================================================

RASTER_EXTENSIONS = ['.tif', '.tiff', '.img', '.bil', '.hgt', '.dem']
ROLLING_TIME_SERIES_MINUTES = 10

DIGITAL_CLOCK_GLYPHS = {
    '0': [" ███  ", "█   █ ", "█   █ ", "█   █ ", " ███  "],
    '1': ["  █   ", " ██   ", "  █   ", "  █   ", " ███  "],
    '2': [" ███  ", "    █ ", " ███  ", "█     ", "█████ "],
    '3': ["████  ", "    █ ", " ███  ", "    █ ", "████  "],
    '4': ["█  █  ", "█  █  ", "█████ ", "   █  ", "   █  "],
    '5': ["█████ ", "█     ", "████  ", "    █ ", "████  "],
    '6': [" ███  ", "█     ", "████  ", "█   █ ", " ███  "],
    '7': ["█████ ", "    █ ", "   █  ", "  █   ", "  █   "],
    '8': [" ███  ", "█   █ ", " ███  ", "█   █ ", " ███  "],
    '9': [" ███  ", "█   █ ", " ████ ", "    █ ", " ███  "],
    ':': ["      ", "  ██  ", "      ", "  ██  ", "      "],
}

def _first_existing_file(paths):
    """Return the first existing file from a sequence of candidate paths."""
    for path in paths:
        if path and os.path.isfile(path):
            return os.path.normpath(path)
    return None


def _existing_directories(paths):
    """Return unique existing directories while preserving order."""
    seen = set()
    existing_paths = []
    for path in paths:
        if not path:
            continue
        normalized = os.path.normpath(path)
        key = os.path.normcase(normalized)
        if key in seen or not os.path.isdir(normalized):
            continue
        seen.add(key)
        existing_paths.append(normalized)
    return existing_paths


def _candidate_osgeo4w_roots():
    """Return likely OSGeo4W installation roots for this machine."""
    candidates = []

    for env_var in ("OSGEO4W_ROOT", "OSGEO4W_HOME", "OSGeo4W_ROOT"):
        env_value = os.environ.get(env_var)
        if env_value:
            candidates.append(env_value)

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(os.path.join(local_app_data, "Programs", "OSGeo4W"))

    candidates.append(r"C:\OSGeo4W")
    return candidates


def _resolve_grass_executable():
    """Resolve the active GRASS launcher from the current OSGeo4W installation."""
    candidates = [
        os.path.join(root, "bin", "grass84.bat")
        for root in _candidate_osgeo4w_roots()
    ]
    candidates.extend([
        r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
        r"C:\Program Files\QGIS 3.40.6\bin\grass84.bat",
        r"C:\Program Files\QGIS 3.40.4\bin\grass84.bat",
    ])
    return _first_existing_file(candidates)


def _build_qgis_paths():
    """Build the list of available QGIS prefix paths for this machine."""
    candidates = []

    for env_var in ("QGIS_PREFIX_PATH", "QGIS_PREFIX", "QGIS_PREFIXPATH"):
        env_value = os.environ.get(env_var)
        if env_value:
            candidates.append(env_value)

    for root in _candidate_osgeo4w_roots():
        candidates.extend([
            os.path.join(root, "apps", "qgis-ltr"),
            os.path.join(root, "apps", "qgis"),
        ])

    candidates.extend([
        r"C:\Program Files\QGIS 3.40.6",
        r"C:\Program Files\QGIS 3.40.4",
    ])

    return _existing_directories(candidates)


def _get_grass_executable(grass_session=None):
    """Return the GRASS executable for the active session or resolved default."""
    if isinstance(grass_session, dict):
        session_exec = grass_session.get("grass_executable")
        if session_exec and os.path.isfile(session_exec):
            return session_exec

    configured_exec = DEFAULT_CONFIG.get("grass_executable")
    if configured_exec and os.path.isfile(configured_exec):
        return configured_exec

    return _resolve_grass_executable()

# TODO: Move these to a configuration file
# - Find leisure cabins for diff files (Layer: All leisure cabins - Matrikkelen)
# - Connect to DB - matrikkelen and DNT
# - Implement radius search functionality (100m?)

# Default configuration
DEFAULT_CONFIG = {
    'dem_filename': '6605_3_10m_z32.tif', 
    'dem_directory': r'C:\Users\Kenne\Downloads\DTM10 UTM32',
    'output_base_dir': paths.QGIS_SUNMASK_RESULTS_DIR,
    'project_file': paths.QGIS_PROJECT_FILE,
    'grass_executable': _resolve_grass_executable() or r'C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat',
    'analysis_date': '2024-05-07',
    'timezone': 2,
    'time_interval_minutes': 5,
    'start_time': '05:00:00',
    'end_time': '06:15:00',
    'resolution': 100,  # Resolution in meters (50x50 = ~18-20 min per calculation, 100x100 = ~4-6 min)
    'use_county_picker': True,
    'selected_area': None,
    'use_date_picker': True,
    'use_time_interval_picker': True,
    'selected_time_interval_label': None,
    'use_manifest_cache': True,
    'integrate_into_qgis': True,
    'add_raster_layers': True,
    'add_vector_layers': True,
    'add_difference_layers': True,
    'add_fixed_layers': True,
    'fix_diff_geometries': True,
    'build_sunrise_layers': True,
    'max_workers': min(4, os.cpu_count() - 1 if os.cpu_count() and os.cpu_count() > 1 else 1),
    # Cabin layer path (used for Sunrise cabin intersections)
    'cabin_layer_path': r'C:/Users/Kenne/dev/oggeosint/Data/alle_fritidsboliger__matrikkelen.gpkg|layername=alle_fritidsboliger__matrikkelen',
    # Extra specific times to always include (HH:MM:SS), regardless of interval/range
    # Ensures creation of layers like "Sunmask Dawn + 20 min" and "+ 25 min"
    'extra_times': ['06:20:00', '06:25:00', '06:35:00', '06:45:00', '06:50:00', '07:00:00']
}

# QGIS installation paths
QGIS_PATHS = _build_qgis_paths()

# =============================================================================
# SETUP AND INITIALIZATION
# =============================================================================

# Global variables to track QGIS availability
QGIS_AVAILABLE = False
qgs = None

# Global QGIS imports (will be set when available)
QgsApplication = None
QgsRasterLayer = None
QgsSingleBandGrayRenderer = None
QgsContrastEnhancement = None
QgsProject = None
QgsVectorLayer = None

def setup_python_path():
    """Setup Python path for imports."""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, current_dir)
    
    utils_dir = os.path.join(os.path.dirname(current_dir), 'Utils')
    sys.path.insert(0, utils_dir)

def initialize_qgis_environment():
    """
    Initialize QGIS environment with proper error handling.
    
    Returns:
        tuple: (qgs_application, is_available)
    """
    global QGIS_AVAILABLE, qgs
    global QgsApplication, QgsRasterLayer, QgsSingleBandGrayRenderer, QgsContrastEnhancement, QgsProject, QgsVectorLayer
    
    try:
        from qgis.core import (
            QgsApplication as _QgsApplication,
            QgsRasterLayer as _QgsRasterLayer, 
            QgsSingleBandGrayRenderer as _QgsSingleBandGrayRenderer, 
            QgsContrastEnhancement as _QgsContrastEnhancement,
            QgsProject as _QgsProject,
            QgsVectorLayer as _QgsVectorLayer
        )
        from qgis.analysis import QgsRasterCalculator, QgsRasterCalculatorEntry
        
        # Set global variables
        QgsApplication = _QgsApplication
        QgsRasterLayer = _QgsRasterLayer
        QgsSingleBandGrayRenderer = _QgsSingleBandGrayRenderer
        QgsContrastEnhancement = _QgsContrastEnhancement
        QgsProject = _QgsProject
        QgsVectorLayer = _QgsVectorLayer
        
        if not QgsApplication.instance():
            qgis_initialized = False
            active_qgis_path = None
            candidate_paths = list(QGIS_PATHS)

            env_prefix = os.environ.get("QGIS_PREFIX_PATH")
            if env_prefix:
                candidate_paths = _existing_directories([env_prefix] + candidate_paths)

            for qgis_path in candidate_paths:
                try:
                    QgsApplication.setPrefixPath(qgis_path, True)
                    qgs = QgsApplication([], False)
                    qgs.initQgis()
                    print(f"✅ QGIS initialized from: {qgis_path}")
                    qgis_initialized = True
                    active_qgis_path = qgis_path
                    QGIS_AVAILABLE = True
                    break
                except Exception as e:
                    print(f"⚠️ Failed to initialize QGIS from {qgis_path}: {e}")
                    continue

            if not qgis_initialized:
                try:
                    qgs = QgsApplication([], False)
                    qgs.initQgis()
                    active_qgis_path = QgsApplication.prefixPath() or None
                    print("✅ QGIS initialized from current environment")
                    qgis_initialized = True
                    QGIS_AVAILABLE = True
                except Exception as e:
                    print(f"⚠️ Failed to initialize QGIS from current environment: {e}")

            if qgis_initialized:
                try:
                    plugin_candidates = []
                    if active_qgis_path:
                        plugin_candidates.extend([
                            os.path.join(active_qgis_path, 'python', 'plugins'),
                            os.path.join(active_qgis_path, 'plugins'),
                        ])

                    for plugin_path in _existing_directories(plugin_candidates):
                        if plugin_path not in sys.path:
                            sys.path.append(plugin_path)
                            print(f"🧩 Added plugin path: {plugin_path}")

                    try:
                        from qgis.analysis import QgsNativeAlgorithms
                        reg = QgsApplication.processingRegistry()
                        if reg and not any(p.id() == 'native' for p in reg.providers()):
                            reg.addProvider(QgsNativeAlgorithms())
                            print("✅ Registered native processing provider")
                    except Exception as native_err:
                        print(f"⚠️ Native provider registration issue: {native_err}")

                    try:
                        from qgis import processing  # noqa: F401
                        print("✅ 'processing' module import succeeded")
                    except Exception as proc_error:
                        print(f"⚠️ 'processing' module not fully available: {proc_error}")
                except Exception as prep_err:
                    print(f"⚠️ Processing preparation error: {prep_err}")

            if not qgis_initialized:
                print("⚠️ Failed to initialize QGIS from any path")
                QGIS_AVAILABLE = False
                # Reset global variables
                QgsApplication = None
                QgsRasterLayer = None
                QgsSingleBandGrayRenderer = None
                QgsContrastEnhancement = None
                QgsProject = None
                QgsVectorLayer = None
                return None, False
        else:
            print("✅ QGIS already initialized")
            QGIS_AVAILABLE = True
        
            
        return qgs, QGIS_AVAILABLE
        
    except ImportError as e:
        print(f"⚠️ QGIS modules not available: {e}")
        QGIS_AVAILABLE = False
        # Reset global variables
        QgsApplication = None
        QgsRasterLayer = None
        QgsSingleBandGrayRenderer = None
        QgsContrastEnhancement = None
        QgsProject = None
        QgsVectorLayer = None
        return None, False

def verify_qgis_availability():
    """Verify QGIS is available and re-initialize if needed."""
    global QGIS_AVAILABLE, qgs, QgsApplication
    
    if QGIS_AVAILABLE and QgsApplication is not None and QgsApplication.instance():
        return True
    
    print("🔄 Re-initializing QGIS...")
    qgs_app, is_available = initialize_qgis_environment()
    return is_available

def import_dependencies():
    """Import required dependencies with error handling."""
    dependencies = {}
    
    # Import sunmaskV2 functions
    try:
        # from sunmaskV2 import grass_setUp, import_dem_to_grass, sunmask, cleanup_grass_location, cleanup_on_error
        dependencies['sunmask'] = True
        print("✅ Sunmask functions imported")
    except ImportError as e:
        print(f"⚠️ Sunmask functions not available: {e}")
        dependencies['sunmask'] = False
    
    # Import GIS tools
    try:
        from gis_tools import (
            initialize_qgis_application, 
            load_project, 
            setup_layer_group, 
            add_layer_to_project,
            load_raster_layer
        )
        dependencies['gis_tools'] = True
        print("✅ GIS tools imported")
    except ImportError as e:
        print(f"⚠️ GIS tools not available: {e}")
        dependencies['gis_tools'] = False
    
    return dependencies


def ensure_processing_initialized():
    """Ensure the QGIS Processing plugin and native provider are loaded.

    Returns:
        bool: True if processing (and native provider) are available.
    """
    try:
        from qgis.core import QgsApplication
        # Import processing module
        try:
            from qgis import processing  # noqa: F401
        except Exception as e:
            print(f"⚠️ Failed importing 'processing' module: {e}")
            return False

        # Initialize processing framework (older QGIS versions need this)
        try:
            from processing.core.Processing import Processing  # type: ignore
            # If providers list empty or no instance, (re)initialize
            if not getattr(Processing, '_instance', None):
                Processing.initialize()
                print("✅ Processing framework initialized")
        except Exception as init_err:
            # Not fatal if already initialized
            print(f"⚠️ Processing initialize message: {init_err}")

        # Ensure native provider present
        try:
            reg = QgsApplication.processingRegistry()
            if reg is None:
                print("❌ Processing registry unavailable")
                return False
            if not any(p.id() == 'native' for p in reg.providers()):
                try:
                    from qgis.analysis import QgsNativeAlgorithms
                    reg.addProvider(QgsNativeAlgorithms())
                    print("✅ Native provider registered (ensure_processing_initialized)")
                except Exception as prov_err:
                    print(f"❌ Could not register native provider: {prov_err}")
                    return False
        except Exception as reg_err:
            print(f"❌ Registry/provider access error: {reg_err}")
            return False

        # Final lightweight capability test
        try:
            from qgis import processing
            if not hasattr(processing, 'run'):  # pragma: no cover
                print("❌ processing.run not available after initialization")
                return False
        except Exception as final_err:
            print(f"❌ Final processing check failed: {final_err}")
            return False

        return True
    except Exception as e:
        print(f"❌ Unexpected processing init failure: {e}")
        return False

def force_initialize_processing(extra_plugin_paths=None):
    """Force-load the Processing plugin and native provider.

    Args:
        extra_plugin_paths (list|None): Optional list of plugin paths to append to sys.path
    Returns:
        bool: True if processing.run is available afterwards.
    """
    try:
        if extra_plugin_paths:
            for p in extra_plugin_paths:
                if p and os.path.isdir(p) and p not in sys.path:
                    sys.path.append(p)
        # Typical plugin locations relative to QGIS install roots
        for root in QGIS_PATHS:
            for rel in ("python", os.path.join("python","plugins"), "plugins"):
                cand = os.path.join(root, rel)
                if os.path.isdir(cand) and cand not in sys.path:
                    sys.path.append(cand)
        from qgis.core import QgsApplication
        try:
            import processing  # noqa: F401
        except Exception:
            # If direct import fails, try loading via plugin manager (in desktop this would load plugin; headless may not)
            pass
        try:
            from processing.core.Processing import Processing  # type: ignore
            if not getattr(Processing, '_instance', None):
                Processing.initialize()
        except Exception:
            pass
        # Ensure native provider
        try:
            reg = QgsApplication.processingRegistry()
            if reg and not any(p.id() == 'native' for p in reg.providers()):
                from qgis.analysis import QgsNativeAlgorithms
                reg.addProvider(QgsNativeAlgorithms())
        except Exception:
            pass
        # Final test
        try:
            import processing  # noqa: F401
            return hasattr(processing, 'run')
        except Exception:
            return False
    except Exception:
        return False

# =============================================================================
# TIME SERIES GENERATION
# =============================================================================

def generate_time_series(start_time, end_time, interval_minutes, extra_times=None):
    """
    Generate time series for sunmask analysis.
    
    Args:
        start_time: Start time string "HH:MM:SS"
        end_time: End time string "HH:MM:SS"
        interval_minutes: Interval in minutes
    
    Returns:
        list: List of time version dictionaries
    """
    from datetime import datetime, timedelta
    
    start_dt = datetime.strptime(start_time, "%H:%M:%S")
    end_dt = datetime.strptime(end_time, "%H:%M:%S")
    
    time_versions = []
    current_time = start_dt
    
    while current_time <= end_dt:
        time_str = current_time.strftime("%H:%M:%S")
        pattern = current_time.strftime("%H%M")
        # Simple label equals local time HH:MM
        label = time_str[:5]
        time_versions.append({'time': time_str, 'label': label, 'expected_pattern': pattern})
        current_time += timedelta(minutes=interval_minutes)
    
    # Include any extra specific times (e.g., Dawn +20 and +25)
    if extra_times:
        for t in extra_times:
            try:
                extra_dt = datetime.strptime(t, "%H:%M:%S")
                time_str = extra_dt.strftime("%H:%M:%S")
                pattern = extra_dt.strftime("%H%M")
                label = time_str[:5]
                if not any(v['time'] == time_str for v in time_versions):
                    time_versions.append({'time': time_str, 'label': label, 'expected_pattern': pattern})
            except Exception:
                continue

    # Sort chronologically by time
    time_versions.sort(key=lambda v: v['time'])

    return time_versions


def _build_time_version(time_value):
    """Build a single time-version entry from an HH:MM:SS value."""
    pattern = time_value.replace(':', '')[:4]
    return {'time': time_value, 'label': time_value[:5], 'expected_pattern': pattern}


def clear_cli_screen():
    """Clear the interactive CLI screen."""
    os.system('cls' if os.name == 'nt' else 'clear')


def render_cli_clock(time_text):
    """Render a digital clock representation for HH:MM."""
    lines = [""] * 5
    for char in time_text:
        glyph = DIGITAL_CLOCK_GLYPHS.get(char, [f"  {char}   "] * 5)
        for index, segment in enumerate(glyph):
            lines[index] += segment + "  "
    return "\n".join(lines)


def cycle_clock_value(value, delta, min_value, max_value):
    """Cycle a numeric picker value within an inclusive range."""
    span = max_value - min_value + 1
    return ((value - min_value + delta) % span) + min_value


def read_clock_picker_key():
    """Read a single keypress for the CLI clock picker."""
    if os.name == 'nt':
        import msvcrt

        while True:
            key = msvcrt.getwch()
            if key in ('\x00', '\xe0'):
                special = msvcrt.getwch()
                return {
                    'H': 'up',
                    'P': 'down',
                    'K': 'left',
                    'M': 'right',
                }.get(special, 'unknown')
            if key in ('\r', '\n'):
                return 'enter'
            if key == '\x1b':
                return 'escape'
            lowered = key.lower()
            if lowered in ('a', 'd', 'w', 's', 'q'):
                return lowered
            if key.isdigit():
                return key
            return 'unknown'

    try:
        import termios
        import tty

        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            key = sys.stdin.read(1)
            if key == '\x1b':
                next_char = sys.stdin.read(1)
                if next_char == '[':
                    arrow = sys.stdin.read(1)
                    return {
                        'A': 'up',
                        'B': 'down',
                        'C': 'right',
                        'D': 'left',
                    }.get(arrow, 'escape')
                return 'escape'
            if key in ('\r', '\n'):
                return 'enter'
            lowered = key.lower()
            if lowered in ('a', 'd', 'w', 's', 'q'):
                return lowered
            if key.isdigit():
                return key
            return 'unknown'
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    except Exception:
        return 'enter'


def prompt_for_clock_component(stage_name, initial_value, min_value, max_value, display_hour, display_minute):
    """Prompt for one clock component using a digital CLI clock."""
    value = initial_value
    typed_digits = ""

    while True:
        hour_value = value if stage_name == 'hour' else display_hour
        minute_value = value if stage_name == 'minute' else display_minute
        clear_cli_screen()
        print("🕐 CLI Clock Time Picker")
        print("=" * 50)
        print(render_cli_clock(f"{hour_value:02d}:{minute_value:02d}"))
        print()
        print(f"Selecting: {stage_name.upper()}")
        if typed_digits:
            print(f"Typed digits: {typed_digits}")
        enter_action = "go to minutes" if stage_name == 'hour' else "OK"
        print(f"Controls: ↑/↓ = +/-1 | type digits | Enter = {enter_action} | Esc/Q = cancel")

        key = read_clock_picker_key()
        if key == 'up':
            value = cycle_clock_value(value, 1, min_value, max_value)
            typed_digits = ""
        elif key == 'down':
            value = cycle_clock_value(value, -1, min_value, max_value)
            typed_digits = ""
        elif key == 'enter':
            return value
        elif key in ('escape', 'q'):
            return None
        elif key.isdigit():
            typed_digits += key
            max_digits = 2
            if len(typed_digits) >= max_digits:
                numeric_value = int(typed_digits[-max_digits:])
                if min_value <= numeric_value <= max_value:
                    value = numeric_value
                    typed_digits = ""
                else:
                    typed_digits = ""


def build_rolling_interval(end_time_value, duration_minutes=ROLLING_TIME_SERIES_MINUTES):
    """Build a rolling interval ending at the selected time."""
    from datetime import datetime, timedelta

    end_dt = datetime.strptime(end_time_value, "%H:%M:%S")
    start_dt = end_dt - timedelta(minutes=duration_minutes)
    return {
        'label': f"{start_dt.strftime('%H%M')}-{end_dt.strftime('%H%M')}",
        'start': start_dt.strftime("%H:%M:%S"),
        'end': end_dt.strftime("%H:%M:%S"),
        'duration_minutes': duration_minutes,
    }


def parse_selected_time_interval_label(interval_label):
    """Parse a saved interval label back into interval metadata."""
    normalized_label = format_interval_group_label(interval_label)
    if not normalized_label:
        return None

    parts = normalized_label.split('-')
    if len(parts) != 2 or any(len(part) != 4 or not part.isdigit() for part in parts):
        return None

    start_label, end_label = parts
    return {
        'label': normalized_label,
        'start': f"{start_label[:2]}:{start_label[2:]}:00",
        'end': f"{end_label[:2]}:{end_label[2:]}:00",
        'duration_minutes': ROLLING_TIME_SERIES_MINUTES,
    }


def build_time_versions_for_interval(interval_info):
    """Build the two timestamps needed for the selected interval."""
    return [
        _build_time_version(interval_info['start']),
        _build_time_version(interval_info['end']),
    ]


def normalize_analysis_date(value):
    """Normalize supported date formats to YYYY-MM-DD."""
    if not value:
        return None

    date_text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.datetime.strptime(date_text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def resolve_analysis_date(config):
    """Resolve the analysis date, prompting first when running interactively."""
    normalized_date = normalize_analysis_date(config.get('analysis_date', DEFAULT_CONFIG['analysis_date']))
    if normalized_date is None:
        normalized_date = normalize_analysis_date(DEFAULT_CONFIG['analysis_date'])

    if config.get('use_date_picker') and sys.stdin.isatty():
        setup_python_path()
        import utils

        default_date = datetime.datetime.strptime(normalized_date, "%Y-%m-%d").date()
        selected_date = utils.prompt_for_date(
            year=default_date.year,
            title="Sunmask date picker",
            result_label="Using sunmask date",
            default_date=default_date,
        )
        if not selected_date:
            return None

        normalized_selected_date = normalize_analysis_date(selected_date)
        if normalized_selected_date:
            return normalized_selected_date
        return None

    return normalized_date


def prompt_for_time_interval_selection(config=None):
    """Prompt the user to choose hour and minutes with a CLI clock picker."""
    picker_config = config or {}
    default_end_time = picker_config.get('end_time', DEFAULT_CONFIG.get('end_time', '06:15:00'))
    try:
        default_hour = int(default_end_time[:2])
        default_minute = int(default_end_time[3:5])
    except Exception:
        default_hour = 6
        default_minute = 15

    selected_hour = prompt_for_clock_component(
        'hour',
        default_hour,
        0,
        23,
        default_hour,
        default_minute,
    )
    if selected_hour is None:
        return None

    selected_minute = prompt_for_clock_component(
        'minute',
        default_minute,
        0,
        59,
        selected_hour,
        default_minute,
    )
    if selected_minute is None:
        return None

    clear_cli_screen()
    selected_end_time = f"{selected_hour}:{selected_minute}:00"
    return build_rolling_interval(selected_end_time)


def resolve_selected_time_interval(config):
    """Resolve the selected 10-minute rolling interval for the run."""
    selected_label = config.get('selected_time_interval_label')
    if selected_label:
        interval = parse_selected_time_interval_label(selected_label)
        if interval:
            return interval

    if config.get('use_time_interval_picker') and sys.stdin.isatty():
        return prompt_for_time_interval_selection(config)

    return build_rolling_interval(config.get('end_time', DEFAULT_CONFIG['end_time']))


def format_interval_group_label(interval_label):
    """Convert an interval label like '0510 - 0520' to '0510-0520'."""
    if not interval_label:
        return None
    return str(interval_label).replace(" ", "").strip()


def get_selected_area_key(config):
    """Return a filesystem-safe area key when a county/area is selected."""
    selected_area = (config or {}).get('selected_area')
    if not selected_area:
        return None
    return str(selected_area).strip().replace(' ', '_')


def get_dem_stem(context):
    """Return a filesystem-safe DEM identifier without extension."""
    dem_stem = (context or {}).get('dem_stem')
    if dem_stem:
        return str(dem_stem).strip().replace(' ', '_')

    dem_path = (context or {}).get('dem_path')
    if dem_path:
        return os.path.splitext(os.path.basename(dem_path))[0].replace(' ', '_')

    dem_filename = (context or {}).get('dem_filename')
    if dem_filename:
        return os.path.splitext(os.path.basename(dem_filename))[0].replace(' ', '_')

    return None


def format_county_group_name(selected_area, interval_label=None):
    """Convert the selected county key to a display-friendly subgroup name."""
    area_name = (selected_area or "Unknown area").strip()
    if not area_name:
        return "Unknown area"
    display_name = area_name.replace("_", " ").title()
    interval_group_label = format_interval_group_label(interval_label)
    if interval_group_label:
        return f"{display_name} - {interval_group_label}"
    return display_name


def build_time_series_raster_filename(context, expected_pattern):
    """Build the raster output filename for a time step."""
    area_key = get_selected_area_key(context)
    dem_stem = get_dem_stem(context)
    if area_key and dem_stem:
        return f"{area_key}_{dem_stem}_{expected_pattern}.tif"
    if dem_stem:
        return f"{dem_stem}_{expected_pattern}.tif"
    if area_key:
        return f"{area_key}_{expected_pattern}.tif"
    return f"{expected_pattern}.tif"


def build_time_series_vector_filename(context, time_label):
    """Build the vector output filename for a time step."""
    base_name = os.path.splitext(build_time_series_raster_filename(context, time_label))[0]
    return f"{base_name}_vector.gpkg"


def build_time_series_difference_filename(context, time_label1, time_label2):
    """Build the difference output filename for two time steps."""
    area_key = get_selected_area_key(context)
    dem_stem = get_dem_stem(context)
    if area_key and dem_stem:
        return f"{area_key}_{dem_stem}_{time_label1}-{time_label2}_diff.gpkg"
    if dem_stem:
        return f"{dem_stem}_{time_label1}-{time_label2}_diff.gpkg"
    if area_key:
        return f"{area_key}_{time_label1}-{time_label2}_diff.gpkg"
    return f"{time_label1}-{time_label2}_diff.gpkg"


def build_time_series_sunrise_filename(context, time_label1, time_label2):
    """Build the sunrise intersection output filename for two time steps."""
    area_key = get_selected_area_key(context)
    dem_stem = get_dem_stem(context)
    if area_key and dem_stem:
        return f"{area_key}_{dem_stem}_{time_label1}-{time_label2}_sunrise.gpkg"
    if dem_stem:
        return f"{dem_stem}_{time_label1}-{time_label2}_sunrise.gpkg"
    if area_key:
        return f"{area_key}_{time_label1}-{time_label2}_sunrise.gpkg"
    return f"{time_label1}-{time_label2}_sunrise.gpkg"


def build_time_layer_name(context, label, fallback_prefix):
    """Build the layer name for a single time instant."""
    dem_stem = get_dem_stem(context)
    if dem_stem:
        return dem_stem
    area_key = get_selected_area_key(context)
    if area_key:
        return area_key
    return f"{fallback_prefix} {label}"


def build_transition_layer_name(context, time_label1, time_label2, fallback_prefix):
    """Build the layer name for a time transition."""
    dem_stem = get_dem_stem(context)
    if dem_stem:
        return dem_stem
    area_key = get_selected_area_key(context)
    if area_key:
        return area_key
    return f"{fallback_prefix} {time_label1} → {time_label2}"


def build_dem_output_directory(base_output_dir, context):
    """Build the output directory for a specific county/DEM pair."""
    area_key = get_selected_area_key(context) or "single_dem"
    dem_stem = get_dem_stem(context) or "unknown_dem"
    return os.path.join(base_output_dir, area_key, dem_stem)


def resolve_dem_file_path(dem_directory, dem_filename):
    """Resolve a DEM filename to an existing raster file path."""
    if not dem_directory or not dem_filename:
        return None

    exact_match = os.path.join(dem_directory, dem_filename)
    if os.path.exists(exact_match):
        return exact_match

    base_name = os.path.splitext(dem_filename)[0]
    for ext in RASTER_EXTENSIONS:
        candidate = os.path.join(dem_directory, f"{base_name}{ext}")
        if os.path.exists(candidate):
            return candidate

    return None


def _select_menu_option(options):
    """Reuse the sunmaskV2 interactive menu implementations."""
    from sunmaskV2 import (
        KEYBOARD_AVAILABLE,
        MSVCRT_AVAILABLE,
        interactive_menu_fallback,
        interactive_menu_keyboard,
        interactive_menu_msvcrt,
    )

    if os.name == 'nt' and MSVCRT_AVAILABLE:
        return interactive_menu_msvcrt(options)
    if KEYBOARD_AVAILABLE:
        return interactive_menu_keyboard(options)
    return interactive_menu_fallback(options)


def resolve_dem_file_paths(dem_directory, dem_filenames):
    """Resolve a list of DEM filenames to existing raster file paths."""
    resolved_paths = []
    missing_files = []

    for dem_filename in dem_filenames:
        resolved_path = resolve_dem_file_path(dem_directory, dem_filename)
        if resolved_path:
            resolved_paths.append(resolved_path)
        else:
            missing_files.append(dem_filename)

    return resolved_paths, missing_files


def prompt_for_time_series_dem_selection(config):
    """Prompt for county selection and resolve all DEM files for that county."""
    from sunmaskV2 import load_dem_lists

    print("🚀 Loading DEM area options...")
    dem_lists = load_dem_lists()

    if not dem_lists:
        print("❌ Could not load DEM lists. Exiting.")
        return None

    selected_area = _select_menu_option(list(dem_lists.keys()))
    selected_dem_list = dem_lists.get(selected_area) or []
    if not selected_dem_list:
        print(f"❌ No DEM files configured for area: {selected_area}")
        return None

    resolved_paths, missing_files = resolve_dem_file_paths(config['dem_directory'], selected_dem_list)
    if not resolved_paths:
        print(f"❌ None of the DEM files for {selected_area} were found in {config['dem_directory']}")
        return None

    print("DEM files to process:")
    for dem_file in selected_dem_list[:5]:
        print(f"  • {dem_file}")
    if len(selected_dem_list) > 5:
        print(f"  ... and {len(selected_dem_list) - 5} more files")
    if missing_files:
        print()
        print(f"⚠️ Missing DEM files: {len(missing_files)}")

    print(f"Selected area: {selected_area}")
    print(f"Resolved DEM files: {len(resolved_paths)}")
    if missing_files:
        print(f"Missing DEM files: {len(missing_files)}")
    print()

    return {
        'selected_area': selected_area,
        'dem_file_paths': resolved_paths,
        'missing_dem_files': missing_files,
    }


def resolve_time_series_targets(config):
    """Resolve the DEM targets, optionally prompting with the county picker."""
    if config.get('use_county_picker'):
        from sunmaskV2 import load_dem_lists

        selected_area = config.get('selected_area')
        if selected_area:
            dem_lists = load_dem_lists()
            selected_dem_list = dem_lists.get(selected_area) if dem_lists else None
            if not selected_dem_list:
                return None
            resolved_paths, missing_files = resolve_dem_file_paths(config['dem_directory'], selected_dem_list)
            if not resolved_paths:
                return None
            return {
                'selected_area': selected_area,
                'dem_file_paths': resolved_paths,
                'missing_dem_files': missing_files,
            }

        if sys.stdin.isatty():
            selection = prompt_for_time_series_dem_selection(config)
            if not selection:
                return None
            return selection

    dem_file_path = resolve_dem_file_path(config['dem_directory'], config['dem_filename'])
    if not dem_file_path:
        return None

    return {
        'selected_area': config.get('selected_area'),
        'dem_file_paths': [dem_file_path],
        'missing_dem_files': [],
    }


def build_dem_context(config, dem_path):
    """Build naming and grouping context for a single DEM worker."""
    dem_stem = os.path.splitext(os.path.basename(dem_path))[0].replace(' ', '_')
    selected_area = config.get('selected_area')
    return {
        'selected_area': selected_area,
        'county_group_name': (
            format_county_group_name(selected_area, config.get('selected_time_interval_label'))
            if selected_area else None
        ),
        'dem_path': dem_path,
        'dem_stem': dem_stem,
        'dem_filename': os.path.basename(dem_path),
    }


def flatten_worker_results(worker_results):
    """Flatten successful outputs and differences from all DEM workers."""
    successful_outputs = []
    difference_results = []
    for result in worker_results:
        successful_outputs.extend(result.get('successful_outputs', []))
        difference_results.extend(result.get('difference_results', []))
    return successful_outputs, difference_results


def get_worker_manifest_path(output_dir):
    """Return the per-DEM manifest path."""
    return os.path.join(output_dir, "_run_manifest.json")


def _normalize_manifest_path(path_value):
    """Normalize a path for manifest comparisons."""
    return os.path.normcase(os.path.normpath(path_value)) if path_value else None


def build_worker_manifest_signature(dem_context, config, time_versions):
    """Build the config signature used to validate cached worker outputs."""
    return {
        'dem_path': _normalize_manifest_path(dem_context.get('dem_path')),
        'dem_stem': dem_context.get('dem_stem'),
        'selected_area': dem_context.get('selected_area'),
        'analysis_date': normalize_analysis_date(config.get('analysis_date')),
        'timezone': config.get('timezone'),
        'resolution': config.get('resolution'),
        'interval_label': format_interval_group_label(config.get('selected_time_interval_label')),
        'extra_times': sorted(config.get('extra_times') or []),
        'time_versions': [
            {
                'time': version['time'],
                'label': version['label'],
                'expected_pattern': version['expected_pattern'],
            }
            for version in time_versions
        ],
    }


def _manifest_file_exists(output_dir, relative_path):
    """Check whether a manifest-referenced file exists."""
    if not relative_path:
        return False
    return os.path.exists(os.path.join(output_dir, relative_path))


def read_worker_manifest(output_dir):
    """Read and parse the cached worker manifest."""
    manifest_path = get_worker_manifest_path(output_dir)
    if not os.path.exists(manifest_path):
        return None
    try:
        with open(manifest_path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def manifest_matches(manifest, dem_context, config, time_versions, output_dir):
    """Return True when a manifest matches the requested worker inputs and outputs."""
    if not isinstance(manifest, dict):
        return False

    signature = manifest.get('signature')
    if signature != build_worker_manifest_signature(dem_context, config, time_versions):
        return False

    successful_outputs = manifest.get('successful_outputs') or []
    difference_results = manifest.get('difference_results') or []
    expected_differences = max(0, len(time_versions) - 1)
    if len(successful_outputs) != len(time_versions) or len(difference_results) != expected_differences:
        return False

    for output in successful_outputs:
        if not _manifest_file_exists(output_dir, output.get('file')):
            return False
        vector_result = output.get('vector_result') or {}
        if vector_result and not _manifest_file_exists(output_dir, vector_result.get('vector_file')):
            return False

    for diff in difference_results:
        diff_result = diff.get('diff_result') or {}
        if diff_result and not _manifest_file_exists(output_dir, diff_result.get('diff_file')):
            return False

    return True


def _relativize_output_path(output_dir, path_value):
    """Store manifest paths relative to the per-DEM output directory."""
    if not path_value:
        return None
    return os.path.relpath(path_value, output_dir)


def _absolutize_output_path(output_dir, path_value):
    """Resolve a manifest relative path back to an absolute path."""
    if not path_value:
        return None
    return os.path.join(output_dir, path_value)


def build_worker_manifest(output_dir, dem_context, config, time_versions, successful_outputs, difference_results):
    """Build the manifest payload for a completed worker run."""
    return {
        'signature': build_worker_manifest_signature(dem_context, config, time_versions),
        'successful_outputs': [
            {
                'version': output['version'],
                'file': _relativize_output_path(output_dir, output.get('file')),
                'size_mb': output.get('size_mb'),
                'vector_result': (
                    {
                        'vector_file': _relativize_output_path(
                            output_dir,
                            (output.get('vector_result') or {}).get('vector_file'),
                        ),
                        'size_mb': (output.get('vector_result') or {}).get('size_mb'),
                    }
                    if output.get('vector_result')
                    else None
                ),
            }
            for output in successful_outputs
        ],
        'difference_results': [
            {
                'from_time': diff.get('from_time'),
                'to_time': diff.get('to_time'),
                'from_label': diff.get('from_label'),
                'to_label': diff.get('to_label'),
                'diff_result': (
                    {
                        'diff_file': _relativize_output_path(
                            output_dir,
                            (diff.get('diff_result') or {}).get('diff_file'),
                        ),
                        'size_mb': (diff.get('diff_result') or {}).get('size_mb'),
                    }
                    if diff.get('diff_result')
                    else None
                ),
            }
            for diff in difference_results
        ],
    }


def write_worker_manifest(output_dir, manifest):
    """Write the manifest atomically after a complete worker run."""
    manifest_path = get_worker_manifest_path(output_dir)
    temp_manifest_path = f"{manifest_path}.tmp"
    with open(temp_manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
    os.replace(temp_manifest_path, manifest_path)


def hydrate_worker_result_from_manifest(output_dir, dem_context, manifest):
    """Rebuild worker outputs from a cached manifest without starting GRASS."""
    successful_outputs = []
    difference_results = []

    for output in manifest.get('successful_outputs') or []:
        vector_result = output.get('vector_result') or None
        successful_outputs.append({
            'selected_area': dem_context.get('selected_area'),
            'county_group_name': dem_context.get('county_group_name'),
            'dem_path': dem_context.get('dem_path'),
            'dem_stem': dem_context.get('dem_stem'),
            'version': output['version'],
            'file': _absolutize_output_path(output_dir, output.get('file')),
            'grass_layer': None,
            'grass_layer_name': None,
            'grass_layer_live': False,
            'vector_result': (
                {
                    'vector_file': _absolutize_output_path(output_dir, vector_result.get('vector_file')),
                    'grass_vector_layer': None,
                    'grass_vector_layer_live': False,
                    'size_mb': vector_result.get('size_mb'),
                }
                if vector_result
                else None
            ),
            'size_mb': output.get('size_mb'),
        })

    for diff in manifest.get('difference_results') or []:
        diff_result = diff.get('diff_result') or None
        difference_results.append({
            'selected_area': dem_context.get('selected_area'),
            'county_group_name': dem_context.get('county_group_name'),
            'dem_path': dem_context.get('dem_path'),
            'dem_stem': dem_context.get('dem_stem'),
            'from_time': diff.get('from_time'),
            'to_time': diff.get('to_time'),
            'from_label': diff.get('from_label'),
            'to_label': diff.get('to_label'),
            'diff_result': (
                {
                    'diff_file': _absolutize_output_path(output_dir, diff_result.get('diff_file')),
                    'size_mb': diff_result.get('size_mb'),
                }
                if diff_result
                else None
            ),
        })

    return {
        'dem_context': dem_context,
        'output_dir': output_dir,
        'successful_outputs': successful_outputs,
        'difference_results': difference_results,
        'missing_time_labels': [],
        'skipped_differences': [],
        'error': None,
        'from_manifest': True,
    }

# =============================================================================
# GRASS GIS OPERATIONS
# =============================================================================

def execute_grass_sunmask_calculation(grass_session, grass_dem_layer, time_config, label, file_info, output_dir, config):
    """
    Execute sunmask calculation for a specific time using GRASS GIS.
    
    Args:
        grass_session: GRASS session information
        grass_dem_layer: DEM layer name in GRASS
        time_config: Time configuration dictionary
        label: Descriptive label for this calculation
        file_info: File progress information
        output_dir: Output directory for results
    
    Returns:
        dict: Result with grass_layer and output_file, or None if failed
    """
    from sunmaskV2 import progress_bar_thread
    
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            raise FileNotFoundError("Could not locate grass84.bat for the active GRASS session")

        # Parse time configuration
        hour, minute, second = map(int, time_config['time'].split(':'))
        time_suffix = time_config['time'].replace(':', '')
        sunmask_layer_name = f"sunmask_{time_suffix}"
        
        print(f"☀️ Computing sunmask for {label} ({time_config['time']})")
        
        # Build GRASS command
        analysis_date = str(config.get('analysis_date', DEFAULT_CONFIG['analysis_date'])).split('-')
        timezone = config.get('timezone', DEFAULT_CONFIG['timezone'])
        sunmask_command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.sunmask",
            f"elevation={grass_dem_layer}",
            f"year={analysis_date[0]}",
            f"month={analysis_date[1]}",
            f"day={analysis_date[2]}",
            f"hour={hour:02d}",
            f"minute={minute:02d}",
            f"second={second:02d}",
            f"timezone={timezone}",
            f"output={sunmask_layer_name}",
            "--overwrite"
        ]
        
        # Execute with progress tracking (estimate based on resolution)
        res = 100
        try:
            res = int(grass_session.get('resolution', 100))
        except Exception:
            res = 100
        # Heuristic: 50m can take much longer; give a generous estimate for the progress bar
        est_seconds = 7200 if res <= 50 else 1800  # 2h for 50m; 30m for >=100m
        show_progress_bar = bool(config.get('show_progress_bar', True))
        progress_dict = {'completed': False, 'error': False, 'start_time': time.time()}
        progress_thread = None
        if show_progress_bar:
            progress_thread = threading.Thread(
                target=progress_bar_thread,
                args=(progress_dict, est_seconds, file_info)
            )
            progress_thread.daemon = True
            progress_thread.start()
        
        # Run without a hard timeout to avoid aborting long 50m runs
        result = subprocess.run(
            sunmask_command,
            capture_output=True,
            text=True,
            cwd=grass_session['location_path'],
            env=grass_session.get('env'),
        )
        
        progress_dict['completed'] = True
        if progress_thread:
            progress_thread.join(timeout=1)
        
        if result.returncode == 0:
            print(f"✅ Sunmask calculation completed for {label}")
            return export_sunmask_to_geotiff(grass_session, sunmask_layer_name, time_config, output_dir, config)
        else:
            print(f"❌ Sunmask calculation failed for {label}: {result.stderr}")
            return None
            
    except Exception as e:
        print(f"❌ Error in sunmask calculation for {label}: {e}")
        return None

def export_sunmask_to_geotiff(grass_session, sunmask_layer_name, time_config, output_dir, config):
    """
    Export GRASS sunmask layer to GeoTIFF format.
    
    Args:
        grass_session: GRASS session information
        sunmask_layer_name: Name of the sunmask layer in GRASS
        time_config: Time configuration dictionary
        output_dir: Output directory
    
    Returns:
        dict: Result with grass_layer and output_file, or None if failed
    """
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            raise FileNotFoundError("Could not locate grass84.bat for the active GRASS session")

        grass_layer = f"{sunmask_layer_name}@{grass_session['mapset']}"
        output_filename = build_time_series_raster_filename(config, time_config['expected_pattern'])
        output_file = os.path.join(output_dir, output_filename)
        
        export_command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.out.gdal",
            f"input={sunmask_layer_name}",
            f"output={output_file}",
            "format=GTiff",
            "createopt=COMPRESS=LZW,TILED=YES",
            "--overwrite"
        ]
        
        result = subprocess.run(
            export_command,
            capture_output=True,
            text=True,
            timeout=60,
            env=grass_session.get('env'),
        )
        
        if result.returncode == 0:
            print(f"✅ Exported to GeoTIFF: {output_filename}")
            if os.path.exists(output_file):
                file_size = os.path.getsize(output_file) / (1024 * 1024)
                print(f"   📊 File size: {file_size:.2f} MB")
                
                return {
                    'grass_layer': grass_layer,
                    'grass_layer_name': sunmask_layer_name,
                    'grass_layer_live': True,
                    'output_file': output_file,
                    'file_size_mb': file_size
                }
        
        print(f"❌ Export failed: {result.stderr}")
        return None
        
    except Exception as e:
        print(f"❌ Export error: {e}")
        return None

def import_existing_sunmask_to_grass(grass_session, sunmask_file, layer_name):
    """
    Import existing sunmask file into GRASS GIS.
    
    Args:
        grass_session: GRASS session information
        sunmask_file: Path to existing sunmask file
        layer_name: Name to assign in GRASS
    
    Returns:
        str: Full GRASS layer name or None if failed
    """
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            raise FileNotFoundError("Could not locate grass84.bat for the active GRASS session")

        print(f"📥 Importing: {os.path.basename(sunmask_file)}")
        
        import_command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.in.gdal",
            f"input={sunmask_file}",
            f"output={layer_name}",
            "--overwrite"
        ]
        
        result = subprocess.run(
            import_command,
            capture_output=True,
            text=True,
            timeout=60,
            env=grass_session.get('env'),
        )
        
        if result.returncode == 0:
            full_layer_name = f"{layer_name}@{grass_session['mapset']}"
            print(f"✅ Imported as: {full_layer_name}")
            return full_layer_name
        else:
            print(f"❌ Import failed: {result.stderr}")
            return None
            
    except Exception as e:
        print(f"❌ Import error: {e}")
        return None

# =============================================================================
# QGIS LAYER MANAGEMENT
# =============================================================================

def create_sunmask_raster_layer(raster_file, layer_name):
    """
    Create QGIS raster layer with sunmask symbology.
    
    Args:
        raster_file: Path to raster file
        layer_name: Display name for layer
    
    Returns:
        QgsRasterLayer: Styled raster layer or None if failed
    """
    if not verify_qgis_availability():
        print(f"⚠️ QGIS not available for layer: {layer_name}")
        return None
    
    try:
        print(f"🗺️ Creating raster layer: {layer_name}")
        
        raster_layer = QgsRasterLayer(raster_file, layer_name)
        
        if raster_layer.isValid():
            # Apply sunmask-specific symbology
            provider = raster_layer.dataProvider()
            renderer = QgsSingleBandGrayRenderer(provider, 1)
            renderer.setGradient(QgsSingleBandGrayRenderer.WhiteToBlack)
            
            # Configure contrast for sunmask range (0-1)
            contrast = QgsContrastEnhancement(provider.dataType(1))
            contrast.setMinimumValue(0)
            contrast.setMaximumValue(1)
            contrast.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
            
            renderer.setContrastEnhancement(contrast)
            raster_layer.setRenderer(renderer)
            raster_layer.triggerRepaint()
            
            print(f"✅ Raster layer created: {layer_name}")
            return raster_layer
        else:
            print(f"❌ Invalid raster layer: {layer_name}")
            return None
            
    except Exception as e:
        print(f"❌ Error creating raster layer {layer_name}: {e}")
        return None

def create_sunmask_vector_layer(vector_file, layer_name):
    """
    Create QGIS vector layer from GeoPackage.
    
    Args:
        vector_file: Path to vector file
        layer_name: Display name for layer
    
    Returns:
        QgsVectorLayer: Vector layer or None if failed
    """
    if not verify_qgis_availability():
        print(f"⚠️ QGIS not available for vector layer: {layer_name}")
        return None
    
    try:
        print(f"🗺️ Creating vector layer: {layer_name}")
        
        vector_layer = QgsVectorLayer(vector_file, layer_name, "ogr")
        
        if vector_layer.isValid():
            print(f"✅ Vector layer created: {layer_name}")
            return vector_layer
        else:
            print(f"❌ Invalid vector layer: {layer_name}")
            return None
            
    except Exception as e:
        print(f"❌ Error creating vector layer {layer_name}: {e}")
        return None

# =============================================================================
# GEOMETRY VALIDATION UTILITIES
# =============================================================================

# =============================================================================
# VECTOR PROCESSING
# =============================================================================
# =============================================================================

def rasterize_sunmask_to_vector(
    grass_session,
    sunmask_file,
    output_dir,
    time_label,
    config,
    *,
    grass_raster_name=None,
    grass_raster_live=False,
):
    """
    Convert sunmask raster to vector polygons using GRASS GIS.
    
    Args:
        grass_session: GRASS session information
        sunmask_file: Path to sunmask raster file
        output_dir: Output directory for vector file
        time_label: Time label for naming
    
    Returns:
        dict: Result with vector_file and metadata, or None if failed
    """
    try:
        print(f"🔄 Vectorizing: {os.path.basename(sunmask_file)}")
        
        # Check if vector already exists
        vector_filename = build_time_series_vector_filename(config, time_label)
        vector_output_file = os.path.join(output_dir, vector_filename)
        temp_raster = None
        vector_name = f"sunmask_vector_{time_label}"
        source_raster_name = grass_raster_name

        if not source_raster_name:
            temp_raster = f"temp_sunmask_{uuid.uuid4().hex[:8]}"
            import_success = import_raster_to_grass(grass_session, sunmask_file, temp_raster)
            if not import_success:
                return None
            source_raster_name = temp_raster

        if os.path.exists(vector_output_file):
            file_size = os.path.getsize(vector_output_file) / (1024 * 1024)
            if grass_raster_live and source_raster_name:
                vector_success = convert_raster_to_vector(grass_session, source_raster_name, vector_name)
                if not vector_success:
                    if temp_raster:
                        cleanup_grass_raster(grass_session, temp_raster)
                    return None
                if temp_raster:
                    cleanup_grass_raster(grass_session, temp_raster)
                print(f"   ✅ Vector exists on disk and was recreated in GRASS: {vector_filename} ({file_size:.2f} MB)")
                return {
                    'vector_file': vector_output_file,
                    'grass_vector_layer': f"{vector_name}@{grass_session['mapset']}",
                    'grass_vector_layer_live': True,
                    'size_mb': file_size
                }

            if temp_raster:
                cleanup_grass_raster(grass_session, temp_raster)
            print(f"   ✅ Vector exists: {vector_filename} ({file_size:.2f} MB)")
            return {
                'vector_file': vector_output_file,
                'grass_vector_layer': None,
                'grass_vector_layer_live': False,
                'size_mb': file_size
            }

        vector_success = convert_raster_to_vector(grass_session, source_raster_name, vector_name)
        if not vector_success:
            if temp_raster:
                cleanup_grass_raster(grass_session, temp_raster)
            return None

        export_success = export_vector_to_geopackage(grass_session, vector_name, vector_output_file)
        if not export_success:
            if temp_raster:
                cleanup_grass_raster(grass_session, temp_raster)
            return None

        if temp_raster:
            cleanup_grass_raster(grass_session, temp_raster)

        if os.path.exists(vector_output_file):
            file_size = os.path.getsize(vector_output_file) / (1024 * 1024)
            print(f"   ✅ Vector created: {vector_filename} ({file_size:.2f} MB)")
            
            return {
                'vector_file': vector_output_file,
                'grass_vector_layer': f"{vector_name}@{grass_session['mapset']}",
                'grass_vector_layer_live': True,
                'size_mb': file_size
            }
        else:
            print(f"   ❌ Vector file not found: {vector_output_file}")
            return None
            
    except Exception as e:
        print(f"   ❌ Vectorization error: {e}")
        return None

def import_raster_to_grass(grass_session, raster_file, layer_name):
    """Import raster file to GRASS GIS."""
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            return False

        command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.in.gdal",
            f"input={raster_file}",
            f"output={layer_name}",
            "--overwrite"
        ]
        
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=60,
            env=grass_session.get('env'),
        )
        return result.returncode == 0
        
    except Exception:
        return False

def convert_raster_to_vector(grass_session, raster_name, vector_name):
    """Convert raster to vector using GRASS r.to.vect."""
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            return False

        command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.to.vect",
            f"input={raster_name}",
            f"output={vector_name}",
            "type=area",
            "column=sunlit",
            "--overwrite"
        ]
        
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=120,
            env=grass_session.get('env'),
        )
        return result.returncode == 0
        
    except Exception:
        return False

def export_vector_to_geopackage(grass_session, vector_name, output_file):
    """Export vector to GeoPackage format."""
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            return False

        command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.out.ogr",
            f"input={vector_name}",
            f"output={output_file}",
            "format=GPKG",
            "--overwrite"
        ]
        
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=60,
            env=grass_session.get('env'),
        )
        return result.returncode == 0
        
    except Exception:
        return False

def cleanup_grass_raster(grass_session, raster_name):
    """Clean up temporary GRASS raster."""
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            return

        command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "g.remove",
            "type=raster",
            f"name={raster_name}",
            "-f"
        ]
        
        subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            env=grass_session.get('env'),
        )
        
    except Exception:
        pass

def calculate_vector_difference(grass_session, vector_result1, vector_result2, time_label1, time_label2, output_dir, config):
    """
    Calculate vector difference between consecutive sunmask layers with robust error handling.
    
    Args:
        grass_session: GRASS session information
        vector_layer1: Path to first vector layer (earlier time)
        vector_layer2: Path to second vector layer (later time)
        time_label1: Time label for first layer
        time_label2: Time label for second layer
        output_dir: Output directory
    
    Returns:
        dict: Result with diff_file and metadata, or None if failed
    """
    try:
        print(f"🔀 Computing difference: {time_label1} → {time_label2}")
        
        # Check if difference already exists
        diff_filename = build_time_series_difference_filename(config, time_label1, time_label2)
        diff_output_file = os.path.join(output_dir, diff_filename)
        
        if os.path.exists(diff_output_file):
            file_size = os.path.getsize(diff_output_file) / (1024 * 1024)
            print(f"   ✅ Difference exists: {diff_filename} ({file_size:.2f} MB)")
            return {
                'diff_file': diff_output_file,
                'size_mb': file_size
            }
        
        vector_layer1 = (vector_result1 or {}).get('vector_file')
        vector_layer2 = (vector_result2 or {}).get('vector_file')

        # Validate input files exist
        if not vector_layer1 or not os.path.exists(vector_layer1):
            print(f"   ❌ Vector layer 1 not found: {vector_layer1}")
            return None
             
        if not vector_layer2 or not os.path.exists(vector_layer2):
            print(f"   ❌ Vector layer 2 not found: {vector_layer2}")
            return None
        
        print(f"   📁 Input 1: {os.path.basename(vector_layer1)}")
        print(f"   📁 Input 2: {os.path.basename(vector_layer2)}")
        
        # Use GRASS processing only here so worker threads never create QGIS objects.
        print(f"   🌱 Running GRASS processing...")
        grass_result = perform_grass_difference(
            grass_session,
            vector_result1,
            vector_result2,
            time_label1,
            time_label2,
            diff_output_file,
        )
        if grass_result:
            print(f"   ✅ GRASS processing successful")
            return grass_result
        return None
        
    except Exception as e:
        print(f"   ❌ Difference calculation error: {e}")
        import traceback
        print(f"   📋 Error details: {traceback.format_exc()}")
        return None

def attempt_qgis_difference(vector_layer1, vector_layer2, output_file, config=None):
    """Attempt to use QGIS processing for vector difference."""
    if not verify_qgis_availability():
        return None
    
    try:
        # Try to import processing module dynamically
        try:
            from qgis import processing
        except ImportError:
            print(f"   ⚠️ QGIS processing module not available")
            return None
        
        # Simple check for processing availability
        if not (hasattr(processing, 'run') and callable(getattr(processing, 'run'))):
            return None
        
        print(f"   📊 Using QGIS native:difference")
        
        # Load layers
        layer1 = QgsVectorLayer(vector_layer1, "temp_layer1", "ogr")
        layer2 = QgsVectorLayer(vector_layer2, "temp_layer2", "ogr")
        
        if not (layer1.isValid() and layer2.isValid()):
            print(f"   ❌ Invalid input layers")
            return None
        
        print(f"   🧮 Computing difference...")
        # Align QGIS grid snapping to our configured resolution (e.g., 50 m)
        resolved_config = config or DEFAULT_CONFIG
        grid_size = resolved_config.get('resolution')
        if not isinstance(grid_size, (int, float)) or grid_size <= 0:
            grid_size = None
        if grid_size:
            print(f"   📏 Grid size (snap): {grid_size}")
        try:
            result = processing.run("native:difference", {
                'INPUT': layer2,
                'OVERLAY': layer1,
                'OUTPUT': output_file,
                'GRID_SIZE': grid_size
            })
            
            if os.path.exists(output_file):
                file_size = os.path.getsize(output_file) / (1024 * 1024)
                print(f"   ✅ QGIS difference: {os.path.basename(output_file)} ({file_size:.2f} MB)")
                return {
                    'diff_file': output_file,
                    'size_mb': file_size
                }
            else:
                print(f"   ❌ Output file not created")
                return None
                
        except Exception as e:
            print(f"   ❌ Difference calculation failed: {e}")
            return None
        
    except Exception as e:
        print(f"   ❌ QGIS processing failed: {e}")
        return None

def validate_and_fix_geometries_memory(layer):
    """Validate and fix geometries for a memory layer."""
    try:
        from qgis import processing
        
        if not layer or not layer.isValid():
            return None
        
        # Remove invalid geometries
        valid_result = processing.run("native:extractbyexpression", {
            'INPUT': layer,
            'EXPRESSION': '$geometry is not null AND is_valid($geometry) AND area($geometry) > 0',
            'OUTPUT': 'memory:'
        })
        
        return valid_result['OUTPUT']
        
    except Exception:
        return layer

def attempt_alternative_difference(layer1, layer2, output_file, config=None):
    """Alternative difference calculation using buffer method."""
    try:
        from qgis import processing
        
        print(f"   🔄 Trying alternative difference method...")
        
        # Method: Use buffer(0) to clean geometries further
        buffered_layer1_result = processing.run("native:buffer", {
            'INPUT': layer1,
            'DISTANCE': 0,
            'SEGMENTS': 5,
            'END_CAP_STYLE': 0,
            'JOIN_STYLE': 0,
            'MITER_LIMIT': 2,
            'DISSOLVE': False,
            'OUTPUT': 'memory:'
        })
        buffered_layer1 = buffered_layer1_result['OUTPUT']
        
        buffered_layer2_result = processing.run("native:buffer", {
            'INPUT': layer2,
            'DISTANCE': 0,
            'SEGMENTS': 5,
            'END_CAP_STYLE': 0,
            'JOIN_STYLE': 0,
            'MITER_LIMIT': 2,
            'DISSOLVE': False,
            'OUTPUT': 'memory:'
        })
        buffered_layer2 = buffered_layer2_result['OUTPUT']
        
        # Try difference again
        # Use same grid snapping as main path
        resolved_config = config or DEFAULT_CONFIG
        grid_size = resolved_config.get('resolution')
        if not isinstance(grid_size, (int, float)) or grid_size <= 0:
            grid_size = None
        result = processing.run("native:difference", {
            'INPUT': buffered_layer2,
            'OVERLAY': buffered_layer1,
            'OUTPUT': output_file,
            'GRID_SIZE': grid_size
        })
        
        if os.path.exists(output_file):
            file_size = os.path.getsize(output_file) / (1024 * 1024)
            print(f"   ✅ Alternative difference: {os.path.basename(output_file)} ({file_size:.2f} MB)")
            return {
                'diff_file': output_file,
                'size_mb': file_size
            }
        
        return None
        
    except Exception as e:
        print(f"   ❌ Alternative method failed: {e}")
        return None

def ensure_vector_layer_in_grass(grass_session, vector_result, default_layer_name):
    """Return a GRASS vector layer name, importing from disk only when needed."""
    live_layer_name = (vector_result or {}).get('grass_vector_layer')
    if live_layer_name and (vector_result or {}).get('grass_vector_layer_live'):
        return str(live_layer_name).split('@')[0], []

    imported_layer_name = f"{default_layer_name}_{uuid.uuid4().hex[:8]}"
    vector_file = (vector_result or {}).get('vector_file')
    if not vector_file or not import_vector_to_grass(grass_session, vector_file, imported_layer_name):
        return None, []
    return imported_layer_name, [imported_layer_name]


def perform_grass_difference(grass_session, vector_result1, vector_result2, time_label1, time_label2, output_file):
    """Perform vector difference using GRASS GIS."""
    try:
        print(f"   📊 Using GRASS v.overlay")
        
        temp_diff = f"diff_{time_label1}_{time_label2}_{uuid.uuid4().hex[:8]}"
        cleanup_vectors = []

        vector_layer1, cleanup1 = ensure_vector_layer_in_grass(
            grass_session,
            vector_result1,
            f"temp_vec1_{time_label1}",
        )
        if not vector_layer1:
            return None

        vector_layer2, cleanup2 = ensure_vector_layer_in_grass(
            grass_session,
            vector_result2,
            f"temp_vec2_{time_label2}",
        )
        if not vector_layer2:
            if cleanup1:
                cleanup_grass_vectors(grass_session, cleanup1)
            return None

        cleanup_vectors.extend(cleanup1)
        cleanup_vectors.extend(cleanup2)
        
        # Calculate difference
        if not calculate_grass_overlay(grass_session, vector_layer1, vector_layer2, temp_diff):
            if cleanup_vectors:
                cleanup_grass_vectors(grass_session, cleanup_vectors)
            return None
        
        # Export result
        if not export_vector_to_geopackage(grass_session, temp_diff, output_file):
            cleanup_grass_vectors(grass_session, cleanup_vectors + [temp_diff])
            return None
        
        # Cleanup
        cleanup_grass_vectors(grass_session, cleanup_vectors + [temp_diff])
        
        if os.path.exists(output_file):
            file_size = os.path.getsize(output_file) / (1024 * 1024)
            print(f"   ✅ GRASS difference: {os.path.basename(output_file)} ({file_size:.2f} MB)")
            return {
                'diff_file': output_file,
                'size_mb': file_size
            }
        
        return None
        
    except Exception as e:
        print(f"   ❌ GRASS difference error: {e}")
        return None

def import_vector_to_grass(grass_session, vector_file, layer_name):
    """Import vector file to GRASS."""
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            return False

        command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.in.ogr",
            f"input={vector_file}",
            f"output={layer_name}",
            "--overwrite"
        ]
        
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=60,
            env=grass_session.get('env'),
        )
        return result.returncode == 0
        
    except Exception:
        return False

def calculate_grass_overlay(grass_session, vector1, vector2, output_name):
    """Calculate overlay using GRASS v.overlay."""
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            return False

        # Use session/configured resolution as snapping threshold to align geometry grid
        snap_threshold = grass_session.get('resolution') if isinstance(grass_session, dict) else None
        if not isinstance(snap_threshold, (int, float)) or snap_threshold <= 0:
            snap_threshold = DEFAULT_CONFIG.get('resolution', 0)
        snap_arg = f"snap={float(snap_threshold)}" if snap_threshold else None
        command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.overlay",
            f"ainput={vector1}",
            f"binput={vector2}",
            f"output={output_name}",
            "operator=not",
            "--overwrite"
        ]
        if snap_arg:
            # Insert snap before overwrite to be safe
            command.insert(-1, snap_arg)
        
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=120,
            env=grass_session.get('env'),
        )
        return result.returncode == 0
        
    except Exception:
        return False

def cleanup_grass_vectors(grass_session, vector_names):
    """Clean up temporary GRASS vectors."""
    try:
        grass_executable = _get_grass_executable(grass_session)
        if not grass_executable:
            return

        command = [
            grass_executable,
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "g.remove",
            "type=vector",
            f"name={','.join(vector_names)}",
            "-f"
        ]
        
        subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            env=grass_session.get('env'),
        )
        
    except Exception:
        pass

# =============================================================================
# PROJECT MANAGEMENT
# =============================================================================

def get_or_create_layer_group(project, group_name):
    """
    Get existing layer group or create new one if it doesn't exist.
    
    Args:
        project: QgsProject instance
        group_name: Name of the layer group
    
    Returns:
        QgsLayerTreeGroup: The layer group (existing or newly created)
    """
    if not verify_qgis_availability():
        print(f"⚠️ QGIS not available for layer group: {group_name}")
        return None
    
    try:
        root = project.layerTreeRoot()
        
        # Check if group already exists
        existing_group = root.findGroup(group_name)
        if existing_group:
            print(f"✅ Found existing group: {group_name}")
            return existing_group
        
        # Create new group
        new_group = root.addGroup(group_name)
        print(f"✅ Created new group: {group_name}")
        return new_group
        
    except Exception as e:
        print(f"❌ Error with layer group {group_name}: {e}")
        return None

def get_or_create_subgroup(parent_group, subgroup_name):
    """
    Get existing subgroup or create new one if it doesn't exist.
    
    Args:
        parent_group: Parent QgsLayerTreeGroup
        subgroup_name: Name of the subgroup
    
    Returns:
        QgsLayerTreeGroup: The subgroup (existing or newly created)
    """
    try:
        # Check if subgroup already exists
        existing_subgroup = parent_group.findGroup(subgroup_name)
        if existing_subgroup:
            print(f"   ✅ Found existing subgroup: {subgroup_name}")
            return existing_subgroup
        
        # Create new subgroup
        new_subgroup = parent_group.addGroup(subgroup_name)
        print(f"   ✅ Created new subgroup: {subgroup_name}")
        return new_subgroup
        
    except Exception as e:
        print(f"   ❌ Error with subgroup {subgroup_name}: {e}")
        return None

def layer_exists_in_group(group, layer_name, source_path=None):
    """
    Check if a layer with the given name already exists in the group.
    
    Args:
        group: QgsLayerTreeGroup to search in
        layer_name: Name of the layer to find
        source_path: Optional file path to distinguish layers with the same display name
    
    Returns:
        bool: True if layer exists, False otherwise
    """
    try:
        normalized_source_path = None
        if source_path:
            normalized_source_path = os.path.normcase(os.path.normpath(source_path))
        for child in group.children():
            if hasattr(child, 'layer') and child.layer():
                if child.layer().name() == layer_name:
                    if not normalized_source_path:
                        return True
                    layer_source = child.layer().source()
                    normalized_layer_source = os.path.normcase(os.path.normpath(layer_source))
                    if (
                        normalized_layer_source == normalized_source_path
                        or normalized_layer_source.startswith(f"{normalized_source_path}|")
                    ):
                        return True
        return False
    except Exception:
        return False


def get_target_subgroup(parent_group, item):
    """Return the county subgroup for an item, or the parent group if not grouped by county."""
    county_group_name = (item or {}).get('county_group_name')
    if county_group_name:
        return get_or_create_subgroup(parent_group, county_group_name)
    return parent_group

def integrate_layers_into_qgis_project(successful_outputs, difference_results=None, config=None):
    """
    Integrate all generated layers into QGIS project with organized structure.
    
    Args:
        successful_outputs: List of successful processing results
        difference_results: List of difference calculation results
    
    Returns:
        bool: True if successful, False otherwise
    """
    import_dependencies()
    
    if not verify_qgis_availability():
        print("⚠️ QGIS not available - skipping project integration")
        return False
    
    try:
        print("\n🗺️ Integrating layers into QGIS project...")

        project = QgsProject.instance()
        if project is None:
            print("❌ QGIS project instance unavailable")
            return False

        project_path = (config or {}).get('project_file', DEFAULT_CONFIG['project_file'])
        target_project = os.path.normcase(os.path.normpath(project_path))
        current_project = project.fileName()
        current_project_norm = os.path.normcase(os.path.normpath(current_project)) if current_project else None

        if current_project_norm != target_project:
            if not project.read(project_path):
                print("❌ Failed to load project")
                return False

        diff_group = get_or_create_layer_group(project, "Sunmask Analysis")
        if not diff_group:
            print("❌ Failed to create main group")
            return False

        raster_group = get_or_create_subgroup(diff_group, "Raster Layers")
        vector_group = get_or_create_subgroup(diff_group, "Vector Layers")
        diff_layer_group = get_or_create_subgroup(diff_group, "Difference Layers")
        fixed_layer_group = get_or_create_subgroup(diff_group, "Fixed Geometry Layers")
        sunrise_group = get_or_create_subgroup(diff_group, "Sunrise cabins")

        print("✅ Layer groups ready:")
        print("   📁 Sunmask Analysis")
        print("      📁 Raster Layers")
        print("      📁 Vector Layers")
        print("      📁 Difference Layers")
        print("      📁 Fixed Geometry Layers")
        print("      📁 Sunrise cabins")

        raster_count = 0
        vector_count = 0
        diff_count = 0
        if (config or {}).get('add_raster_layers', True):
            raster_count = add_raster_layers_to_group(project, raster_group, successful_outputs, config)
        if (config or {}).get('add_vector_layers', True):
            vector_count = add_vector_layers_to_group(project, vector_group, successful_outputs, config)
        if (config or {}).get('add_difference_layers', True):
            diff_count = add_difference_layers_to_group(project, diff_layer_group, difference_results, config)

        fixed_count = 0
        sunrise_count = 0
        if difference_results:
            try:
                should_fix_geometries = (
                    (config or {}).get('fix_diff_geometries', True)
                    and (
                        (config or {}).get('add_fixed_layers', True)
                        or (config or {}).get('build_sunrise_layers', True)
                    )
                )
                if difference_results and should_fix_geometries:
                    difference_results = fix_difference_geometries(difference_results)
                    if (config or {}).get('add_fixed_layers', True):
                        fixed_count = add_fixed_difference_layers_to_group(project, fixed_layer_group, difference_results, config)
                    cabin_path = (config or {}).get('cabin_layer_path', DEFAULT_CONFIG.get('cabin_layer_path'))
                    if (
                        (config or {}).get('build_sunrise_layers', True)
                        and cabin_path
                        and sunrise_group
                    ):
                        sunrise_count = intersect_fixed_layers_with_cabins(
                            project,
                            sunrise_group,
                            difference_results,
                            cabin_path,
                            config,
                        )
            except Exception as fix_err:
                print(f"⚠️ Geometry fixing / sunrise integration failed: {fix_err}")

        if not project.write():
            print("⚠️ Failed to save project")
        else:
            print("✅ Project saved successfully")

        print(f"\n📊 Integration Summary:")
        print(f"   🗺️ Raster layers: {raster_count}")
        print(f"   📐 Vector layers: {vector_count}")
        print(f"   🔀 Difference layers: {diff_count}")
        print(f"   🛠️ Fixed difference layers: {fixed_count}")
        print(f"   🌅 Sunrise cabin layers: {sunrise_count}")

        return True

    except Exception as e:
        print(f"❌ Error integrating layers: {e}")
        return False

def add_raster_layers_to_group(project, group, successful_outputs, config=None):
    """Add raster layers to the specified group."""
    count = 0
    
    for output in successful_outputs:
        target_group = get_target_subgroup(group, output)
        layer_name = build_time_layer_name(output, output['version']['label'], "Sunmask")
        raster_file = output.get('file')
        
        # Check if layer already exists
        if layer_exists_in_group(target_group, layer_name, raster_file):
            print(f"   ✅ Layer already exists: {layer_name}")
            count += 1
            continue
        
        if not output.get('qgis_layer') and raster_file:
            if os.path.exists(raster_file):
                raster_layer = create_sunmask_raster_layer(raster_file, layer_name)
                if raster_layer:
                    output['qgis_layer'] = raster_layer
        
        if output.get('qgis_layer'):
            try:
                project.addMapLayer(output['qgis_layer'], False)
                target_group.addLayer(output['qgis_layer'])
                count += 1
                print(f"   ✅ Added raster: {output['qgis_layer'].name()}")
            except Exception as e:
                print(f"   ⚠️ Failed to add raster {output['version']['label']}: {e}")
    
    return count

def add_vector_layers_to_group(project, group, successful_outputs, config=None):
    """Add vector layers to the specified group."""
    count = 0
    
    for output in successful_outputs:
        target_group = get_target_subgroup(group, output)
        layer_name = build_time_layer_name(output, output['version']['label'], "Vector")
        vector_file = output.get('vector_result', {}).get('vector_file')
        
        # Check if layer already exists
        if layer_exists_in_group(target_group, layer_name, vector_file):
            print(f"   ✅ Layer already exists: {layer_name}")
            count += 1
            continue
        
        if not output.get('vector_qgis_layer') and vector_file:
            if os.path.exists(vector_file):
                vector_layer = create_sunmask_vector_layer(vector_file, layer_name)
                if vector_layer:
                    output['vector_qgis_layer'] = vector_layer
        
        if output.get('vector_qgis_layer'):
            try:
                project.addMapLayer(output['vector_qgis_layer'], False)
                target_group.addLayer(output['vector_qgis_layer'])
                count += 1
                print(f"   ✅ Added vector: {output['vector_qgis_layer'].name()}")
            except Exception as e:
                print(f"   ⚠️ Failed to add vector {output['version']['label']}: {e}")
    
    return count

def add_difference_layers_to_group(project, group, difference_results, config=None):
    """Add difference layers to the specified group."""
    count = 0
    
    if not difference_results:
        return count
    
    for diff in difference_results:
        target_group = get_target_subgroup(group, diff)
        layer_name = build_transition_layer_name(diff, diff['from_label'], diff['to_label'], "Difference")
        diff_file = diff.get('diff_result', {}).get('diff_file')
        
        # Check if layer already exists
        if layer_exists_in_group(target_group, layer_name, diff_file):
            print(f"   ✅ Layer already exists: {layer_name}")
            count += 1
            continue
        
        if not diff.get('qgis_layer') and diff_file:
            if os.path.exists(diff_file):
                diff_layer = create_sunmask_vector_layer(diff_file, layer_name)
                if diff_layer:
                    diff['qgis_layer'] = diff_layer
        
        if diff.get('qgis_layer'):
            try:
                project.addMapLayer(diff['qgis_layer'], False)
                target_group.addLayer(diff['qgis_layer'])
                count += 1
                print(f"   ✅ Added difference: {diff['qgis_layer'].name()}")
            except Exception as e:
                print(f"   ⚠️ Failed to add difference {diff['from_label']} → {diff['to_label']}: {e}")
    
    return count

def fix_difference_geometries(difference_results):
    """Run native:fixgeometries on each difference layer and store results.

    Args:
        difference_results (list): List of difference result dicts (each contains diff_result with diff_file)
        output_dir (str): Directory where fixed files will be written

    Returns:
        list: Updated difference_results with 'fixed_result' entries added where successful
    """
    if not difference_results:
        return difference_results

    # Ensure processing framework and native provider are ready
    if not ensure_processing_initialized():
        print("⚠️ Processing framework unavailable. Skipping geometry fixing stage.")
        return difference_results

    # Import processing after ensured initialization
    try:
        from qgis import processing
    except Exception as e:
        print(f"⚠️ Processing import failed post-initialization: {e}")
        return difference_results

    print("\n🛠️ Fixing geometries for difference layers...")
    for diff in difference_results:
        diff_info = diff.get('diff_result') or {}
        diff_file = diff_info.get('diff_file')
        if not diff_file or not os.path.exists(diff_file):
            continue

        # Skip if already fixed
        if diff.get('fixed_result', {}).get('fixed_file'):
            continue

        base_name = os.path.splitext(os.path.basename(diff_file))[0]
        output_dir = os.path.dirname(diff_file)
        fixed_filename = f"{base_name}_fixed.gpkg"
        fixed_path = os.path.join(output_dir, fixed_filename)

        # If file exists, trust it and attach
        if os.path.exists(fixed_path):
            size_mb = os.path.getsize(fixed_path)/(1024*1024)
            diff['fixed_result'] = {
                'fixed_file': fixed_path,
                'size_mb': size_mb,
                'from_cache': True
            }
            print(f"   ♻️ Using cached fixed layer: {fixed_filename} ({size_mb:.2f} MB)")
            continue

        try:
            layer = QgsVectorLayer(diff_file, base_name, 'ogr')
            if not layer.isValid():
                print(f"   ❌ Invalid layer, skip: {diff_file}")
                continue

            print(f"   🔧 Fixing: {os.path.basename(diff_file)} -> {fixed_filename}")
            try:
                # Preferred path: processing.run
                if hasattr(processing, 'run'):
                    processing.run("native:fixgeometries", {
                        'INPUT': layer,
                        'OUTPUT': fixed_path
                    })
                else:
                    raise RuntimeError("processing.run not available")
            except Exception as alg_err:
                # Fallback attempt using algorithm instance directly (rarely needed)
                print(f"      ⚠️ Primary fixgeometries call failed: {alg_err}")
                try:
                    from qgis.core import (QgsApplication, QgsProcessingContext, QgsProcessingFeedback)
                    reg = QgsApplication.processingRegistry()
                    alg = reg.algorithmById("native:fixgeometries") if reg else None
                    if not alg:
                        raise RuntimeError("native:fixgeometries algorithm not found in registry")
                    context = QgsProcessingContext()
                    feedback = QgsProcessingFeedback()
                    params = {'INPUT': layer, 'OUTPUT': fixed_path}
                    alg.run(params, context, feedback)
                except Exception as fb_err:
                    print(f"      ❌ Fix geometries failed (fallback): {fb_err}")
                    continue

            # Validate output
            if os.path.exists(fixed_path):
                size_mb = os.path.getsize(fixed_path)/(1024*1024)
                diff['fixed_result'] = {
                    'fixed_file': fixed_path,
                    'size_mb': size_mb,
                    'from_cache': False
                }
                print(f"      ✅ Fixed saved: {fixed_filename} ({size_mb:.2f} MB)")
            else:
                print(f"      ❌ Fixed file not created: {fixed_filename}")
        except Exception as e:
            print(f"   ❌ Error fixing {diff_file}: {e}")

    return difference_results

def add_fixed_difference_layers_to_group(project, group, difference_results, config=None):
    """Add fixed geometry difference layers to the specified group."""
    count = 0
    if not difference_results:
        return count
    for diff in difference_results:
        fixed_info = diff.get('fixed_result') or {}
        fixed_file = fixed_info.get('fixed_file')
        if not fixed_file or not os.path.exists(fixed_file):
            continue

        target_group = get_target_subgroup(group, diff)
        layer_name = build_transition_layer_name(
            diff,
            diff.get('from_label', '?'),
            diff.get('to_label', '?'),
            "Fixed",
        )

        if layer_exists_in_group(target_group, layer_name, fixed_file):
            count += 1
            continue

        layer = create_sunmask_vector_layer(fixed_file, layer_name)
        if layer:
            try:
                project.addMapLayer(layer, False)
                target_group.addLayer(layer)
                count += 1
                diff['fixed_result']['qgis_layer'] = layer
                print(f"   ✅ Added fixed difference: {layer.name()}")
            except Exception as e:
                print(f"   ⚠️ Failed to add fixed layer {layer_name}: {e}")
    return count

# -----------------------------------------------------------------------------
# Sunrise cabins intersection
# -----------------------------------------------------------------------------
def intersect_fixed_layers_with_cabins(project, sunrise_group, difference_results, cabin_layer_path, config=None):
    """Run intersection (native:intersection) between cabin layer and each fixed difference layer.

    Produces a new layer named "Sunrise <from_label> → <to_label>" added under Sunrise Cabins group.
    Existing outputs are reused.
    """
    if not difference_results:
        return 0
    # First attempt normal initialization
    init_ok = ensure_processing_initialized()
    if not init_ok:
        print("⚠️ Initial processing init failed, forcing load...")
        if not force_initialize_processing():
            print("❌ Unable to initialize Processing - aborting intersections")
            return 0
    try:
        from qgis import processing  # noqa: F401
    except Exception as e:
        print(f"❌ Processing module still unavailable: {e}")
        return 0

    cabin_layer = QgsVectorLayer(cabin_layer_path, "Cabins", "ogr")
    if not cabin_layer.isValid():
        print(f"❌ Cabin layer invalid: {cabin_layer_path}")
        return 0

    added = 0
    print("\n🌅 Intersections with cabins (Sunrise Cabins)...")
    for diff in difference_results:
        fixed_info = diff.get('fixed_result') or {}
        fixed_file = fixed_info.get('fixed_file')
        if not fixed_file or not os.path.exists(fixed_file):
            continue
        from_label = diff.get('from_label', '?')
        to_label = diff.get('to_label', '?')
        target_group = get_target_subgroup(sunrise_group, diff)
        layer_name = build_transition_layer_name(diff, from_label, to_label, "Sunrise")
        output_dir = os.path.dirname(fixed_file)
        sunrise_filename = build_time_series_sunrise_filename(diff, from_label, to_label)
        sunrise_path = os.path.join(output_dir, sunrise_filename)
        if layer_exists_in_group(target_group, layer_name, sunrise_path):
            added += 1
            continue
        if os.path.exists(sunrise_path):
            sunrise_layer = create_sunmask_vector_layer(sunrise_path, layer_name)
            if sunrise_layer:
                project.addMapLayer(sunrise_layer, False)
                target_group.addLayer(sunrise_layer)
                diff['sunrise_result'] = {
                    'sunrise_file': sunrise_path,
                    'size_mb': os.path.getsize(sunrise_path)/(1024*1024),
                    'from_cache': True
                }
                added += 1
                continue
        print(f"   🔁 Intersection: {os.path.basename(fixed_file)} ∩ cabins → {sunrise_filename}")
        try:
            params = {
                'INPUT': cabin_layer,
                'INPUT_FIELDS': [],
                'OVERLAY': fixed_file,
                'OVERLAY_FIELDS': [],
                'OVERLAY_FIELDS_PREFIX': '',
                'GRID_SIZE': None,
                'OUTPUT': sunrise_path
            }
            res = processing.run("native:intersection", params)
        except Exception as inter_err:
            # Retry path if plugin not loaded
            if 'Processing plugin has not been loaded' in str(inter_err):
                print("      ⚠️ Processing not loaded (first attempt). Forcing re-init and retry...")
                if force_initialize_processing():
                    try:
                        from qgis import processing as _processing  # re-import
                        res = _processing.run("native:intersection", params)
                    except Exception as inter_err2:
                        print(f"   ❌ Retry failed {layer_name}: {inter_err2}")
                        continue
                else:
                    print("   ❌ Forced processing init failed")
                    continue
            else:
                print(f"   ❌ Intersection error {layer_name}: {inter_err}")
                continue
        out_path = res.get('OUTPUT') if isinstance(res, dict) else sunrise_path
        if out_path and os.path.exists(out_path):
            sunrise_layer = create_sunmask_vector_layer(out_path, layer_name)
            if sunrise_layer:
                project.addMapLayer(sunrise_layer, False)
                target_group.addLayer(sunrise_layer)
                diff['sunrise_result'] = {
                    'sunrise_file': out_path,
                    'size_mb': os.path.getsize(out_path)/(1024*1024),
                    'from_cache': False
                }
                added += 1
                print(f"   ✅ Sunrise layer created: {layer_name}")
        else:
            print(f"   ❌ No output produced for {layer_name}")
    return added

# =============================================================================
# MAIN PROCESSING LOGIC
# =============================================================================

def process_single_dem_time_series(dem_path_info, time_versions, output_root_dir, base_config):
    """Process all time steps for a single DEM, intended to run inside a worker."""
    dem_path, index, total = dem_path_info
    dem_context = build_dem_context(base_config, dem_path)
    output_dir = build_dem_output_directory(output_root_dir, dem_context)
    os.makedirs(output_dir, exist_ok=True)

    worker_config = base_config.copy()
    worker_config['show_progress_bar'] = bool(worker_config.get('max_workers', 1) <= 1)

    print(f"\n🚀 Processing DEM {index}/{total}: {os.path.basename(dem_path)}")
    if worker_config.get('use_manifest_cache'):
        manifest = read_worker_manifest(output_dir)
        if manifest_matches(manifest, dem_context, worker_config, time_versions, output_dir):
            print(f"♻️ Reusing manifest cache for {dem_context['dem_stem']}")
            return hydrate_worker_result_from_manifest(output_dir, dem_context, manifest)

    existing_files = check_existing_sunmask_files(output_dir, time_versions, dem_context)
    missing_count = len(time_versions) - len(existing_files)

    successful_outputs = []
    difference_results = []
    grass_session = None

    try:
        from sunmaskV2 import grass_setUp, import_dem_to_grass, cleanup_on_error, cleanup_grass_location

        location_name = f"sunmask_ts_{dem_context['dem_stem']}_{uuid.uuid4().hex[:8]}"
        grass_session = grass_setUp(dem_path, location_name, worker_config['resolution'])
        if not grass_session:
            raise RuntimeError("Failed to setup GRASS environment")

        grass_dem_layer = None
        if missing_count > 0:
            print(f"\n📥 Importing DEM to GRASS for {dem_context['dem_stem']}...")
            grass_dem_layer = import_dem_to_grass(dem_path, grass_session)
            if not grass_dem_layer:
                raise RuntimeError("Failed to import DEM to GRASS")
            print(f"✅ DEM imported: {grass_dem_layer}")

        successful_outputs = process_time_versions(
            grass_session,
            grass_dem_layer,
            time_versions,
            existing_files,
            output_dir,
            dem_context,
            worker_config,
        )

        if len(successful_outputs) >= 2:
            difference_results = compute_consecutive_differences(
                grass_session,
                successful_outputs,
                output_dir,
                dem_context,
            )

        cleanup_grass_location(grass_session)
        grass_session = None

        successful_time_set = {output['version']['time'] for output in successful_outputs}
        skipped_differences = []
        for i in range(len(time_versions) - 1):
            if (
                time_versions[i]['time'] not in successful_time_set
                or time_versions[i + 1]['time'] not in successful_time_set
            ):
                skipped_differences.append(
                    f"{time_versions[i]['expected_pattern']}-{time_versions[i + 1]['expected_pattern']}"
                )

        if (
            worker_config.get('use_manifest_cache')
            and len(successful_time_set) == len(time_versions)
            and len(difference_results) == max(0, len(time_versions) - 1)
        ):
            manifest = build_worker_manifest(
                output_dir,
                dem_context,
                worker_config,
                time_versions,
                successful_outputs,
                difference_results,
            )
            write_worker_manifest(output_dir, manifest)

        return {
            'dem_context': dem_context,
            'output_dir': output_dir,
            'successful_outputs': successful_outputs,
            'difference_results': difference_results,
            'missing_time_labels': [
                version['label']
                for version in time_versions
                if version['time'] not in successful_time_set
            ],
            'skipped_differences': skipped_differences,
            'error': None,
        }

    except Exception as e:
        print(f"❌ Error processing {os.path.basename(dem_path)}: {e}")
        if grass_session:
            cleanup_on_error(grass_session, f"{dem_context['dem_stem']} failed: {e}")
        return {
            'dem_context': dem_context,
            'output_dir': output_dir,
            'successful_outputs': successful_outputs,
            'difference_results': difference_results,
            'missing_time_labels': [version['label'] for version in time_versions],
            'skipped_differences': [],
            'error': str(e),
        }


def resolve_run_configuration(config):
    """Resolve DEM targets and interactive selections before execution starts."""
    target_selection = resolve_time_series_targets(config)
    if not target_selection:
        return None

    resolved_config = config.copy()
    resolved_config['selected_area'] = target_selection.get('selected_area')

    selected_analysis_date = resolve_analysis_date(resolved_config)
    if not selected_analysis_date:
        return None
    resolved_config['analysis_date'] = selected_analysis_date

    selected_interval = resolve_selected_time_interval(resolved_config)
    if not selected_interval:
        return None
    resolved_config['selected_time_interval_label'] = selected_interval['label']

    return {
        'config': resolved_config,
        'target_selection': target_selection,
        'selected_analysis_date': selected_analysis_date,
        'selected_interval': selected_interval,
        'time_versions': build_time_versions_for_interval(selected_interval),
    }


def process_sunmask_time_series(config=None):
    """
    Main processing function for sunmask time series analysis.
    
    Args:
        config: Configuration dictionary (optional, uses defaults if not provided)
    
    Returns:
        bool: True if successful, False otherwise
    """
    if config is None:
        config = DEFAULT_CONFIG.copy()
    else:
        merged_config = DEFAULT_CONFIG.copy()
        merged_config.update(config)
        config = merged_config
    
    print("🌄 Sunmask Time Series Analysis")
    print("=" * 50)
    
    output_dir = os.path.join(config['output_base_dir'], "time_series_analysis")
    os.makedirs(output_dir, exist_ok=True)

    resolved_run = resolve_run_configuration(config)
    if not resolved_run:
        print(f"❌ Run parameters could not be resolved")
        return False

    config = resolved_run['config']
    target_selection = resolved_run['target_selection']
    config['selected_area'] = target_selection.get('selected_area')
    dem_file_paths = target_selection.get('dem_file_paths') or []
    missing_dem_files = target_selection.get('missing_dem_files') or []
    if not dem_file_paths:
        print(f"❌ No DEM files resolved for processing")
        return False
    
    summary_label = (
        f"{config['selected_area']} ({len(dem_file_paths)} DEMs)"
        if config.get('selected_area')
        else os.path.basename(dem_file_paths[0])
    )
    print(f"🎯 Target: {summary_label}")
    if config.get('selected_area'):
        print(f"🗺️ Selected area: {config['selected_area']}")
    print(f"🧩 Source DEMs: {len(dem_file_paths)}")
    if missing_dem_files:
        print(f"⚠️ Missing DEM files skipped: {len(missing_dem_files)}")
    print(f"📁 Source directory: {config['dem_directory']}")
    if len(dem_file_paths) == 1:
        print(f"📊 File size: {os.path.getsize(dem_file_paths[0]) / (1024 * 1024):.2f} MB")
    
    selected_analysis_date = resolved_run['selected_analysis_date']
    selected_interval = resolved_run['selected_interval']
    time_versions = resolved_run['time_versions']
    
    print(f"📅 Selected date: {selected_analysis_date}")
    print(f"⏰ Selected interval: {selected_interval['label']}")
    print(f"⏰ Processing {len(time_versions)} time points:")
    for i, version in enumerate(time_versions, 1):
        print(f"   {i:2d}. {version['label']}: {version['time']}")
    
    max_workers = max(1, min(config['max_workers'], len(dem_file_paths)))
    config['max_workers'] = max_workers
    print(f"📁 Output directory: {output_dir}")
    print(f"🧠 Parallel DEM workers: {max_workers}")
    
    try:
        indexed_dems = [(dem_path, i + 1, len(dem_file_paths)) for i, dem_path in enumerate(dem_file_paths)]
        worker_results = []
        completed_count = 0

        print(f"\n☀️ Processing sunmask calculations...")
        if max_workers == 1:
            for dem_info in indexed_dems:
                worker_results.append(process_single_dem_time_series(dem_info, time_versions, output_dir, config))
                completed_count += 1
                print(f"📊 DEM progress: {completed_count}/{len(indexed_dems)} completed")
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_dem = {
                    executor.submit(process_single_dem_time_series, dem_info, time_versions, output_dir, config): dem_info
                    for dem_info in indexed_dems
                }
                for future in as_completed(future_to_dem):
                    worker_results.append(future.result())
                    completed_count += 1
                    print(f"📊 DEM progress: {completed_count}/{len(indexed_dems)} completed")

        successful_outputs, difference_results = flatten_worker_results(worker_results)
        successful_outputs.sort(key=lambda item: (item.get('county_group_name') or '', item.get('dem_stem') or '', item['version']['time']))
        difference_results.sort(key=lambda item: (item.get('county_group_name') or '', item.get('dem_stem') or '', item['from_time']))

        integration_success = False
        if config.get('integrate_into_qgis', True):
            print(f"\n🗺️ Integrating layers into QGIS project...")
            integration_success = integrate_layers_into_qgis_project(successful_outputs, difference_results, config)

        print_processing_summary(
            successful_outputs,
            difference_results,
            summary_label,
            output_dir,
            integration_success,
            config.get('selected_time_interval_label'),
        )

        worker_failures = [result for result in worker_results if result.get('error')]
        if worker_failures:
            print("\n⚠️ Worker failures:")
            for failure in worker_failures:
                dem_name = failure.get('dem_context', {}).get('dem_stem', 'unknown_dem')
                print(f"   - {dem_name}: {failure['error']}")

        return len(successful_outputs) > 0
        
    except KeyboardInterrupt:
        print(f"\n❌ Processing interrupted by user")
        return False
        
    except Exception as e:
        print(f"\n❌ Processing error: {e}")
        print(f"📋 Error details:")
        traceback.print_exc()
        return False

def check_existing_sunmask_files(output_dir, time_versions, dem_context):
    """Check for existing sunmask files."""
    existing_files = {}
    
    print(f"\n🔍 Checking for existing files...")
    for version in time_versions:
        expected_filename = build_time_series_raster_filename(dem_context, version['expected_pattern'])
        file_path = os.path.join(output_dir, expected_filename)
        
        if os.path.exists(file_path):
            existing_files[version['time']] = {
                'file_path': file_path,
                'filename': expected_filename,
                'version': version
            }
            print(f"✅ Found: {version['label']} - {expected_filename}")
        else:
            print(f"❌ Missing: {version['label']} - {expected_filename}")
    
    return existing_files

def process_time_versions(grass_session, grass_dem_layer, time_versions, existing_files, output_dir, dem_context, config):
    """Process each time version for sunmask calculation."""
    successful_outputs = []
    
    for i, version in enumerate(time_versions, 1):
        print(f"\n   🕐 Processing {i:2d}/{len(time_versions)}: {version['label']}")
        
        if version['time'] in existing_files:
            # Process existing file
            result = process_existing_sunmask_file(
                grass_session, existing_files[version['time']], version, output_dir, dem_context
            )
        else:
            # Generate new sunmask
            result = generate_new_sunmask(
                grass_session, grass_dem_layer, version, i, len(time_versions), output_dir, dem_context, config
            )
        
        if result:
            successful_outputs.append(result)
        else:
            print(f"❌ Failed to process {version['label']}")
    
    return successful_outputs

def process_existing_sunmask_file(grass_session, existing_info, version, output_dir, dem_context):
    """Process an existing sunmask file."""
    print(f"   📁 Using existing: {existing_info['filename']}")
    
    # Import to GRASS
    time_suffix = version['time'].replace(':', '')
    grass_layer_name = f"sunmask_{time_suffix}"
    
    imported_layer = import_existing_sunmask_to_grass(
        grass_session, existing_info['file_path'], grass_layer_name
    )
    
    if not imported_layer:
        return None
    
    # Get file info
    file_size = os.path.getsize(existing_info['file_path']) / (1024 * 1024)
    print(f"   📊 File size: {file_size:.2f} MB")
    
    # Vectorize
    vector_result = rasterize_sunmask_to_vector(
        grass_session,
        existing_info['file_path'],
        output_dir,
        version['expected_pattern'],
        dem_context,
        grass_raster_name=grass_layer_name,
        grass_raster_live=True,
    )
    
    return {
        'selected_area': dem_context.get('selected_area'),
        'county_group_name': dem_context.get('county_group_name'),
        'dem_path': dem_context.get('dem_path'),
        'dem_stem': dem_context.get('dem_stem'),
        'version': version,
        'file': existing_info['file_path'],
        'grass_layer': imported_layer,
        'grass_layer_name': grass_layer_name,
        'grass_layer_live': True,
        'vector_result': vector_result,
        'size_mb': file_size
    }

def generate_new_sunmask(grass_session, grass_dem_layer, version, current_idx, total_count, output_dir, dem_context, config):
    """Generate a new sunmask calculation."""
    print(f"   🔧 Generating new sunmask...")
    
    if not grass_dem_layer:
        print(f"❌ No DEM layer available")
        return None
    
    # File progress info
    file_info = {'current': current_idx, 'total': total_count}
    
    # Execute sunmask calculation
    sunmask_result = execute_grass_sunmask_calculation(
        grass_session, grass_dem_layer, version, version['label'], file_info, output_dir, dict(config, **dem_context)
    )
    
    if not sunmask_result:
        return None
    
    print(f"✅ {version['label']} completed")
    print(f"   📄 Output: {sunmask_result['output_file']}")
    print(f"   📊 Size: {sunmask_result['file_size_mb']:.2f} MB")
    
    # Vectorize
    vector_result = rasterize_sunmask_to_vector(
        grass_session,
        sunmask_result['output_file'],
        output_dir,
        version['expected_pattern'],
        dem_context,
        grass_raster_name=sunmask_result.get('grass_layer_name'),
        grass_raster_live=sunmask_result.get('grass_layer_live', False),
    )
    
    return {
        'selected_area': dem_context.get('selected_area'),
        'county_group_name': dem_context.get('county_group_name'),
        'dem_path': dem_context.get('dem_path'),
        'dem_stem': dem_context.get('dem_stem'),
        'version': version,
        'file': sunmask_result['output_file'],
        'grass_layer': sunmask_result['grass_layer'],
        'grass_layer_name': sunmask_result.get('grass_layer_name'),
        'grass_layer_live': sunmask_result.get('grass_layer_live', False),
        'vector_result': vector_result,
        'size_mb': sunmask_result['file_size_mb']
    }

def compute_consecutive_differences(grass_session, successful_outputs, output_dir, dem_context):
    """Compute differences between consecutive time periods."""
    print(f"   📊 Computing {len(successful_outputs)-1} consecutive differences")
    
    difference_results = []
    
    for i in range(len(successful_outputs) - 1):
        current_output = successful_outputs[i]
        next_output = successful_outputs[i + 1]
        
        # Check if both have vector results
        if (current_output.get('vector_result') and 
            next_output.get('vector_result')):
            
            current_label = current_output['version']['expected_pattern']
            next_label = next_output['version']['expected_pattern']
            
            print(f"\n   🔍 Difference: {current_label} → {next_label}")
            
            # Calculate difference
            diff_result = calculate_vector_difference(
                grass_session,
                current_output['vector_result'],
                next_output['vector_result'],
                current_label,
                next_label,
                output_dir,
                dem_context,
            )
            
            if diff_result:
                difference_results.append({
                    'selected_area': dem_context.get('selected_area'),
                    'county_group_name': dem_context.get('county_group_name'),
                    'dem_path': dem_context.get('dem_path'),
                    'dem_stem': dem_context.get('dem_stem'),
                    'from_time': current_output['version']['time'],
                    'to_time': next_output['version']['time'],
                    'from_label': current_label,
                    'to_label': next_label,
                    'diff_result': diff_result,
                })
    
    if difference_results:
        print(f"\n   ✅ Generated {len(difference_results)} difference layers")
        for diff in difference_results:
            filename = os.path.basename(diff['diff_result']['diff_file'])
            size_mb = diff['diff_result']['size_mb']
            print(f"      • {diff['from_label']} → {diff['to_label']}: {filename} ({size_mb:.2f} MB)")
    
    return difference_results

def print_processing_summary(successful_outputs, difference_results, dem_filename, output_dir, integration_success, selected_interval_label=None):
    """Print processing summary."""
    print(f"\n🎉 Processing completed successfully!")
    print(f"   📤 Input: {dem_filename}")
    if selected_interval_label:
        print(f"   ⏰ Interval: {selected_interval_label}")
    print(f"   ✅ Processed {len(successful_outputs)} time points")
    
    vector_count = sum(1 for output in successful_outputs if output.get('vector_result'))
    print(f"   🔄 Vectorized {vector_count}/{len(successful_outputs)} layers")
    
    if difference_results:
        print(f"   🔀 Generated {len(difference_results)} difference layers")
    
    if integration_success:
        print(f"   🗺️ Integrated into QGIS project")
    
    print(f"   📁 Output directory: {output_dir}")

# =============================================================================
# STANDALONE GEOMETRY FIXING UTILITIES
# =============================================================================

def main_fix_geometries():
    """
    Main function to fix geometries in difference files.
    Can be run independently to fix problematic difference files.
    """
    print("🔧 Geometry Fixing Utility")
    print("=" * 50)
    
    # Check if QGIS is available
    if not verify_qgis_availability():
        print("❌ QGIS not available. Please run with QGIS Python:")
        print("   C:\\OSGeo4W\\bin\\python-qgis-ltr.bat sunmask_time_series_processor.py")
        return False
    
    # Default configuration
    output_dir = os.path.join(DEFAULT_CONFIG['output_base_dir'], "time_series_analysis")
    
    print(f"📁 Looking for difference files in: {output_dir}")
    
    if not os.path.exists(output_dir):
        print(f"❌ Directory not found: {output_dir}")
        return False
    
    # Fix specific file if provided as argument
    if len(sys.argv) > 1:
        specific_file = sys.argv[1]
        if os.path.isabs(specific_file):
            file_path = specific_file
        else:
            file_path = os.path.join(output_dir, specific_file)
        
        print(f"🎯 Specific file: {file_path}")
        print("⚠️ Geometry fixing functions have been removed")
        return False
    
    # Batch processing disabled
    print("⚠️ Batch geometry fixing functions have been removed")
    return False

def fix_specific_file():
    """Fix the specific problematic file mentioned in the error."""
    problem_file = r'C:/Users/KennethOpheimshaug/Dev/geosint/Qgis/sunmaskRes/time_series_analysis/diff_0535-0540.gpkg'
    
    print("🔧 Specific problematic file")
    print("=" * 50)
    print(f"🎯 Target file: {os.path.basename(problem_file)}")
    print("⚠️ Geometry fixing functions have been removed")
    
    return False

# =============================================================================
# MAIN EXECUTION
# =============================================================================

def main():
    """Main entry point with multiple execution modes."""
    print(f"🌄 Sunmask Time Series Processor")
    print(f"=" * 50)
    
    # Check command line arguments for different modes
    if len(sys.argv) > 1:
        mode = sys.argv[1].lower()
        
        if mode == 'fix' or mode == '--fix':
            # Geometry fixing mode
            return main_fix_geometries()
        elif mode == 'fix-specific' or mode == '--fix-specific':
            # Fix specific problematic file
            return fix_specific_file()
        elif mode.endswith('.gpkg'):
            # Fix specific file by filename
            print(f"🎯 Specific file: {mode}")
            file_path = mode if os.path.isabs(mode) else os.path.join(
                DEFAULT_CONFIG['output_base_dir'], "time_series_analysis", mode
            )
            print("⚠️ Geometry fixing functions have been removed")
            return False
    
    # Default mode: full sunmask processing
    print(f"📊 Running full sunmask time series analysis...")
    print(f"💡 Note: Geometry fixing functions have been removed")
    print(f"")
    
    print(f"🚀 Starting Sunmask Time Series Analysis")
    print(f"⏰ Start time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Setup environment
    setup_python_path()
    if DEFAULT_CONFIG.get('integrate_into_qgis', True):
        initialize_qgis_environment()
    
    # Record start time
    start_time = datetime.datetime.now()
    
    # Run processing
    success = process_sunmask_time_series()
    
    # Calculate duration
    end_time = datetime.datetime.now()
    duration = end_time - start_time
    
    # Print final summary
    print(f"\n📊 Processing Summary")
    print(f"=" * 50)
    print(f"⏰ Start: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"⏰ End: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"⏱️ Duration: {duration}")
    print(f"🎯 Status: {'SUCCESS' if success else 'FAILED'}")
    
    if success:
        print(f"\n💡 Next steps:")
        print(f"   - Review generated layers in QGIS")
        print(f"   - Analyze sunlight progression patterns")
        print(f"   - Export results for further analysis")
    else:
        print(f"\n💡 Troubleshooting:")
        print(f"   - Check DEM file accessibility")
        print(f"   - Verify GRASS GIS installation")
        print(f"   - Review error messages above")
    
    return success

if __name__ == "__main__":
    main()
