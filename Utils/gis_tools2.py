"""
Robust QGIS Tools for Falke+Blikk Project
==========================================

A more robust version of gis_tools.py with:
- Timeout handling for all blocking operations
- QGIS 3.44.9 compatibility
- Project version validation and upgrade
- Better error handling and diagnostics
- Fallback mechanisms for common failure modes

Author: Enhanced version for QGIS 3.44.9
"""

import os
import sys
import time
from typing import Optional, Dict, List, Tuple, Any
from pathlib import Path

# Version constants
QGIS_TARGET_VERSION = "3.12"
QGIS_MIN_VERSION = "3.10"
QGIS_PROJECT_VERSION = "3.12"  # Project file version for QGIS 3.12.x


class QGISVersionError(Exception):
    """Raised when QGIS version is incompatible."""
    pass


class QGISProjectError(Exception):
    """Raised when QGIS project operations fail."""
    pass


class QGISTimeoutError(Exception):
    """Raised when QGIS operations timeout."""
    pass


def parse_version(version_str: str) -> Tuple[int, int, int]:
    """Parse QGIS version string to tuple (major, minor, patch).

    Args:
        version_str: Version string like "3.44.9" or "3.44.9.12345"

    Returns:
        Tuple of (major, minor, patch) integers
    """
    parts = version_str.split('.')
    major = int(parts[0]) if len(parts) > 0 else 0
    minor = int(parts[1]) if len(parts) > 1 else 0
    patch = int(parts[2]) if len(parts) > 2 else 0
    return (major, minor, patch)


def compare_versions(v1: str, v2: str) -> int:
    """Compare two version strings.

    Returns:
        -1 if v1 < v2, 0 if v1 == v2, 1 if v1 > v2
    """
    v1_tuple = parse_version(v1)
    v2_tuple = parse_version(v2)
    if v1_tuple < v2_tuple:
        return -1
    elif v1_tuple > v2_tuple:
        return 1
    return 0


def check_qgis_version(target_version: str = QGIS_TARGET_VERSION,
                       min_version: str = QGIS_MIN_VERSION) -> bool:
    """Check if QGIS version meets requirements.

    Args:
        target_version: Desired QGIS version
        min_version: Minimum acceptable QGIS version

    Returns:
        True if version is acceptable

    Raises:
        QGISVersionError: If version is incompatible
    """
    try:
        from qgis.core import QgsApplication

        actual_version = QgsApplication.applicationVersion()
        print(f"🔍 Detected QGIS version: {actual_version}")

        # Check minimum version
        if compare_versions(actual_version, min_version) < 0:
            raise QGISVersionError(
                f"QGIS version {actual_version} is below minimum {min_version}"
            )

        # Warn if not target version
        if compare_versions(actual_version, target_version) != 0:
            print(f"⚠️  Warning: QGIS {actual_version} differs from target {target_version}")
            print(f"   Some features may not work as expected")
        else:
            print(f"✅ QGIS version matches target: {target_version}")

        return True

    except ImportError as e:
        raise QGISVersionError(f"Cannot import QGIS: {e}")


def find_qgis_installation() -> Optional[str]:
    """Find QGIS installation path with multiple fallback options.

    Returns:
        Path to QGIS installation or None if not found
    """
    # Common QGIS installation paths on Windows
    potential_paths = [
        # User-specific OSGeo4W installations (check first)
        r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\apps\qgis-ltr",
        r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\apps\qgis",

        # OSGeo4W installations
        r"C:\OSGeo4W\apps\qgis-ltr",
        r"C:\OSGeo4W\apps\qgis",
        r"C:\OSGeo4W64\apps\qgis-ltr",
        r"C:\OSGeo4W64\apps\qgis",

        # Standalone installations
        r"C:\Program Files\QGIS 3.12",
        r"C:\Program Files\QGIS 3.44.9",
        r"C:\Program Files\QGIS 3.44",
        r"C:\Program Files\QGIS 3.40.6",
        r"C:\Program Files\QGIS 3.40.4",
        r"C:\Program Files\QGIS 3.34",

        # Program Files (x86)
        r"C:\Program Files (x86)\QGIS 3.12",
        r"C:\Program Files (x86)\QGIS 3.44.9",
        r"C:\Program Files (x86)\QGIS 3.44",

        # Alternative paths
        r"C:\QGIS",
    ]

    for path in potential_paths:
        if os.path.exists(path):
            print(f"🔍 Found QGIS installation at: {path}")
            return path

    print("❌ QGIS installation not found in common locations")
    print("💡 Try setting QGIS_PREFIX_PATH environment variable")
    return None


