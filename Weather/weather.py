import calendar
import requests
import os
import sys
import time
import psycopg2
import json
from psycopg2 import connect
from datetime import date, datetime, timedelta, UTC, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

"""
Henter ut nedbør- og solskinnsdata for 600 værstasjoner som er sør for Trondheim. 

TODO:
    Opprette DB-tabell for temperatur - temperature

Usage: 
    python Weather\\weather.py

Data-filer:
    PRECIPITATION_BASES_FILE
    SUNSHINE_BASES_FILE
    TEMPERATURE_BASES_FILE

    
    
JSON-responce example:
{
  "@context": "https://frost.met.no/schema",
  "@type": "ObservationResponse",
  "apiVersion": "v0",
  "license": "https://creativecommons.org/licenses/by/3.0/no/",
  "createdAt": "2025-08-27T11:01:39Z",
  "queryTime": 0.698,
  "currentItemCount": 1,
  "itemsPerPage": 1,
  "offset": 0,
  "totalItemCount": 1,
  "currentLink": "https://frost.met.no/observations/v0.jsonld?sources=SN27406&referencetime=2025-08-27T11%3A00%3A00Z&elements=sum(precipitation_amount%20PT1H)",
  "data": [
    {
      "sourceId": "SN27406:0",
      "referenceTime": "2025-08-27T11:00:00.000Z",
      "observations": [
        {
          "elementId": "sum(precipitation_amount PT1H)",
          "value": 19.4,
          "unit": "mm",
          "timeOffset": "PT0H",
          "timeResolution": "PT1H",
          "timeSeriesId": 0,
          "performanceCategory": "C",
          "exposureCategory": "2",
          "qualityCode": 0
        }
      ]
    }
  ]
}
"""

# Correctly add the Utils directory to the Python path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.append(parent_dir)

from Utils import paths, utils
from database.config import load_config
from dotenv import load_dotenv; load_dotenv(paths.repo_path(".env"))

# API credentials (minimal)
CLIENT_ID = os.getenv("FROST_API_KEY")  # expects key in .env or environment
if not CLIENT_ID:
    print("⚠️  Missing FROST_API_KEY in environment/.env")

# Load weather station data
precipitation_bases = utils.load_json(paths.PRECIPITATION_BASES_FILE)["data"]
sunshine_bases = utils.load_json(paths.SUNSHINE_BASES_FILE)["data"]
temperature_bases = utils.load_json(paths.TEMPERATURE_BASES_FILE)["data"]

station_ids = []
stations = []

DEFAULT_WEATHER_YEAR = 2026

try:
    OSLO_TZ = ZoneInfo("Europe/Oslo")
except ZoneInfoNotFoundError:
    # Keep the workflow usable even if the local tz database is unavailable.
    OSLO_TZ = timezone(timedelta(hours=1))
# station_coordinates = []

def get_stations():
    """Get weather stations south of Trondheim (latitude < 64.0)"""
    errors = []
    for base in precipitation_bases:
        if 'geometry' in base and base['geometry']['coordinates'][-1] < 64.0:
            stations.append({
                'id': base['id'],
                'coordinates': base['geometry']['coordinates']
            })
            station_ids.append(base['id'])
            # station_coordinates.append(base['geometry']['coordinates'])
        else:
            errors.append(base)

    print(f"Loaded {len(station_ids)} weather stations south of Trondheim")
    return station_ids, stations

baseID_list , stations = get_stations()


def format_weather_date(day: int, month: int, year: int = DEFAULT_WEATHER_YEAR) -> str:
    """Validate and format a weather date as DD.MM.YYYY."""
    return datetime(year, month, day).strftime("%d.%m.%Y")


def get_default_weather_picker_date(current_date: date | None = None) -> date:
    """Return the default 2026 weather date, seeded from today's local month/day."""
    today = current_date or datetime.now(OSLO_TZ).date()
    day = min(today.day, calendar.monthrange(DEFAULT_WEATHER_YEAR, today.month)[1])
    return date(DEFAULT_WEATHER_YEAR, today.month, day)


