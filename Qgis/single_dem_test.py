#!/usr/bin/env python3

r"""
Single DEM Sunmask Test Script
==============================

This script processes a single DEM file using the functions from sunmaskV2.py:
1. Imports the specified DEM: "6503_2_10m_z32.tif"
2. Sets up GRASS GIS environment and mapset
3. Imports the DEM into GRASS
4. Runs r.sunmask calculation
5. Exports the result to GeoTIFF
6. Converts sunmask rasters to vector polygons (GeoPackage format)
7. Creates QGIS raster and vector layers for visualization

Target DEM: 6503_2_10m_z32.tif
"""

# NOTAT 
# Forandre navn på fil
# Sjekke med 50x50
# Gjøre slik at den ikke legger til nye grupper i QGIS for hver gjennomkjøring
# Finne fritidsboliger for diff-filene (Layernavn: Alle fritidsboliger - Matrikkelen)
# Koble på DB - matrikkelen og DNT
# Kan en gjøre finn alle i en radius? 100M?

import os
import sys
import datetime
import traceback

# Add the current directory to Python path to import from sunmaskV2
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

# Add Utils directory to path for gis_tools
utils_dir = os.path.join(os.path.dirname(current_dir), 'Utils')
sys.path.insert(0, utils_dir)

# Global QGIS availability flag
QGIS_AVAILABLE = False
qgs = None

# Import QGIS modules for raster layer creation
try:
    from qgis.core import (
        QgsApplication,
        QgsRasterLayer, 
        QgsSingleBandGrayRenderer, 
        QgsContrastEnhancement,
        QgsProject,
        QgsVectorLayer
    )
    from qgis.analysis import QgsRasterCalculator, QgsRasterCalculatorEntry
    # Note: processing module will be imported dynamically when needed after QGIS initialization
    
    # Initialize QGIS Application if not already done
    if not QgsApplication.instance():
        # Try multiple QGIS installation paths
        qgis_paths = [
            r"C:\PROGRA~1\QGIS34~1.6\apps\qgis",
            r"C:\OSGeo4W\apps\qgis-ltr", 
            r"C:\OSGeo4W\apps\qgis",
            r"C:\Program Files\QGIS 3.40.6",
            r"C:\Program Files\QGIS 3.40.4"
        ]
        
        qgis_initialized = False
        for qgis_path in qgis_paths:
            if os.path.exists(qgis_path):
                try:
                    QgsApplication.setPrefixPath(qgis_path, True)
                    qgs = QgsApplication([], False)
                    qgs.initQgis()
                    print(f"✅ QGIS Application initialized successfully from: {qgis_path}")
                    qgis_initialized = True
                    QGIS_AVAILABLE = True
                    
                    # Initialize processing plugins after QGIS initialization
                    try:
                        from qgis import processing
                        # Note: processing framework may not be fully available
                        # but core QGIS functionality is working
                        print(f"✅ QGIS Processing module imported successfully")
                    except Exception as proc_error:
                        print(f"⚠️ QGIS Processing module not available: {proc_error}")
                        # Processing may not be available, but QGIS core is still functional
                    
                    break
                except Exception as e:
                    print(f"⚠️ Failed to initialize QGIS from {qgis_path}: {e}")
                    continue
        
        if not qgis_initialized:
            print("⚠️ Failed to initialize QGIS from any path")
            QGIS_AVAILABLE = False
    else:
        print("✅ QGIS Application already initialized")
        QGIS_AVAILABLE = True
    
except ImportError as e:
    print(f"⚠️ QGIS modules not available - raster/vector layer creation will be skipped: {e}")
    QGIS_AVAILABLE = False

def ensure_qgis_available():
    """
    Ensure QGIS is available and properly initialized.
    """
    global QGIS_AVAILABLE, qgs
    
    if QGIS_AVAILABLE and QgsApplication.instance():
        return True
    
    try:
        if not QgsApplication.instance():
            # Try multiple QGIS installation paths
            qgis_paths = [
                r"C:\PROGRA~1\QGIS34~1.6\apps\qgis",
                r"C:\OSGeo4W\apps\qgis-ltr", 
                r"C:\OSGeo4W\apps\qgis",
                r"C:\Program Files\QGIS 3.40.6",
                r"C:\Program Files\QGIS 3.40.4"
            ]
            
            for qgis_path in qgis_paths:
                if os.path.exists(qgis_path):
                    try:
                        QgsApplication.setPrefixPath(qgis_path, True)
                        qgs = QgsApplication([], False)
                        qgs.initQgis()
                        print(f"✅ QGIS Application re-initialized successfully from: {qgis_path}")
                        QGIS_AVAILABLE = True
                        
                        # Initialize processing plugins after QGIS initialization
                        try:
                            from qgis import processing
                            # Note: processing framework may not be fully available
                            # but core QGIS functionality is working
                            print(f"✅ QGIS Processing module re-imported successfully")
                        except Exception as proc_error:
                            print(f"⚠️ QGIS Processing module not available: {proc_error}")
                            # Processing may not be available, but QGIS core is still functional
                        
                        return True
                    except Exception as e:
                        print(f"⚠️ Failed to re-initialize QGIS from {qgis_path}: {e}")
                        continue
            
            print("❌ Failed to re-initialize QGIS from any path")
            QGIS_AVAILABLE = False
            return False
        else:
            QGIS_AVAILABLE = True
            return True
            
    except Exception as e:
        print(f"❌ Error ensuring QGIS availability: {e}")
        QGIS_AVAILABLE = False
        return False

# Import the necessary functions from sunmaskV2
from sunmaskV2 import grass_setUp, import_dem_to_grass, sunmask, cleanup_grass_location, cleanup_on_error

# Import QGIS project management functions from gis_tools
try:
    from gis_tools import (
        initialize_qgis_application, 
        load_project, 
        setup_layer_group, 
        add_layer_to_project,
        load_raster_layer
    )
    GIS_TOOLS_AVAILABLE = True
    print("✅ GIS tools imported successfully")
except ImportError as e:
    print(f"⚠️ GIS tools not available: {e}")
    GIS_TOOLS_AVAILABLE = False