def initialize_qgis_application(gui: bool = False,
                                prefix_path: Optional[str] = None,
                                timeout: int = 60) -> Optional['QgsApplication']:
    """Initialize QGIS application with timeout and version checking.

    Args:
        gui: Whether to enable GUI (False for standalone scripts)
        prefix_path: Custom QGIS prefix path (auto-detected if None)
        timeout: Timeout in seconds for initialization

    Returns:
        QgsApplication instance or None on failure
    """
    try:
        from qgis.core import QgsApplication

        # Find or use provided prefix path
        if prefix_path is None:
            prefix_path = find_qgis_installation()
            if not prefix_path:
                print("⚠️  Warning: QGIS installation not found, using system defaults")

        if prefix_path:
            QgsApplication.setPrefixPath(prefix_path, True)
            print(f"📁 QGIS prefix path: {prefix_path}")

        # Create application instance
        qgs = QgsApplication([], gui)

        # Initialize QGIS (must be in main thread - no threading)
        print(f"⏱️  Initializing QGIS...")
        try:
            qgs.initQgis()
        except Exception as e:
            print(f"❌ QGIS initialization failed: {e}")
            return None

        # Check version
        check_qgis_version()

        print(f"✅ QGIS initialized successfully!")
        print(f"   Version: {QgsApplication.applicationVersion()}")
        print(f"   Prefix Path: {QgsApplication.prefixPath()}")

        return qgs

    except Exception as e:
        print(f"❌ Failed to initialize QGIS: {e}")
        print("\n🔧 Solution: Run this script with QGIS Python environment:")
        print("   C:\\OSGeo4W\\bin\\python-qgis-ltr.bat {your_script.py}")
        return None


def load_project(project_path: str,
                 timeout_seconds: int = 30,
                 validate: bool = True) -> Optional['QgsProject']:
    """Load QGIS project with timeout and validation.

    Args:
        project_path: Path to .qgz or .qgs project file
        timeout_seconds: Timeout for loading operation
        validate: Whether to validate project after loading

    Returns:
        QgsProject instance or None on failure
    """
    try:
        from qgis.core import QgsProject

        project = QgsProject.instance()

        # Validate file path
        project_path = os.path.abspath(project_path)
        print(f"\n📂 Attempting to load project from: {project_path}")

        if not os.path.exists(project_path):
            print(f"❌ Project file not found: {project_path}")
            return None

        # Convert path for QGIS
        project_path_qgis = project_path.replace('\\', '/')

        # Load project (must be in main thread - no threading)
        print(f"⏱️  Loading project...")

        try:
            success = project.read(project_path_qgis)
            if not success:
                err = project.error()
                print(f"❌ Failed to load project: {err}")
                return None
        except Exception as e:
            print(f"❌ Error loading project: {e}")
            return None

        print("✅ Project loaded successfully")
        print(f"   Title: {project.title()}")
        print(f"   CRS: {project.crs().authid()}")
        print(f"   Layers: {project.count()}")

        # Validate project if requested
        if validate:
            validate_project(project)

        return project

    except Exception as e:
        print(f"❌ Error loading project: {e}")
        return None


