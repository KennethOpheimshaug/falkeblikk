import json
from datetime import datetime, timedelta

def load_json(file_path):
    # with open(file_path) as f:
    with open(file_path, "r", encoding="utf-8") as f:  # ✅ Force UTF-8 encoding
        return json.load(f)

def write_to_file(file_path, data, title):
    with open(file_path, 'w') as file:
        file.write(f"{title}:\n")
        for item in data:
            file.write(str(item) + "\n")
            file.write("\n")
            file.write("\n")

def append_to_file(file_path, data):
    with open(file_path, 'a') as file:  # Open in append mode
        for item in data:
            file.write(str(item) + "\n")

def write_to_summary(file_path, data):
    with open(file_path, 'w') as file:
        if isinstance(data, str):
            file.write(data)
        else:
            for item in data:
                file.write(str(item) + "\n")

def check_for_duplicate_ICAO():
    aircraft_codes_path = '/home/kenneth/Desktop/prosjekt/geosint/Data/aircraft_codes.json'
    
    with open(aircraft_codes_path, 'r') as file:
        data = json.load(file)
    
    seen_codes = set()
    
    for aircraft_code in data:
        normalized_code = aircraft_code.strip().upper()

        if normalized_code in seen_codes:
            print(f"Duplicate aircraft code found: {normalized_code}")
        else:
            seen_codes.add(aircraft_code)
            

def parse_timestamp(timestamp_str):
    """Parse timestamp strings consistently"""
    if not timestamp_str:
        return None
    try:
        return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00')).replace(tzinfo=None)
    except ValueError:
        return None
    

def format_last_updated(timestamp_str: str, hour_offset: int = 2) -> str:
    """Format ISO timestamp to 'Day Mon - HHMM' adding hour_offset hours.

    Args:
        timestamp_str: ISO 8601 string (e.g., '2025-08-15T07:00:34.000Z')
        hour_offset: Hours to add to UTC (default 2)

    Returns:
        Formatted string or 'Unknown'
    """
    dt = parse_timestamp(timestamp_str)
    if not dt:
        return 'Unknown'
    dt_local = dt + timedelta(hours=hour_offset)
    return dt_local.strftime('%d %b - %H%M')