def process_sunmask_with_time(grass_session, grass_dem_layer, time_str, label, file_info, output_dir):
    """
    Process sunmask with a specific time by creating a custom sunmask command.
    
    Args:
        grass_session: GRASS session info
        grass_dem_layer: DEM layer name in GRASS
        time_str: Time string in format "HH:MM:SS"
        label: Human-readable label for this time version
        file_info: File progress info dict
        output_dir: Custom output directory
    
    Returns:
        dict: Result dictionary with grass_layer and output_file keys, or None if failed
    """
    import subprocess
    import threading
    import time
    import os
    from sunmaskV2 import progress_bar_thread
    
    try:
        # Parse the time string
        hour, minute, second = map(int, time_str.split(':'))
        
        # Create a custom output name that includes the time (simple format)
        time_suffix = time_str.replace(':', '')
        custom_output_name = f"sunmask_{time_suffix}"
        
        print(f"☀️ Running r.sunmask for {label} ({time_str})...")
        
        # Construct the sunmask command with custom time
        sunmask_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.sunmask",
            f"elevation={grass_dem_layer}",
            "year=2024",
            "month=05",
            "day=07",
            f"hour={hour:02d}",
            f"minute={minute:02d}",
            f"second={second:02d}",
            "timezone=2",
            f"output={custom_output_name}",
            "--overwrite"
        ]
        
        # Start progress bar in background thread
        progress_dict = {'completed': False, 'error': False, 'start_time': time.time()}
        progress_thread = threading.Thread(target=progress_bar_thread, args=(progress_dict, 120, file_info))
        progress_thread.daemon = True
        progress_thread.start()
        
        # Execute the sunmask command
        result = subprocess.run(
            sunmask_cmd,
            capture_output=True,
            text=True,
            timeout=300,  # 5 minute timeout
            cwd=grass_session['location_path']
        )
        
        # Stop progress bar
        progress_dict['completed'] = True
        progress_thread.join(timeout=1)
        
        if result.returncode == 0:
            print(f"✅ r.sunmask completed successfully for {label}")
            
            # Export to GeoTIFF
            grass_layer = f"{custom_output_name}@{grass_session['mapset']}"
            # Use simple HHMM format for filename
            hour_min = time_str[:5].replace(':', '')  # "05:50" -> "0550"
            output_filename = f"{hour_min}.tif"
            output_file = os.path.join(output_dir, output_filename)
            
            # Export command
            export_cmd = [
                r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
                os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
                "--exec", "r.out.gdal",
                f"input={custom_output_name}",
                f"output={output_file}",
                "format=GTiff",
                "createopt=COMPRESS=LZW,TILED=YES",
                "--overwrite"
            ]
            
            export_result = subprocess.run(export_cmd, capture_output=True, text=True, timeout=60)
            
            if export_result.returncode == 0:
                print(f"✅ Sunmask exported successfully to GeoTIFF")
                if os.path.exists(output_file):
                    file_size = os.path.getsize(output_file) / (1024 * 1024)
                    print(f"✅ Exported file verified: {output_file} ({file_size:.2f} MB)")
                
                return {
                    'grass_layer': grass_layer,
                    'output_file': output_file
                }
            else:
                print(f"❌ Failed to export {label} to GeoTIFF")
                print(f"Export error: {export_result.stderr}")
                return None
        else:
            print(f"❌ r.sunmask failed for {label} (return code: {result.returncode})")
            if result.stderr:
                print(f"Error output: {result.stderr}")
            progress_dict['error'] = True
            return None
            
    except subprocess.TimeoutExpired:
        print(f"❌ r.sunmask timed out for {label}")
        progress_dict['error'] = True
        return None
    except Exception as e:
        print(f"❌ Error processing {label}: {str(e)}")
        progress_dict['error'] = True
        return None

def import_existing_sunmask(grass_session, sunmask_file, grass_layer_name):
    """
    Import an existing sunmask GeoTIFF file into GRASS GIS.
    
    Args:
        grass_session: GRASS session info
        sunmask_file: Path to the existing sunmask GeoTIFF file
        grass_layer_name: Name to assign to the layer in GRASS
    
    Returns:
        str: GRASS layer name if successful, None if failed
    """
    import subprocess
    
    try:
        print(f"📥 Importing existing sunmask: {os.path.basename(sunmask_file)}")
        
        # Import command
        import_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.in.gdal",
            f"input={sunmask_file}",
            f"output={grass_layer_name}",
            "--overwrite"
        ]
        
        result = subprocess.run(import_cmd, capture_output=True, text=True, timeout=60)
        
        if result.returncode == 0:
            full_layer_name = f"{grass_layer_name}@{grass_session['mapset']}"
            print(f"✅ Imported successfully: {full_layer_name}")
            return full_layer_name
        else:
            print(f"❌ Failed to import {os.path.basename(sunmask_file)}")
            if result.stderr:
                print(f"   Error: {result.stderr}")
            return None
            
    except Exception as e:
        print(f"❌ Error importing {os.path.basename(sunmask_file)}: {str(e)}")
        return None


def create_qgis_raster_layer(raster_file, layer_name):
    """
    Create a QGIS raster layer with proper symbology for sunmask visualization.
    
    Args:
        raster_file: Path to the sunmask GeoTIFF file
        layer_name: Name for the layer in QGIS
    
    Returns:
        QgsRasterLayer: The created and styled raster layer, or None if failed
    """
    # Ensure QGIS is available
    if not ensure_qgis_available():
        print(f"⚠️ QGIS not available - skipping layer creation for {layer_name}")
        return None
    
    try:
        print(f"🗺️ Creating QGIS raster layer: {layer_name}")
        
        # Create raster layer
        raster_layer = QgsRasterLayer(raster_file, layer_name)
        
        if raster_layer.isValid():
            # Setting the correct symbology for the raster layer
            provider = raster_layer.dataProvider()
            band = 1

            renderer = QgsSingleBandGrayRenderer(provider, band)
            renderer.setGradient(QgsSingleBandGrayRenderer.WhiteToBlack)
            
            contrast = QgsContrastEnhancement(provider.dataType(band))
            # Sunmask files use 0-1 range (1 for sunlit, 0 for shadow)
            contrast.setMinimumValue(0)
            contrast.setMaximumValue(1)
            contrast.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
            
            renderer.setContrastEnhancement(contrast)
            raster_layer.setRenderer(renderer)
            raster_layer.triggerRepaint()
            
            print(f"✅ QGIS raster layer created successfully: {layer_name}")
            return raster_layer
        else:
            print(f"❌ Failed to create valid QGIS raster layer for {layer_name}")
            return None
            
    except Exception as e:
        print(f"❌ Error creating QGIS raster layer {layer_name}: {str(e)}")
        return None


