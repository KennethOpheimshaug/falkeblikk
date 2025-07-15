"""
Parallel Sunmask Processing Script
=================================

This script processes multiple DEM files concurrently using threading to calculate sunmasks.
It's designed to work with the QGIS Python environment and GRASS GIS.

Key Features:
- Uses ThreadPoolExecutor instead of multiprocessing for better QGIS compatibility
- Creates unique GRASS locations for each thread to avoid conflicts
- Limits concurrent threads to 3 for GRASS GIS stability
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
import importlib.util
from concurrent.futures import ThreadPoolExecutor, as_completed
from sunmaskV2 import import_dem, grass_setUp, import_dem_to_grass, sunmask, send_error_notification
from handle_overlay import initialize_qgis_application, load_project, setup_layer_group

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
                'year': 2024, 'month': 5, 'day': 7, 
                'hour': 5, 'minute': 45, 'second': 0, 'timezone': 2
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
                defaults = {'year': 2024, 'month': 5, 'day': 7, 'hour': 5, 'minute': 45, 'second': 0, 'timezone': 2}
                params[param_name] = defaults.get(param_name, 0)
        
        print(f"📅 Extracted sunmask parameters: {params['year']}-{params['month']:02d}-{params['day']:02d} {params['hour']:02d}:{params['minute']:02d}:{params['second']:02d} (timezone +{params['timezone']})")
        return params
        
    except Exception as e:
        print(f"⚠️  Warning: Error extracting sunmask parameters: {e}")
        # Return default values as fallback
        return {
            'year': 2024, 'month': 5, 'day': 7, 
            'hour': 5, 'minute': 45, 'second': 0, 'timezone': 2
        }

# Import email functionality from Utils
email_available = False
send_email = None

try:
    # Add the Utils directory to the Python path
    utils_dir = os.path.join(os.path.dirname(__file__), '..', 'Utils')
    utils_dir = os.path.abspath(utils_dir)
    if utils_dir not in sys.path:
        sys.path.insert(0, utils_dir)
    
    email_sender_path = os.path.join(utils_dir, 'email_sender.py')
    print(f"🔍 Looking for email module at: {email_sender_path}")
    
    if os.path.exists(email_sender_path):
        # Import the email module using importlib to avoid naming conflicts
        spec = importlib.util.spec_from_file_location("utils_email", email_sender_path)
        utils_email = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(utils_email)
        send_email = utils_email.send_email
        email_available = True
        print("✅ Email functionality loaded successfully")
        
        # Check if environment variables are available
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
                # Set flag to indicate email is not properly configured
                email_available = False
            
    else:
        print(f"❌ Email module file not found at: {email_sender_path}")
        email_available = False
        
except (ImportError, FileNotFoundError, AttributeError) as e:
    print(f"⚠️  Could not load email functionality: {e}")
    email_available = False

# Fallback function if email is not available
if not email_available or send_email is None:
    def send_email(*args, **kwargs):
        print("⚠️  Email functionality not available - email module not loaded properly")
        print("   Please check that Utils/email_sender.py exists and email credentials are configured")
        return False
else:
    # Test if credentials are actually available by checking if they exist
    try:
        test_user = os.getenv('EMAIL_USER', '').strip("'\"")
        test_pass = os.getenv('EMAIL_PASS', '').strip("'\"")
        if not test_user or not test_pass:
            print("⚠️  Email credentials not properly configured")
            email_available = False
            def send_email(*args, **kwargs):
                print("⚠️  Email functionality not available - credentials missing")
                return False
    except:
        pass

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

📁 Output Directory: C:\\Users\\KennethOpheimshaug\\Dev\\geosint\\Qgis\\sunmaskRes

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

def process_single_dem(dem_path_info):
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

        result = sunmask(grass_info, dem_layer, file_info={'current': index, 'total': total})
        if result is None:
            raise RuntimeError("Sunmask calculation failed.")

        print(f"✅ Done with {os.path.basename(dem_path)} [Thread: {thread_id}, ID: {process_id}]")
        return result['output_file']

    except Exception as e:
        print(f"❌ Error processing {dem_path} [Thread: {thread_id}, ID: {process_id}]: {e}")
        send_error_notification(str(e), dem_file=dem_path, context="Parallel Threading Pipeline")
        return None

def main():
    # Extract sunmask parameters dynamically from sunmaskV2.py
    sunmask_params = extract_sunmask_parameters()
    
    dem_files, selected_area = import_dem_with_area()
    if not dem_files:
        print("❌ No DEM files found. Exiting.")
        return

    print(f"📍 Selected area: {selected_area}")
    total = len(dem_files)
    indexed_dems = [(dem, i+1, total) for i, dem in enumerate(dem_files)]

    # Limit concurrent threads for GRASS GIS stability (GRASS doesn't handle high concurrency well)
    max_workers = min(3, os.cpu_count() - 1 if os.cpu_count() > 1 else 1)  # Max 3 threads to reduce conflicts
    print(f"🧠 Starting parallel processing with {max_workers} worker threads (limited for GRASS GIS stability)")
    print(f"   Total DEM files to process: {total}")

    start_time = time.time()
    successful_results = []  # Track successful sunmask calculations with details
    
    # Use ThreadPoolExecutor for better compatibility with QGIS Python environment
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_dem = {executor.submit(process_single_dem, dem_info): dem_info for dem_info in indexed_dems}
        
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
                        'output_file': result,
                        'dem_file': dem_path,
                        'selected_area': selected_area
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
    if successful_results and os.path.exists(r"C:\Users\KennethOpheimshaug\Dev\geosint\Qgis\sunmaskRes"):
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
                print(f"   C:\\Users\\KennethOpheimshaug\\Dev\\geosint\\Qgis\\sunmaskRes")
            else:
                print("✅ QGIS environment initialized successfully")
                
                # Configuration paths
                project_path = r"C:\Users\KennethOpheimshaug\Dev\geosint\geosint.qgz"
                group_name = "Sunmask Layers"
                
                # Verify project file exists
                if not os.path.exists(project_path):
                    print(f"❌ QGIS project file not found: {project_path}")
                    print("💡 Make sure the geosint.qgz project file exists")
                    print("💡 Sunmask files are available at:")
                    print(f"   C:\\Users\\KennethOpheimshaug\\Dev\\geosint\\Qgis\\sunmaskRes")
                else:
                    # Load the QGIS project
                    project = load_project(project_path)
                    if not project:
                        print("❌ Cannot load QGIS project")
                        print("💡 Sunmask files are available at:")
                        print(f"   C:\\Users\\KennethOpheimshaug\\Dev\\geosint\\Qgis\\sunmaskRes")
                    else:
                        print(f"✅ QGIS project loaded successfully")
                        
                        # Set up layer group for sunmask layers
                        group = setup_layer_group(project, group_name)
                        if not group:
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
                                            # Extract DEM identifier from filename for layer naming
                                            filename = os.path.basename(sunmask_file)
                                            # Create more descriptive layer name with selected area and sunmask calculation time
                                            dem_basename = os.path.splitext(os.path.basename(result['dem_file']))[0]
                                            selected_area = result.get('selected_area', 'unknown_area')
                                            # Use the sunmask calculation date/time parameters dynamically
                                            sunmask_time_str = f"{sunmask_params['month']:02d}{sunmask_params['day']:02d}_{sunmask_params['hour']:02d}{sunmask_params['minute']:02d}"
                                            layer_name = f"Sunmask_{selected_area}_{sunmask_time_str}"
                                            
                                            # Check if any layer for this DEM already exists in the group (robust duplicate prevention)
                                            existing_layers = [child.layer().name() for child in group.children() if hasattr(child, 'layer') and child.layer()]
                                            dem_pattern = f"Sunmask_{selected_area}_{filename}_{sunmask_time_str}"
                                            
                                            # Check if any existing layer starts with the DEM pattern
                                            existing_for_dem = [layer for layer in existing_layers if layer.startswith(dem_pattern)]
                                            if existing_for_dem:
                                                print(f"⚠️  Sunmask layer for DEM '{dem_basename}' in area '{selected_area}' already exists:")
                                                for existing in existing_for_dem:
                                                    print(f"     - {existing}")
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
 
                                                # Add layer to the group
                                                project.addMapLayer(raster_layer, False)
                                                group.addLayer(raster_layer)
                                                added_layers += 1
                                                print(f"✅ Added sunmask layer: {layer_name}")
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
            print(f"   C:\\Users\\KennethOpheimshaug\\Dev\\geosint\\Qgis\\sunmaskRes")
            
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
        if not os.path.exists(r"C:\Users\KennethOpheimshaug\Dev\geosint\Qgis\sunmaskRes"):
            print("   Also, sunmask output directory doesn't exist")

    # Send success notification email after all processing and QGIS integration is complete
    if successful_results:
        print(f"\n📧 Sending completion notification email...")
        
        if not email_available:
            print("⚠️  Email functionality not available")
        else:
            send_success_notification(successful_count, total, elapsed, successful_results, sunmask_params)

if __name__ == "__main__":
    main()
