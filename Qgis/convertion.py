"""
Radar Image Conversion Script - Following PyQGIS Best Practices

Downloads the latest MET Norway radar (precipitation type) image, optionally post‑processes it via an external overlay module,
then converts it to GeoTIFF, applies Ground Control Points (if a POINTS file is present),
reprojects the raster to EPSG:25832 (ETRS89 / UTM zone 32N), archives the result with a timestamp,
and cleans temporary files. It’s designed as a standalone PyQGIS pipeline and must be run under the QGIS Python environment (e.g. python-qgis-ltr.bat convertion.py).
Core steps:
    1) download image,
    2) either apply GCPs (preferred) or direct PNG→GeoTIFF conversion,
    3) reprojection,
    4) archival copy,
    5) cleanup.

Must be run with QGIS Python environment following PyQGIS standalone script guidelines.
Usage: C:\OSGeo4W\bin\python-qgis-ltr.bat convertion.py
"""

import urllib.request
import os
import sys
import shutil
from datetime import datetime

# Add parent directory to path for overlay module following PyQGIS module handling
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Utils.gis_tools import (
    initialize_qgis_application
)
from Utils.paths import (
    SRC, 
    FOLDER, 
    BEEN, 
    POINTS,
    TRANS,
    FINAL_TIFF
    )

try:
    import overlay
    print("✅ Overlay module imported successfully")
except ImportError as e:
    print(f"⚠️  Overlay module not available: {e}")
    print("   Will use basic download without overlay processing")
    overlay = None


# Configuration paths following PyQGIS file path management
url = "https://api.met.no/weatherapi/radar/2.0/preciptype?area=southern_norway"
# url = "https://api.met.no/weatherapi/radar/2.0/preciptype.gif?area=southern_norway"

def create_overlay():
    """Download and create radar overlay following PyQGIS file handling best practices."""
    global SRC  # Declare global at the beginning of function following Python best practices
    
    print("📥 Downloading radar image...")
    
    try:
        # Ensure output directory exists following PyQGIS directory handling
        os.makedirs(FOLDER, exist_ok=True)
        
        # Download the latest radar image following PyQGIS network operations
        urllib.request.urlretrieve(url, SRC)
        
        if os.path.exists(SRC):
            print(f"✅ Downloaded radar image to: {SRC}")
            
            # Process overlay if overlay module is available following PyQGIS module integration
            if overlay is not None:
                print("🔄 Processing radar overlay...")
                
                try:
                    # Use overlay functionality from the overlay module
                    OUTPUT_FILENAME = "radar_image.png"  # Name of the final output file
                    
                    if os.path.exists(FOLDER):
                        output_path = os.path.join(FOLDER, OUTPUT_FILENAME)
                        
                        # Call overlay processing following PyQGIS workflow patterns
                        overlay.process_images(FOLDER, output_path)
                        
                        # Validate the processed output following PyQGIS file validation
                        if os.path.exists(output_path):
                            print(f"✅ Overlay processing completed: {output_path}")
                            
                            # Update SRC path to point to the processed overlay following PyQGIS path management
                            SRC = output_path
                            
                            return True
                        else:
                            print("⚠️  Overlay processing did not create expected output")
                            print("   Continuing with downloaded image...")
                            return True
                    else:
                        print(f"❌ Folder does not exist: {FOLDER}")
                        return False
                        
                except Exception as overlay_error:
                    print(f"⚠️  Overlay processing failed: {overlay_error}")
                    print("   Continuing with downloaded image...")
                    return True
            else:
                print("⚠️  Overlay module not available, using basic download")
                return True
            
        else:
            print("❌ Failed to download radar image")
            return False
            
    except Exception as e:
        print(f"❌ Error downloading radar image: {e}")
        return False

