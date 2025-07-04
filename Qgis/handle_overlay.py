"""
QGIS Radar Overlay Handler - Following PyQGIS Best Practices

This script adds radar images to QGIS as raster layers with temporal properties.
Must be run with QGIS Python environment following PyQGIS standalone script guidelines.

Usage: C:\OSGeo4W\bin\python-qgis-ltr.bat handle_overlay.py
"""

import os
import re
import sys
from datetime import datetime

def find_qgis_installation():
    """Find QGIS installation following PyQGIS best practices."""
    # Common QGIS installation paths on Windows
    potential_paths = [
        r"C:\OSGeo4W\apps\qgis-ltr",     # OSGeo4W LTR installation (recommended)
        r"C:\OSGeo4W\apps\qgis",         # OSGeo4W regular installation
        r"C:\Program Files\QGIS 3.40.6", # Standalone installation
        r"C:\Program Files\QGIS 3.40.4", # Alternative standalone
    ]
    
    for path in potential_paths:
        if os.path.exists(path):
            print(f"🔍 Found QGIS installation at: {path}")
            return path
    
    return None

def initialize_qgis_application():
    """Initialize QGIS application following PyQGIS standalone script best practices."""
    try:
        # Import qgis.core module following PyQGIS guidelines
        from qgis.core import QgsApplication
        
        # Find QGIS installation path
        qgis_prefix = find_qgis_installation()
        if qgis_prefix:
            # Supply path to qgis install location following PyQGIS instructions
            # The second argument True specifies that default paths are to be used
            QgsApplication.setPrefixPath(qgis_prefix, True)
        
        # Create a reference to the QgsApplication following PyQGIS pattern
        # Setting the second argument to False disables the GUI for standalone scripts
        qgs = QgsApplication([], False)
        
        # Load providers following PyQGIS initialization guidelines
        qgs.initQgis()
        
        print(f"✅ QGIS initialized successfully!")
        print(f"   Version: {QgsApplication.applicationVersion()}")
        print(f"   Prefix Path: {QgsApplication.prefixPath()}")
        
        return qgs
        
    except Exception as e:
        print(f"❌ Failed to initialize QGIS: {e}")
        print("\n🔧 Solution: Run this script with QGIS Python environment:")
        print("   C:\\OSGeo4W\\bin\\python-qgis-ltr.bat handle_overlay.py")
        return None

def load_project(project_path):
    """Load QGIS project following PyQGIS project management best practices."""
    try:
        # Import PyQGIS modules after initialization
        from qgis.core import QgsProject
        
        # Get project instance following PyQGIS project handling
        project = QgsProject.instance()
        
        # Validate project file path
        project_path = os.path.abspath(project_path)
        print(f"\nAttempting to load project from: {project_path}")
        
        if not os.path.exists(project_path):
            print(f"❌ Project file not found at: {project_path}")
            return None
        
        # Convert path to forward slashes for QGIS following PyQGIS file handling
        project_path_qgis = project_path.replace('\\', '/')
        
        # Load the project following PyQGIS project loading guidelines
        if not project.read(project_path_qgis):
            print(f"❌ Failed to load project: {project.error()}")
            return None
        
        print("✅ Project loaded successfully")
        print(f"   Title: {project.title()}")
        print(f"   CRS: {project.crs().authid()}")
        
        return project
        
    except Exception as e:
        print(f"❌ Error loading project: {e}")
        return None

def setup_layer_group(project, group_name):
    """Set up layer group following PyQGIS layer tree management best practices."""
    try:
        # Get the root of the layer tree following PyQGIS layer management
        root = project.layerTreeRoot()
        
        # Check if group exists, create if not following PyQGIS group handling
        met_api_group = root.findGroup(group_name)
        if not met_api_group:
            met_api_group = root.addGroup(group_name)
            print(f"✅ Created new group: {group_name}")
        else:
            print(f"✅ Found existing group: {group_name}")
        
        return met_api_group
        
    except Exception as e:
        print(f"❌ Error managing group: {e}")
        return None

