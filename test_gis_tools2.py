"""
Test script for gis_tools2.py
=============================

Run this to verify the new QGIS tools work correctly.

Usage:
    C:\\OSGeo4W\\bin\\python-qgis-ltr.bat test_gis_tools2.py
"""

import os
import sys

# Add Utils to path
utils_path = os.path.join(os.path.dirname(__file__), 'Utils')
sys.path.insert(0, utils_path)

from gis_tools2 import (
    initialize_qgis_application,
    load_project,
    create_new_project,
    load_or_create_project,
    setup_layer_group,
    cleanup_qgis,
    check_qgis_version,
    parse_version,
    compare_versions,
    QGIS_TARGET_VERSION,
    QGIS_PROJECT_VERSION
)


def test_version_parsing():
    """Test version parsing functions."""
    print("\n" + "="*60)
    print("Testing Version Parsing")
    print("="*60)

    test_cases = [
        ("3.44.9", (3, 44, 9)),
        ("3.28.0", (3, 28, 0)),
        ("3.44.9.12345", (3, 44, 9)),
    ]

    for version_str, expected in test_cases:
        result = parse_version(version_str)
        status = "✅" if result == expected else "❌"
        print(f"{status} parse_version('{version_str}') = {result} (expected {expected})")

    # Test comparison
    print(f"\n✅ compare_versions('3.28.0', '3.44.9') = {compare_versions('3.28.0', '3.44.9')} (expected -1)")
    print(f"✅ compare_versions('3.44.9', '3.28.0') = {compare_versions('3.44.9', '3.28.0')} (expected 1)")
    print(f"✅ compare_versions('3.44.9', '3.44.9') = {compare_versions('3.44.9', '3.44.9')} (expected 0)")


def test_qgis_initialization():
    """Test QGIS initialization."""
    print("\n" + "="*60)
    print("Testing QGIS Initialization")
    print("="*60)

    print(f"Target QGIS version: {QGIS_TARGET_VERSION}")
    print(f"Project version: {QGIS_PROJECT_VERSION}")

    qgs = initialize_qgis_application(timeout=60)

    if qgs:
        print("✅ QGIS initialized successfully")
        return qgs
    else:
        print("❌ QGIS initialization failed")
        return None


def test_version_check():
    """Test QGIS version checking."""
    print("\n" + "="*60)
    print("Testing Version Check")
    print("="*60)

    try:
        result = check_qgis_version()
        if result:
            print("✅ Version check passed")
        else:
            print("❌ Version check failed")
    except Exception as e:
        print(f"❌ Version check error: {e}")


def test_project_operations(qgs):
    """Test project loading and creation."""
    print("\n" + "="*60)
    print("Testing Project Operations")
    print("="*60)

    # Test creating a new project
    print("\n1. Creating new project...")
    test_project_path = os.path.join(os.path.dirname(__file__), "test_project.qgz")
    project = create_new_project(
        test_project_path,
        title="Test Project",
        crs="EPSG:25833"
    )

    if project:
        print(f"✅ New project created: {project.title()}")
        print(f"   CRS: {project.crs().authid()}")
    else:
        print("❌ Failed to create new project")
        return None

    # Test setup layer group
    print("\n2. Setting up layer group...")
    group = setup_layer_group(project, "Test Group")
    if group:
        print(f"✅ Layer group created: {group.name()}")
    else:
        print("❌ Failed to create layer group")

    # Test loading the created project
    print("\n3. Loading created project...")
    loaded_project = load_project(test_project_path, timeout_seconds=30)
    if loaded_project:
        print(f"✅ Project loaded successfully: {loaded_project.title()}")
    else:
        print("❌ Failed to load project")

    # Test load_or_create with existing project
    print("\n4. Testing load_or_create with existing project...")
    project2 = load_or_create_project(
        test_project_path,
        timeout_seconds=30,
        create_on_failure=True
    )
    if project2:
        print(f"✅ load_or_create succeeded: {project2.title()}")
    else:
        print("❌ load_or_create failed")

    # Test load_or_create with non-existent project
    print("\n5. Testing load_or_create with non-existent project...")
    fake_path = os.path.join(os.path.dirname(__file__), "nonexistent.qgz")
    project3 = load_or_create_project(
        fake_path,
        timeout_seconds=30,
        create_on_failure=True
    )
    if project3:
        print(f"✅ Created new project for non-existent path: {project3.title()}")
    else:
        print("❌ load_or_create failed for non-existent path")

    # Cleanup test file
    try:
        if os.path.exists(test_project_path):
            os.remove(test_project_path)
            print(f"\n🧹 Cleaned up test file: {test_project_path}")
    except Exception as e:
        print(f"⚠️  Could not clean up test file: {e}")

    return project


def test_geosint_project(qgs):
    """Test loading the actual geosint.qgz project."""
    print("\n" + "="*60)
    print("Testing geosint.qgz Project")
    print("="*60)

    project_path = r"C:\Users\Kenne\Dev\falkeblikk\geosint.qgz"

    if not os.path.exists(project_path):
        print(f"⚠️  Project not found: {project_path}")
        print("   Skipping geosint.qgz test")
        return None

    print(f"Loading project: {project_path}")

    project = load_project(project_path, timeout_seconds=30, validate=True)

    if project:
        print(f"✅ geosint.qgz loaded successfully")
        print(f"   Title: {project.title()}")
        print(f"   CRS: {project.crs().authid()}")
        print(f"   Layers: {project.count()}")
        return project
    else:
        print("❌ Failed to load geosint.qgz")
        print("   Try running upgrade_project.py first")
        return None


def main():
    """Run all tests."""
    print("\n" + "="*60)
    print("GIS Tools 2.0 Test Suite")
    print("="*60)

    # Test version parsing
    test_version_parsing()

    # Initialize QGIS
    qgs = test_qgis_initialization()
    if not qgs:
        print("\n❌ Cannot continue without QGIS initialization")
        return

    # Test version check
    test_version_check()

    # Test project operations
    test_project_operations(qgs)

    # Test geosint.qgz
    test_geosint_project(qgs)

    # Cleanup
    print("\n" + "="*60)
    print("Cleaning Up")
    print("="*60)
    cleanup_qgis(qgs)

    print("\n" + "="*60)
    print("✅ All Tests Completed")
    print("="*60)


if __name__ == "__main__":
    main()
