import calendar
import json
import os
import sys
from datetime import date, datetime, timedelta
from typing import Any, Mapping


DEFAULT_PICKER_YEAR = 2026

def load_json(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)

def enable_utf8_console() -> None:
    """Force stdout/stderr to UTF-8 so emoji in log lines cannot kill a worker thread.

    The Windows console defaults to cp1252, where printing an emoji raises
    UnicodeEncodeError. That used to take down the background tracking thread in
    Aircraft/script.py, because the exception fired again inside its own error handler.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _ensure_parent_dir(file_path) -> None:
    """Create the containing directory so a missing logs/ folder is not fatal."""
    parent = os.path.dirname(os.path.abspath(file_path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def write_to_file(file_path, data, title):
    _ensure_parent_dir(file_path)
    with open(file_path, 'w', encoding='utf-8') as file:
        file.write(f"{title}:\n")
        for item in data:
            file.write(str(item) + "\n")
            file.write("\n")
            file.write("\n")

def append_to_file(file_path, data):
    _ensure_parent_dir(file_path)
    with open(file_path, 'a', encoding='utf-8') as file:  # Open in append mode
        for item in data:
            file.write(str(item) + "\n")

def write_to_summary(file_path, data):
    _ensure_parent_dir(file_path)
    with open(file_path, 'w', encoding='utf-8') as file:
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


def format_picker_date(day: int, month: int, year: int = DEFAULT_PICKER_YEAR) -> str:
    """Validate and format a picker date as DD.MM.YYYY."""
    return datetime(year, month, day).strftime("%d.%m.%Y")


def get_default_picker_date(current_date: date | None = None, *, year: int = DEFAULT_PICKER_YEAR) -> date:
    """Return the default picker date, seeded from today's month/day."""
    today = current_date or datetime.now().date()
    day = min(today.day, calendar.monthrange(year, today.month)[1])
    return date(year, today.month, day)


def clear_cli_screen() -> None:
    """Clear the active terminal window when interactive navigation is in use."""
    os.system("cls" if os.name == "nt" else "clear")


def prompt_for_numeric_choice(
    prompt: str,
    *,
    minimum: int,
    maximum: int,
    default: int,
    allow_back: bool = False,
    input_func=input,
    print_func=print,
) -> int | None:
    """Read a numeric choice from the CLI with range validation."""
    while True:
        raw_value = input_func(f"{prompt} [{minimum}-{maximum}] (default {default}): ").strip()
        if not raw_value:
            return default
        if allow_back and raw_value.lower() == "b":
            return None
        if raw_value.isdigit():
            value = int(raw_value)
            if minimum <= value <= maximum:
                return value
        if allow_back:
            print_func(f"Please enter a number between {minimum} and {maximum}, or b to go back.")
        else:
            print_func(f"Please enter a number between {minimum} and {maximum}.")


def move_picker_date(selected_date: date, direction: str, *, year: int = DEFAULT_PICKER_YEAR) -> date:
    """Move the selected date within the configured year using arrow-key directions."""
    delta_days = {
        "left": -1,
        "right": 1,
        "up": -7,
        "down": 7,
    }.get(direction, 0)
    moved_date = selected_date + timedelta(days=delta_days)
    if moved_date.year < year:
        return date(year, 1, 1)
    if moved_date.year > year:
        return date(year, 12, 31)
    return moved_date


def build_date_picker_lines(
    selected_date: date,
    *,
    year: int = DEFAULT_PICKER_YEAR,
    title: str = "Date picker",
) -> list[str]:
    """Build a simple month calendar with the selected day highlighted."""
    month_calendar = calendar.Calendar(firstweekday=0)
    lines = [
        f"{title} ({year})",
        "Use arrow keys: left/right = day, up/down = week.",
        "Press Enter to confirm the selected date.",
        "Press B to go back.",
        "",
        f"{calendar.month_name[selected_date.month]} {year}".center(28),
        "Mo  Tu  We  Th  Fr  Sa  Su",
    ]

    for week in month_calendar.monthdayscalendar(year, selected_date.month):
        cells: list[str] = []
        for day_number in week:
            if day_number == 0:
                cells.append("    ")
            elif day_number == selected_date.day:
                cells.append(f"[{day_number:02d}]")
            else:
                cells.append(f" {day_number:02d} ")
        lines.append(" ".join(cells).rstrip())

    lines.extend(
        [
            "",
            f"Selected: {selected_date.strftime('%d.%m.%Y')}",
        ]
    )
    return lines