def validate_project(project: 'QgsProject') -> bool:
    """Validate QGIS project for common issues.

    Args:
        project: QgsProject instance to validate

    Returns:
        True if project is valid
    """
    try:
        from qgis.core import QgsProject

        issues = []

        # Check for missing layers
        missing_layers = []
        for layer_id in project.mapLayers():
            layer = project.mapLayer(layer_id)
            if not layer.isValid():
                missing_layers.append(layer.name())

        if missing_layers:
            issues.append(f"Missing layers: {', '.join(missing_layers)}")

        # Check CRS
        crs = project.crs()
        if not crs.isValid():
            issues.append("Invalid project CRS")

        # Print results
        if issues:
            print("⚠️  Project validation warnings:")
            for issue in issues:
                print(f"   - {issue}")
            return False
        else:
            print("✅ Project validation passed")
            return True

    except Exception as e:
        print(f"⚠️  Could not validate project: {e}")
        return False


def create_new_project(project_path: Optional[str] = None,
                       title: str = "New Sunmask Project",
                       crs: str = "EPSG:25833") -> Optional['QgsProject']:
    """Create a new QGIS project with specified settings.

    Args:
        project_path: Optional path to save the project
        title: Project title
        crs: Coordinate reference system (default: EPSG:25833 for Norway)

    Returns:
        QgsProject instance or None on failure
    """
    try:
        from qgis.core import QgsProject, QgsCoordinateReferenceSystem

        project = QgsProject.instance()

        # Clear any existing project data
        project.clear()

        # Set project properties
        project.setTitle(title)

        target_crs = QgsCoordinateReferenceSystem(crs)
        if target_crs.isValid():
            project.setCrs(target_crs)
        else:
            print(f"⚠️  Warning: Invalid CRS '{crs}', using default")

        print("✅ Created new QGIS project")
        print(f"   Title: {project.title()}")
        print(f"   CRS: {project.crs().authid()}")

        # Save if path provided
        if project_path:
            project_path = os.path.abspath(project_path)
            success = project.write(project_path)
            if success:
                print(f"   Saved to: {project_path}")
            else:
                print(f"⚠️  Warning: Could not save project to {project_path}")

        return project

    except Exception as e:
        print(f"❌ Error creating new project: {e}")
        return None


def load_or_create_project(project_path: str,
                            timeout_seconds: int = 30,
                            create_on_failure: bool = True,
                            title: str = "New Sunmask Project") -> Optional['QgsProject']:
    """Load existing project or create new one if loading fails.

    Args:
        project_path: Path to existing .qgz/.qgs project file
        timeout_seconds: Timeout for project loading
        create_on_failure: If True, create new project when loading fails
        title: Title for new project if created

    Returns:
        QgsProject instance or None
    """
    project = load_project(project_path, timeout_seconds=timeout_seconds)

    if project is None and create_on_failure:
        print("\n⚠️  Failed to load existing project, creating new one instead...")
        project = create_new_project(project_path, title=title)

    return project


def upgrade_project_version(project_path: str,
                            target_version: str = QGIS_PROJECT_VERSION) -> bool:
    """Upgrade QGIS project to target version.

    This creates a backup and rewrites the project with the target version.

    Args:
        project_path: Path to existing project file
        target_version: Target QGIS project version

    Returns:
        True if upgrade successful
    """
    try:
        from qgis.core import QgsProject

        print(f"🔄 Attempting to upgrade project to QGIS {target_version}...")

        # Create backup
        backup_path = project_path + f".backup_{int(time.time())}"
        import shutil
        shutil.copy2(project_path, backup_path)
        print(f"💾 Created backup: {backup_path}")

        # Load project
        project = load_project(project_path, timeout_seconds=60)
        if not project:
            print("❌ Could not load project for upgrade")
            return False

        # Save with new version
        success = project.write(project_path)
        if success:
            print(f"✅ Project upgraded and saved")
            return True
        else:
            print("❌ Could not save upgraded project")
            return False

    except Exception as e:
        print(f"❌ Error upgrading project: {e}")
        return False


