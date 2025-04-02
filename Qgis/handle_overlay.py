# Adds the current radar image to QGIS as a raster layer and groups it with other layers under the "MET API" group.
#
import os
import re
import sys
from processing.algs.gdal.GdalUtils import GdalUtils
from osgeo import gdal
print("Python Executable:", sys.executable)
print("Python Version:", sys.version)

# Set QGIS environment variables for OSGeo4W
os.environ['QGIS_PREFIX_PATH'] = r"C:\OSGeo4W\apps\qgis"
os.environ['PROJ_LIB'] = r"C:\OSGeo4W\share\proj"
# os.environ['GDAL_DATA'] = r"C:\OSGeo4W\share\gdal"
os.environ['PATH'] = r"C:\OSGeo4W\bin;" + os.environ['PATH']
os.environ['PROJ_DATA'] = r"C:\OSGeo4W\share\proj"
os.environ['PROJ_NETWORK'] = "ON"

# Debug prints for environment variables
print("\nEnvironment Variables:")
print(f"QGIS_PREFIX_PATH: {os.environ.get('QGIS_PREFIX_PATH')}")
print(f"PROJ_LIB: {os.environ.get('PROJ_LIB')}")
print(f"PROJ_DATA: {os.environ.get('PROJ_DATA')}")
# print(f"GDAL_DATA: {os.environ.get('GDAL_DATA')}")
print(f"PATH: {os.environ.get('PATH')}")

# Verify proj.db exists and get its absolute path
proj_db_path = os.path.join(os.environ['PROJ_LIB'], 'proj.db')
proj_db_path = os.path.abspath(proj_db_path)
print(f"\nChecking proj.db at: {proj_db_path}")
print(f"proj.db exists: {os.path.exists(proj_db_path)}")
if os.path.exists(proj_db_path):
    print(f"proj.db file size: {os.path.getsize(proj_db_path)} bytes")
    print(f"proj.db permissions: {oct(os.stat(proj_db_path).st_mode)[-3:]}")

# Add QGIS Python directories to sys.path
sys.path.append(r"C:\OSGeo4W\apps\qgis\python")
sys.path.append(r"C:\OSGeo4W\apps\qgis\python\plugins")

# Import QGIS modules after environment setup
from PyQt5.QtCore import QDateTime, Qt, QFile, QIODevice, QDate, QTime
from qgis.core import QgsApplication, QgsProject, QgsRasterLayer, QgsRasterLayerTemporalProperties, QgsCoordinateReferenceSystem, QgsDateTimeRange, QgsUnitTypes, Qgis

# Initialize QGIS with explicit prefix path and PROJ database
QgsApplication.setPrefixPath(r"C:\OSGeo4W\apps\qgis", True)
os.environ['PROJ_DB'] = proj_db_path  # Set PROJ_DB explicitly
qgs = QgsApplication([], False)
qgs.initQgis()

print("\n✅ Environment variables set successfully!")
print("✅ QGIS Initialized Successfully!")

# Get project instance
project = QgsProject.instance()
print("🚀 Script started...")

# Specify the path to your QGIS project file
project_path = os.path.abspath(r"C:\Users\KennethOpheimshaug\Dev\geosint\geosint.qgz")
print(f"\nAttempting to load project from: {project_path}")

# Check if project file exists
if not os.path.exists(project_path):
    print(f"❌ Project file not found at: {project_path}")
    qgs.exitQgis()
    sys.exit(1)

# Check file permissions
try:
    file_stat = os.stat(project_path)
    print(f"Project file permissions: {oct(file_stat.st_mode)[-3:]}")
    print(f"Project file size: {file_stat.st_size} bytes")
except Exception as e:
    print(f"Warning: Could not get file stats: {str(e)}")

