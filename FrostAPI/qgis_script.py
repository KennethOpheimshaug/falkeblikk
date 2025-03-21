import urllib.request
import os
import sys
from qgis.core import QgsProject, QgsRasterLayer, QgsApplication
from processing.algs.gdal.GdalUtils import GdalUtils
from osgeo import gdal

# Set QGIS installation path (Adjust if needed)
QGIS_PREFIX_PATH = r"C:\OSGeo4W\apps\qgis"
# Initialize QGIS
QgsApplication.setPrefixPath(QGIS_PREFIX_PATH, True)
qgs = QgsApplication([], False)
qgs.initQgis()

print("✅ QGIS Initialized Successfully!")


# Set environment variables for QGIS
os.environ["QGIS_PREFIX_PATH"] = QGIS_PREFIX_PATH
os.environ["GDAL_DATA"] = r"C:\OSGeo4W\share\gdal"
os.environ["PROJ_LIB"] = r"C:\OSGeo4W\share\proj"

# Add QGIS Python libraries to system path
sys.path.append(r"C:\OSGeo4W\apps\qgis\python")
sys.path.append(r"C:\OSGeo4W\apps\qgis\python\plugins")

gdal.UseExceptions()

print("🛠 GDAL Version:", gdal.VersionInfo())  # Confirm GDAL is loaded correctly

# Paths
# url = "https://api.met.no/weatherapi/radar/2.0/5level_reflectivity?area=southern_norway"
url = "https://api.met.no/weatherapi/radar/2.0/preciptype?area=southern_norway"

src = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\georeferencertest.png"
points = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\georeferencertest.points"
trans = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\georeferencertest_trans.tif"
final_tiff = r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\georeferencertest_fixed.tif"  # Must be EPSG:25832

# **Step 1: Download the latest radar image**
print("📥 Downloading radar image...")
urllib.request.urlretrieve(url, src)
print("✅ Download complete!")

def convert_png_to_tif(): 
    # **Step 2: Convert PNG to GeoTIFF**
    if not os.path.exists(src):
        print(f"❌ Error: Source PNG file not found at {src}")
        sys.exit(1)

    if not os.access(os.path.dirname(trans), os.W_OK):
        print(f"❌ Error: No write permissions for {os.path.dirname(trans)}")
        sys.exit(1)

    # GDAL Translate command
    command = [
        "gdal_translate",
        "-of", "GTiff",
        src,
        trans
    ]

    # Run the command using QGIS utilities
    print("🛠 Running GDAL Translate via QGIS GdalUtils...")
    GdalUtils.runGdal(command, None)
    print("✅ GDAL Translate completed via QGIS!")



def read_and_apply_gcps():
    # **Step 3: Read GCPs from the file and apply them**
    print("📌 Reading GCPs from file...")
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

    print(f"✅ Loaded {len(gcp_list)} GCPs.")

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
    print("🛠 Running GDAL Translate via QGIS GdalUtils...")
    GdalUtils.runGdal(command, None)
    print("✅ GDAL Translate completed via QGIS!")



def reproject_CRS():
    # **Step 5: Transform using gdalwarp (if needed)**
    print("🗺 Reprojecting to EPSG:25832 (ETRS89 / UTM 32N)...")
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
        print(f"🗑 Removing old {final_tiff}...")
        os.remove(final_tiff)

    # Run GDAL Warp via QGIS Utilities
    print("🛠 Running GDAL Warp via QGIS GdalUtils...")
    GdalUtils.runGdal(command, None)
    print("✅ GDAL Warp completed via QGIS!")

def main():
    convert_png_to_tif()
    read_and_apply_gcps()
    reproject_CRS()

    print("✅ Successfully georeferenced and reprojected the image!")
    
if __name__ == "__main__":
    main()
    
    # from terminal:
        # C:\OSGeo4W\apps\Python312\python.exe c:/Users/KennethOpheimshaug/Dev/geosint/FrostAPI/qgis_script.py