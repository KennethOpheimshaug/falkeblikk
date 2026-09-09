"""
Upgrade QGIS Project to Version 3.44.9
======================================

This script upgrades an existing QGIS project to be compatible with QGIS 3.44.9.

Usage:
    C:\\OSGeo4W\\bin\\python-qgis-ltr.bat upgrade_project.py

The script will:
1. Load the existing project
2. Create a backup
3. Re-save the project with QGIS 3.44.9 format
"""

import os
import sys
import shutil
import time
from pathlib import Path

# Add Utils to path
utils_path = os.path.join(os.path.dirname(__file__), 'Utils')
sys.path.insert(0, utils_path)

from gis_tools2 import (
    initialize_qgis_application,
    load_project,
    cleanup_qgis,
    QGIS_TARGET_VERSION,
    QGIS_PROJECT_VERSION
)


def upgrade_project(project_path: str, backup: bool = True) -> bool:
    """Upgrade a QGIS project to the target version.

    Args:
        project_path: Path to the .qgz or .qgs project file
        backup: Whether to create a backup before upgrading

    Returns:
        True if upgrade successful
    """
    print(f"{'='*80}")
    print(f"QGIS Project Upgrade Tool")
    print(f"{'='*80}")
    print(f"Target QGIS Version: {QGIS_TARGET_VERSION}")
    print(f"Project Version: {QGIS_PROJECT_VERSION}")
    print(f"{'='*80}\n")

    # Validate project path
    project_path = os.path.abspath(project_path)
    if not os.path.exists(project_path):
        print(f"❌ Project file not found: {project_path}")
        return False

    print(f"📂 Project: {project_path}")

    # Create backup
    if backup:
        timestamp = int(time.time())
        backup_path = f"{project_path}.backup_{timestamp}"
        print(f"💾 Creating backup: {backup_path}")
        try:
            shutil.copy2(project_path, backup_path)
            print(f"✅ Backup created successfully")
        except Exception as e:
            print(f"❌ Failed to create backup: {e}")
            return False

    # Initialize QGIS
    print(f"\n🔧 Initializing QGIS...")
    qgs = initialize_qgis_application(timeout=60)
    if not qgs:
        print("❌ Failed to initialize QGIS")
        return False

    try:
        # Load project
        print(f"\n📂 Loading project...")
        project = load_project(project_path, timeout_seconds=60, validate=True)
        if not project:
            print("❌ Failed to load project")
            return False

        print(f"\n✅ Project loaded successfully")
        print(f"   Title: {project.title()}")
        print(f"   CRS: {project.crs().authid()}")
        print(f"   Layers: {project.count()}")

        # Save project (this will write it in current QGIS version format)
        print(f"\n💾 Saving project in QGIS {QGIS_TARGET_VERSION} format...")
        success = project.write(project_path)

        if success:
            print(f"✅ Project upgraded and saved successfully")
            print(f"\n📝 Summary:")
            print(f"   - Original: {project_path}")
            if backup:
                print(f"   - Backup: {backup_path}")
            print(f"   - Upgraded: {project_path}")
            print(f"   - Version: {QGIS_TARGET_VERSION}")
            return True
        else:
            print(f"❌ Failed to save upgraded project")
            return False

    except Exception as e:
        print(f"❌ Error during upgrade: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        # Cleanup
        cleanup_qgis(qgs)


def main():
    """Main entry point."""
    # Default project path
    default_project = r"C:\Users\Kenne\Dev\falkeblikk\geosint.qgz"

    # Check if project exists
    if not os.path.exists(default_project):
        print(f"❌ Default project not found: {default_project}")
        print(f"\n💡 Please provide the project path as an argument:")
        print(f"   python upgrade_project.py <path_to_project.qgz>")
        return

    # Run upgrade
    success = upgrade_project(default_project, backup=True)

    if success:
        print(f"\n{'='*80}")
        print(f"✅ Upgrade completed successfully!")
        print(f"{'='*80}")
        print(f"\n💡 You can now open the project in QGIS {QGIS_TARGET_VERSION}")
    else:
        print(f"\n{'='*80}")
        print(f"❌ Upgrade failed!")
        print(f"{'='*80}")
        print(f"\n💡 Check the error messages above for details")


if __name__ == "__main__":
    main()
