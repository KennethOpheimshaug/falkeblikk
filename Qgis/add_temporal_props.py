r"""
QGIS Radar Overlay Handler - Following PyQGIS Best Practices

This script adds radar-overlay images to QGIS as raster layers with temporal properties.
Must be run with QGIS Python environment following PyQGIS standalone script guidelines.

Uses the available images in Weather/log/radar/radar_last_3_hours
Adds the images to QGIS project as raster with temporal properties.


Usage: C:\OSGeo4W\bin\python-qgis-ltr.bat add_temporal_props.py
"""

import os
import re
import sys
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Utils.gis_tools import (
    initialize_qgis_application,
    load_project,
    setup_layer_group,
    load_raster_layer,
    add_layer_to_project
)
from Utils.paths import QGIS_PROJECT_FILE, RADAR_LAST_3_HOURS_DIR


RADAR_GROUP_PATH = "Prod/Weather/Radar/Radar-last-3-hours"

def parse_timestamp_from_filename(filename):
    """Parse timestamp from filename following PyQGIS naming conventions."""
    try:
        # Regular expression to extract timestamps (formats: MMDD_HHMM.tif, MMDD_HHMM_01.tif)
        timestamp_pattern = re.compile(r'(?P<day_month>\d{4})_(?P<hour_minute>\d{4})(?:_\d+)?\.tif$')
        
        match = timestamp_pattern.search(filename)
        if not match:
            return None
        
        timestamp_str = os.path.splitext(filename)[0]
        day_month = match.group("day_month")
        hour_minute = match.group("hour_minute")
        
        # Parse components (MMDD_HHMM format)
        month = int(day_month[:2])
        day = int(day_month[2:])
        hour = int(hour_minute[:2])
        minute = int(hour_minute[2:])
        
        # Get current year for temporal range
        current_year = datetime.now().year
        
        return {
            'timestamp_str': timestamp_str,
            'year': current_year,
            'month': month,
            'day': day,
            'hour': hour,
            'minute': minute
        }
        
    except Exception as e:
        print(f"❌ Error parsing timestamp from {filename}: {e}")
        return None

def create_temporal_range(timestamp_info):
    """Create temporal range following PyQGIS temporal handling best practices."""
    try:
        # Import PyQGIS temporal modules after initialization
        from qgis.PyQt.QtCore import QDate, QDateTime, QTime
        from qgis.core import QgsDateTimeRange

        base_dt = datetime(
            timestamp_info['year'],
            timestamp_info['month'],
            timestamp_info['day'],
            timestamp_info['hour'],
            timestamp_info['minute'],
        )
        start_dt = base_dt + timedelta(hours=2)
        end_dt = start_dt + timedelta(minutes=5)

        start_time_str = start_dt.strftime("%Y-%m-%dT%H:%M:%S")
        end_time_str = end_dt.strftime("%Y-%m-%dT%H:%M:%S")

        # Create QDateTime objects without relying on Qt5/Qt6-specific enum names.
        start_time = QDateTime(
            QDate(start_dt.year, start_dt.month, start_dt.day),
            QTime(start_dt.hour, start_dt.minute, start_dt.second),
        )
        end_time = QDateTime(
            QDate(end_dt.year, end_dt.month, end_dt.day),
            QTime(end_dt.hour, end_dt.minute, end_dt.second),
        )
        
        if not start_time.isValid() or not end_time.isValid():
            print(f"❌ Invalid temporal range: {start_time_str} to {end_time_str}")
            return None
        
        # Create temporal range following PyQGIS temporal range handling
        temporal_range = QgsDateTimeRange(start_time, end_time, True, True)
        
        if temporal_range.isEmpty():
            print(f"❌ Empty temporal range created")
            return None
        
        print(f"⏰ Time range (+2 hours): {start_time_str} to {end_time_str}")
        
        return temporal_range
        
    except Exception as e:
        print(f"❌ Error creating temporal range: {e}")
        return None

def configure_layer_temporal_properties(raster_layer, temporal_range):
    """Configure layer temporal properties following PyQGIS temporal best practices."""
    try:
        # Import PyQGIS temporal modules
        from qgis.core import Qgis
        
        # Get temporal properties following PyQGIS temporal handling
        temporal_properties = raster_layer.temporalProperties()
        
        if not temporal_properties:
            print(f"❌ No temporal properties available for layer")
            return False
        
        # Set temporal mode following PyQGIS temporal configuration
        temporal_properties.setMode(Qgis.RasterTemporalMode.FixedTemporalRange)
        
        # Set the temporal range following PyQGIS temporal range handling
        temporal_properties.setFixedTemporalRange(temporal_range)
        
        # Activate temporal properties following PyQGIS temporal activation
        temporal_properties.setIsActive(True)
        
        # Verify configuration following PyQGIS validation patterns
        actual_range = temporal_properties.fixedTemporalRange()
        if actual_range.isEmpty():
            print(f"❌ Temporal range validation failed")
            return False
        
        print(f"✅ Temporal properties configured successfully")
        print(f"   Range: {actual_range.begin().toString('yyyy-MM-dd HH:mm:ss')} to {actual_range.end().toString('yyyy-MM-dd HH:mm:ss')}")
        print(f"   Duration: {actual_range.begin().secsTo(actual_range.end())} seconds")
        print(f"   Active: {temporal_properties.isActive()}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error configuring temporal properties: {e}")
        return False


def _layer_source_path(layer) -> str:
    source = layer.source() if hasattr(layer, "source") else ""
    return os.path.abspath((source or "").split("|", 1)[0]) if source else ""