def create_qgis_vector_layer(vector_file, layer_name):
    """
    Create a QGIS vector layer from a GeoPackage file.
    
    Args:
        vector_file: Path to the vector GeoPackage file
        layer_name: Name for the layer in QGIS
    
    Returns:
        QgsVectorLayer: The created vector layer, or None if failed
    """
    # Ensure QGIS is available
    if not ensure_qgis_available():
        print(f"⚠️ QGIS not available - skipping vector layer creation for {layer_name}")
        return None
    
    try:
        from qgis.core import QgsVectorLayer, QgsProject
        
        print(f"🗺️ Creating QGIS vector layer: {layer_name}")
        
        # Create vector layer
        vector_layer = QgsVectorLayer(vector_file, layer_name, "ogr")
        
        if vector_layer.isValid():
            print(f"✅ QGIS vector layer created successfully: {layer_name}")
            return vector_layer
        else:
            print(f"❌ Failed to create valid QGIS vector layer for {layer_name}")
            return None
            
    except Exception as e:
        print(f"❌ Error creating QGIS vector layer {layer_name}: {str(e)}")
        return None


def calc_diff(grass_session, vector_layer1, vector_layer2, time_label1, time_label2, output_dir):
    """
    Calculate the vector difference between two consecutive sunmask vector layers.
    Uses QGIS native:difference if available, otherwise falls back to GRASS GIS v.overlay.
    
    Args:
        grass_session: GRASS session info
        vector_layer1: Path to the first vector layer (earlier time)
        vector_layer2: Path to the second vector layer (later time)
        time_label1: Time label for first layer (e.g., "0500")
        time_label2: Time label for second layer (e.g., "0505")
        output_dir: Directory to save the difference output
    
    Returns:
        dict: Result dictionary with diff_file and size_mb keys, or None if failed
    """
    import subprocess
    
    try:
        print(f"🔀 Calculating vector difference: {time_label1} → {time_label2}")
        
        # Create output filename
        diff_filename = f"diff_{time_label1}-{time_label2}.gpkg"
        diff_output_file = os.path.join(output_dir, diff_filename)
        
        # Check if difference file already exists
        if os.path.exists(diff_output_file):
            file_size = os.path.getsize(diff_output_file) / (1024 * 1024)
            print(f"   ✅ Difference file already exists: {diff_filename} ({file_size:.2f} MB)")
            print(f"   ⏭️ Skipping difference calculation - using existing file")
            
            return {
                'diff_file': diff_output_file,
                'size_mb': file_size
            }
        
        # Try QGIS processing first if available
        if ensure_qgis_available():
            # Check if processing is available following PyQGIS best practices
            processing_available = False
            
            try:
                # Import processing after QGIS initialization as per PyQGIS guidelines
                from qgis import processing
                
                # Simple check - try to access processing.run
                if hasattr(processing, 'run') and callable(getattr(processing, 'run')):
                    processing_available = True
                    print(f"   📊 Using QGIS native:difference algorithm")
                else:
                    print(f"   ⚠️ QGIS processing.run not available")
                        
            except ImportError:
                print(f"   ⚠️ QGIS processing module not available")
            except Exception as init_error:
                print(f"   ⚠️ QGIS processing check failed: {init_error}")
            
            if processing_available:
                try:
                    # Load vector layers for layer name detection
                    layer1 = QgsVectorLayer(vector_layer1, "temp_layer1", "ogr")
                    layer2 = QgsVectorLayer(vector_layer2, "temp_layer2", "ogr")
                    
                    if not layer1.isValid() or not layer2.isValid():
                        print(f"   ⚠️ Failed to load input vector layers, falling back to GRASS")
                        raise Exception("Invalid vector layers")
                    
                    # Get layer names from the GeoPackage files
                    layer1_name = layer1.sourceName() or "vectorized"
                    layer2_name = layer2.sourceName() or "vectorized"
                    
                    # Construct input strings with layer names
                    input1_str = f"{vector_layer1}|layername={layer1_name}"
                    input2_str = f"{vector_layer2}|layername={layer2_name}"
                    
                    print(f"   📥 Input: {os.path.basename(vector_layer1)} (layer: {layer1_name})")
                    print(f"   📥 Overlay: {os.path.basename(vector_layer2)} (layer: {layer2_name})")
                    
                    # Run QGIS difference algorithm
                    result = processing.run("native:difference", {
                        'INPUT': input2_str,           # Later time layer (what we want to find new areas in)
                        'OVERLAY': input1_str,         # Earlier time layer (subtract this from input)
                        'OUTPUT': diff_output_file,
                        'GRID_SIZE': None
                    })
                    
                    # Verify output file
                    if os.path.exists(diff_output_file):
                        file_size = os.path.getsize(diff_output_file) / (1024 * 1024)
                        print(f"   ✅ QGIS difference calculated: {diff_filename} ({file_size:.2f} MB)")
                        
                        return {
                            'diff_file': diff_output_file,
                            'size_mb': file_size
                        }
                    else:
                        raise Exception("QGIS output file not found")
                        
                except Exception as qgis_error:
                    print(f"   ⚠️ QGIS processing failed: {qgis_error}")
                    print(f"   🔄 Falling back to GRASS GIS v.overlay...")
            else:
                print(f"   🔄 Falling back to GRASS GIS v.overlay...")
        
        # Fallback to GRASS GIS processing
        print(f"   📊 Using GRASS GIS v.overlay algorithm")
        
        # Create unique layer names
        timestamp = int(datetime.datetime.now().timestamp())
        temp_vector1 = f"temp_vec1_{timestamp}"
        temp_vector2 = f"temp_vec2_{timestamp}"
        temp_diff = f"diff_{time_label1}_{time_label2}"
        
        # Step 1: Import first vector layer to GRASS
        import_cmd1 = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.in.ogr",
            f"input={vector_layer1}",
            f"output={temp_vector1}",
            "--overwrite"
        ]
        
        result1 = subprocess.run(import_cmd1, capture_output=True, text=True, timeout=60)
        if result1.returncode != 0:
            print(f"   ❌ Failed to import first vector layer: {result1.stderr}")
            return None
        
        # Step 2: Import second vector layer to GRASS
        import_cmd2 = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.in.ogr",
            f"input={vector_layer2}",
            f"output={temp_vector2}",
            "--overwrite"
        ]
        
        result2 = subprocess.run(import_cmd2, capture_output=True, text=True, timeout=60)
        if result2.returncode != 0:
            print(f"   ❌ Failed to import second vector layer: {result2.stderr}")
            return None
        
        # Step 3: Calculate vector difference using v.overlay
        # This finds areas in vector2 that are NOT in vector1 (newly sunlit areas)
        overlay_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.overlay",
            f"ainput={temp_vector1}",
            f"binput={temp_vector2}",
            f"output={temp_diff}",
            "operator=not",
            "--overwrite"
        ]
        
        result3 = subprocess.run(overlay_cmd, capture_output=True, text=True, timeout=120)
        if result3.returncode != 0:
            print(f"   ❌ Failed to calculate vector difference: {result3.stderr}")
            return None
        
        # Step 4: Export difference result to GeoPackage
        export_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.out.ogr",
            f"input={temp_diff}",
            f"output={diff_output_file}",
            "format=GPKG",
            "--overwrite"
        ]
        
        result4 = subprocess.run(export_cmd, capture_output=True, text=True, timeout=60)
        if result4.returncode != 0:
            print(f"   ❌ Failed to export difference result: {result4.stderr}")
            return None
        
        # Step 5: Clean up temporary vector layers
        cleanup_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "g.remove",
            f"type=vector",
            f"name={temp_vector1},{temp_vector2}",
            "-f"
        ]
        
        subprocess.run(cleanup_cmd, capture_output=True, text=True, timeout=30)
        
        # Verify output file
        if os.path.exists(diff_output_file):
            file_size = os.path.getsize(diff_output_file) / (1024 * 1024)
            print(f"   ✅ GRASS difference calculated: {diff_filename} ({file_size:.2f} MB)")
            
            return {
                'diff_file': diff_output_file,
                'size_mb': file_size
            }
        else:
            print(f"   ❌ Difference output file not found: {diff_output_file}")
            return None
        
    except Exception as e:
        print(f"   ❌ Error in difference calculation: {str(e)}")
        return None


