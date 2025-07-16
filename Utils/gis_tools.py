import os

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

def find_qgis_installation():
    """Find QGIS installation following PyQGIS best practices."""
    # Common QGIS installation paths on Windows - same as test.py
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
        print("   C:\\OSGeo4W\\bin\\python-qgis-ltr.bat {your_script.py}")
        return None