def parse_timestamp_from_filename(filename):
    """Parse timestamp from filename following PyQGIS naming conventions."""
    try:
        # Regular expression to extract timestamps (format: MMDD_HHMM.tif)
        timestamp_pattern = re.compile(r'(\d{4}_\d{4})\.tif')
        
        match = timestamp_pattern.search(filename)
        if not match:
            return None
        
        timestamp_str = match.group(1)
        day_month, hour_minute = timestamp_str.split("_")
        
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
        from PyQt5.QtCore import QDateTime, Qt
        from qgis.core import QgsDateTimeRange
        
        # Add 2 hours to correct timezone offset following PyQGIS temporal guidelines
        corrected_hour = timestamp_info['hour'] + 2
        corrected_day = timestamp_info['day']
        corrected_month = timestamp_info['month']
        corrected_year = timestamp_info['year']
        
        # Handle hour overflow following PyQGIS date/time handling best practices
        if corrected_hour >= 24:
            corrected_hour -= 24
            corrected_day += 1
            
            # Handle day overflow following PyQGIS temporal calculations
            days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
            
            # Check for leap year following PyQGIS date handling patterns
            if corrected_year % 4 == 0 and (corrected_year % 100 != 0 or corrected_year % 400 == 0):
                days_in_month[1] = 29
            
            if corrected_day > days_in_month[corrected_month - 1]:
                corrected_day = 1
                corrected_month += 1
                
                # Handle month overflow following PyQGIS temporal management
                if corrected_month > 12:
                    corrected_month = 1
                    corrected_year += 1
        
        # Create datetime objects with corrected time following PyQGIS temporal guidelines
        start_time_str = f"{corrected_year}-{corrected_month:02d}-{corrected_day:02d}T{corrected_hour:02d}:{timestamp_info['minute']:02d}:00"
        
        # Calculate end time (5 minutes later) following PyQGIS temporal range handling
        end_minute = timestamp_info['minute'] + 5
        end_hour = corrected_hour
        end_day = corrected_day
        end_month = corrected_month
        end_year = corrected_year
        
        # Handle minute overflow following PyQGIS time calculations
        if end_minute >= 60:
            end_minute -= 60
            end_hour += 1
            
            # Handle hour overflow for end time
            if end_hour >= 24:
                end_hour -= 24
                end_day += 1
                
                # Handle day overflow for end time
                if end_day > days_in_month[end_month - 1]:
                    end_day = 1
                    end_month += 1
                    
                    # Handle month overflow for end time
                    if end_month > 12:
                        end_month = 1
                        end_year += 1
        
        end_time_str = f"{end_year}-{end_month:02d}-{end_day:02d}T{end_hour:02d}:{end_minute:02d}:00"
        
        # Create QDateTime objects following PyQGIS temporal object creation
        start_time = QDateTime.fromString(start_time_str, Qt.ISODate)
        end_time = QDateTime.fromString(end_time_str, Qt.ISODate)
        
        if not start_time.isValid() or not end_time.isValid():
            print(f"❌ Invalid temporal range: {start_time_str} to {end_time_str}")
            return None
        
        # Create temporal range following PyQGIS temporal range handling
        temporal_range = QgsDateTimeRange(start_time, end_time, True, True)
        
        if temporal_range.isEmpty():
            print(f"❌ Empty temporal range created")
            return None
        
        print(f"⏰ Time corrected (+2 hours): {start_time_str} to {end_time_str}")
        
        return temporal_range
        
    except Exception as e:
        print(f"❌ Error creating temporal range: {e}")
        return None

def load_raster_layer(file_path, layer_name):
    """Load raster layer following PyQGIS raster handling best practices."""
    try:
        # Import PyQGIS raster modules after initialization
        from qgis.core import QgsRasterLayer
        
        # Validate file path following PyQGIS file handling
        if not os.path.exists(file_path):
            print(f"❌ File does not exist: {file_path}")
            return None
        
        # Convert path for QGIS following PyQGIS path conventions
        file_path_qgis = file_path.replace('\\', '/')
        
        # Load raster layer following PyQGIS raster loading guidelines
        raster_layer = QgsRasterLayer(file_path_qgis, layer_name, "gdal")
        
        if not raster_layer.isValid():
            print(f"❌ Failed to load raster layer: {raster_layer.error().message()}")
            return None
        
        print(f"✅ Raster layer loaded successfully: {layer_name}")
        print(f"   CRS: {raster_layer.crs().authid()}")
        print(f"   Extent: {raster_layer.extent().toString()}")
        print(f"   Size: {raster_layer.width()} x {raster_layer.height()}")
        
        return raster_layer
        
    except Exception as e:
        print(f"❌ Error loading raster layer: {e}")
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

def add_layer_to_project(project, raster_layer, group):
    """Add layer to project and group following PyQGIS layer management best practices."""
    try:
        # Add layer to project following PyQGIS layer addition guidelines
        project.addMapLayer(raster_layer, False)  # False = don't add to legend yet
        
        # Add layer to group following PyQGIS group management
        group.addLayer(raster_layer)
        
        # Set layer transparency following PyQGIS renderer handling
        raster_layer.renderer().setOpacity(0.7)
        
        print(f"✅ Added layer to project and group: {raster_layer.name()}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error adding layer to project: {e}")
        return False

def process_raster_files(raster_directory, project, group):
    """Process all raster files following PyQGIS batch processing best practices."""
    try:
        if not os.path.exists(raster_directory):
            print(f"❌ Raster directory not found: {raster_directory}")
            return 0
        
        print(f"\n📂 Processing raster files from: {raster_directory}")
        
        files = os.listdir(raster_directory)
        tif_files = [f for f in files if f.endswith('.tif')]
        
        print(f"Found {len(tif_files)} .tif files")
        
        processed_count = 0
        
        for filename in tif_files:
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
            file_path = os.path.join(raster_directory, filename)
            layer_name = f"Radar {timestamp_info['timestamp_str']}"
            raster_layer = load_raster_layer(file_path, layer_name)
            if not raster_layer:
                continue
            
            # Configure temporal properties following PyQGIS temporal configuration
            if not configure_layer_temporal_properties(raster_layer, temporal_range):
                continue
            
            # Add layer to project following PyQGIS layer management
            if add_layer_to_project(project, raster_layer, group):
                processed_count += 1
        
        print(f"\n✅ Successfully processed {processed_count} out of {len(tif_files)} files")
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
            print("   C:\\OSGeo4W\\bin\\python-qgis-ltr.bat handle_overlay.py")
            sys.exit(1)
        
        # Configuration paths
        project_path = r"C:\Users\KennethOpheimshaug\Dev\geosint\geosint.qgz"
        raster_directory = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\been"
        group_name = "MET API TEST"
        
        # Load project following PyQGIS project management
        project = load_project(project_path)
        if not project:
            print("❌ Cannot proceed without valid project")
            sys.exit(1)
        
        # Set up layer group following PyQGIS layer tree management
        group = setup_layer_group(project, group_name)
        if not group:
            print("❌ Cannot proceed without valid group")
            sys.exit(1)
        
        # Process raster files following PyQGIS batch processing
        processed_count = process_raster_files(raster_directory, project, group)
        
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
