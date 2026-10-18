r"""
QGIS Radar Overlay Handler - Following PyQGIS Best Practices

This script adds radar-overlay images to QGIS as raster layers with temporal properties.
Must be run with QGIS Python environment following PyQGIS standalone script guidelines.

Uses the available images in Weather/log/radar/radar_last_3_hours
Adds the images to QGIS project as raster with temporal properties.


Usage: C:\OSGeo4W\bin\python-qgis.bat add_temporal_props.py
"""

import os
import re
import sys
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Utils import paths
from Utils.gis_tools import (
    initialize_qgis_application,
    load_project,
    setup_layer_group,
    load_raster_layer,
    add_layer_to_project
)

# Radar frames are named in UTC; the project shows Oslo local time.
TIMEZONE_OFFSET_HOURS = 2
# Each radar frame covers a five-minute slot.
FRAME_DURATION_MINUTES = 5

RADAR_LAST_3_HOURS_DIR = paths.RADAR_LAST_3_HOURS_DIR
RADAR_GROUP_PATH = "Prod/Weather/Radar/Radar-last-3-hours"

# MMDD_HHMM.tif, optionally with a disambiguating _NN suffix (MMDD_HHMM_01.tif).
TIMESTAMP_PATTERN = re.compile(r"(\d{4}_\d{4}(?:_\d+)?)\.tif$", re.IGNORECASE)


def parse_timestamp_from_filename(filename):
    """Parse timestamp from filename following PyQGIS naming conventions."""
    try:
        match = TIMESTAMP_PATTERN.search(filename)
        if not match:
            return None

        timestamp_str = match.group(1)
        day_month, hour_minute = timestamp_str.split("_")[:2]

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
        # Import PyQGIS temporal modules after initialization. Going through
        # qgis.PyQt keeps this working on both Qt5 and Qt6 QGIS builds.
        from qgis.PyQt.QtCore import QDate, QDateTime, QTime
        from qgis.core import QgsDateTimeRange

        # datetime does the calendar arithmetic, so hour/day/month/year overflow
        # and leap years all fall out for free.
        start = datetime(
            timestamp_info['year'],
            timestamp_info['month'],
            timestamp_info['day'],
            timestamp_info['hour'],
            timestamp_info['minute'],
        ) + timedelta(hours=TIMEZONE_OFFSET_HOURS)
        end = start + timedelta(minutes=FRAME_DURATION_MINUTES)

        start_time = _to_qdatetime(start, QDate, QTime, QDateTime)
        end_time = _to_qdatetime(end, QDate, QTime, QDateTime)

        if not start_time.isValid() or not end_time.isValid():
            print(f"❌ Invalid temporal range: {start:%Y-%m-%dT%H:%M:%S} to {end:%Y-%m-%dT%H:%M:%S}")
            return None

        # Create temporal range following PyQGIS temporal range handling
        temporal_range = QgsDateTimeRange(start_time, end_time, True, True)

        if temporal_range.isEmpty():
            print("❌ Empty temporal range created")
            return None

        print(
            f"⏰ Time corrected (+{TIMEZONE_OFFSET_HOURS} hours): "
            f"{start:%Y-%m-%dT%H:%M:%S} to {end:%Y-%m-%dT%H:%M:%S}"
        )

        return temporal_range

    except Exception as e:
        print(f"❌ Error creating temporal range: {e}")
        return None


def _to_qdatetime(value, QDate, QTime, QDateTime):
    """Build a QDateTime without going through Qt's date-format enums."""
    return QDateTime(
        QDate(value.year, value.month, value.day),
        QTime(value.hour, value.minute, value.second),
    )