# Try to load the existing project
try:
    print("\nLoading existing project...")
    
    # Convert path to forward slashes for QGIS
    project_path_qgis = project_path.replace('\\', '/')
    print(f"Using path: {project_path_qgis}")
    
    # Load the project
    if not project.read(project_path_qgis):
        print("❌ Failed to load project")
        print(f"Project error: {project.error()}")
        qgs.exitQgis()
        sys.exit(1)
    
    print("✅ Project loaded successfully")
    print("\nProject Information:")
    print(f"Title: {project.title()}")
    print(f"Filename: {project.fileName()}")
    print(f"Path: {project.absolutePath()}")
    print(f"CRS: {project.crs().authid()}")
    
except Exception as e:
    print(f"❌ Error loading project: {str(e)}")
    qgs.exitQgis()
    sys.exit(1)

# Get the root of the layer tree
try:
    root = project.layerTreeRoot()
    print("✅ Layer tree root accessed successfully")
except Exception as e:
    print(f"❌ Error accessing layer tree: {str(e)}")
    qgs.exitQgis()
    sys.exit(1)

# Check if the "MET API" group already exists, otherwise create it
group_name = "MET API TEST"
try:
    met_api_group = root.findGroup(group_name)
    if not met_api_group:
        met_api_group = root.addGroup(group_name)
        print(f"Created new group: {group_name}")
    else:
        print(f"Found existing group: {group_name}")
except Exception as e:
    print(f"❌ Error managing group: {str(e)}")
    qgs.exitQgis()
    sys.exit(1)