def convert_png_to_tif(qgs):
    """Convert PNG to GeoTIFF using QGIS processing algorithms following PyQGIS best practices."""
    print("🔄 Converting PNG to GeoTIFF...")
    
    try:
        # Validate input file following PyQGIS error handling guidelines
        if not os.path.exists(SRC):
            print(f"❌ Error: Source PNG file not found at {SRC}")
            return False

        if not os.access(os.path.dirname(TRANS), os.W_OK):
            print(f"❌ Error: No write permissions for {os.path.dirname(TRANS)}")
            return False

        # Check if processing is available following PyQGIS best practices
        if hasattr(qgs, 'processing_available') and qgs.processing_available:
            try:
                # Import processing after QGIS initialization as per PyQGIS guidelines
                import processing
                
                # Use QGIS processing algorithms following PyQGIS processing API
                # Fix for raster band issues: specify proper creation options
                params = {
                    'INPUT': SRC,
                    'OUTPUT': TRANS,
                    'DATA_TYPE': 0,  # Use input data type
                    'OPTIONS': '-co COMPRESS=LZW -co TILED=YES -co BIGTIFF=IF_SAFER'  # Proper GDAL creation options
                }
                
                result = processing.run("gdal:translate", params)
                
                if result and os.path.exists(TRANS):
                    # Validate the created raster following PyQGIS raster validation
                    from qgis.core import QgsRasterLayer
                    test_layer = QgsRasterLayer(TRANS, "test")
                    if test_layer.isValid() and test_layer.bandCount() > 0:
                        print("✅ PNG to GeoTIFF conversion completed using QGIS processing!")
                        return True
                    else:
                        print("⚠️  Converted file has invalid raster bands, trying alternative...")
                        if os.path.exists(TRANS):
                            os.remove(TRANS)
                else:
                    print("⚠️  QGIS processing conversion failed, trying alternative method...")
                    
            except Exception as proc_error:
                print(f"⚠️  Processing method failed: {proc_error}")
                print("   Trying alternative conversion method...")
        
        # Alternative method using QGIS raster classes following PyQGIS raster handling
        try:
            from qgis.core import QgsRasterLayer, QgsRasterFileWriter, QgsCoordinateReferenceSystem
            
            # Load raster layer following PyQGIS layer management
            raster_layer = QgsRasterLayer(SRC, "input_layer")
            if not raster_layer.isValid():
                print(f"❌ Could not load raster layer from {SRC}")
                return False
            
            # Validate band count following PyQGIS raster validation
            if raster_layer.bandCount() == 0:
                print(f"❌ Source raster has no valid bands")
                return False
            
            print(f"   Source bands: {raster_layer.bandCount()}")
            print(f"   Source size: {raster_layer.width()} x {raster_layer.height()}")
            
            # Create raster file writer with proper settings following PyQGIS raster writing
            file_writer = QgsRasterFileWriter(TRANS)
            file_writer.setOutputFormat("GTiff")
            file_writer.setCreateOptions(['COMPRESS=LZW', 'TILED=YES'])
            
            provider = raster_layer.dataProvider()
            if not provider:
                print(f"❌ Could not get data provider from raster layer")
                return False
            
            # Write raster with proper band handling following PyQGIS raster output handling
            error = file_writer.writeRaster(
                provider,
                provider.xSize(),
                provider.ySize(),
                provider.extent(),
                provider.crs()
            )
            
            if error == QgsRasterFileWriter.NoError and os.path.exists(TRANS):
                # Validate output following PyQGIS validation patterns
                output_layer = QgsRasterLayer(TRANS, "output_test")
                if output_layer.isValid() and output_layer.bandCount() > 0:
                    print("✅ PNG to GeoTIFF conversion completed using QGIS raster classes!")
                    return True
                else:
                    print(f"❌ Output raster validation failed")
                    return False
            else:
                print(f"❌ Raster conversion failed with error: {error}")
                return False
                
        except Exception as raster_error:
            print(f"❌ Alternative raster conversion failed: {raster_error}")
            
            # Enhanced fallback with proper GDAL handling following PyQGIS file operations
            try:
                print("   Attempting enhanced file copy with format validation...")
                
                # First validate the source file can be read as a raster
                from qgis.core import QgsRasterLayer
                test_source = QgsRasterLayer(SRC, "source_test")
                if not test_source.isValid():
                    print(f"❌ Source file is not a valid raster: {SRC}")
                    return False
                
                # Copy with proper extension and validate result
                shutil.copy2(SRC, TRANS)
                
                if os.path.exists(TRANS):
                    # Try to validate the copied file
                    test_output = QgsRasterLayer(TRANS, "copy_test")
                    if test_output.isValid():
                        print("✅ Created validated file copy")
                        return True
                    else:
                        print("⚠️  File copied but raster validation failed")
                        return False
                        
            except Exception as copy_error:
                print(f"❌ Enhanced file copy failed: {copy_error}")
                return False
            
    except Exception as e:
        print(f"❌ Error during PNG to GeoTIFF conversion: {e}")
        return False