def setup_qgis_project_layers(successful_outputs, difference_results=None):
    """
    Set up QGIS project with proper layer groups and add all generated layers.
    
    Args:
        successful_outputs: List of successful sunmask processing results
        difference_results: List of difference calculation results (optional)
    
    Returns:
        bool: True if successful, False otherwise
    """
    if not GIS_TOOLS_AVAILABLE:
        print("⚠️ GIS tools not available - skipping QGIS project setup")
        return False
    
    # Ensure QGIS is available for layer creation
    if not ensure_qgis_available():
        print("⚠️ QGIS not available - skipping QGIS project setup")
        return False
    
    try:
        print("\n🗺️ Setting up QGIS project layers...")
        
        # Initialize QGIS application if needed
        qgs_app = initialize_qgis_application()
        if not qgs_app:
            print("❌ Failed to initialize QGIS application")
            return False
        
        # Load the Geosint project
        geosint_project_path = r"C:\Users\KennethOpheimshaug\Dev\geosint\geosint.qgz"
        project = load_project(geosint_project_path)
        if not project:
            print("❌ Failed to load Geosint project")
            return False
        
        # Set up main "Diff" group
        diff_group = setup_layer_group(project, "Diff")
        if not diff_group:
            print("❌ Failed to create Diff group")
            return False
        
        # Set up sub-groups under "Diff"
        sunmask_group = diff_group.addGroup("Sunmask")
        vectors_group = diff_group.addGroup("Vectors") 
        finished_diff_group = diff_group.addGroup("finished diff")
        
        print("✅ Created layer groups:")
        print("   📁 Diff")
        print("      📁 Sunmask")
        print("      📁 Vectors")
        print("      📁 finished diff")
        
        # Add sunmask raster layers to Sunmask group
        sunmask_count = 0
        for output in successful_outputs:
            # Create QGIS raster layer if not already created
            if not output.get('qgis_layer') and output.get('file'):
                raster_file = output['file']
                if os.path.exists(raster_file):
                    try:
                        layer_name = f"Sunmask {output['version']['label']}"
                        raster_layer = QgsRasterLayer(raster_file, layer_name)
                        if raster_layer.isValid():
                            # Apply sunmask symbology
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
                            
                            output['qgis_layer'] = raster_layer
                            print(f"   🔧 Created QGIS raster layer: {layer_name}")
                        else:
                            print(f"   ⚠️ Failed to create QGIS raster layer for {raster_file}")
                            continue
                    except Exception as e:
                        print(f"   ⚠️ Error creating raster layer: {e}")
                        continue
            
            # Add the layer to the project and group
            if output.get('qgis_layer'):
                try:
                    project.addMapLayer(output['qgis_layer'], False)
                    sunmask_group.addLayer(output['qgis_layer'])
                    sunmask_count += 1
                    print(f"   ✅ Added sunmask: {output['qgis_layer'].name()}")
                except Exception as e:
                    print(f"   ⚠️ Failed to add sunmask {output['version']['label']}: {e}")
        
        # Add vector layers to Vectors group
        vector_count = 0
        for output in successful_outputs:
            # Create QGIS vector layer if not already created
            if not output.get('vector_qgis_layer') and output.get('vector_result', {}).get('vector_file'):
                vector_file = output['vector_result']['vector_file']
                if os.path.exists(vector_file):
                    try:
                        layer_name = f"Sunmask Vector {output['version']['label']}"
                        vector_layer = QgsVectorLayer(vector_file, layer_name, "ogr")
                        if vector_layer.isValid():
                            output['vector_qgis_layer'] = vector_layer
                            print(f"   🔧 Created QGIS vector layer: {layer_name}")
                        else:
                            print(f"   ⚠️ Failed to create QGIS vector layer for {vector_file}")
                            continue
                    except Exception as e:
                        print(f"   ⚠️ Error creating vector layer: {e}")
                        continue
            
            # Add the layer to the project and group
            if output.get('vector_qgis_layer'):
                try:
                    project.addMapLayer(output['vector_qgis_layer'], False)
                    vectors_group.addLayer(output['vector_qgis_layer'])
                    vector_count += 1
                    print(f"   ✅ Added vector: {output['vector_qgis_layer'].name()}")
                except Exception as e:
                    print(f"   ⚠️ Failed to add vector {output['version']['label']}: {e}")
        
        # Add difference layers to finished diff group
        diff_count = 0
        if difference_results:
            for diff in difference_results:
                # Create QGIS layer from difference file if not already created
                if not diff.get('qgis_layer') and diff.get('diff_result', {}).get('diff_file'):
                    diff_file = diff['diff_result']['diff_file']
                    if os.path.exists(diff_file):
                        try:
                            # Create vector layer from GeoPackage file
                            layer_name = f"Sunlight Difference {diff['from_label']} → {diff['to_label']}"
                            diff_layer = QgsVectorLayer(diff_file, layer_name, "ogr")
                            if diff_layer.isValid():
                                diff['qgis_layer'] = diff_layer
                                print(f"   🔧 Created QGIS layer for difference: {layer_name}")
                            else:
                                print(f"   ⚠️ Failed to create QGIS layer for {diff_file}")
                                continue
                        except Exception as e:
                            print(f"   ⚠️ Error creating difference layer: {e}")
                            continue
                
                # Add the layer to the project and group
                if diff.get('qgis_layer'):
                    try:
                        project.addMapLayer(diff['qgis_layer'], False)
                        finished_diff_group.addLayer(diff['qgis_layer'])
                        diff_count += 1
                        print(f"   ✅ Added difference: {diff['qgis_layer'].name()}")
                    except Exception as e:
                        print(f"   ⚠️ Failed to add difference {diff['from_label']} → {diff['to_label']}: {e}")
        
        # Save the project
        if not project.write():
            print("⚠️ Failed to save project changes")
        else:
            print("✅ Project saved successfully")
        
        print(f"\n📊 Layer Summary:")
        print(f"   🗺️ Sunmask layers added: {sunmask_count}")
        print(f"   📐 Vector layers added: {vector_count}")
        print(f"   🔀 Difference layers added: {diff_count}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error setting up QGIS project: {str(e)}")
        return False


