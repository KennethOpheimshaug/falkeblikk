import os


def _find_child_group(parent_group, group_name):
    for child in parent_group.children():
        child_name = child.name() if hasattr(child, "name") else None
        if child_name == group_name:
            return child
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

        if isinstance(group_name, (list, tuple)):
            group_segments = [str(segment).strip() for segment in group_name if str(segment).strip()]
        else:
            group_segments = [segment.strip() for segment in str(group_name).split("/") if segment.strip()]

        if not group_segments:
            print("❌ Layer group path is empty")
            return None

        # Preserve existing behavior for single top-level groups.
        if len(group_segments) == 1:
            resolved_group_name = group_segments[0]
            existing_group = root.findGroup(resolved_group_name)
            if existing_group is not None:
                print(f"✅ Found existing group: {resolved_group_name}")
                return existing_group

            new_group = root.addGroup(resolved_group_name)
            print(f"✅ Created new group: {resolved_group_name}")
            return new_group

        current_group = root
        created_any = False
        for group_segment in group_segments:
            child_group = _find_child_group(current_group, group_segment)
            if child_group is None:
                child_group = current_group.addGroup(group_segment)
                created_any = True
            current_group = child_group

        group_path = "/".join(group_segments)
        if created_any:
            print(f"✅ Created group path: {group_path}")
        else:
            print(f"✅ Found existing group path: {group_path}")

        return current_group
        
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

def log_processing_algorithms():
    """
    Log out all available methods from the QGIS processing toolbox.
    
    This function retrieves and prints all available processing algorithms
    from the QGIS processing registry along with their display names.
    """
    try:
        from qgis.core import QgsApplication
        print("🔍 Available QGIS Processing Algorithms:")
        print("=" * 60)

        app_instance = QgsApplication.instance()
        if not app_instance:
            print("❌ QgsApplication instance not found (run after init)")
            return

        registry = QgsApplication.processingRegistry()
        if not registry:
            print("❌ Processing registry not available")
            return

        providers = registry.providers()
        if not providers:
            print("⚠️ No providers registered. Attempting native provider registration...")
            try:
                from qgis.analysis import QgsNativeAlgorithms
                registry.addProvider(QgsNativeAlgorithms())
                providers = registry.providers()
                print("✅ Native provider added")
            except Exception as prov_err:
                print(f"❌ Failed to add native provider: {prov_err}")

        print(f"📊 Providers: {[p.id() for p in providers]}")

        algs = list(registry.algorithms())
        if not algs:
            print("⚠️ No algorithms exposed by current providers")
            print("   Hints: Ensure QGIS 'Processing' plugin is installed/enabled or run inside full QGIS Python env (python-qgis*.bat)")
        else:
            for alg in algs:
                try:
                    pid = alg.provider().id() if alg.provider() else 'unknown'
                    print(f"{alg.id()} -> {alg.displayName()} [{pid}]")
                except Exception:
                    pass
        print("=" * 60)
        print(f"📊 Total algorithms found: {len(algs)}")
    except Exception as e:
        print(f"❌ Unable to list processing algorithms: {e}")