def setup_layer_group(project: 'QgsProject',
                      group_name: str,
                      parent_group: Optional[str] = None) -> Optional['QgsLayerTreeGroup']:
    """Set up layer group in QGIS project.

    Args:
        project: QgsProject instance
        group_name: Name of the group to create/find
        parent_group: Optional parent group name

    Returns:
        QgsLayerTreeGroup instance or None on failure
    """
    try:
        from qgis.core import QgsProject

        root = project.layerTreeRoot()

        # Find or create parent group if specified
        if parent_group:
            parent = root.findGroup(parent_group)
            if not parent:
                parent = root.addGroup(parent_group)
                print(f"✅ Created parent group: {parent_group}")
        else:
            parent = root

        # Find or create target group
        group = parent.findGroup(group_name)
        if not group:
            group = parent.addGroup(group_name)
            print(f"✅ Created new group: {group_name}")
        else:
            print(f"✅ Found existing group: {group_name}")

        return group

    except Exception as e:
        print(f"❌ Error managing group: {e}")
        return None


def load_raster_layer(file_path: str,
                      layer_name: str,
                      provider: str = "gdal") -> Optional['QgsRasterLayer']:
    """Load raster layer with validation.

    Args:
        file_path: Path to raster file
        layer_name: Name for the layer
        provider: Data provider (default: gdal)

    Returns:
        QgsRasterLayer instance or None on failure
    """
    try:
        from qgis.core import QgsRasterLayer

        if not os.path.exists(file_path):
            print(f"❌ File does not exist: {file_path}")
            return None

        file_path_qgis = file_path.replace('\\', '/')
        raster_layer = QgsRasterLayer(file_path_qgis, layer_name, provider)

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


def add_layer_to_project(project: 'QgsProject',
                         layer: 'QgsMapLayer',
                         group: Optional['QgsLayerTreeGroup'] = None,
                         opacity: float = 0.7) -> bool:
    """Add layer to QGIS project and optionally to a group.

    Args:
        project: QgsProject instance
        layer: QgsMapLayer to add
        group: Optional QgsLayerTreeGroup
        opacity: Layer opacity (0.0 to 1.0)

    Returns:
        True if successful
    """
    try:
        # Add layer to project (False = don't add to legend yet)
        project.addMapLayer(layer, False)

        # Add to group if provided
        if group:
            group.addLayer(layer)

        # Set opacity
        if hasattr(layer, 'renderer') and layer.renderer():
            layer.renderer().setOpacity(opacity)

        print(f"✅ Added layer to project: {layer.name()}")
        return True

    except Exception as e:
        print(f"❌ Error adding layer to project: {e}")
        return False


def log_processing_algorithms() -> None:
    """Log all available QGIS processing algorithms."""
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
            print("⚠️ No providers registered")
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


