# Adds the current radar image to QGIS as a raster layer and groups it with other layers under the "MET API" group.
#

from qgis.core import QgsApplication, QgsProject, QgsRasterLayer

QGIS_PREFIX_PATH = r"C:\Program Files\QGIS 3.40.4\apps\qgis-ltr"

# Set prefix path
QgsApplication.setPrefixPath(QGIS_PREFIX_PATH, True)

# Initialize QGIS application
qgs = QgsApplication([], False)
qgs.initQgis()

# Get project instance
project = QgsProject.instance()

# Specify the path to your QGIS project file
project_path = r"C:\Users\KennethOpheimshaug\Dev\geosint\geosint.qgz"

if project.read(project_path):
    print(f"Project loaded successfully: {project.title()}")

    # Get the root of the layer tree
    root = project.layerTreeRoot()

    # Check if the "MET API" group already exists, otherwise create it
    group_name = "MET API"
    met_api_group = root.findGroup(group_name)
    if not met_api_group:
        met_api_group = root.addGroup(group_name)
        print(f"Created new group: {group_name}")

    # Path to the raster file (update with actual path)
    # raster_path = r"C:/Users/KennethOpheimshaug/Dev/geosint/FrostAPI/log/extracted_colors_modified.tif"
    raster_path = r"C:/Users/KennethOpheimshaug/Dev/geosint/FrostAPI/log/radar/current/radar_current.tif"

    raster_layer = QgsRasterLayer(raster_path, "Radar current") # TODO: Add Day, Hour and Minute to the name

    if raster_layer.isValid():
        QgsProject.instance().addMapLayer(raster_layer, False)  # Add layer without showing in root
        met_api_group.addLayer(raster_layer)  # Move it into the "MET API" group
        # Set the transparency of the raster layer to 70%
        raster_layer.renderer().setOpacity(0.7)
        print(f"Added raster layer: {raster_layer.name()} to group '{group_name}'")
    else:
        print("Failed to load raster layer.")

    # Save the project
    project.write()

else:
    print("Failed to load project.")

# Exit QGIS
qgs.exitQgis()