# Path to the raster file
raster_path = os.path.abspath(r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\been")
print(f"\nChecking raster directory: {raster_path}")

# Check if raster directory exists
if not os.path.exists(raster_path):
    print(f"❌ Raster directory not found at: {raster_path}")
    qgs.exitQgis()
    sys.exit(1)

print("✅ Raster directory exists")

# Regular expression to extract timestamps (Assumes format: `0331_0800.tif`)
timestamp_pattern = re.compile(r'(\d{4}_\d{4})\.tif')

# Get the current year
current_year = QDateTime.currentDateTimeUtc().date().year()

# Loop through all .tif files in the directory
print("\nSearching for .tif files...")
try:
    files = os.listdir(raster_path)
    print(f"Found {len(files)} files in directory")
    processed_files = 0
    for filename in files:
        if filename.endswith(".tif"):
            file_path = os.path.join(raster_path, filename)
            file_path_qgis = file_path.replace('\\', '/')  # Convert to forward slashes for QGIS
            print(f"\nProcessing file: {filename}")
            print(f"Full path: {file_path_qgis}")

            # Extract timestamp from filename
            match = timestamp_pattern.search(filename)
            if not match:
                print(f"⚠️ Skipping {filename}: No valid timestamp found.")
                continue
            
            timestamp_str = match.group(1)  # Extract "0331_0800"
            day_month, hour_minute = timestamp_str.split("_")  # Split into date and time parts
            
            # Parse day, month, hour, and minute (correcting the order - it's MMDD_HHMM)
            month = int(day_month[:2])  # First two digits are month
            day = int(day_month[2:])    # Last two digits are day
            hour = int(hour_minute[:2])
            minute = int(hour_minute[2:])

            # Debug print the parsed values
            print(f"\nDebug - Parsed values from filename:")
            print(f"Filename: {filename}")
            print(f"Timestamp string: {timestamp_str}")
            print(f"Month: {month}")
            print(f"Day: {day}")
            print(f"Hour: {hour}")
            print(f"Minute: {minute}")

            # Create start and end times using QDateTime.fromString
            start_time_str = f"{current_year}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:00"
            end_time_str = f"{current_year}-{month:02d}-{day:02d}T{(hour + (minute + 5) // 60):02d}:{(minute + 5) % 60:02d}:00"
            
            start_time = QDateTime.fromString(start_time_str, Qt.ISODate)
            end_time = QDateTime.fromString(end_time_str, Qt.ISODate)
            
            if not start_time.isValid():
                print(f"❌ Invalid start time created: {start_time_str}")
                continue

            if not end_time.isValid():
                print(f"❌ Invalid end time created: {end_time_str}")
                continue
            
            # Debug print the time values
            print(f"\nDebug - Time values:")
            print(f"Start time string: {start_time_str}")
            print(f"End time string: {end_time_str}")
            print(f"Start time: {start_time.toString('yyyy-MM-dd HH:mm:ss')}")
            print(f"End time: {end_time.toString('yyyy-MM-dd HH:mm:ss')}")
            print(f"Duration in seconds: {start_time.secsTo(end_time)}")
            print(f"Start time valid: {start_time.isValid()}")
            print(f"End time valid: {end_time.isValid()}")
            print(f"Start time timezone: {start_time.timeZone()}")
            print(f"End time timezone: {end_time.timeZone()}")

            # Load raster layer
            print("Loading raster layer...")
            try:
                # Check if file exists and is readable
                if not os.path.exists(file_path):
                    print(f"❌ File does not exist: {file_path}")
                    continue
                
                # Check file size
                file_size = os.path.getsize(file_path)
                print(f"File size: {file_size} bytes")
                
                # Use GDAL to check the file
                print("Checking file with GDAL...")
                dataset = gdal.Open(file_path)
                if dataset is None:
                    print("❌ GDAL could not open the file")
                    print(f"GDAL error: {gdal.GetLastErrorMsg()}")
                    continue
                
                # Get GDAL information
                print("GDAL Dataset Information:")
                print(f"Driver: {dataset.GetDriver().LongName}")
                print(f"Size: {dataset.RasterXSize} x {dataset.RasterYSize}")
                print(f"Bands: {dataset.RasterCount}")
                print(f"Projection: {dataset.GetProjection()}")
                
                # Try to load the raster layer with GDAL provider
                print("Attempting to load with GDAL provider...")
                raster_layer = QgsRasterLayer(file_path_qgis, f"Radar {timestamp_str}", "gdal")
                
                # Check if layer is valid
                if not raster_layer.isValid():
                    print("❌ Failed to load raster layer")
                    print(f"Layer error: {raster_layer.error().message()}")
                    print(f"Layer provider: {raster_layer.providerType()}")
                    print(f"Layer data provider: {raster_layer.dataProvider()}")
                    continue
                
                # Get layer information
                print("✅ Raster layer loaded successfully")
                print(f"Layer name: {raster_layer.name()}")
                print(f"Layer provider: {raster_layer.providerType()}")
                print(f"Layer CRS: {raster_layer.crs().authid()}")
                print(f"Layer extent: {raster_layer.extent().toString()}")
                print(f"Layer width: {raster_layer.width()}")
                print(f"Layer height: {raster_layer.height()}")
                
                # Test data provider
                provider = raster_layer.dataProvider()
                if provider:
                    print(f"Provider capabilities: {provider.capabilities()}")
                    print(f"Provider band count: {provider.bandCount()}")
                
                # Close GDAL dataset
                dataset = None
                
                # Add layer to project
                try:
                    # Add layer to project (not visible yet)
                    QgsProject.instance().addMapLayer(raster_layer, False)
                    
                    # Move the layer into the "MET API" group
                    met_api_group.addLayer(raster_layer)
                    
                    # Set the transparency of the raster layer to 70%
                    raster_layer.renderer().setOpacity(0.7)
                    
                    # Enable Temporal Control
                    temporal_properties = raster_layer.temporalProperties()
                    
                    # Debug current temporal mode
                    current_mode = temporal_properties.mode()
                    print(f"\nDebug - Current temporal mode: {current_mode}")
                    
                    # Set temporal mode to FixedTemporalRange using the correct enum
                    temporal_properties.setMode(Qgis.RasterTemporalMode.FixedTemporalRange)
                    
                    # Verify the mode was set correctly
                    new_mode = temporal_properties.mode()
                    print(f"Debug - New temporal mode after setting: {new_mode}")
                    print(f"Debug - Is FixedTemporalRange? {new_mode == Qgis.RasterTemporalMode.FixedTemporalRange}")
                    
                    # Create temporal range using QgsDateTimeRange with exact 5-minute window
                    temporal_range = QgsDateTimeRange(start_time, end_time, True, True)
                    
                    # Debug print the temporal range details
                    print(f"\nDebug - Temporal range details:")
                    print(f"Range start: {temporal_range.begin().toString('yyyy-MM-dd HH:mm:ss')}")
                    print(f"Range end: {temporal_range.end().toString('yyyy-MM-dd HH:mm:ss')}")
                    print(f"Range duration: {temporal_range.begin().secsTo(temporal_range.end())} seconds")
                    print(f"Range is empty: {temporal_range.isEmpty()}")
                    print(f"Range is instant: {temporal_range.isInstant()}")
                    print(f"Range includes beginning: {temporal_range.includeBeginning()}")
                    print(f"Range includes end: {temporal_range.includeEnd()}")
                    
                    # Verify the temporal range is valid
                    if temporal_range.isEmpty():
                        print(f"⚠️ Warning: Empty temporal range for layer {raster_layer.name()}")
                        continue
                    
                    if temporal_range.isInstant():
                        print(f"⚠️ Warning: Instant temporal range for layer {raster_layer.name()}")
                        continue
                    
                    if temporal_properties:
                        # Set the fixed temporal range
                        temporal_properties.setFixedTemporalRange(temporal_range)
                        # Activate temporal properties
                        temporal_properties.setIsActive(True)
                        print(f"✅ Temporal range set for layer {raster_layer.name()}")
                    else:
                        print(f"❌ No temporal properties available for layer {raster_layer.name()}")
                    
                    # Verify the temporal range was set correctly
                    actual_range = temporal_properties.fixedTemporalRange()
                    print(f"\nDebug - Actual temporal range after setting:")
                    print(f"Actual range start: {actual_range.begin().toString('yyyy-MM-dd HH:mm:ss')}")
                    print(f"Actual range end: {actual_range.end().toString('yyyy-MM-dd HH:mm:ss')}")
                    print(f"Actual range duration: {actual_range.begin().secsTo(actual_range.end())} seconds")
                    print(f"Temporal properties active: {temporal_properties.isActive()}")
                    print(f"Temporal mode: {temporal_properties.mode()}")
                    print(f"Temporal mode is FixedTemporalRange: {temporal_properties.mode() == Qgis.RasterTemporalMode.FixedTemporalRange}")
                    
                    print(f"✅ Added raster layer: {raster_layer.name()} to group '{group_name}'")
                    print(f"✅ Set temporal range from {actual_range.begin().toString('yyyy-MM-dd HH:mm:ss')} to {actual_range.end().toString('yyyy-MM-dd HH:mm:ss')}")
                    print(f"✅ Layer will be visible for exactly 5 minutes")
                    print(f"✅ Temporal range is valid: {not actual_range.isEmpty()}")
                    print(f"✅ Temporal range includes start: {actual_range.includeBeginning()}")
                    print(f"✅ Temporal range includes end: {actual_range.includeEnd()}")
                    processed_files += 1
                except Exception as e:
                    print(f"❌ Error adding layer to project: {str(e)}")
                    print(f"Error type: {type(e).__name__}")
                    import traceback
                    print(f"Traceback: {traceback.format_exc()}")
                    continue
            
            except Exception as e:
                print(f"❌ Error loading raster layer: {str(e)}")
                print(f"Error type: {type(e).__name__}")
                import traceback
                print(f"Traceback: {traceback.format_exc()}")
                continue

    print(f"\nProcessing complete. Successfully processed {processed_files} files.")

except Exception as e:
    print(f"❌ Error processing files: {str(e)}")
    qgs.exitQgis()
    sys.exit(1)

# Save the project
try:
    project.write()
    print("✅ Project saved successfully")
except Exception as e:
    print(f"❌ Error saving project: {str(e)}")

# Exit QGIS
qgs.exitQgis()
