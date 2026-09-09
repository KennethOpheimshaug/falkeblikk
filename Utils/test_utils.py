"""
Test suite for Utils module
"""

import sys
import os
from datetime import datetime, timedelta

# Windows consoles default to cp1252, which can't encode the emoji below
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# Add Utils to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import (
    load_json,
    write_to_file,
    append_to_file,
    write_to_summary,
    check_for_duplicate_ICAO,
    parse_timestamp,
    format_last_updated
)


def test_parse_timestamp():
    """Test timestamp parsing functionality"""
    print("Testing parse_timestamp...")

    # Test valid ISO timestamp with Z
    ts1 = "2025-08-15T07:00:34.000Z"
    result1 = parse_timestamp(ts1)
    expected1 = datetime(2025, 8, 15, 7, 0, 34)
    assert result1 == expected1, f"Expected {expected1}, got {result1}"

    # Test valid ISO timestamp without Z
    ts2 = "2025-08-15T07:00:34.000"
    result2 = parse_timestamp(ts2)
    expected2 = datetime(2025, 8, 15, 7, 0, 34)
    assert result2 == expected2, f"Expected {expected2}, got {result2}"

    # Test invalid timestamp
    ts3 = "invalid-timestamp"
    result3 = parse_timestamp(ts3)
    assert result3 is None, f"Expected None, got {result3}"

    # Test empty string
    ts4 = ""
    result4 = parse_timestamp(ts4)
    assert result4 is None, f"Expected None, got {result4}"

    print("PASS: parse_timestamp tests passed")


def test_format_last_updated():
    """Test timestamp formatting functionality"""
    print("Testing format_last_updated...")

    # Test with default offset (2 hours)
    ts1 = "2025-08-15T07:00:34.000Z"
    result1 = format_last_updated(ts1)
    expected1 = "15 Aug - 0900"  # 07:00 + 2 hours = 09:00
    assert result1 == expected1, f"Expected {expected1}, got {result1}"

    # Test with custom offset
    ts2 = "2025-08-15T22:00:00.000Z"
    result2 = format_last_updated(ts2, hour_offset=-5)  # UTC-5
    expected2 = "15 Aug - 1700"  # 22:00 - 5 hours = 17:00
    assert result2 == expected2, f"Expected {expected2}, got {result2}"

    # Test invalid timestamp
    ts3 = "invalid-timestamp"
    result3 = format_last_updated(ts3)
    assert result3 == 'Unknown', f"Expected 'Unknown', got {result3}"

    print("✅ format_last_updated tests passed")


def test_file_operations():
    """Test file writing operations"""
    print("Testing file operations...")

    test_dir = os.path.join(os.path.dirname(__file__), "test_output")
    os.makedirs(test_dir, exist_ok=True)

    # Test write_to_file
    test_file1 = os.path.join(test_dir, "test_write.txt")
    test_data = ["item1", "item2", "item3"]
    write_to_file(test_file1, test_data, "Test Title")

    assert os.path.exists(test_file1), "File should exist"
    with open(test_file1, 'r') as f:
        content = f.read()
        assert "Test Title:" in content
        assert "item1" in content
        assert "item2" in content
        assert "item3" in content

    # Test append_to_file
    test_file2 = os.path.join(test_dir, "test_append.txt")
    append_to_file(test_file2, ["line1", "line2"])
    append_to_file(test_file2, ["line3"])

    assert os.path.exists(test_file2), "File should exist"
    with open(test_file2, 'r') as f:
        lines = f.readlines()
        assert len(lines) == 3
        assert lines[0].strip() == "line1"
        assert lines[1].strip() == "line2"
        assert lines[2].strip() == "line3"

    # Test write_to_summary
    test_file3 = os.path.join(test_dir, "test_summary.txt")
    write_to_summary(test_file3, ["summary1", "summary2"])

    assert os.path.exists(test_file3), "File should exist"
    with open(test_file3, 'r') as f:
        content = f.read()
        assert "summary1" in content
        assert "summary2" in content

    # Write to summary with string content
    test_file4 = os.path.join(test_dir, "test_summary2.txt")
    write_to_summary(test_file4, "Just a summary line")

    assert os.path.exists(test_file4), "File should exist"
    with open(test_file4, 'r') as f:
        content = f.read()
        assert content == "Just a summary line"

    # Cleanup
    import shutil
    shutil.rmtree(test_dir)

    print("✅ File operations tests passed")


def test_json_operations():
    """Test JSON loading operations"""
    print("Testing JSON operations...")

    test_dir = os.path.join(os.path.dirname(__file__), "test_json")
    os.makedirs(test_dir, exist_ok=True)

    # Create test JSON file
    test_file = os.path.join(test_dir, "test.json")
    test_data = {"key1": "value1", "key2": [1, 2, 3], "key3": {"nested": "value"}}

    import json
    with open(test_file, 'w') as f:
        json.dump(test_data, f)

    # Test load_json
    loaded_data = load_json(test_file)
    assert loaded_data == test_data, f"Expected {test_data}, got {loaded_data}"

    # Test with non-existent file (should raise exception)
    try:
        load_json(os.path.join(test_dir, "nonexistent.json"))
        assert False, "Should have raised exception"
    except FileNotFoundError:
        pass  # Expected

    # Cleanup
    import shutil
    shutil.rmtree(test_dir)

    print("✅ JSON operations tests passed")


def run_all_tests():
    """Run all test functions"""
    print("Running Utils test suite...\n")

    try:
        test_parse_timestamp()
        test_format_last_updated()
        test_file_operations()
        test_json_operations()

        print("\n🎉 All tests passed!")
        return True
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)