def extract_first_coordinates(gpkg_path, limit=50, layer_name=None, output_file=None):
    """Extract the first N feature coordinates from a GeoPackage.

    Designed for the Norwegian cabins GeoPackage (points). Returns list of (x, y)
    coordinates (map units). Optionally writes them to a CSV-like text file.

    Parameters:
        gpkg_path (str): Absolute or relative path to the .gpkg file.
        limit (int): Max number of features to extract (default 50).
        layer_name (str|None): Specific layer inside the GeoPackage. If None, the
            first sublayer is used.
        output_file (str|None): If provided, writes "x,y" per line.

    Returns:
        list[tuple[float, float]]: Collected coordinates (may be < limit if file shorter).

    Notes:
        * Uses PyQGIS (OGR provider). Make sure QGIS app is initialized (call
          initialize_qgis_application() earlier in your script) OR run inside
          a QGIS Python console.
        * Handles Point / MultiPoint geometries. For other geometry types it
          will use centroid.
    """
    try:
        if not os.path.exists(gpkg_path):
            print(f"❌ GeoPackage not found: {gpkg_path}")
            return []

        from qgis.core import (
            QgsVectorLayer,
            QgsProviderRegistry,
            QgsWkbTypes,
        )

        # Resolve layer name if not provided by inspecting sublayers
        if layer_name is None:
            prov_md = QgsProviderRegistry.instance().providerMetadata('ogr')
            try:
                sublayers = prov_md.sublayers(gpkg_path)
            except Exception as e:
                print(f"⚠️ Could not list sublayers: {e}")
                sublayers = []
            if not sublayers:
                print("⚠️ No sublayers found, trying to load as single layer")
            else:
                # Sublayer entries look like: '0:layer_name:geometry:featurecount'
                first = sublayers[0]
                parts = first.split(':')
                if len(parts) >= 2:
                    layer_name = parts[1]
                    print(f"🔍 Auto-detected layer: {layer_name}")

        # Build URI
        uri = gpkg_path.replace('\\', '/')
        if layer_name:
            uri = f"{uri}|layername={layer_name}"

        vlayer = QgsVectorLayer(uri, layer_name or 'cabins_layer', 'ogr')
        if not vlayer.isValid():
            print(f"❌ Failed to load vector layer (uri={uri})")
            return []

        coords = []
        for feat in vlayer.getFeatures():
            if len(coords) >= limit:
                break
            geom = feat.geometry()
            if not geom or geom.isEmpty():
                continue
            gtype = geom.type()
            if gtype == QgsWkbTypes.PointGeometry:
                # Could be single or multi
                if geom.isMultipart():
                    pts = geom.asMultiPoint()
                    for pt in pts:
                        coords.append((pt.x(), pt.y()))
                        if len(coords) >= limit:
                            break
                else:
                    pt = geom.asPoint()
                    coords.append((pt.x(), pt.y()))
            else:
                # Fallback: centroid of geometry
                c = geom.centroid().asPoint()
                coords.append((c.x(), c.y()))

        if output_file:
            try:
                out_path = os.path.abspath(output_file)
                with open(out_path, 'w', encoding='utf-8') as f:
                    for x, y in coords[:limit]:
                        f.write(f"{x},{y}\n")
                print(f"💾 Wrote {len(coords)} coordinates to {out_path}")
            except Exception as e:
                print(f"⚠️ Failed to write output file: {e}")

        print(f"✅ Extracted {len(coords)} coordinate(s)")
        return coords

    except Exception as e:
        print(f"❌ Error extracting coordinates: {e}")
        return []