def remove_existing_group_layers_for_source(project, group, raster_path):
    removed_count = 0
    normalized_raster_path = os.path.abspath(raster_path)

    for child in list(group.children()):
        layer = child.layer() if hasattr(child, "layer") else None
        if not layer:
            continue
        if _layer_source_path(layer) != normalized_raster_path:
            continue
        project.removeMapLayer(layer.id())
        removed_count += 1

    if removed_count:
        print(f"🗑️ Removed {removed_count} existing layer(s) for {os.path.basename(raster_path)}")

    return removed_count


def clear_group_layers(project, group):
    removed_count = 0

    for child in list(group.children()):
        layer = child.layer() if hasattr(child, "layer") else None
        if layer is not None:
            project.removeMapLayer(layer.id())
            removed_count += 1
            continue

        if hasattr(child, "children"):
            removed_count += clear_group_layers(project, child)

    if removed_count:
        group_name = group.name() if hasattr(group, "name") else "group"
        print(f"🧹 Cleared {removed_count} existing layer(s) from {group_name}")

    return removed_count


def process_raster_file_paths(file_paths, project, group):
    """Process specific raster file paths following PyQGIS batch processing best practices."""
    try:
        tif_file_paths = sorted(
            os.path.abspath(file_path)
            for file_path in file_paths
            if str(file_path).lower().endswith(".tif")
        )

        print(f"Found {len(tif_file_paths)} .tif files")

        processed_count = 0

        for file_path in tif_file_paths:
            filename = os.path.basename(file_path)
            print(f"\n🔄 Processing: {filename}")

            # Parse timestamp following PyQGIS naming conventions
            timestamp_info = parse_timestamp_from_filename(filename)
            if not timestamp_info:
                print(f"⚠️  Skipping {filename}: No valid timestamp found")
                continue

            # Create temporal range following PyQGIS temporal handling
            temporal_range = create_temporal_range(timestamp_info)
            if not temporal_range:
                print(f"⚠️  Skipping {filename}: Could not create temporal range")
                continue

            # Load raster layer following PyQGIS raster loading
            layer_name = f"Radar {timestamp_info['timestamp_str']}"
            remove_existing_group_layers_for_source(project, group, file_path)
            raster_layer = load_raster_layer(file_path, layer_name)
            if not raster_layer:
                continue

            # Configure temporal properties following PyQGIS temporal configuration
            if not configure_layer_temporal_properties(raster_layer, temporal_range):
                continue

            # Add layer to project following PyQGIS layer management
            if add_layer_to_project(project, raster_layer, group):
                processed_count += 1

        print(f"\n✅ Successfully processed {processed_count} out of {len(tif_file_paths)} files")
        return processed_count

    except Exception as e:
        print(f"❌ Error processing raster files: {e}")
        return 0

def process_raster_files(raster_directory, project, group):
    """Process all raster files following PyQGIS batch processing best practices."""
    try:
        if not os.path.exists(raster_directory):
            print(f"❌ Raster directory not found: {raster_directory}")
            return 0
        
        print(f"\n📂 Processing raster files from: {raster_directory}")

        tif_file_paths = [
            os.path.join(raster_directory, filename)
            for filename in os.listdir(raster_directory)
            if filename.endswith(".tif")
        ]
        return process_raster_file_paths(tif_file_paths, project, group)
        
    except Exception as e:
        print(f"❌ Error processing raster files: {e}")
        return 0


def add_temporal_rasters_to_project(project, group_name, raster_directory=None, file_paths=None, clear_existing_group=False):
    """Add temporal raster layers to a project group using either a directory or explicit file paths."""
    group = setup_layer_group(project, group_name)
    if group is None:
        print("❌ Cannot proceed without valid group")
        return 0

    if clear_existing_group:
        clear_group_layers(project, group)

    if file_paths is not None:
        return process_raster_file_paths(file_paths, project, group)

    if raster_directory is None:
        print("❌ No raster source provided")
        return 0

    return process_raster_files(raster_directory, project, group)

def main():
    """Main function following PyQGIS standalone script pattern."""
    print("🚀 Starting QGIS Radar Overlay Handler")
    print("=" * 50)
    print("Following PyQGIS best practices for standalone scripts")
    
    qgs = None
    
    try:
        # Initialize QGIS environment following PyQGIS best practices
        qgs = initialize_qgis_application()
        if not qgs:
            print("❌ Cannot proceed without QGIS environment")
            print("\n💡 Make sure you run this script with:")
            print("   C:\\OSGeo4W\\bin\\python-qgis-ltr.bat add_temporal_props.py")
            sys.exit(1)
        
        # Configuration paths
        project_path = QGIS_PROJECT_FILE
        raster_directory = RADAR_LAST_3_HOURS_DIR
        group_name = RADAR_GROUP_PATH
        
        # Load project following PyQGIS project management
        project = load_project(project_path)
        if not project:
            print("❌ Cannot proceed without valid project")
            sys.exit(1)
        
        # Process raster files following PyQGIS batch processing
        processed_count = add_temporal_rasters_to_project(
            project,
            group_name,
            raster_directory=raster_directory,
            clear_existing_group=True,
        )
        
        # Save project following PyQGIS project persistence
        try:
            project.write()
            print(f"\n✅ Project saved successfully with {processed_count} radar layers")
        except Exception as e:
            print(f"❌ Error saving project: {e}")
        
        print("\n" + "=" * 50)
        print("🎉 Radar overlay processing completed successfully!")
        
    except KeyboardInterrupt:
        print("\n⚠️  Process interrupted by user")
        sys.exit(1)
        
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
        
    finally:
        # Clean up QGIS resources following PyQGIS best practices
        if qgs:
            try:
                # exitQgis() is called to remove the provider and layer registries from memory
                qgs.exitQgis()
                print("✅ QGIS resources cleaned up")
            except Exception as e:
                print(f"⚠️  Error during QGIS cleanup: {e}")

if __name__ == "__main__":
    main()