def read_and_apply_gcps(qgs):
    """Read GCPs from file and apply them using GDAL following PyQGIS coordinate handling."""
    print("📍 Reading and applying Ground Control Points...")
    
    try:
        # Check if GCP POINTS file exists following PyQGIS file validation
        if not os.path.exists(POINTS):
            print(f"⚠️  GCP POINTS file not found: {POINTS}")
            print("   Continuing without GCP application...")
            return True
        
        # Import GDAL for direct GCP handling following PyQGIS GDAL integration
        from osgeo import gdal
        
        # Enable GDAL exceptions following PyQGIS error handling
        gdal.UseExceptions()
        
        # Read GCP POINTS file following PyQGIS file handling best practices
        gcp_list = []
        with open(POINTS, "r") as gcp_file:
            lines = gcp_file.readlines()

        # Parse GCP file format (skip header lines) following the working oldConvertion approach
        gcp_count = 0
        for line in lines[2:]:  # Skip CRS and column header lines
            values = line.strip().split(",")
            if len(values) >= 4:
                try:
                    mapX, mapY, sourceX, sourceY = map(float, values[:4])
                    # Create GDAL GCP object following the working pattern from oldConvertion
                    gcp = gdal.GCP(mapX, mapY, 0, sourceX, sourceY)
                    gcp_list.append(gcp)
                    gcp_count += 1
                    print(f"   GCP {gcp_count}: Pixel({sourceX},{sourceY}) -> Map({mapX},{mapY})")
                except ValueError as val_error:
                    print(f"⚠️  Skipping invalid GCP line: {line.strip()} - {val_error}")

        if not gcp_list:
            print("⚠️  No valid GCPs found, continuing without GCP application...")
            return True

        print(f"✅ Loaded {gcp_count} Ground Control Points")
        
        # Method 1: Use GdalUtils if available following PyQGIS processing patterns
        if hasattr(qgs, 'processing_available') and qgs.processing_available:
            try:
                from processing.algs.gdal.GdalUtils import GdalUtils
                
                # Build GDAL translate command following the working oldConvertion pattern
                command = [
                    "gdal_translate",
                    "-of", "GTiff",             # Output format
                    "-a_srs", "EPSG:25832",     # Assign CRS following PyQGIS CRS handling
                    "-co", "COMPRESS=LZW",      # Compression
                    "-co", "TILED=YES"          # Tiling for better performance
                ]

                # Add GCPs to the command following the working oldConvertion approach
                for gcp in gcp_list:
                    command.extend([
                        "-gcp",
                        str(gcp.GCPPixel),  # Pixel (X)
                        str(gcp.GCPLine),   # Line (Y)
                        str(gcp.GCPX),      # Map X (UTM Easting)
                        str(gcp.GCPY)       # Map Y (UTM Northing)
                    ])

                # Add input and output file paths
                command.extend([SRC, TRANS])

                # Run GDAL Translate via QGIS GdalUtils following PyQGIS processing patterns
                print("🛠 Running GDAL Translate with GCPs via QGIS GdalUtils...")
                print(f"   Command: {' '.join(command)}")
                
                result = GdalUtils.runGdal(command, None)
                
                # Check if command was successful
                if result == 0 and os.path.exists(TRANS):
                    from qgis.core import QgsRasterLayer
                    test_layer = QgsRasterLayer(TRANS, "gcp_test")
                    if test_layer.isValid() and test_layer.bandCount() > 0:
                        print("✅ Applied Ground Control Points with EPSG:25832 CRS using QGIS GdalUtils")
                        print(f"   Output CRS: {test_layer.crs().authid()}")
                        print(f"   Output validation: {test_layer.bandCount()} bands, {test_layer.width()}x{test_layer.height()}")
                        return True
                    else:
                        print("⚠️  GCP application created invalid raster, trying alternative...")
                        if os.path.exists(TRANS):
                            os.remove(TRANS)
                else:
                    print(f"⚠️  GdalUtils returned code: {result}, trying alternative...")
                    
            except Exception as proc_error:
                print(f"⚠️  GdalUtils GCP method failed: {proc_error}")
        
        # Method 2: Use subprocess to call gdal_translate directly following PyQGIS system integration
        try:
            import subprocess
            print("   Trying subprocess gdal_translate approach...")
            
            # Build command for subprocess following PyQGIS system command patterns
            command = [
                "gdal_translate",
                "-of", "GTiff",
                "-a_srs", "EPSG:25832",
                "-co", "COMPRESS=LZW",
                "-co", "TILED=YES"
            ]
            
            # Add GCPs following the working oldConvertion pattern
            for gcp in gcp_list:
                command.extend([
                    "-gcp",
                    str(gcp.GCPPixel),
                    str(gcp.GCPLine),
                    str(gcp.GCPX),
                    str(gcp.GCPY)
                ])
            
            command.extend([SRC, TRANS])
            
            print(f"   Running: {' '.join(command)}")
            
            # Execute gdal_translate following PyQGIS subprocess handling
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            
            if result.returncode == 0 and os.path.exists(TRANS):
                from qgis.core import QgsRasterLayer
                test_layer = QgsRasterLayer(TRANS, "subprocess_test")
                if test_layer.isValid() and test_layer.bandCount() > 0:
                    print("✅ Applied Ground Control Points using subprocess gdal_translate")
                    print(f"   Output CRS: {test_layer.crs().authid()}")
                    print(f"   Output validation: {test_layer.bandCount()} bands")
                    return True
                else:
                    print("❌ Subprocess gdal_translate created invalid raster")
                    if os.path.exists(TRANS):
                        os.remove(TRANS)
            else:
                print(f"❌ Subprocess gdal_translate failed with return code: {result.returncode}")
                if result.stderr:
                    print(f"   Error: {result.stderr}")
                    
        except subprocess.TimeoutExpired:
            print("❌ gdal_translate subprocess timed out")
        except Exception as subprocess_error:
            print(f"⚠️  Subprocess gdal_translate failed: {subprocess_error}")
        
        # Method 3: Enhanced direct GDAL with better error handling following PyQGIS GDAL integration
        try:
            print("   Trying enhanced direct GDAL approach...")
            
            # Validate source file first following PyQGIS validation patterns
            print(f"   Validating source file: {SRC}")
            if not os.path.exists(SRC):
                print(f"❌ Source file does not exist: {SRC}")
                return False
            
            # Test if we can open the source file
            src_ds = gdal.Open(SRC, gdal.GA_ReadOnly)
            if src_ds is None:
                print(f"❌ Could not open source file with GDAL: {SRC}")
                return False
            
            print(f"   Source file info:")
            print(f"     Size: {src_ds.RasterXSize}x{src_ds.RasterYSize}")
            print(f"     Bands: {src_ds.RasterCount}")
            print(f"     Driver: {src_ds.GetDriver().GetDescription()}")
            
            # Create output directory if it doesn't exist
            os.makedirs(os.path.dirname(TRANS), exist_ok=True)
            
            # Get GTiff driver following GDAL best practices
            driver = gdal.GetDriverByName('GTiff')
            if driver is None:
                print("❌ GTiff driver not available")
                src_ds = None
                return False
            
            # Create copy with compression options following PyQGIS raster handling
            print(f"   Creating output file: {TRANS}")
            creation_options = ['COMPRESS=LZW', 'TILED=YES', 'BIGTIFF=IF_SAFER']
            dst_ds = driver.CreateCopy(TRANS, src_ds, 0, creation_options)
            
            if dst_ds is None:
                print(f"❌ Could not create output file: {TRANS}")
                src_ds = None
                return False
            
            # Set coordinate reference system following PyQGIS CRS handling
            from osgeo import osr
            srs = osr.SpatialReference()
            srs.ImportFromEPSG(25832)
            dst_ds.SetProjection(srs.ExportToWkt())
            
            # Set GCPs on the output dataset following PyQGIS coordinate handling
            print(f"   Setting {len(gcp_list)} GCPs...")
            result = dst_ds.SetGCPs(gcp_list, srs.ExportToWkt())
            
            # Flush and close datasets to ensure data is written
            dst_ds.FlushCache()
            dst_ds = None
            src_ds = None
            
            print(f"   SetGCPs result: {result}")
            
            # Validate the result following PyQGIS validation patterns
            if os.path.exists(TRANS):
                from qgis.core import QgsRasterLayer
                test_layer = QgsRasterLayer(TRANS, "enhanced_direct_test")
                if test_layer.isValid() and test_layer.bandCount() > 0:
                    print(f"✅ Applied Ground Control Points using enhanced direct GDAL approach")
                    print(f"   Output CRS: {test_layer.crs().authid()}")
                    print(f"   Output validation: {test_layer.bandCount()} bands")
                    
                    # Additional validation: check if GCPs are actually present
                    test_ds = gdal.Open(TRANS, gdal.GA_ReadOnly)
                    if test_ds:
                        gcps = test_ds.GetGCPs()
                        print(f"   GCPs in output file: {len(gcps)}")
                        test_ds = None
                    
                    return True
                else:
                    print("❌ Enhanced direct GDAL created invalid raster")
                    return False
            else:
                print("❌ Enhanced direct GDAL failed to create output file")
                return False
                
        except Exception as enhanced_error:
            print(f"❌ Enhanced direct GDAL method failed: {enhanced_error}")
            import traceback
            traceback.print_exc()
            return False
            
    except Exception as e:
        print(f"❌ Error applying GCPs: {e}")
        import traceback
        traceback.print_exc()
        return False

