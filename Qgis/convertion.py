import urllib.request
import os
import sys
import shutil
from datetime import datetime
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from FrostAPI import overlay
from qgis.core import QgsProject, QgsRasterLayer, QgsApplication
from processing.algs.gdal.GdalUtils import GdalUtils
from osgeo import gdal

# Add the directory containing the FostAPI module to the system path

# Set QGIS installation path (Adjust if needed)
# QGIS_PREFIX_PATH = r"C:\OSGeo4W\apps\qgis" CAN REMOVE THIS IF CODE WORKS
QGIS_PREFIX_PATH = r"C:\Program Files\QGIS 3.40.4\apps\qgis-ltr" 

# Initialize QGIS
QgsApplication.setPrefixPath(QGIS_PREFIX_PATH, True)
qgs = QgsApplication([], False)
qgs.initQgis()

# print("✅ QGIS Initialized Successfully")

# Set environment variables for QGIS
os.environ["QGIS_PREFIX_PATH"] = QGIS_PREFIX_PATH
os.environ["GDAL_DATA"] = r"C:\OSGeo4W\share\gdal"
os.environ["PROJ_LIB"] = r"C:\OSGeo4W\share\proj"

# Add QGIS Python libraries to system path
sys.path.append(r"C:\OSGeo4W\apps\qgis\python")
sys.path.append(r"C:\OSGeo4W\apps\qgis\python\plugins")

gdal.UseExceptions()

# print("🛠 GDAL Version:", gdal.VersionInfo())  # Confirm GDAL is loaded correctly

# Paths
# url = "https://api.met.no/weatherapi/radar/2.0/5level_reflectivity?area=southern_norway"
url = "https://api.met.no/weatherapi/radar/2.0/preciptype?area=southern_norway"

src = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\current\radar_image.png"
folder = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\current"
been = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\been"
points = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\georeferencertest.points"
trans = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\current\georeferencertest_trans.tif"
final_tiff = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\current\radar_current.tif"  # Must be EPSG:25832

# **Step 1: Download the latest radar image**
# print("📥 Downloading radar image...")
urllib.request.urlretrieve(url, src)
# print("✅ Download complete!")

def create_overlay():
    OUTPUT_FILENAME = "radar_image.png"  # Name of the final output file
    
    if os.path.exists(folder):
        output_path = os.path.join(folder, OUTPUT_FILENAME)
        overlay.process_images(folder, output_path)
    else:
        print("Error: Folder does not exist.")

# OLD CODE - may delete later if new code works
# def convert_png_to_tif(): 
#     # **Step 2: Convert PNG to GeoTIFF**
#     if not os.path.exists(src):
#         print(f"❌ Error: Source PNG file not found at {src}")
#         sys.exit(1)

#     if not os.access(os.path.dirname(trans), os.W_OK):
#         print(f"❌ Error: No write permissions for {os.path.dirname(trans)}")
#         sys.exit(1)

#     # GDAL Translate command
#     command = [
#         "gdal_translate",
#         "-of", "GTiff",
#         src,
#         trans
#     ]

#     # Run the command using QGIS utilities
#     print("🛠 Running GDAL Translate via QGIS GdalUtils...")
#     GdalUtils.runGdal(command, None)
#     print("✅ GDAL Translate completed via QGIS!")

def convert_png_to_tif(): 
    """ Converts PNG to GeoTIFF while preserving transparency. """
    if not os.path.exists(src):
        print(f"❌ Error: Source PNG file not found at {src}")
        sys.exit(1)

    if not os.access(os.path.dirname(trans), os.W_OK):
        print(f"❌ Error: No write permissions for {os.path.dirname(trans)}")
        sys.exit(1)

    # GDAL Translate command with Alpha Channel (Transparency)
    command = [
        "gdal_translate",
        "-of", "GTiff",            # Output format
        "-b", "1", "-b", "2", "-b", "3", "-b", "4",  # Include Alpha (4th) channel
        "-co", "ALPHA=YES",        # Enable Alpha (Transparency)
        "-co", "COMPRESS=LZW",     # Compression (Optional)
        src,
        trans
    ]

    # Run the command using QGIS utilities
    # print("🛠 Running GDAL Translate via QGIS GdalUtils with transparency...")
    GdalUtils.runGdal(command, None)
    # print("✅ GDAL Translate completed with Alpha Channel (Transparency)!")