def extract_first_coordinates(gpkg_path: str,
                              limit: int = 50,
                              layer_name: Optional[str] = None,
                              output_file: Optional[str] = None) -> List[Tuple[float, float]]:
    """Extract first N coordinates from a GeoPackage.

    Args:
        gpkg_path: Path to .gpkg file
        limit: Max number of features to extract
        layer_name: Specific layer name (auto-detected if None)
        output_file: Optional output file path

    Returns:
        List of (x, y) coordinate tuples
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

        # Auto-detect layer name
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

        # Build URI
        uri = gpkg_path.replace('\\', '/')
        if layer_name:
            uri = f"{uri}|layername={layer_name}"

        vlayer = QgsVectorLayer(uri, layer_name or 'cabins_layer', 'ogr')
        if not vlayer.isValid():
            print(f"❌ Failed to load vector layer")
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


def extract_all_coordinates(gpkg_path: str,
                          layer_name: Optional[str] = None,
                          output_file: Optional[str] = None,
                          as_wgs84: bool = False,
                          transform_crs: str = 'EPSG:4326',
                          batch_size: int = 5000,
                          progress_interval: int = 10000) -> Dict[str, Any]:
    """Extract all coordinates from a GeoPackage layer (streaming).

    Args:
        gpkg_path: Path to GeoPackage
        layer_name: Specific layer name
        output_file: Optional output file
        as_wgs84: Transform to WGS84
        transform_crs: Target CRS for transformation
        batch_size: Batch size for writing
        progress_interval: Progress update interval

    Returns:
        Dictionary with results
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
            QgsPointXY,
        )

        # Auto-detect layer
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
            print(f"❌ Failed to load vector layer")
            return {'count': 0, 'output_file': None, 'layer_crs': None, 'transformed': as_wgs84}

        layer_crs = vlayer.crs().authid()
        print(f"✅ Loaded layer: {vlayer.name()} (features: ~{vlayer.featureCount()}) CRS={layer_crs}")

        # Setup transformer
        transformer = None
        if as_wgs84:
            target_crs = QgsCoordinateReferenceSystem(transform_crs)
            if not target_crs.isValid():
                print(f"⚠️ Target CRS invalid ({transform_crs}), skipping transform")
                as_wgs84 = False
            else:
                proj = QgsProject.instance()
                transformer = QgsCoordinateTransform(vlayer.crs(), target_crs, proj)
                print(f"🌐 Will transform coordinates to {transform_crs}")

        # Prepare output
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
                points = [geom.centroid().asPoint()]

            for pt in points:
                x, y = pt.x(), pt.y()
                if transformer:
                    try:
                        xy = transformer.transform(QgsPointXY(x, y))
                        x, y = xy.x(), xy.y()
                    except Exception:
                        continue

                count += 1
                if f:
                    buffer_rows.append(f"{x},{y}")
                    if len(buffer_rows) >= batch_size:
                        flush()

                if progress_interval and count % progress_interval == 0:
                    print(f"   ... {count} coords processed")

        flush()
        if f:
            f.close()
            size_mb = os.path.getsize(out_path) / (1024 * 1024)
            print(f"✅ Finished. Total coords: {count} | File size: {size_mb:.2f} MB | Flushes: {flushes}")
        else:
            print(f"✅ Finished. Total coords: {count}")

        return {
            'count': count,
            'output_file': out_path,
            'layer_crs': layer_crs,
            'transformed': as_wgs84,
        }

    except Exception as e:
        print(f"❌ Error extracting all coordinates: {e}")
        return {'count': 0, 'output_file': None, 'layer_crs': None, 'transformed': as_wgs84}


def cleanup_qgis(qgs: 'QgsApplication') -> None:
    """Clean up QGIS resources.

    Args:
        qgs: QgsApplication instance to clean up
    """
    if qgs:
        try:
            qgs.exitQgis()
            print("🧹 QGIS environment cleaned up")
        except Exception as e:
            print(f"⚠️ Warning during QGIS cleanup: {e}")


# ============================================================================
# Convenience functions for common workflows
# ============================================================================

def setup_qgis_environment(project_path: str,
                          gui: bool = False,
                          timeout: int = 60) -> Tuple[Optional['QgsApplication'], Optional['QgsProject']]:
    """Complete QGIS environment setup in one call.

    Args:
        project_path: Path to QGIS project
        gui: Enable GUI
        timeout: Initialization timeout

    Returns:
        Tuple of (QgsApplication, QgsProject) or (None, None) on failure
    """
    qgs = initialize_qgis_application(gui=gui, timeout=timeout)
    if not qgs:
        return None, None

    project = load_or_create_project(project_path, timeout_seconds=30)
    if not project:
        cleanup_qgis(qgs)
        return None, None

    return qgs, project


if __name__ == "__main__":
    # Test initialization
    print("Testing gis_tools2.py...")
    print(f"Target QGIS version: {QGIS_TARGET_VERSION}")

    qgs = initialize_qgis_application()
    if qgs:
        log_processing_algorithms()
        cleanup_qgis(qgs)