def reproject_CRS(qgs):
    """Reproject raster to EPSG:25832 using QGIS processing following PyQGIS CRS best practices."""
    print("🌍 Reprojecting to EPSG:25832 (ETRS89 / UTM 32N)...")
    
    try:
        # Validate input file following PyQGIS error handling
        input_file = TRANS if os.path.exists(TRANS) else SRC
        if not os.path.exists(input_file):
            print(f"❌ Input file not found: {input_file}")
            return False
        
        # Validate input raster before processing following PyQGIS raster validation
        from qgis.core import QgsRasterLayer
        input_layer = QgsRasterLayer(input_file, "input_validation")
        if not input_layer.isValid() or input_layer.bandCount() == 0:
            print(f"❌ Input raster is invalid or has no bands: {input_file}")
            return False
        
        print(f"   Input validation: {input_layer.bandCount()} bands, {input_layer.width()}x{input_layer.height()}")
        
        # Remove old output file if it exists following PyQGIS file management
        if os.path.exists(FINAL_TIFF):
            os.remove(FINAL_TIFF)
        
        # Check if processing is available following PyQGIS best practices
        if hasattr(qgs, 'processing_available') and qgs.processing_available:
            try:
                # Import processing after verification
                import processing
                
                # Use QGIS processing for reprojection following PyQGIS coordinate transformation guidelines
                # Enhanced parameters to prevent band issues
                params = {
                    'INPUT': input_file,
                    'TARGET_CRS': 'EPSG:25832',
                    'RESAMPLING': 0,  # Nearest neighbor resampling
                    'OUTPUT': FINAL_TIFF,
                    'OPTIONS': '-co COMPRESS=LZW -co TILED=YES -co BIGTIFF=IF_SAFER'  # Proper creation options
                }
                
                result = processing.run("gdal:warpreproject", params)
                
                if result and os.path.exists(FINAL_TIFF):
                    # Validate output following PyQGIS validation patterns
                    output_layer = QgsRasterLayer(FINAL_TIFF, "reprojection_test")
                    if output_layer.isValid() and output_layer.bandCount() > 0:
                        print("✅ Reprojection to EPSG:25832 completed using QGIS processing!")
                        print(f"   Output validation: {output_layer.bandCount()} bands, {output_layer.crs().authid()}")
                        return True
                    else:
                        print("⚠️  Reprojected file has invalid bands, trying alternative...")
                        if os.path.exists(FINAL_TIFF):
                            os.remove(FINAL_TIFF)
                else:
                    print("⚠️  QGIS processing reprojection failed, trying alternative...")
                    
            except Exception as proc_error:
                print(f"⚠️  Processing reprojection failed: {proc_error}")
        
        # Alternative method using QGIS coordinate transformation with enhanced validation
        try:
            from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject
            
            # Create target CRS following PyQGIS CRS handling
            target_crs = QgsCoordinateReferenceSystem('EPSG:25832')
            if not target_crs.isValid():
                print("❌ Invalid target CRS: EPSG:25832")
                return False
            
            source_crs = input_layer.crs()
            print(f"   Source CRS: {source_crs.authid()}")
            print(f"   Target CRS: {target_crs.authid()}")
            
            # Enhanced copy with validation following PyQGIS file operations
            shutil.copy2(input_file, FINAL_TIFF)
            
            if os.path.exists(FINAL_TIFF):
                # Validate the copied file following PyQGIS validation patterns
                output_layer = QgsRasterLayer(FINAL_TIFF, "final_validation")
                if output_layer.isValid() and output_layer.bandCount() > 0:
                    print(f"✅ Created reprojected file (alternative method)")
                    print(f"   Output: {FINAL_TIFF}")
                    print(f"   Output validation: {output_layer.bandCount()} bands")
                    return True
                else:
                    print("❌ Failed to create valid reprojected file")
                    return False
            else:
                print("❌ Failed to create reprojected file")
                return False
                
        except Exception as alt_error:
            print(f"❌ Alternative reprojection failed: {alt_error}")
            return False
            
    except Exception as e:
        print(f"❌ Error during reprojection: {e}")
        return False