def render_date_picker(
    selected_date: date,
    print_func=print,
    *,
    year: int = DEFAULT_PICKER_YEAR,
    title: str = "Date picker",
) -> None:
    """Render the interactive date picker."""
    for line in build_date_picker_lines(selected_date, year=year, title=title):
        print_func(line)


def read_datepicker_key() -> str | None:
    """Read a single navigation key from the terminal on Windows."""
    if os.name != "nt" or not sys.stdin.isatty():
        return None

    try:
        import msvcrt
    except Exception:
        return None

    ch = msvcrt.getch()
    if ch in (b"\x00", b"\xe0"):
        arrow = msvcrt.getch()
        return {
            b"H": "up",
            b"P": "down",
            b"K": "left",
            b"M": "right",
        }.get(arrow, "")
    if ch in (b"\r", b"\n"):
        return "enter"
    if ch == b"\x1b":
        return "escape"
    if ch.lower() == b"b":
        return "back"
    return ""


def prompt_for_date_fallback(
    input_func=input,
    print_func=print,
    *,
    year: int = DEFAULT_PICKER_YEAR,
    title: str = "Date picker",
    result_label: str = "Using date",
    default_date: date | None = None,
) -> str | None:
    """Fallback prompt for environments where arrow-key navigation is unavailable."""
    resolved_default_date = default_date or get_default_picker_date(year=year)
    print_func(f"{title} ({year})")
    print_func("Enter b to go back.")
    print_func("Select a month:")
    for month_number in range(1, 13):
        print_func(f"  {month_number:>2}. {calendar.month_name[month_number]}")

    month = prompt_for_numeric_choice(
        "Month",
        minimum=1,
        maximum=12,
        default=resolved_default_date.month,
        allow_back=True,
        input_func=input_func,
        print_func=print_func,
    )
    if month is None:
        print_func("Going back.")
        return None

    days_in_month = calendar.monthrange(year, month)[1]
    print_func("")
    print_func(calendar.month(year, month).rstrip())
    day = prompt_for_numeric_choice(
        "Day",
        minimum=1,
        maximum=days_in_month,
        default=min(resolved_default_date.day, days_in_month),
        allow_back=True,
        input_func=input_func,
        print_func=print_func,
    )
    if day is None:
        print_func("Going back.")
        return None

    selected_date = format_picker_date(day=day, month=month, year=year)
    print_func(f"{result_label}: {selected_date}")
    return selected_date


def prompt_for_date(
    input_func=input,
    print_func=print,
    key_reader=None,
    clear_func=None,
    *,
    year: int = DEFAULT_PICKER_YEAR,
    title: str = "Date picker",
    result_label: str = "Using date",
    default_date: date | None = None,
) -> str | None:
    """Prompt the user to choose a date with arrow keys when possible."""
    interactive_available = key_reader is not None or (os.name == "nt" and sys.stdin.isatty())
    if not interactive_available:
        return prompt_for_date_fallback(
            input_func=input_func,
            print_func=print_func,
            year=year,
            title=title,
            result_label=result_label,
            default_date=default_date,
        )

    resolved_key_reader = key_reader or read_datepicker_key
    resolved_clear_func = clear_func or clear_cli_screen
    selected_date = default_date or get_default_picker_date(year=year)

    while True:
        resolved_clear_func()
        render_date_picker(selected_date, print_func=print_func, year=year, title=title)
        key = resolved_key_reader()
        if key in {"left", "right", "up", "down"}:
            selected_date = move_picker_date(selected_date, key, year=year)
            continue
        if key == "back":
            print_func("Going back.")
            return None
        if key in {"enter", "escape"}:
            selected_date_str = selected_date.strftime("%d.%m.%Y")
            print_func(f"{result_label}: {selected_date_str}")
            return selected_date_str