# ---------------------------------------------------------------------------
# New: extract ALL coordinates (streaming) from the cabins GeoPackage
# ---------------------------------------------------------------------------
def extract_all_coordinates(
    gpkg_path,
    layer_name=None,
    output_file=None,
    as_wgs84=False,
    transform_crs='EPSG:4326',
    batch_size=5000,
    progress_interval=10000,
):
    """Extract all feature coordinates from a (point) GeoPackage layer.

    Streams through features to avoid large memory usage.

    Parameters:
        gpkg_path (str): Path to GeoPackage (.gpkg)
        layer_name (str|None): Specific layer; if None auto-detect first.
        output_file (str|None): If provided, writes CSV rows. Columns:
            x,y  (original layer CRS) OR lon,lat if as_wgs84=True
        as_wgs84 (bool): If True, coordinates transformed to EPSG:4326 and
            header becomes lon,lat
        transform_crs (str): Target CRS when as_wgs84 True (default EPSG:4326)
        batch_size (int): Number of coordinates to keep in memory before
            flushing to disk when writing file.
        progress_interval (int): Print progress every N features.

    Returns:
        dict: {
            'count': <int>,
            'output_file': <path or None>,
            'layer_crs': <authid str>,
            'transformed': <bool>
        }

    Notes:
        * Handles Point/MultiPoint. Non-point geometries -> centroid.
        * If output_file not set, will still iterate but ONLY returns count
          (keeping all coords in memory is avoided to protect RAM).
    """
    try:
        if not os.path.exists(gpkg_path):
            print(f"❌ GeoPackage not found: {gpkg_path}")
            return {'count': 0, 'output_file': None, 'layer_crs': None, 'transformed': as_wgs84}

        from qgis.core import (
            QgsVectorLayer,
            QgsProviderRegistry,
            QgsWkbTypes,
            QgsCoordinateReferenceSystem,
            QgsCoordinateTransform,
            QgsProject,
        )

        # Resolve layer name if needed
        if layer_name is None:
            prov_md = QgsProviderRegistry.instance().providerMetadata('ogr')
            try:
                sublayers = prov_md.sublayers(gpkg_path)
            except Exception as e:
                print(f"⚠️ Could not list sublayers: {e}")
                sublayers = []
            if sublayers:
                first = sublayers[0].split(':')
                if len(first) >= 2:
                    layer_name = first[1]
                    print(f"🔍 Auto-detected layer: {layer_name}")

        uri = gpkg_path.replace('\\', '/')
        if layer_name:
            uri = f"{uri}|layername={layer_name}"
        vlayer = QgsVectorLayer(uri, layer_name or 'cabins_layer', 'ogr')
        if not vlayer.isValid():
            print(f"❌ Failed to load vector layer (uri={uri})")
            return {'count': 0, 'output_file': None, 'layer_crs': None, 'transformed': as_wgs84}

        layer_crs = vlayer.crs().authid()
        print(f"✅ Loaded layer: {vlayer.name()} (features: ~{vlayer.featureCount()}) CRS={layer_crs}")

        transformer = None
        if as_wgs84:
            target_crs = QgsCoordinateReferenceSystem(transform_crs)
            if not target_crs.isValid():
                print(f"⚠️ Target CRS invalid ({transform_crs}), skipping transform.")
                as_wgs84 = False
            else:
                # Need a QgsProject context for transforms
                proj = QgsProject.instance()
                if proj.crs().authid() != vlayer.crs().authid():
                    # Setting project CRS not strictly required for transform, but we keep project instance for context
                    pass
                transformer = QgsCoordinateTransform(vlayer.crs(), target_crs, proj)
                print(f"🌐 Will transform coordinates to {transform_crs}")

        # Prepare output file
        out_path = None
        f = None
        if output_file:
            out_path = os.path.abspath(output_file)
            header = 'lon,lat' if as_wgs84 else 'x,y'
            f = open(out_path, 'w', encoding='utf-8')
            f.write(header + '\n')
            print(f"💾 Writing coordinates to: {out_path}")

        buffer_rows = []
        count = 0
        flushes = 0

        def flush():
            nonlocal buffer_rows, flushes
            if f and buffer_rows:
                f.write('\n'.join(buffer_rows) + '\n')
                buffer_rows = []
                flushes += 1

        for feat in vlayer.getFeatures():
            geom = feat.geometry()
            if not geom or geom.isEmpty():
                continue
            gtype = geom.type()
            points = []
            if gtype == QgsWkbTypes.PointGeometry:
                if geom.isMultipart():
                    points = geom.asMultiPoint()
                else:
                    points = [geom.asPoint()]
            else:
                # Centroid fallback
                points = [geom.centroid().asPoint()]
            for pt in points:
                x, y = pt.x(), pt.y()
                if transformer:
                    try:
                        # Use QgsPointXY for transform
                        from qgis.core import QgsPointXY
                        xy = transformer.transform(QgsPointXY(x, y))
                        x, y = xy.x(), xy.y()
                    except Exception as te:
                        # Skip if transform fails
                        continue
                count += 1
                if f:
                    buffer_rows.append(f"{x},{y}")
                    if len(buffer_rows) >= batch_size:
                        flush()
                if progress_interval and count % progress_interval == 0:
                    print(f"   ... {count} coords processed")

        # Final flush
        flush()
        if f:
            f.close()
            size_mb = os.path.getsize(out_path)/(1024*1024)
            print(f"✅ Finished. Total coords: {count} | File size: {size_mb:.2f} MB | Flushes: {flushes}")
        else:
            print(f"✅ Finished. Total coords (not written to file): {count}")

        return {
            'count': count,
            'output_file': out_path,
            'layer_crs': layer_crs,
            'transformed': as_wgs84,
        }
    except Exception as e:
        print(f"❌ Error extracting all coordinates: {e}")
        return {'count': 0, 'output_file': None, 'layer_crs': None, 'transformed': as_wgs84}

# Quick manual usage example (uncomment to run):
# if __name__ == "__main__":
#     qgs = initialize_qgis_application()
#     gpkg = r"C:/Users/KennethOpheimshaug/Documents/alle_fritidsboliger__matrikkelen.gpkg"
#     coords = extract_first_coordinates(gpkg, limit=50, output_file="first_50_cabins.csv")
#     print(coords)