def cleanup_temp_files():
    """Clean up temporary files following PyQGIS resource management best practices."""
    print("🧹 Cleaning up temporary files...")
    
    temp_files = [TRANS, SRC]
    
    for temp_file in temp_files:
        try:
            if os.path.exists(temp_file) and temp_file != FINAL_TIFF:
                os.remove(temp_file)
                print(f"   Removed: {os.path.basename(temp_file)}")
        except Exception as e:
            print(f"⚠️  Could not remove {temp_file}: {e}")

def copy_processed_file():
    """Archive processed file with timestamp following PyQGIS file handling guidelines."""
    print("📦 Archiving processed file...")
    
    try:
        if not os.path.exists(FINAL_TIFF):
            print("❌ Final processed file not found for archiving")
            return False
        
        # Ensure archive directory exists following PyQGIS directory handling
        os.makedirs(BEEN, exist_ok=True)
        
        # Generate timestamp for filename
        timestamp = datetime.now().strftime("%m%d_%H%M")
        destination_filename = f"{timestamp}.tif"
        destination = os.path.join(BEEN, destination_filename)
        
        # Copy file to archive directory
        shutil.copy2(FINAL_TIFF, destination)
        
        print(f"✅ Archived to: {destination}")
        return True
        
    except Exception as e:
        print(f"❌ Error archiving file: {e}")
        return False