def configure_layer_temporal_properties(raster_layer, temporal_range):
    """Configure layer temporal properties following PyQGIS temporal best practices."""
    try:
        # Import PyQGIS temporal modules
        from qgis.core import Qgis

        # Get temporal properties following PyQGIS temporal handling
        temporal_properties = raster_layer.temporalProperties()

        if not temporal_properties:
            print("❌ No temporal properties available for layer")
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
            print("❌ Temporal range validation failed")
            return False

        print("✅ Temporal properties configured successfully")
        print(f"   Range: {actual_range.begin().toString('yyyy-MM-dd HH:mm:ss')} to {actual_range.end().toString('yyyy-MM-dd HH:mm:ss')}")
        print(f"   Duration: {actual_range.begin().secsTo(actual_range.end())} seconds")
        print(f"   Active: {temporal_properties.isActive()}")

        return True

    except Exception as e:
        print(f"❌ Error configuring temporal properties: {e}")
        return False


def collect_radar_files(raster_directory):
    """Return the .tif files in a radar directory, oldest slot first."""
    if not os.path.isdir(raster_directory):
        print(f"❌ Raster directory not found: {raster_directory}")
        return []

    return sorted(
        os.path.join(raster_directory, filename)
        for filename in os.listdir(raster_directory)
        if filename.lower().endswith(".tif")
    )


def add_temporal_raster(project, group, file_path):
    """Add a single radar GeoTIFF to a group with its temporal range configured."""
    filename = os.path.basename(file_path)
    print(f"\n🔄 Processing: {filename}")

    timestamp_info = parse_timestamp_from_filename(filename)
    if timestamp_info is None:
        print(f"⚠️  Skipping {filename}: No valid timestamp found")
        return False

    temporal_range = create_temporal_range(timestamp_info)
    if temporal_range is None:
        print(f"⚠️  Skipping {filename}: Could not create temporal range")
        return False

    raster_layer = load_raster_layer(file_path, f"Radar {timestamp_info['timestamp_str']}")
    if raster_layer is None:
        return False

    if not configure_layer_temporal_properties(raster_layer, temporal_range):
        return False

    return add_layer_to_project(project, raster_layer, group)


def clear_group_layers(project, group):
    """Remove every layer currently registered under a group."""
    removed_count = 0
    for child in list(group.children()):
        layer = child.layer() if hasattr(child, "layer") else None
        if layer is None:
            continue
        project.removeMapLayer(layer.id())
        removed_count += 1
    return removed_count


def add_temporal_rasters_to_project(
    project,
    group_path=RADAR_GROUP_PATH,
    *,
    file_paths=None,
    raster_directory=None,
    clear_existing_group=True,
):
    """Add radar GeoTIFFs with temporal properties under ``group_path``.

    ``group_path`` accepts a "Parent/Child" string or a tuple of segments; missing
    levels are created. Pass either an explicit ``file_paths`` list or a
    ``raster_directory`` to scan. Returns the number of layers added.
    """
    try:
        if file_paths is None:
            file_paths = collect_radar_files(raster_directory or RADAR_LAST_3_HOURS_DIR)

        file_paths = list(file_paths)
        if not file_paths:
            print("ℹ️ No radar GeoTIFFs to add")
            return 0

        group = setup_layer_group(project, group_path)
        if group is None:  # empty QgsLayerTreeGroup is falsy
            print(f"❌ Could not resolve layer group: {group_path}")
            return 0

        if clear_existing_group:
            removed_count = clear_group_layers(project, group)
            if removed_count:
                print(f"🧹 Removed {removed_count} existing layer(s) from {group_path}")

        processed_count = sum(
            1 for file_path in file_paths if add_temporal_raster(project, group, file_path)
        )

        print(f"\n✅ Successfully processed {processed_count} out of {len(file_paths)} files")
        return processed_count

    except Exception as e:
        print(f"❌ Error processing raster files: {e}")
        return 0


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
            print(f"   {paths.QGIS_LTR_BAT} add_temporal_props.py")
            sys.exit(1)

        # Load project following PyQGIS project management
        project = load_project(paths.QGIS_PROJECT_FILE)
        if project is None:
            print("❌ Cannot proceed without valid project")
            sys.exit(1)

        print(f"\n📂 Processing raster files from: {RADAR_LAST_3_HOURS_DIR}")
        processed_count = add_temporal_rasters_to_project(
            project,
            RADAR_GROUP_PATH,
            raster_directory=RADAR_LAST_3_HOURS_DIR,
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