def read_and_apply_gcps():
    # **Step 3: Read GCPs from the file and apply them**
    # print("📌 Reading GCPs from file...")
    gcp_list = []
    with open(points, "r") as gcp_file:
        lines = gcp_file.readlines()

    # Skip header lines (first two)
    for line in lines[2:]:  # Skip CRS and column header lines
        values = line.strip().split(",")  # Split by comma
        if len(values) >= 5:  # Ensure correct number of columns
            try:
                mapX, mapY, sourceX, sourceY = map(float, values[:4])  # Extract relevant columns
                gcp = gdal.GCP(mapX, mapY, 0, sourceX, sourceY)  # Correct ordering
                gcp_list.append(gcp)
            except ValueError:
                print(f"⚠️ Skipping invalid GCP line: {line}")

    if not gcp_list:
        print("❌ Error: No GCPs found in the file!")
        sys.exit(1)

    # print(f"✅ Loaded {len(gcp_list)} GCPs.")

    # Convert PNG to GeoTIFF with GCPs and output CRS
    command = [
        "gdal_translate",
        "-of", "GTiff",             # Output format
        "-a_srs", "EPSG:25832",     # Assign CRS
    ]

    # Add GCPs to the command
    for gcp in gcp_list:
        command.extend([
            "-gcp",
            str(gcp.GCPPixel),  # Pixel (X)
            str(gcp.GCPLine),   # Line (Y)
            str(gcp.GCPX),      # Map X (Longitude / UTM Easting)
            str(gcp.GCPY)       # Map Y (Latitude / UTM Northing)
        ])

    # Add input and output file paths
    command.extend([src, trans])

    # Run GDAL Translate via QGIS Utilities
    # print("🛠 Running GDAL Translate via QGIS GdalUtils...")
    GdalUtils.runGdal(command, None)
    # print("✅ GDAL Translate completed via QGIS!")



def reproject_CRS():
    # **Step 5: Transform using gdalwarp (if needed)**
    # print("🗺 Reprojecting to EPSG:25832 (ETRS89 / UTM 32N)...")
    # GDAL Warp command to reproject to EPSG:25832
    command = [
        "gdalwarp",
        "-r", "near",          # Nearest neighbor resampling
        "-order", "1",         # First-order polynomial transformation
        "-co", "COMPRESS=",    # Compression (modify if needed)
        "-t_srs", "EPSG:25832",  # Set correct projection
        trans,
        final_tiff
    ]

    # Removing old final_tiff if it exists
    if os.path.exists(final_tiff):
        # print(f"🗑 Removing old {final_tiff}...")
        os.remove(final_tiff)
        
    # Run GDAL Warp via QGIS Utilities
    # print("🛠 Running GDAL Warp via QGIS GdalUtils...")
    GdalUtils.runGdal(command, None)
    # print("✅ GDAL Warp completed via QGIS!")

    # Removing trans and src if they exists
    if os.path.exists(trans):
        # print(f"🗑 Removing old {trans}...")
        os.remove(trans)
        
    if os.path.exists(src):
        # print(f"🗑 Removing old {src}...")
        os.remove(src)
        
    copy_processed_file()

def copy_processed_file():
    """Copies the processed GeoTIFF file to the 'been' directory with a timestamped filename."""
    try:
        if os.path.exists(final_tiff):
            # Generate a timestamp for the filename
            timestamp = datetime.now().strftime("%m%d_%H%M")
            # Create a new filename with the timestamp
            destination_filename = f"{timestamp}.tif"
            destination = os.path.join(been, destination_filename)
            
            # print(f"📂 Copying {final_tiff} to {destination}...")
            shutil.copy(final_tiff, destination)
            # print("✅ File successfully copied to 'been' directory with timestamped filename.")
        else:
            print("❌ Processed file not found. Nothing to copy.")
    except Exception as e:
        print(f"❌ Error while copying the file: {e}")

def main():
    create_overlay()
    convert_png_to_tif()
    read_and_apply_gcps()
    reproject_CRS()
    print("✅ Successfully georeferenced and reprojected the image!")

if __name__ == "__main__":
    main()