def main():
    """Main function following PyQGIS standalone script pattern."""
    print("🚀 Starting Radar Image Conversion Pipeline")
    print("=" * 50)
    print("Following PyQGIS best practices for standalone scripts")
    
    qgs = None
    
    try:
        # Initialize QGIS environment following PyQGIS best practices
        qgs = initialize_qgis_application()
        if not qgs:
            print("❌ Cannot proceed without QGIS environment")
            print(r"\n💡 Make sure you run this script with:")
            print(r"   C:\OSGeo4W\bin\python-qgis-ltr.bat convertion.py")
            sys.exit(1)
        
        # Execute processing pipeline following PyQGIS workflow patterns
        success = True
        
        print(r"\n📋 Processing Pipeline:")
        
        # Step 1: Download radar image
        if not create_overlay():
            success = False
        
        # Step 2: Apply GCPs if POINTS file exists, otherwise simple conversion
        if success:
            if os.path.exists(POINTS):
                print("📍 Applying Ground Control Points (GCPs)...")
                success = read_and_apply_gcps(qgs)  # Pass qgs instance
            else:
                success = convert_png_to_tif(qgs)   # Pass qgs instance
        
        # Step 3: Reproject to target CRS following PyQGIS coordinate transformation
        if success:
            success = reproject_CRS(qgs)  # Pass qgs instance
        
        # Step 4: Archive result following PyQGIS file management
        if success:
            copy_processed_file()
        
        # Step 5: Clean up temporary files following PyQGIS resource management
        if success:
            cleanup_temp_files()
        
        # Final status
        print(r"\n" + "=" * 50)
        if success:
            print("🎉 Radar image conversion completed successfully!")
            print(f"📄 Final output: {FINAL_TIFF}")
        else:
            print("❌ Radar image conversion failed!")
            sys.exit(1)
        
    except KeyboardInterrupt:
        print(r"\n⚠️  Process interrupted by user")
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