DEFAULT_WEATHER_PICKER_DATE = get_default_weather_picker_date()
DEFAULT_WEATHER_MONTH = DEFAULT_WEATHER_PICKER_DATE.month
DEFAULT_WEATHER_DAY = DEFAULT_WEATHER_PICKER_DATE.day
DEFAULT_WEATHER_DATE = DEFAULT_WEATHER_PICKER_DATE.strftime("%d.%m.%Y")


def clear_cli_screen() -> None:
    """Clear the active terminal window when interactive navigation is in use."""
    os.system("cls" if os.name == "nt" else "clear")


def prompt_for_numeric_choice(
    prompt: str,
    *,
    minimum: int,
    maximum: int,
    default: int,
    input_func=input,
    print_func=print,
) -> int:
    """Read a numeric choice from the CLI with range validation."""
    while True:
        raw_value = input_func(f"{prompt} [{minimum}-{maximum}] (default {default}): ").strip()
        if not raw_value:
            return default
        if raw_value.isdigit():
            value = int(raw_value)
            if minimum <= value <= maximum:
                return value
        print_func(f"Please enter a number between {minimum} and {maximum}.")


def move_weather_date(selected_date: date, direction: str) -> date:
    """Move the selected date within 2026 using arrow-key style directions."""
    delta_days = {
        "left": -1,
        "right": 1,
        "up": -7,
        "down": 7,
    }.get(direction, 0)
    moved_date = selected_date + timedelta(days=delta_days)
    if moved_date.year < DEFAULT_WEATHER_YEAR:
        return date(DEFAULT_WEATHER_YEAR, 1, 1)
    if moved_date.year > DEFAULT_WEATHER_YEAR:
        return date(DEFAULT_WEATHER_YEAR, 12, 31)
    return moved_date


def build_weather_date_picker_lines(selected_date: date) -> list[str]:
    """Build a simple month calendar with the selected day highlighted."""
    month_calendar = calendar.Calendar(firstweekday=0)
    lines = [
        f"Weather date picker ({DEFAULT_WEATHER_YEAR})",
        "Use arrow keys: left/right = day, up/down = week.",
        "Press Enter to confirm the selected date.",
        "",
        f"{calendar.month_name[selected_date.month]} {DEFAULT_WEATHER_YEAR}".center(28),
        "Mo  Tu  We  Th  Fr  Sa  Su",
    ]

    for week in month_calendar.monthdayscalendar(DEFAULT_WEATHER_YEAR, selected_date.month):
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


def render_weather_date_picker(selected_date: date, print_func=print) -> None:
    """Render the interactive weather date picker."""
    for line in build_weather_date_picker_lines(selected_date):
        print_func(line)


def read_weather_datepicker_key() -> str | None:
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
    return ""


def prompt_for_weather_date_fallback(input_func=input, print_func=print) -> str:
    """Fallback prompt for environments where arrow-key navigation is unavailable."""
    default_date = get_default_weather_picker_date()
    print_func(f"Weather date picker ({DEFAULT_WEATHER_YEAR})")
    print_func("Select a month:")
    for month_number in range(1, 13):
        print_func(f"  {month_number:>2}. {calendar.month_name[month_number]}")

    month = prompt_for_numeric_choice(
        "Month",
        minimum=1,
        maximum=12,
        default=default_date.month,
        input_func=input_func,
        print_func=print_func,
    )

    days_in_month = calendar.monthrange(DEFAULT_WEATHER_YEAR, month)[1]
    print_func("")
    print_func(calendar.month(DEFAULT_WEATHER_YEAR, month).rstrip())
    day = prompt_for_numeric_choice(
        "Day",
        minimum=1,
        maximum=days_in_month,
        default=min(default_date.day, days_in_month),
        input_func=input_func,
        print_func=print_func,
    )

    selected_date = format_weather_date(day=day, month=month)
    print_func(f"Using weather date: {selected_date}")
    return selected_date


def prompt_for_weather_date(input_func=input, print_func=print, key_reader=None, clear_func=None) -> str:
    """Prompt the user to choose a 2026 date with arrow keys when possible."""
    interactive_available = key_reader is not None or (os.name == "nt" and sys.stdin.isatty())
    if not interactive_available:
        return prompt_for_weather_date_fallback(input_func=input_func, print_func=print_func)

    resolved_key_reader = key_reader or read_weather_datepicker_key
    resolved_clear_func = clear_func or clear_cli_screen

    selected_date = get_default_weather_picker_date()

    while True:
        resolved_clear_func()
        render_weather_date_picker(selected_date, print_func=print_func)
        key = resolved_key_reader()
        if key in {"left", "right", "up", "down"}:
            selected_date = move_weather_date(selected_date, key)
            continue
        if key in {"enter", "escape"}:
            selected_date_str = selected_date.strftime("%d.%m.%Y")
            print_func(f"Using weather date: {selected_date_str}")
            return selected_date_str