def vectorize_sunmask_layer(grass_session, sunmask_file, output_dir, time_label):
    """
    Convert a sunmask raster layer to a vector layer using GRASS GIS r.to.vect.
    
    Args:
        grass_session: GRASS session info
        sunmask_file: Path to the sunmask GeoTIFF file
        output_dir: Directory to save the vector output
        time_label: Time label for naming (e.g., "0545")
    
    Returns:
        dict: Result dictionary with vector_file and grass_vector_layer keys, or None if failed
    """
    import subprocess
    import os
    
    try:
        print(f"🔄 Converting sunmask to vector: {os.path.basename(sunmask_file)}")
        
        # Check if vector file already exists
        vector_filename = f"sunmask_vector_{time_label}.gpkg"
        vector_output_file = os.path.join(output_dir, vector_filename)
        
        if os.path.exists(vector_output_file):
            file_size = os.path.getsize(vector_output_file) / (1024 * 1024)
            print(f"   ✅ Vector file already exists: {vector_filename} ({file_size:.2f} MB)")
            print(f"   ⏭️ Skipping vectorization - using existing file")
            
            return {
                'vector_file': vector_output_file,
                'grass_vector_layer': f"sunmask_vector_{time_label}@{grass_session['mapset']}",
                'size_mb': file_size
            }
        
        # Create unique layer names
        timestamp = int(datetime.datetime.now().timestamp())
        temp_raster = f"temp_sunmask_{timestamp}"
        temp_vector = f"sunmask_vector_{time_label}"
        
        # Step 1: Import the sunmask raster to GRASS
        import_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.in.gdal",
            f"input={sunmask_file}",
            f"output={temp_raster}",
            "--overwrite"
        ]
        
        result1 = subprocess.run(import_cmd, capture_output=True, text=True, timeout=60)
        if result1.returncode != 0:
            print(f"   ❌ Failed to import sunmask raster: {result1.stderr}")
            return None
        
        # Step 2: Convert raster to vector using r.to.vect
        # Convert only the sunlit areas (value = 1) to polygons
        vectorize_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "r.to.vect",
            f"input={temp_raster}",
            f"output={temp_vector}",
            "type=area",
            "column=sunlit",
            "--overwrite"
        ]
        
        result2 = subprocess.run(vectorize_cmd, capture_output=True, text=True, timeout=120)
        if result2.returncode != 0:
            print(f"   ❌ Failed to vectorize sunmask: {result2.stderr}")
            return None
        
        # Step 3: Export vector to GeoPackage
        vector_filename = f"sunmask_vector_{time_label}.gpkg"
        vector_output_file = os.path.join(output_dir, vector_filename)
        
        export_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "v.out.ogr",
            f"input={temp_vector}",
            f"output={vector_output_file}",
            "format=GPKG",
            "--overwrite"
        ]
        
        result3 = subprocess.run(export_cmd, capture_output=True, text=True, timeout=60)
        if result3.returncode != 0:
            print(f"   ❌ Failed to export vector: {result3.stderr}")
            return None
        
        # Step 4: Clean up temporary raster layer
        cleanup_cmd = [
            r"C:\PROGRA~1\QGIS34~1.6\bin\grass84.bat",
            os.path.join(grass_session['gisdb'], grass_session['location'], grass_session['mapset']),
            "--exec", "g.remove",
            f"type=raster",
            f"name={temp_raster}",
            "-f"
        ]
        
        subprocess.run(cleanup_cmd, capture_output=True, text=True, timeout=30)
        
        # Verify output file
        if os.path.exists(vector_output_file):
            file_size = os.path.getsize(vector_output_file) / (1024 * 1024)
            print(f"   ✅ Vector created: {vector_filename} ({file_size:.2f} MB)")
            
            return {
                'vector_file': vector_output_file,
                'grass_vector_layer': f"{temp_vector}@{grass_session['mapset']}",
                'size_mb': file_size
            }
        else:
            print(f"   ❌ Vector output file not found: {vector_output_file}")
            return None
        
    except Exception as e:
        print(f"   ❌ Error in vectorization: {str(e)}")
        return None

