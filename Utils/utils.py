import json
import os
from datetime import datetime, timedelta
from typing import Any, Mapping

def load_json(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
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

def _project_aircraft_codes_path() -> str:
    try:
        from Utils import paths as project_paths

        return project_paths.AIRCRAFT_CODES_FILE
    except ImportError:
        return os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "Data", "aircraft_codes.json"))


def check_for_duplicate_ICAO(aircraft_codes_path: str | None = None):
    aircraft_codes_path = aircraft_codes_path or _project_aircraft_codes_path()
    
    with open(aircraft_codes_path, 'r') as file:
        data = json.load(file)
    
    seen_codes = set()
    
    for aircraft_code in data:
        normalized_code = aircraft_code.strip().upper()

        if normalized_code in seen_codes:
            print(f"Duplicate aircraft code found: {normalized_code}")
        else:
            seen_codes.add(normalized_code)


def get_flight_value(flight: Any, key: str, default: Any = None) -> Any:
    if isinstance(flight, Mapping):
        return flight.get(key, default)
    return getattr(flight, key, default)


def get_flight_registration(flight: Any) -> str:
    registration = get_flight_value(flight, "registration", "")
    return str(registration or "")


def get_flight_aircraft_code(flight: Any) -> str:
    aircraft_code = get_flight_value(flight, "aircraft_code", "")
    return str(aircraft_code or "")


def is_micro_registered_flight(flight: Any, mikro_registreringsmerker: set[str] | list[str]) -> bool:
    registration = get_flight_registration(flight)
    return registration in mikro_registreringsmerker or registration.startswith("LN-Y")


def is_helicopter_flight(flight: Any) -> bool:
    return get_flight_registration(flight).startswith("LN-O")


def is_glider_flight(flight: Any) -> bool:
    registration = get_flight_registration(flight)
    return registration.startswith("LN-G") or get_flight_aircraft_code(flight) == "GLID"


def is_norwegian_registered_flight(flight: Any, norske_registreringsmerker: set[str] | list[str]) -> bool:
    return get_flight_registration(flight) in norske_registreringsmerker


def classify_flight(
    flight: Any,
    *,
    mikro_registreringsmerker: set[str] | list[str],
    norske_registreringsmerker: set[str] | list[str],
    luftambulanse_registreringsmerker: set[str] | list[str],
) -> dict[str, bool | str]:
    registration = get_flight_registration(flight)
    is_micro = is_micro_registered_flight(flight, mikro_registreringsmerker)
    is_heli = is_helicopter_flight(flight)
    is_glider = is_glider_flight(flight)
    is_no_reg = registration in norske_registreringsmerker
    is_amb = registration in luftambulanse_registreringsmerker

    classification = (
        "luftambulanse" if is_amb else
        "helicopter" if is_heli else
        "glider" if is_glider else
        "microflight" if is_micro else
        "norwegian" if is_no_reg else
        "unknown"
    )

    return {
        "is_micro_registered": is_micro,
        "is_micro_registred": is_micro,
        "is_helicopter": is_heli,
        "is_glider": is_glider,
        "is_norwegian_registered": is_no_reg,
        "is_norwegian_registred": is_no_reg,
        "is_luftambulanse": is_amb,
        "classification": classification,
    }
             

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