def sun_bases() -> int:
    """Print and return total count of sunshine bases (no per-base detail)."""
    total = len(sunshine_bases)
    print(f"Total sunshine bases: {total}")
    return total



def create_table_with_date():
    """Creates the 'rain_observations' table with today's date if it does not exist."""
    config = load_config()
    config['sslmode'] = 'disable'  # Ensure SSL doesn't block the connection

    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS rain_observations (
        id SERIAL PRIMARY KEY,
        source_id TEXT NOT NULL,
        coordinates GEOMETRY(Point, 4326) NOT NULL,
        value DOUBLE PRECISION NOT NULL,
        unit TEXT NOT NULL,
        reference_time TIMESTAMP NOT NULL,
        time_resolution TEXT,
        time_offset TEXT,
        quality_code INT
    );
    """
    create_sunshine_table_sql = f"""
    CREATE TABLE IF NOT EXISTS sunshine_last_24 (
        id SERIAL PRIMARY KEY,
        source_id TEXT NOT NULL,
        coordinates GEOMETRY(Point, 4326) NOT NULL,
        value DOUBLE PRECISION NOT NULL,
        unit TEXT NOT NULL,
        reference_time TIMESTAMP NOT NULL,
        time_resolution TEXT,
        time_offset TEXT,
        quality_code INT
    );
    """
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE EXTENSION IF NOT EXISTS postgis;")  # Ensure PostGIS is enabled
                cur.execute(create_table_sql)
                cur.execute(create_sunshine_table_sql)
                conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print(f"❌ Database error while creating table: {error}")

def save_rain_observations_to_db(observations):
    """Save rain observations to the database"""
    config = load_config()
    config['sslmode'] = 'disable'  # Ensure SSL doesn't block the connection

    insert_sql = f"""
    INSERT INTO rain_observations (
        source_id, coordinates, value, unit, reference_time, time_resolution, time_offset, quality_code
    ) VALUES (%s, ST_SetSRID(ST_GeomFromText(%s), 4326), %s, %s, %s, %s, %s, %s);
    """
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                for observation in observations:
                    cur.execute(insert_sql, (
                        observation['sourceId'],
                        f"POINT({observation['coordinates'][0]} {observation['coordinates'][1]})",
                        observation['value'],
                        observation['unit'],
                        observation['referenceTime'],
                        observation['timeResolution'],
                        observation['timeOffset'],
                        observation['qualityCode']
                    ))
                conn.commit()
        print("✅ Rain observations inserted successfully.")
    except (Exception, psycopg2.DatabaseError) as error:
        print(f"❌ Database error while inserting data: {error}")

def save_sunshine_observations_to_db(observations):
    """Save sunshine observations to the sunshine_last_24 table."""
    if not observations:
        return
    config = load_config()
    config['sslmode'] = 'disable'

    insert_sql = """
    INSERT INTO sunshine_last_24 (
        source_id, coordinates, value, unit, reference_time, time_resolution, time_offset, quality_code
    ) VALUES (%s, ST_SetSRID(ST_GeomFromText(%s), 4326), %s, %s, %s, %s, %s, %s);
    """

    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                for observation in observations:
                    cur.execute(insert_sql, (
                        observation['sourceId'],
                        f"POINT({observation['coordinates'][0]} {observation['coordinates'][1]})",
                        observation['value'],
                        observation['unit'],
                        observation['referenceTime'],
                        observation.get('timeResolution'),
                        observation.get('timeOffset'),
                        observation.get('qualityCode'),
                    ))
                conn.commit()
        print("✅ Sunshine observations inserted successfully.")
    except (Exception, psycopg2.DatabaseError) as error:
        print(f"❌ Database error while inserting sunshine data: {error}")

def get_rain_observations(batch, date_str: str = DEFAULT_WEATHER_DATE):
    """Fetch hourly rain observations for a given day for a batch of stations.

    Uses an interval referencetime covering the entire day so that the returned
    entries contain the actual hour in entry['referenceTime'] when precipitation
    occurred. Primary query uses aggregated element
    sum(precipitation_amount PT1H); fallback fetches raw hourly values.
    """
    endpoint = 'https://frost.met.no/observations/v0.jsonld'

    # Build the full requested local-day interval for Frost.
    try:
        # Interpret the provided date as a local Oslo day.
        day = datetime.strptime(date_str, "%d.%m.%Y").replace(tzinfo=OSLO_TZ)
    except ValueError:
        # If date is wrong, nothing to do
        return
    start_time = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end_time = start_time + timedelta(days=1)
    # Use the resolved local Oslo offset in the interval.
    reference_interval = f"{start_time.isoformat()}/{end_time.isoformat()}"

    # Station metadata lookup for coordinates
    station_lookup = {station['id']: station for station in stations}

    # Prepare primary and fallback params
    primary_params = {
        'sources': ','.join(batch),
        'elements': 'sum(precipitation_amount PT1H)',  # hourly sums
        'referencetime': reference_interval,
        'qualities': '0,1'
    }
    fallback_params = {
        'sources': ','.join(batch),
        'elements': 'precipitation_amount',  # raw hourly
        'referencetime': reference_interval,
        'timeresolutions': 'PT1H',
        'qualities': '0,1'
    }

    def run(params):
        r = requests.get(endpoint, params=params, auth=(CLIENT_ID or '', CLIENT_ID or ''))
        r.raise_for_status()
        return r.json()

    try:
        try:
            json_response = run(primary_params)
        except requests.exceptions.HTTPError as he:
            # If primary fails (e.g., 400), try fallback
            try:
                json_response = run(fallback_params)
            except Exception:
                raise he

        if 'data' not in json_response:
            print("No data returned for batch:", batch)
            return

        data = json_response['data']
        # print(f"Data retrieved from Frost API for {len(batch)} stations in interval {reference_interval}")

        missing_stations = []
        observations = []
        for entry in data:
            # Frost often returns like "SN12345:0"; keep the part before ':'
            source_id = entry.get('sourceId', '').split(':')[0] or entry.get('sourceId', '')[:-2]
            station = station_lookup.get(source_id)
            if not station:
                missing_stations.append(source_id)
                # Keep going; we just can't build coordinates
                continue

            for observation in entry.get('observations', []):
                val = observation.get('value')
                if val is None or float(val) <= 0:
                    continue
                # Convert returned referenceTime (likely UTC/Z) to local Oslo naive datetime for DB.
                ref_iso = entry.get('referenceTime')
                local_ref_dt = None
                if ref_iso:
                    try:
                        parsed = datetime.fromisoformat(ref_iso.replace('Z', '+00:00'))
                        # Shift to local Oslo time and drop tzinfo for TIMESTAMP column.
                        local_ref_dt = (parsed.astimezone(OSLO_TZ)).replace(tzinfo=None)
                    except Exception:
                        # Fallback: try naive parse or default to start_time
                        try:
                            local_ref_dt = datetime.fromisoformat(ref_iso[:19]).replace(tzinfo=None)
                        except Exception:
                            local_ref_dt = start_time.replace(tzinfo=None)
                observations.append({
                    'sourceId': source_id,
                    'coordinates': station['coordinates'],
                    'value': float(val),
                    'unit': observation.get('unit'),
                    'referenceTime': local_ref_dt,
                    'timeResolution': observation.get('timeResolution'),
                    'timeOffset': observation.get('timeOffset'),
                    'qualityCode': observation.get('qualityCode')
                })

        if missing_stations:
            print(f"Missing stations: {missing_stations}")

        if observations:
            save_rain_observations_to_db(observations)

    except requests.exceptions.RequestException as e:
        print(f"Error fetching data: {e}")
        return

def batch_sources(sources, batch_size=50):
    """Helper function to split sources into batches of batch_size"""
    for i in range(0, len(sources), batch_size):
        yield sources[i:i + batch_size]


def get_precipitation_last_day(date_str: str = DEFAULT_WEATHER_DATE, batch_size: int = 50) -> list[str]:
    """Return a list of station IDs that registered precipitation on the given date.

    - Queries Frost API with elements=sum(precipitation_amount P1D) for all precipitation stations
    - Returns a list like ["SN47230", "SN23670", ...] for stations with value > 0 on that date

    Args:
        date_str: Date in format DD.MM.YYYY (e.g., "01.01.2026").
        batch_size: Number of sources per API call.

    Returns:
        List[str]: Station IDs with precipitation > 0 for the specified date. Empty list on error/no data.
    """
    try:
        # Treat the requested date as a local Oslo day.
        day = datetime.strptime(date_str, "%d.%m.%Y").replace(tzinfo=OSLO_TZ)
    except ValueError:
        # Invalid date format -> no results
        return []

    start_time = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end_time = start_time + timedelta(days=1)
    # Include the resolved local Oslo offset explicitly.
    reference_interval = f"{start_time.isoformat()}/{end_time.isoformat()}"

    endpoint = 'https://frost.met.no/observations/v0.jsonld'

    # Quick exit if no known stations
    if not baseID_list:
        return []

    stations_with_precip: set[str] = set()

    def process_batch(batch):
        params = {
            'sources': ','.join(batch),
            'elements': 'sum(precipitation_amount P1D)',
            'referencetime': reference_interval,
            'qualities': '0,1'
        }
        try:
            r = requests.get(endpoint, params=params, auth=(CLIENT_ID or '', CLIENT_ID or ''))
            r.raise_for_status()
            js = r.json()
        except requests.exceptions.RequestException:
            return

        for entry in js.get('data', []):
            # Example sourceId: "SN12345:0" -> keep before ':'
            base_id = entry.get('sourceId', '').split(':')[0]
            for o in entry.get('observations', []):
                val = o.get('value')
                if val is None:
                    continue
                if float(val) > 0:
                    stations_with_precip.add(base_id)
                    # no need to keep summing; presence is enough
                    break

    # Iterate all stations in batches
    for batch in batch_sources(baseID_list, batch_size=batch_size):
        process_batch(batch)
        time.sleep(0.1)

    # Return in the original baseID_list order (stable, readable)
    return [sid for sid in baseID_list if sid in stations_with_precip]


def fetch_sunshine_duration_last_24h(date_str: str = DEFAULT_WEATHER_DATE, batch_size: int = 50):
    """Fetch sunshine duration for a specific date for all sunshine bases and print a summary table.

    Strategy:
        1) Primary request uses elements=sum(duration_of_sunshine PT1H) letting the element expression define aggregation.
        2) On 400 errors for a batch, fallback to raw element duration_of_sunshine with explicit timeresolutions=PT1H then sum client-side.

    Notes:
        - Uses timezone-aware Oslo datetimes.
        - Prints debug info when a batch fails to aid troubleshooting.
    """
    endpoint = 'https://frost.met.no/observations/v0.jsonld'
    day = datetime.strptime(date_str, "%d.%m.%Y").replace(tzinfo=OSLO_TZ)
    start_time = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end_time = start_time + timedelta(days=1)
    # Frost accepts ISO8601 intervals with local offsets.
    reference_interval = f"{start_time.isoformat()}/{end_time.isoformat()}"

    # Collect source IDs from sunshine bases
    sunshine_ids = [b.get('id') for b in sunshine_bases if b.get('id')]
    if not sunshine_ids:
        print("No sunshine station IDs found.")
        return

    agg: dict[str, dict] = {}
    sunshine_rows: list[dict] = []

    def do_batch(batch):
        # First attempt: aggregated element expression + ISO8601 timeResolution
        primary_params = {
            'sources': ','.join(batch),
            'elements': 'sum(duration_of_sunshine PT1H)',  # aggregated hourly sums
            'referencetime': reference_interval,
        }
        fallback_params = {
            'sources': ','.join(batch),
            'elements': 'duration_of_sunshine',  # raw hourly values
            'referencetime': reference_interval,
            'timeresolutions': 'PT1H'
        }

        def run(params, label):
            try:
                r = requests.get(endpoint, params=params, auth=(CLIENT_ID or '', CLIENT_ID or ''))
                r.raise_for_status()
                return r.json(), None
            except requests.exceptions.HTTPError as he:
                # Capture error body for debugging
                body = None
                try:
                    body = r.json()
                except Exception:
                    body = r.text if 'r' in locals() else ''
                return None, (he, body, label, params)
            except requests.exceptions.RequestException as e:
                return None, (e, None, label, params)

        js, err = run(primary_params, 'primary')
        if err:
            # Log and fallback
            exc, body, _label, params_dbg = err
            print(f"Primary request failed for batch {batch[0]}..{batch[-1]}: {exc} | params={params_dbg} | body={body}")
            js, err = run(fallback_params, 'fallback')
            if err:
                exc2, body2, _label2, params_dbg2 = err
                print(f"Fallback request failed for batch {batch[0]}..{batch[-1]}: {exc2} | params={params_dbg2} | body={body2}")
                return

        data = js.get('data', [])

        for entry in data:
            # Robust base ID parsing: handle formats like "SN12345:0"
            sid_full = entry.get('sourceId', '')
            source_id = sid_full.split(':')[0] if ':' in sid_full else sid_full[:-2]
            # Find coordinates from sunshine_bases
            coords = None
            # Precompute lookup for better performance if needed; small list ok here
            for b in sunshine_bases:
                if b.get('id') == source_id:
                    coords = b.get('geometry', {}).get('coordinates')
                    break
            # Convert referenceTime to local naive datetime for DB (like rain)
            ref_iso = entry.get('referenceTime')
            local_ref_dt = None
            if ref_iso:
                try:
                    parsed = datetime.fromisoformat(ref_iso.replace('Z', '+00:00'))
                    local_ref_dt = (parsed.astimezone(OSLO_TZ)).replace(tzinfo=None)
                except Exception:
                    try:
                        local_ref_dt = datetime.fromisoformat(ref_iso[:19]).replace(tzinfo=None)
                    except Exception:
                        local_ref_dt = datetime.now(OSLO_TZ).replace(tzinfo=None)
            for o in entry.get('observations', []):
                val = o.get('value')
                unit = (o.get('unit') or '').strip().lower()
                if val is None:
                    continue
                # Normalize to seconds
                seconds = None
                try:
                    if unit in ("minute", "minutes", "min"):
                        seconds = float(val) * 60.0
                    elif unit in ("second", "seconds", "s"):
                        seconds = float(val)
                    else:
                        # Unknown unit, assume seconds to avoid crashing
                        seconds = float(val)
                except Exception:
                    continue

                rec = agg.setdefault(source_id, {'total_seconds': 0.0, 'count': 0})
                rec['total_seconds'] += seconds
                rec['count'] += 1

                # Save per-observation row for DB if we have coordinates
                if coords is not None and local_ref_dt is not None:
                    sunshine_rows.append({
                        'sourceId': source_id,
                        'coordinates': coords,
                        'value': float(val),  # store original unit value
                        'unit': o.get('unit'),
                        'referenceTime': local_ref_dt,
                        'timeResolution': o.get('timeResolution'),
                        'timeOffset': o.get('timeOffset'),
                        'qualityCode': o.get('qualityCode'),
                    })

    for i in range(0, len(sunshine_ids), batch_size):
        do_batch(sunshine_ids[i:i + batch_size])
        time.sleep(0.1)

    if not agg:
        print("No sunshine data retrieved in last 24h.")
        return

    # Insert sunshine rows into DB (only sunshine_bases)
    if sunshine_rows:
        save_sunshine_observations_to_db(sunshine_rows)

    # # Build table
    # headers = ["Station", "ObsCount", "Total (sec)", "Total (min)"]
    # rows = []
    # for sid, rec in sorted(agg.items()):
    #     total_sec = rec.get('total_seconds', 0.0)
    #     rows.append([
    #         sid,
    #         str(rec['count']),
    #         f"{total_sec:.0f}",
    #         f"{(total_sec/60):.2f}"
    #     ])

    # col_widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    # sep = '+' + '+'.join('-'*(w+2) for w in col_widths) + '+'
    # def fmt_row(cells):
    #     return '| ' + ' | '.join(cells[i].ljust(col_widths[i]) for i in range(len(cells))) + ' |'

    # # print(f"Sunshine duration for {date_str} (local Oslo interval {reference_interval})")
    # print(sep)
    # print(fmt_row(headers))
    # print(sep)
    # for r in rows:
    #     print(fmt_row(r))
    # print(sep)
    # print(f"Stations with data: {len(rows)} / {len(sunshine_ids)}")

def print_hourly_precip_for_one_station(date_str: str = DEFAULT_WEATHER_DATE) -> None:
    """Print all hourly precipitation entries for the first station that had precipitation.

    Picks the first station from get_precipitation_last_day(date_str) and prints each
    hourly observation (referenceTime, value, unit, qualityCode, timeResolution, timeOffset).
    """
    ids = get_precipitation_last_day(date_str)
    if not ids:
        print(f"No stations with precipitation on {date_str}.")
        return
    station_id = ids[0]

    # Optional: coordinates for context
    coord = None
    for s in stations:
        if s.get('id') == station_id:
            coord = s.get('coordinates')
            break

    try:
        day = datetime.strptime(date_str, "%d.%m.%Y").replace(tzinfo=OSLO_TZ)
    except ValueError:
        print(f"Invalid date format: {date_str}")
        return

    start_time = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end_time = start_time + timedelta(days=1)
    reference_interval = f"{start_time.isoformat()}/{end_time.isoformat()}"

    endpoint = 'https://frost.met.no/observations/v0.jsonld'
    primary_params = {
        'sources': station_id,
        'elements': 'sum(precipitation_amount PT1H)',  # aggregated hourly sums
        'referencetime': reference_interval,
        'qualities': '0,1'
    }
    fallback_params = {
        'sources': station_id,
        'elements': 'precipitation_amount',          # raw hourly
        'referencetime': reference_interval,
        'timeresolutions': 'PT1H',
        'qualities': '0,1'
    }

    def run(params):
        r = requests.get(endpoint, params=params, auth=(CLIENT_ID or '', CLIENT_ID or ''))
        r.raise_for_status()
        return r.json()

    try:
        # First attempt: aggregated hourly sums
        js = run(primary_params)
    except requests.exceptions.HTTPError as he:
        # Fallback to raw hourly
        try:
            js = run(fallback_params)
        except Exception:
            print(f"Error fetching precipitation for {station_id}: {he}")
            return

    data = js.get('data', [])
    if not data:
        print(f"No hourly data for {station_id} on {date_str}.")
        return

    print(f"Hourly precipitation for station {station_id} on {date_str} (local Oslo time)")
    if coord:
        print(f"Coordinates: ({coord[0]}, {coord[1]})")
    print("Time, Value, Unit, Quality, TimeResolution, TimeOffset")

    rows = 0
    for entry in data:
        ref_time_iso = entry.get('referenceTime')
        # Convert to local (+02:00) for printing
        try:
            ref_time_local = datetime.fromisoformat(ref_time_iso.replace('Z', '+00:00')).astimezone(OSLO_TZ).isoformat()
        except Exception:
            ref_time_local = ref_time_iso
        for o in entry.get('observations', []):
            val = o.get('value')
            unit = o.get('unit')
            q = o.get('qualityCode')
            tres = o.get('timeResolution')
            toff = o.get('timeOffset')
            print(f"{ref_time_local}, {val}, {unit}, {q}, {tres}, {toff}")
            rows += 1

    print(f"Total hourly records: {rows}")

def main(date_str: str | None = None):
    """Run the interactive weather workflow for a selected 2026 date."""
    selected_date = date_str or prompt_for_weather_date()
    create_table_with_date()

    # Iterate over batches and fetch observations
    # for batch in batch_sources(baseID_list, batch_size=50):
    #     get_rain_observations(batch)
    #     time.sleep(0.1)  # Optional: Add a delay to avoid overwhelming the API
        
    # sun_bases()
    fetch_sunshine_duration_last_24h(selected_date)
    
    ids = get_precipitation_last_day(selected_date)
    # print(f"Weatherstations that has registered percipitation 24.08: {len(ids)}: {ids}")
    for batch in batch_sources(ids, batch_size=50):
        get_rain_observations(batch, selected_date)
        time.sleep(0.1)

    # Print detailed hourly precipitation for a single station
    # print_hourly_precip_for_one_station("27.08.2025")
        
    print(f"Done fetching weather data for {selected_date}.")

if __name__ == "__main__":
    main()