def process_single_dem():
    """
    Process a single DEM file through the complete sunmask workflow with multiple time stamps.
    First checks for existing sunmask files, imports them if available, otherwise creates new ones.
    """
    
    print("🌄 Single DEM Sunmask Processing - 16 Time Versions")
    print("=" * 50)
    
    # Configuration
    dem_filename = "6503_2_10m_z32.tif"
    dem_directory = r"C:\Users\KennethOpheimshaug\Downloads\DTM10 UTM32"
    dem_file_path = os.path.join(dem_directory, dem_filename)
    
    # Define the time versions with expected file patterns (5-minute intervals)
    time_versions = [
        {"time": "05:00:00", "label": "Pre-Dawn", "expected_pattern": "0500"},
        {"time": "05:05:00", "label": "Pre-Dawn + 5 min", "expected_pattern": "0505"},
        {"time": "05:10:00", "label": "Pre-Dawn + 10 min", "expected_pattern": "0510"},
        {"time": "05:15:00", "label": "Pre-Dawn + 15 min", "expected_pattern": "0515"},
        {"time": "05:20:00", "label": "Pre-Dawn + 20 min", "expected_pattern": "0520"},
        {"time": "05:25:00", "label": "Pre-Dawn + 25 min", "expected_pattern": "0525"},
        {"time": "05:30:00", "label": "Pre-Dawn + 30 min", "expected_pattern": "0530"},
        {"time": "05:35:00", "label": "Pre-Dawn + 35 min", "expected_pattern": "0535"},
        {"time": "05:40:00", "label": "Pre-Dawn + 40 min", "expected_pattern": "0540"},
        {"time": "05:45:00", "label": "Early Dawn", "expected_pattern": "0545"},
        {"time": "05:50:00", "label": "Dawn + 5 min", "expected_pattern": "0550"},
        {"time": "05:55:00", "label": "Dawn + 10 min", "expected_pattern": "0555"},
        {"time": "06:00:00", "label": "Dawn + 15 min", "expected_pattern": "0600"},
        {"time": "06:05:00", "label": "Dawn + 20 min", "expected_pattern": "0605"},
        {"time": "06:10:00", "label": "Morning + 25 min", "expected_pattern": "0610"},
        {"time": "06:15:00", "label": "Morning + 30 min", "expected_pattern": "0615"}
    ]
    
    print(f"🎯 Target DEM: {dem_filename}")
    print(f"📁 Source directory: {dem_directory}")
    print(f"⏰ Processing {len(time_versions)} different sun positions:")
    for i, version in enumerate(time_versions, 1):
        print(f"   {i:2d}. {version['label']}: {version['time']}")
    
    # Verify DEM file exists
    if not os.path.exists(dem_file_path):
        print(f"❌ DEM file not found: {dem_file_path}")
        print(f"📁 Please ensure the file exists in: {dem_directory}")
        return False
    
    print(f"✅ DEM file found: {dem_file_path}")
    
    # Get file info
    file_size_mb = os.path.getsize(dem_file_path) / (1024 * 1024)
    print(f"📊 File size: {file_size_mb:.2f} MB")
    
    # Create custom output directory for sun propagation analysis
    base_output_dir = r"C:\Users\KennethOpheimshaug\Dev\geosint\Qgis\sunmaskRes"
    sun_propagation_dir = os.path.join(base_output_dir, "sun_propagation")
    
    # Ensure the sun_propagation directory exists
    os.makedirs(sun_propagation_dir, exist_ok=True)
    print(f"📁 Output directory: {sun_propagation_dir}")
    
    # Check for existing sunmask files
    print(f"\n🔍 Checking for existing sunmask files...")
    existing_files = {}
    if os.path.exists(sun_propagation_dir):
        for version in time_versions:
            pattern = version['expected_pattern']
            # Look for files with exact HHMM.tif format
            expected_filename = f"{pattern}.tif"
            file_path = os.path.join(sun_propagation_dir, expected_filename)
            if os.path.exists(file_path):
                existing_files[version['time']] = {
                    'file_path': file_path,
                    'filename': expected_filename,
                    'version': version
                }
                print(f"✅ Found existing: {version['label']} - {expected_filename}")
            else:
                print(f"❌ Missing: {version['label']} (expected: {expected_filename})")
    
    missing_count = len(time_versions) - len(existing_files)
    if missing_count > 0:
        print(f"📊 Found {len(existing_files)}/{len(time_versions)} existing files, need to generate {missing_count}")
    else:
        print(f"✅ All {len(time_versions)} sunmask files found!")
    
    grass_session = None
    successful_outputs = []
    
    try:
        # Step 1: Set up GRASS GIS environment (once for all versions)
        print(f"\n🔧 Step 1: Setting up GRASS GIS environment...")
        
        # Use a unique location name for this test
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        location_name = f"sunmask_test_{timestamp}"
        
        grass_session = grass_setUp(dem_file_path, location_name)
        
        if not grass_session:
            print(f"❌ Failed to set up GRASS environment")
            return False
        
        print(f"✅ GRASS environment ready")
        print(f"   📂 Location: {grass_session['location_path']}")
        print(f"   📁 Mapset: {grass_session['mapset']}")
        
        # Step 2: Import DEM to GRASS (once for all versions) - only if we need to generate sunmasks
        grass_dem_layer = None
        if missing_count > 0:
            print(f"\n📥 Step 2: Importing DEM to GRASS...")
            grass_dem_layer = import_dem_to_grass(dem_file_path, grass_session)
            
            if not grass_dem_layer:
                print(f"❌ Failed to import DEM to GRASS")
                cleanup_on_error(grass_session, "DEM import failed")
                return False
            
            print(f"✅ DEM imported successfully: {grass_dem_layer}")
        else:
            print(f"\n⏭️ Step 2: Skipping DEM import (all sunmasks already exist)")
        
        print(f"\n☀️ Step 3: Processing sunmask for each time version...")
        print(f"   📅 Date: 2024-05-07 (timezone +2)")
        print(f"   🎯 Resolution: 100m")
        
        for i, version in enumerate(time_versions, 1):
            print(f"\n   🕐 Processing version {i:2d}/16: {version['label']} - {version['time']}")
            
            if version['time'] in existing_files:
                # Import existing file
                existing_info = existing_files[version['time']]
                print(f"   📁 Using existing file: {existing_info['filename']}")
                
                # Create GRASS layer name for import (simple format)
                time_suffix = version['time'].replace(':', '')
                grass_layer_name = f"sunmask_{time_suffix}"
                
                imported_layer = import_existing_sunmask(grass_session, existing_info['file_path'], grass_layer_name)
                
                if imported_layer:
                    file_size = os.path.getsize(existing_info['file_path']) / (1024 * 1024)
                    print(f"✅ {version['label']} imported successfully!")
                    print(f"   🗺️ GRASS layer: {imported_layer}")
                    print(f"   📄 Output file: {existing_info['file_path']}")
                    print(f"   📊 Output size: {file_size:.2f} MB")
                    
                    # Create QGIS raster layer with proper symbology
                    qgis_layer = create_qgis_raster_layer(existing_info['file_path'], f"Sunmask {version['label']}")
                    
                    # Vectorize the sunmask
                    time_label = version['expected_pattern']  # e.g., "0545"
                    vector_result = vectorize_sunmask_layer(grass_session, existing_info['file_path'], sun_propagation_dir, time_label)
                    
                    vector_qgis_layer = None
                    if vector_result:
                        print(f"   ✅ Vectorization completed: {os.path.basename(vector_result['vector_file'])}")
                        # Create QGIS vector layer
                        vector_qgis_layer = create_qgis_vector_layer(vector_result['vector_file'], f"Sunmask Vector {version['label']}")
                    else:
                        print(f"   ⚠️ Vectorization failed for {version['label']}")
                    
                    successful_outputs.append({
                        'version': version,
                        'file': existing_info['file_path'],
                        'grass_layer': imported_layer,
                        'qgis_layer': qgis_layer,
                        'vector_result': vector_result,
                        'vector_qgis_layer': vector_qgis_layer,
                        'size_mb': file_size
                    })
                else:
                    print(f"❌ Failed to import existing file for {version['label']}")
                    continue
            else:
                # Generate new sunmask
                print(f"   🔧 Generating new sunmask...")
                
                if not grass_dem_layer:
                    print(f"❌ Cannot generate sunmask without DEM layer")
                    continue
                
                # Create file info for progress display
                file_info = {'current': i, 'total': len(time_versions)}
                
                # Create a custom sunmask function call with the specific time
                sunmask_result = process_sunmask_with_time(
                    grass_session, 
                    grass_dem_layer, 
                    version['time'],
                    version['label'],
                    file_info,
                    sun_propagation_dir
                )
                
                if not sunmask_result:
                    print(f"❌ Sunmask calculation failed for {version['label']}")
                    continue
                
                print(f"✅ {version['label']} completed successfully!")
                print(f"   🗺️ GRASS layer: {sunmask_result['grass_layer']}")
                print(f"   📄 Output file: {sunmask_result['output_file']}")
                
                # Verify output file
                if os.path.exists(sunmask_result['output_file']):
                    output_size_mb = os.path.getsize(sunmask_result['output_file']) / (1024 * 1024)
                    print(f"   📊 Output size: {output_size_mb:.2f} MB")
                    
                    # Create QGIS raster layer with proper symbology
                    qgis_layer = create_qgis_raster_layer(sunmask_result['output_file'], f"Sunmask {version['label']}")
                    
                    # Vectorize the sunmask
                    time_label = version['expected_pattern']  # e.g., "0545"
                    vector_result = vectorize_sunmask_layer(grass_session, sunmask_result['output_file'], sun_propagation_dir, time_label)
                    
                    vector_qgis_layer = None
                    if vector_result:
                        print(f"   ✅ Vectorization completed: {os.path.basename(vector_result['vector_file'])}")
                        # Create QGIS vector layer
                        vector_qgis_layer = create_qgis_vector_layer(vector_result['vector_file'], f"Sunmask Vector {version['label']}")
                    else:
                        print(f"   ⚠️ Vectorization failed for {version['label']}")
                    
                    successful_outputs.append({
                        'version': version,
                        'file': sunmask_result['output_file'],
                        'grass_layer': sunmask_result['grass_layer'],
                        'qgis_layer': qgis_layer,
                        'vector_result': vector_result,
                        'vector_qgis_layer': vector_qgis_layer,
                        'size_mb': output_size_mb
                    })
                else:
                    print(f"❌ Output file not found for {version['label']}")
                    continue
        
        # Step 4: Calculate vector differences between consecutive sunmask layers
        if len(successful_outputs) >= 2:
            print(f"\n🔀 Step 4: Computing vector differences between consecutive sunmask layers...")
            print(f"   📊 Calculating differences to show newly sunlit areas")
            print(f"   🎯 Processing {len(successful_outputs)-1} consecutive transitions")
            
            difference_results = []
            
            # Process each transition between consecutive time versions
            for i in range(len(successful_outputs) - 1):
                current_output = successful_outputs[i]
                next_output = successful_outputs[i + 1]
                
                # Check if both outputs have vector results
                if (current_output.get('vector_result') and 
                    next_output.get('vector_result')):
                    
                    current_label = current_output['version']['expected_pattern']  # e.g., "0500"
                    next_label = next_output['version']['expected_pattern']  # e.g., "0505"
                    
                    print(f"\n   🔍 Computing difference: {current_label} → {next_label}")
                    print(f"      From: {os.path.basename(current_output['vector_result']['vector_file'])}")
                    print(f"      To: {os.path.basename(next_output['vector_result']['vector_file'])}")
                    
                    # Calculate the vector difference
                    diff_result = calc_diff(
                        grass_session,
                        current_output['vector_result']['vector_file'],
                        next_output['vector_result']['vector_file'],
                        current_label,
                        next_label,
                        sun_propagation_dir
                    )
                    
                    if diff_result:
                        # Create QGIS vector layer for the difference
                        diff_layer_name = f"Sunlight Difference {current_label} → {next_label}"
                        diff_qgis_layer = create_qgis_vector_layer(diff_result['diff_file'], diff_layer_name)
                        
                        if diff_qgis_layer:
                            print(f"      ✅ QGIS difference layer created: {diff_layer_name}")
                        
                        difference_results.append({
                            'from_time': current_output['version']['time'],
                            'to_time': next_output['version']['time'],
                            'from_label': current_label,
                            'to_label': next_label,
                            'diff_result': diff_result,
                            'qgis_layer': diff_qgis_layer
                        })
                    else:
                        print(f"      ❌ Difference calculation failed for {current_label} → {next_label}")
                else:
                    current_label = current_output['version']['expected_pattern']
                    next_label = next_output['version']['expected_pattern']
                    print(f"   ⚠️ Skipping difference {current_label} → {next_label}: Missing vector data")
            
            if difference_results:
                print(f"\n   ✅ Vector difference calculation completed!")
                print(f"   🔀 Generated {len(difference_results)} difference layers:")
                for diff in difference_results:
                    filename = os.path.basename(diff['diff_result']['diff_file'])
                    print(f"      • {diff['from_label']} → {diff['to_label']}: {filename} ({diff['diff_result']['size_mb']:.2f} MB)")
        
        # Step 5: Add all layers to QGIS project
        print(f"\n🗺️ Step 5: Adding layers to QGIS project...")
        qgis_success = setup_qgis_project_layers(successful_outputs, difference_results if 'difference_results' in locals() else None)
        if qgis_success:
            print(f"✅ All layers successfully added to Geosint project")
        else:
            print(f"⚠️ Some issues occurred while adding layers to project")
        
        # Step 6: Success summary
        print(f"\n🎉 Processing completed successfully!")
        print(f"   📤 Input: {dem_filename}")
        print(f"   ✅ Generated {len(successful_outputs)} sunmask versions:")
        
        vector_count = 0
        for output in successful_outputs:
            filename = os.path.basename(output['file'])
            vector_info = ""
            if output.get('vector_result'):
                vector_filename = os.path.basename(output['vector_result']['vector_file'])
                vector_size = output['vector_result']['size_mb']
                vector_info = f" + Vector: {vector_filename} ({vector_size:.2f} MB)"
                vector_count += 1
            print(f"      • {output['version']['label']}: {filename} ({output['size_mb']:.2f} MB){vector_info}")
        
        print(f"   📁 Output directory: {sun_propagation_dir}")
        
        if vector_count > 0:
            print(f"   🔄 Vectorized {vector_count}/{len(successful_outputs)} sunmask layers to GeoPackage format")
            
            # Count difference calculations
            if 'difference_results' in locals() and difference_results:
                print(f"   🔀 Generated {len(difference_results)} vector difference layers showing newly sunlit areas")
        
        if qgis_success:
            print(f"   🗺️ All layers added to Geosint QGIS project")
        
        # Note: cleanup_grass_location is called automatically in the sunmask function
        # after successful export, so no manual cleanup needed here
        
        return len(successful_outputs) > 0
        
    except KeyboardInterrupt:
        print(f"\n❌ Processing interrupted by user")
        if grass_session:
            cleanup_on_error(grass_session, "User interrupted processing")
        return False
        
    except Exception as e:
        print(f"\n❌ Unexpected error during processing: {str(e)}")
        print(f"📋 Full error details:")
        traceback.print_exc()
        if grass_session:
            cleanup_on_error(grass_session, f"Unexpected error: {str(e)}")
        return False
        
    except KeyboardInterrupt:
        print(f"\n❌ Processing interrupted by user")
        if grass_session:
            cleanup_on_error(grass_session, "User interrupted processing")
        return False
        
    except Exception as e:
        print(f"\n❌ Unexpected error during processing: {str(e)}")
        print(f"📋 Full error details:")
        traceback.print_exc()
        if grass_session:
            cleanup_on_error(grass_session, f"Unexpected error: {str(e)}")
        return False

def main():
    """
    Main entry point for the single DEM processing script.
    """
    print(f"🚀 Starting single DEM sunmask processing...")
    print(f"⏰ Start time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    start_time = datetime.datetime.now()
    
    success = process_single_dem()
    
    end_time = datetime.datetime.now()
    duration = end_time - start_time
    
    print(f"\n📊 Processing Summary")
    print(f"=" * 50)
    print(f"⏰ Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"⏰ End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"⏱️ Total duration: {duration}")
    
    if success:
        print(f"✅ Status: SUCCESS")
        print(f"\n💡 Next steps:")
        print(f"   - Check output files in: C:\\Users\\KennethOpheimshaug\\Dev\\geosint\\Qgis\\sunmaskRes\\sun_propagation")
        print(f"   - Load the generated sunmask into QGIS for visualization")
    else:
        print(f"❌ Status: FAILED")
        print(f"\n💡 Troubleshooting:")
        print(f"   - Check that the DEM file exists and is accessible")
        print(f"   - Ensure GRASS GIS is properly installed")
        print(f"   - Check system resources (disk space, memory)")

if __name__ == "__main__":
    main()
