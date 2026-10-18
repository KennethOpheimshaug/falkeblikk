try:
    from .fr_api_compat import FlightRadar24API
except ImportError:
    from fr_api_compat import FlightRadar24API
from datetime import datetime, timedelta, timezone
from dateutil import tz
from prettytable import PrettyTable
from progress.spinner import Spinner
import contextlib
import time
import sys
import os
import threading
import psycopg2
from requests.exceptions import ReadTimeout, ConnectionError
import backoff
from typing import Dict, List, Optional, Tuple, Any

# The FlightRadarAPI SDK talks over curl_cffi, so its timeouts are curl_cffi exceptions,
# not requests ones. Retry on both or the backoff decorator below never fires.
try:
    from curl_cffi.requests.exceptions import (
        ConnectionError as CurlConnectionError,
        Timeout as CurlTimeout,
    )

    TRANSIENT_ERRORS: Tuple[type, ...] = (ReadTimeout, ConnectionError, CurlTimeout, CurlConnectionError)
except ImportError:
    TRANSIENT_ERRORS = (ReadTimeout, ConnectionError)

# Ensure the project root and its Utils folder are importable when running from Aircraft/
CURRENT_DIR = os.path.dirname(__file__)
ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, os.pardir))
UTILS_DIR = os.path.join(ROOT_DIR, 'Utils')
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
if UTILS_DIR not in sys.path:
    sys.path.insert(0, UTILS_DIR)
import paths
import utils
from database.config import load_config

start_time = time.time()

stop_collecting = threading.Event()
resume_collecting = threading.Event()
resume_collecting.set()  # Start in a collect-enabled state

# Load data
private_flights = utils.load_json(paths.LUFTFARTOYREGISTER_FILE)
norske_registreringsmerker = [flight['Registreringsmerke'] for flight in private_flights['data']]
icao_data = utils.load_json(paths.AIRCRAFT_CODES_FILE)
mikroflyregister = utils.load_json(paths.MIKROFLYREGISTER_FILE)
mikro_registreringsmerker = [flight['Registreringsmerke'][:6] for flight in mikroflyregister if 'Registreringsmerke' in flight]

luftambulanse_fartøy = [
    {
        'Kategori': flight.get('Kategori', None),
        'Type': flight.get('Type', None),
        'Registreringsmerke': flight.get('Registreringsmerke', None)
    }
    for flight in private_flights['data']
    if 'Norsk Luftambulanse AS' in flight.get('Operatør', '')
]

# Initialize FlightRadar24 API with longer timeout
fr_api = FlightRadar24API(timeout=30)  # Increased timeout to 30 seconds
norway_bounds = fr_api.get_bounds({'tl_y': 63.520434, 'tl_x': 4.589385, 'br_y': 58.08, 'br_x': 12.66})

@backoff.on_exception(backoff.expo, TRANSIENT_ERRORS, max_tries=3)
def get_flights_with_retry(api, bounds):
    """Get flights with retry logic for timeouts and connection errors."""
    try:
        return api.get_flights(bounds=bounds)
    except TRANSIENT_ERRORS as e:
        print(f"API call failed: {e}. Retrying...")
        raise  # Re-raise to trigger backoff

def get_live_flights() -> List[Any]:
    """Fetch current live flights within Norway bounds with retry; never raises, returns list."""
    try:
        return get_flights_with_retry(fr_api, norway_bounds) or []
    except Exception as e:
        print(f"Failed to get flights after retries: {e}")
        return []

# Initialize lists
microflights, flight_info_list, norwegian_flights, helicopters, ground_units, gliders, non_flights, jets, propellers, ufos, detail_errors = ([] for _ in range(11))
aircraft_type = ""
summary = "########## FLIGHT SUMMARY ##########\n"

def is_micro_registered(flight) -> bool:
    return utils.is_micro_registered_flight(flight, mikro_registreringsmerker)

def is_helicopter(flight) -> bool:
    return utils.is_helicopter_flight(flight)

def is_glider(flight) -> bool:
    return utils.is_glider_flight(flight)

def is_norwegian_registered(flight) -> bool:
    return utils.is_norwegian_registered_flight(flight, norske_registreringsmerker)

luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}

def is_real_flight(flight) -> bool:
    """True for airborne flights that aren't gliders or ground units."""
    return (
        getattr(flight, 'aircraft_code', None) != 'GRND'
        and getattr(flight, 'on_ground', 1) != 1
        and getattr(flight, 'altitude', 0) != 0
        and not is_glider(flight)
    )

def classify_engine(flight, icao_index: Dict[str, Dict[str, str]]) -> str:
    """Return engine type from ICAO index or 'ufo' if unknown."""
    return (icao_index.get(getattr(flight, 'aircraft_code', ''), {}) or {}).get('engine', 'ufo')

# real_flights = [flight for flight in flights if flight.aircraft_code != 'GRND' and flight.on_ground != 1 and flight.altitude != 0 and not is_glider(flight)]

# FlightRadar24's per-flight detail endpoint is rate limited far more aggressively than
# the zone feed. Asking for ~60 flights back to back earns HTTP 429 on nearly all of them,
# which is why every flight used to come back as 'Unknown Model' with no trail. Throttle
# the calls, cache them briefly (the tracking loop re-runs every second), and give up for
# a cooldown window once the API starts refusing, so a run degrades instead of stalling.
DETAIL_MIN_INTERVAL = float(os.getenv("FALKEBLIKK_FR24_DETAIL_INTERVAL", "0.6"))
DETAIL_CACHE_TTL = 60.0
DETAIL_COOLDOWN = 60.0
DETAIL_MAX_TRIES = 3

_detail_lock = threading.Lock()
_detail_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_detail_last_call = 0.0
_detail_cooldown_until = 0.0


def _is_rate_limited(error) -> bool:
    status = getattr(getattr(error, "response", None), "status_code", None)
    return status == 429 or "429" in str(error)


def fetch_flight_details(flight) -> Dict[str, Any]:
    """Return FR24 detail payload for ``flight``, or {} when the API will not serve it.

    Never raises: callers treat {} as "details unavailable" and fall back to feed data.
    """
    global _detail_last_call, _detail_cooldown_until

    flight_id = getattr(flight, "id", None)
    now = time.monotonic()

    with _detail_lock:
        cached = _detail_cache.get(flight_id) if flight_id else None
        if cached and now - cached[0] < DETAIL_CACHE_TTL:
            return cached[1]
        if now < _detail_cooldown_until:
            return {}

    for attempt in range(DETAIL_MAX_TRIES):
        with _detail_lock:
            wait = DETAIL_MIN_INTERVAL - (time.monotonic() - _detail_last_call)
            if wait > 0:
                time.sleep(wait)
            _detail_last_call = time.monotonic()

        try:
            details = fr_api.get_flight_details(flight) or {}
        except Exception as error:
            if not _is_rate_limited(error):
                raise
            if attempt < DETAIL_MAX_TRIES - 1:
                time.sleep(2 ** (attempt + 1))
                continue
            with _detail_lock:
                _detail_cooldown_until = time.monotonic() + DETAIL_COOLDOWN
            print(
                f"FlightRadar24 detail endpoint is rate limiting; "
                f"skipping details for {DETAIL_COOLDOWN:.0f}s."
            )
            return {}

        if not isinstance(details, dict):
            return {}
        if flight_id:
            with _detail_lock:
                _detail_cache[flight_id] = (time.monotonic(), details)
        return details

    return {}


def get_flight_details(flight):
    try:
        details = fetch_flight_details(flight)
    except Exception as e:
        return handle_flight_detail_error(flight, e)

    return process_flight_details(flight, details)

def handle_flight_detail_error(flight, error):
    datetime_utc = datetime.fromtimestamp(flight.time)
    local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
    print(f'Error occurred while getting flight details: {error}. Flight {flight}')
    flight_info = create_flight_info(flight, 'Unknown Model', local_time, 'N/A')
    detail_errors.append(flight_info)
    return flight_info

def get_path_last_10(trails: List[Dict[str, Any]]) -> str:
    """Create WKT LINESTRING/POINT from trail points in the last 10 minutes.

    Returns 'N/A' if there are no points in the time window.
    """
    if not trails:
        return 'N/A'

    cutoff = datetime.now(tz=timezone.utc) - timedelta(minutes=10)
    coords: List[str] = []
    for point in trails:
        ts = point.get('ts')
        if ts is None:
            continue
        if datetime.fromtimestamp(ts, tz=timezone.utc) >= cutoff:
            coords.append(f"{point['lng']} {point['lat']}")

    if len(coords) > 1:
        return f"LINESTRING({', '.join(coords)})"
    if len(coords) == 1:
        return f"POINT({coords[0]})"
    return 'N/A'

def process_flight_details(flight, details):
    datetime_utc = datetime.fromtimestamp(flight.time)
    local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
    model = details.get('aircraft', {}).get('model', {}).get('text', 'Unknown Model')
    trails = details.get('trail', [])
    timestamps = [trail['ts'] for trail in trails]

    if not timestamps:
        print(f'No timestamps found for flight {flight}.')
        return create_flight_info(flight, model, local_time, 'N/A')  # Pass 'N/A' for path_last_10
    
    # # Create LINESTRING from the last 10 minutes of trail data
    # path_last_10 = []
    # current_time = datetime.now(tz=timezone.utc)
    # ten_minutes_ago = current_time - timedelta(minutes=10)

    # for point in trails:
    #     timestamp = point["ts"]
    #     formatted_time = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime('%H:%M:%S')

    #     # Only write row if the timestamp is within the last 10 minutes
    #     if datetime.fromtimestamp(timestamp, tz=timezone.utc) >= ten_minutes_ago:
    #         # Append the point to the path_last_10 list
    #         path_last_10.append(f"{point['lng']} {point['lat']}")
    
    # # Create LINESTRING if we have multiple points
    # if len(path_last_10) > 1:
    #     path_last_10 = f"LINESTRING({', '.join(path_last_10)})"
    # elif len(path_last_10) == 1:
    #     # If only one point, create a POINT
    #     path_last_10 = f"POINT({path_last_10[0]})"
    # else:
    #     path_last_10 = 'N/A'

    path_last_10 = get_path_last_10(trails)

    return create_flight_info(flight, model, local_time, path_last_10)

def create_flight_info(flight, model, local_time, path_last_10):
    return {
        'flight_id': flight.id,
        'aircraft_code': flight.aircraft_code,
        'model': model,
        'coordinates': f'POINT({flight.longitude} {flight.latitude})',
        'heading': flight.heading,
        'altitude': flight.altitude,
        'groundspeed': flight.ground_speed,
        'registration': flight.registration,
        'timestamp': flight.time,
        'formatted_time': local_time,
        'path_last_10': path_last_10
    }

def retrieve_flight_info():
    try:
        print("🔍 Comparing live flights with database flights...")

        # Get all live flight IDs (fresh fetch)
        live_flight_ids = {flight.id for flight in get_live_flights() if getattr(flight, 'id', None)}
        print(f"✅ Live flights retrieved: {len(live_flight_ids)}")

        # Get the current time and calculate the time 10 minutes ago
        current_time = datetime.now()
        ten_minutes_ago = current_time - timedelta(minutes=10)

        # Get all flight IDs from the database within the last 10 minutes (inclusive of 10 minutes ago)
        config = load_config()
        config['sslmode'] = 'disable'
        with contextlib.closing(psycopg2.connect(**config)) as conn, conn:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT flight_id, coordinates
                    FROM trackingv2
                    WHERE timestamp BETWEEN %s AND %s
                """, (ten_minutes_ago, current_time))
                db_flight_data = cursor.fetchall()
                db_flight_ids = {row[0] for row in db_flight_data}
                print(f"✅ Database flights retrieved (last 10 minutes): {len(db_flight_ids)}")

        # Find flights in the database but not in live flights
        # Make logic so that it filters out flights are landed:
            # 1. Check coordinates for destination airport
            # 2. Check if the flight is near the airport
            # 3. Check if the height is decreasing in trail data
            # 4. Check if the flight is on ground (on_ground == 1)
        missing_flights = db_flight_ids - live_flight_ids
        if missing_flights:
            print(f"📋 Flights in the database but not in live flights ({len(missing_flights)}): {missing_flights}")

            # Save missing flights to the missing_flights table
            with contextlib.closing(psycopg2.connect(**config)) as conn, conn:
                with conn.cursor() as cursor:
                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS missing_flights (
                            flight_id VARCHAR(30) PRIMARY KEY,
                            timestamp TIMESTAMP DEFAULT NOW()
                        )
                    """)
                    for flight_id in missing_flights:
                        cursor.execute("""
                            INSERT INTO missing_flights (flight_id)
                            VALUES (%s)
                            ON CONFLICT (flight_id) DO NOTHING
                        """, (flight_id,))
                    conn.commit()
                    print(f"✅ Missing flights saved to the missing_flights table.")
        else:
            print("✅ All database flights are present in live flights.")

    except psycopg2.Error as db_error:
        print(f"❌ Database error while retrieving flight info: {db_error}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")

def snap_flight_info(prompt):
    stop_collecting.set()  # Stop collecting after processing
    resume_collecting.clear()  # Disable collecting until user resumes
    import collectICAO
    global aircraft_type
    aircraft_type = prompt
    allowed_categories = ['jet', 'helikopter', 'propeller', 'all']
    if aircraft_type not in allowed_categories:
        print(f"Invalid input: {aircraft_type}. Please enter 'jet', 'helikopter', 'propeller' or 'all.")
        return []
    
    todays_date = datetime.now().strftime("%d_%H%M")
    table_name = f"flight_{todays_date}"
    
    def ensure_snapshot_table(conn, name: str) -> None:
        with conn.cursor() as cursor:
            cursor.execute(f'''
                CREATE TABLE IF NOT EXISTS {name} (
                    flight_id VARCHAR(30) PRIMARY KEY,
                    coordinates GEOGRAPHY NOT NULL,
                    current_coordinates GEOGRAPHY NOT NULL,
                    aircraft_type VARCHAR(50) DEFAULT 'ufo',
                    heading INTEGER NOT NULL,
                    timestamp TIMESTAMP NOT NULL,
                    path_last_10 GEOGRAPHY
                );
            ''')
        conn.commit()

    def insert_snapshot_row(conn, name: str, data: Dict[str, Any], engine: str) -> None:
        with conn.cursor() as cursor:
            # The table name only has minute resolution, so two runs in the same minute
            # reuse it. Upsert instead of failing on the primary key, the way
            # Aircraft/handle_aircraft.py:snap_aircrafts already does.
            cursor.execute(f'''
                INSERT INTO {name}
                (flight_id, coordinates, current_coordinates, aircraft_type, heading, timestamp, path_last_10)
                VALUES (%s, ST_GeogFromText(%s), ST_GeogFromText(%s), %s, %s, %s, ST_GeogFromText(%s))
                ON CONFLICT (flight_id) DO UPDATE SET
                    coordinates = EXCLUDED.coordinates,
                    current_coordinates = EXCLUDED.current_coordinates,
                    aircraft_type = EXCLUDED.aircraft_type,
                    heading = EXCLUDED.heading,
                    timestamp = EXCLUDED.timestamp,
                    path_last_10 = EXCLUDED.path_last_10
            ''', (
                data['flight_id'],
                data['coordinates'],
                data['coordinates'],
                engine,
                data['heading'],
                datetime.fromtimestamp(data['timestamp']),
                data['path_last_10'] if data['path_last_10'] != 'N/A' else None
            ))
        conn.commit()

    snapshot_conn = None
    try:
        config = load_config()
        config['sslmode'] = 'disable'
        # One connection for the whole snapshot. Opening one per flight leaked a backend
        # per row, because psycopg2's connection context manager only ends the
        # transaction -- it never closes the socket.
        snapshot_conn = psycopg2.connect(**config)
        ensure_snapshot_table(snapshot_conn, table_name)
        print(f"Created new table: {table_name}")
    except psycopg2.Error as db_error:
        if snapshot_conn is not None:
            snapshot_conn.close()
        print(f"Database error while creating table: {db_error}")
        return []

    spinner = Spinner(f"Processing {aircraft_type} aircrafts ")
    for _ in range(30):
        spinner.next()
        time.sleep(0.1)
    global summary

    sanity_counter = 0
    try:
        for flight in get_live_flights():
            sanity_counter += 1

            if getattr(flight, 'aircraft_code', None) == 'GRND':
                ground_units.append(flight)
                continue
            if getattr(flight, 'on_ground', 1) == 1 or getattr(flight, 'altitude', 0) == 0:
                non_flights.append(flight)
                continue
            if is_glider(flight):
                gliders.append(flight)
                continue

            flight_data = get_flight_details(flight)
        

        
            # Get the current date and time
            current_datetime = datetime.now()
            formatted_datetime = current_datetime.strftime('%d%m%H%M')
            flight_data['qgis_timestamp'] = formatted_datetime

            if flight_data:
                # Kan legge til is_helicopter for flight.registration
                engine_type = icao_data.get(flight.aircraft_code, {}).get('engine')
                engine_categories = {
                    'helikopter': helicopters,
                    'jet': jets,
                    'propeller': propellers,
                }

                if aircraft_type == 'all' or engine_type == aircraft_type:
                    if engine_type in engine_categories:
                        already_added = any(f['flight_id'] == flight_data['flight_id'] for f in engine_categories[engine_type])
                        if not already_added and getattr(flight, 'on_ground', 1) == 0 and getattr(flight, 'altitude', 0) > 0:
                            flight_info_list.append(flight_data)
                            try:
                                insert_snapshot_row(snapshot_conn, table_name, flight_data, engine_type)
                            except psycopg2.Error as db_error:
                                snapshot_conn.rollback()
                                print(f"Database error while inserting data: {db_error}")
                        engine_categories[engine_type].append(flight_data)
                    else:
                        ufos.append(flight_data)
                        print(f"Unknown engine type '{engine_type}' found: {flight}")
                        if collectICAO.add_aircraft_code(flight_data['aircraft_code'], flight_data.get('model', 'N/A'), icao_data):
                            collectICAO.save_aircraft_codes(icao_data)
                        continue

                elif aircraft_type != engine_type:
                    continue

                else:
                    ufos.append(flight_data)
                    print("UFO found: ", flight)
                    if collectICAO.add_aircraft_code(flight_data['aircraft_code'], flight_data.get('model', 'N/A'), icao_data):
                        collectICAO.save_aircraft_codes(icao_data)
            else:
                print(f'Incomplete flight data for flight: {flight}')
                detail_errors.append(flight)

    finally:
        snapshot_conn.close()

    summary += f"User input: {aircraft_type}\n"
    summary += f"Aircraft counts: {sanity_counter}\n"

    def print_flight_info_table(flight_info_list):
        table = PrettyTable()
        table.field_names = ["Flight ID", "Aircraft Code", "Model", "Coordinates", "Heading", "Altitude", "Ground Speed", "Registration", "Timestamp", "Formatted Time", "Qgis_timestamp"]
        for flight in flight_info_list:
            table.add_row([
                flight['flight_id'],
                flight['aircraft_code'],
                flight['model'],
                flight['coordinates'],
                flight['heading'],
                flight['altitude'],
                flight['groundspeed'],
                flight['registration'],
                flight['timestamp'],
                flight['formatted_time'],
                flight['qgis_timestamp']
            ])

        print(table)

    # print_flight_info_table(flight_info_list)
    return flight_info_list

iteration = 1
tracking_data: Dict[str, List[str]] = {}

def collect_aircraft_coordinates():
    global norway_bounds
    global iteration
    global tracking_data
    import collectICAO
    icao_data = utils.load_json(paths.AIRCRAFT_CODES_FILE)

    try:
        # Get flights with retry logic
        flights = get_flights_with_retry(fr_api, norway_bounds)
        print("\n#####################################")
        print(f"Iteration: {iteration}")

        if tracking_data is None:
            tracking_data = {}

        for flight in flights:
            if not is_real_flight(flight):
                continue

            engine_type = icao_data.get(flight.aircraft_code, {}).get('engine', 'ufo')
            if engine_type == 'ufo':
                # Safely fetch and parse flight details, tolerating missing fields
                try:
                    flight_details = fetch_flight_details(flight)
                except Exception as e:
                    print(f"Failed to fetch details for {getattr(flight, 'id', 'unknown')}: {e}")
                    flight_details = {}

                identification = (flight_details.get("identification") or {})
                aircraft_info = (flight_details.get("aircraft") or {})
                airport_info = (flight_details.get("airport") or {})
                time_info = (flight_details.get("time") or {})
                scheduled_info = (time_info.get("scheduled") or {})
                status_info = (((flight_details.get("status") or {}).get("generic") or {}).get("status") or {})

                flight_number = ((identification.get("number") or {}).get("default")) or "N/A"
                callsign = identification.get("callsign") or "N/A"
                aircraft_model = ((aircraft_info.get("model") or {}).get("text")) or "Unknown Model"
                registration = aircraft_info.get("registration") or getattr(flight, 'registration', None) or "N/A"

                origin_dict = airport_info.get("origin") or None
                destination_dict = airport_info.get("destination") or None
                origin = (origin_dict or {}).get("name") or "Unknown Origin"
                destination = (destination_dict or {}).get("name") or "Unknown Destination"

                scheduled_departure = scheduled_info.get("departure")
                scheduled_arrival = scheduled_info.get("arrival")
                flight_status = status_info.get("text") or "N/A"

                # Add to UFO list
                print(f"UFO found: {flight_number} ({callsign}) - {aircraft_model} ({registration}) from {origin} to {destination}.")
                ufos.append(flight)
                print(f"Unknown aircraft code '{flight.aircraft_code}' encountered.")
                if collectICAO.add_aircraft_code(flight.aircraft_code, aircraft_model, icao_data):
                    collectICAO.save_aircraft_codes(icao_data)
                    print("UFO added to icao")

            flight_id = flight.id
            current_coordinates = f'POINT({flight.longitude} {flight.latitude})'

            if flight_id in tracking_data:
                if current_coordinates not in tracking_data[flight_id]:
                    tracking_data[flight_id].append(current_coordinates)
            else:
                tracking_data[flight_id] = [current_coordinates]

        iteration += 1
        return tracking_data
    except Exception as e:
        print(f"Error in collect_aircraft_coordinates: {e}")
        return tracking_data  # Return existing tracking data if there's an error
    
# TODO - make a function that get the flights that are in the area of the coordinates of previous flights.
# Excample:
    # Your point is 52°34'04.7"N 13°16'57.5"E from Google Maps and radius 2km
    # bounds = fr_api.get_bounds_by_point(52.567967, 13.282644, 2000)
    # flights = fr_api.get_flights(bounds = bounds)
        
        

def prepare_coordinates_string(coordinates: List[str]) -> str:
    if len(coordinates) == 1:
        return coordinates[0]
    return f"LINESTRING({', '.join(coord[6:-1] for coord in coordinates)})"

def get_local_time(timestamp: float) -> str:
    datetime_utc = datetime.fromtimestamp(timestamp)
    return datetime_utc.astimezone(tz.tzlocal()).strftime('%Y-%m-%d %H:%M:%S')

def insert_trackingv2_data(cursor, flight_id: str, coordinates_str: str, current_coordinates: str, aircraft_type: str, heading: int, timestamp: str) -> None:
    """
    Inserts or updates data in the trackingv2 table. If the flight_id exists, update the data.
    Otherwise, insert a new entry.
    """
    cursor.execute('''
        INSERT INTO trackingv2 (flight_id, coordinates, current_coordinates, aircraft_type, heading, timestamp)
        VALUES (%s, ST_GeogFromText(%s), ST_GeogFromText(%s), %s, %s, %s)
        ON CONFLICT (flight_id) DO UPDATE
        SET coordinates = EXCLUDED.coordinates,
            current_coordinates = EXCLUDED.current_coordinates,
            aircraft_type = EXCLUDED.aircraft_type,
            heading = EXCLUDED.heading,
            timestamp = EXCLUDED.timestamp;
    ''', (flight_id, coordinates_str, current_coordinates, aircraft_type, heading, timestamp))

def log_results(cursor) -> None:
    cursor.execute('SELECT COUNT(*) FROM tracking')
    total_entries = cursor.fetchone()[0]
    print(f"\nTotal entries in tracking table: {total_entries}")
    print("#####################################")

def save_tracking_data_to_db(tracking_data: Dict[str, List[str]]) -> None:
    try:
        config = load_config()
        config['sslmode'] = 'disable'
        # closing() is what actually returns the backend; this runs once a second, so
        # the plain context manager leaked a connection per iteration.
        with contextlib.closing(psycopg2.connect(**config)) as conn, conn:
            with conn.cursor() as cursor:
                # Clear the tracking table at the start of each iteration
                cursor.execute("TRUNCATE TABLE tracking")
                print("🔄 Tracking table cleared for new iteration.")

                # Get current flights
                current_flights = get_flights_with_retry(fr_api, norway_bounds)
                filtered_flights = [flight for flight in current_flights 
                                  if flight.aircraft_code != 'GRND' 
                                  and flight.on_ground != 1 
                                  and flight.altitude != 0 
                                  and not is_glider(flight)]

                # Update tracking data to only include current flights
                current_flight_ids = {flight.id for flight in filtered_flights}
                tracking_data = {flight_id: coords 
                               for flight_id, coords in tracking_data.items() 
                               if flight_id in current_flight_ids}
                
                print(f"🔄 Updating tracking data for {len(tracking_data)} flights.")
                retrieve_flight_info()

                # Process each flight
                for flight_id, coordinates in tracking_data.items():
                    if not isinstance(coordinates, list) or not coordinates:
                        continue
                    # Prepare coordinate data
                    current_coordinates = coordinates[-1]
                    coordinates_str = prepare_coordinates_string(coordinates)

                    # Get flight information
                    current_flight = next((f for f in filtered_flights if f.id == flight_id), None)
                    if current_flight is None:
                        print(f"⚠️ Flight ID {flight_id} not found in current flights.")
                        continue

                    # Update last known heading if valid
                    heading = current_flight.heading
                    aircraft_type = icao_data.get(current_flight.aircraft_code, {}).get('engine', 'ufo')

                    # Insert data into tracking table
                    cursor.execute('''
                        INSERT INTO tracking (flight_id, coordinates, current_coordinates, aircraft_type, heading)
                        VALUES (%s, ST_GeogFromText(%s), ST_GeogFromText(%s), %s, %s)
                    ''', (flight_id, coordinates_str, current_coordinates, aircraft_type, heading))

                    # Insert or update data in trackingv2
                    local_time = get_local_time(current_flight.time)
                    insert_trackingv2_data(cursor, flight_id, coordinates_str, current_coordinates, 
                                         aircraft_type, heading, local_time)

                # Notify QGIS and commit
                cursor.execute("NOTIFY qgis_channel, 'Layer updated';")
                conn.commit()

                # Log results
                log_results(cursor)

    except psycopg2.Error as db_error:
        print(f"❌ Database error: {db_error}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")

def continuous_save_to_db() -> None:
    """Continuously collect and save tracking data until stop flag is set."""
    while not stop_collecting.is_set():
        data = collect_aircraft_coordinates()
        if data:
            save_tracking_data_to_db(data)
        else:
            print("No tracking data to save at this time.")
        # keep cadence similar to previous inner loop
        time.sleep(1)

thread_db: threading.Thread | None = None


def start_continuous_save_to_db() -> threading.Thread:
    """Start (once) the background loop that saves tracking data to PostGIS.

    Deliberately not started at import time: ``database.insert`` imports this module,
    so an import-time thread would begin polling FlightRadar24 and writing to the
    database for anyone who merely imports it.
    """
    global thread_db
    if thread_db is not None and thread_db.is_alive():
        return thread_db
    thread_db = threading.Thread(target=continuous_save_to_db, daemon=True)
    thread_db.start()
    return thread_db

def generate_summary_and_write_files():
    summary = "########## FLIGHT SUMMARY ##########\n"
    summary += f"Jets: {len(jets)}\n"
    summary += f"Propellers: {len(propellers)}\n"
    summary += f"Helicopters: {len(helicopters)}\n"
    if len(ufos) > 0:
        summary += f"UFOs: {len(ufos)}\n"
        summary += f"UFO REGISTERED: {ufos}\n"
    summary += "#########################################\n"
    total_flights = len(jets) + len(propellers) + len(microflights) + len(helicopters) + len(ufos)
    summary += f"Total Flights: {total_flights}\n"
    summary += "#########################################\n"
    summary += f"Gliders: {len(gliders)}\n"
    summary += f"Ground Units: {len(ground_units)}\n"
    summary += f"Non-flights: {len(non_flights)}\n"
    summary += "#########################################\n"
    sanity_check = total_flights + len(non_flights) + len(ground_units) + len(gliders)
    summary += f"Sanity Check: {sanity_check}\n"
    summary += "#########################################\n"

    utils.write_to_file(paths.FLIGHTS_FILE, flight_info_list, f'Flight Info ({len(flight_info_list)})')
    utils.write_to_file(paths.NORWEGIAN_FLIGHTS, norwegian_flights, f'Norwegian Flights ({len(norwegian_flights)})')
    utils.write_to_file(paths.MICROFLIGHTS_FILE, microflights, f'Micro Flights ({len(microflights)})')
    utils.write_to_file(paths.GROUND_UNITS_FILE, ground_units, f'Ground Units ({len(ground_units)})')
    utils.write_to_file(paths.HELICOPTERS_FILE, helicopters, f'Helicopters ({len(helicopters)})')
    utils.write_to_file(paths.NONFLIGHTS_FILE, non_flights, f'Non flights ({len(non_flights)})')
    utils.write_to_file(paths.JETS_FILE, jets, f'Jets ({len(jets)})')
    utils.write_to_file(paths.PROPELLERS_FILE, propellers, f'Propellers ({len(propellers)})')
    utils.write_to_file(paths.UFOS_FILE, ufos, f'UFO`s ({len(ufos)})')
    utils.write_to_file(paths.GLIDERS_FILE, gliders, f'Gliders ({len(gliders)})')
    utils.write_to_file(paths.ERRORS_FILE, detail_errors, f'Detail_errors ({len(detail_errors)})')
    utils.write_to_summary(paths.SUMMARY_FILE, summary)
    print('Data written to output files')

def is_flight_nearing_airport(flight_details_data: Dict[str, Any]) -> bool:
    """
    Check if a flight is nearing an airport.

    :param flight_data: Dictionary containing flight details in the format of fullflightdata.json.
    :param airport_coordinates: A tuple (latitude, longitude) of the airport.
    :return: True if the flight is nearing the airport and descending, False otherwise.
    """
    from geopy.distance import geodesic

    # Extract flight coordinates and trail data
    flight_coordinates = (flight_details_data['trail'][-1]['lat'], flight_details_data['trail'][-1]['lng'])
    trail_data = flight_details_data['trail']
    destination = flight_details_data["airport"]["destination"]["position"]
    # Check if the flight is within a 10 km radius of the airport
    distance_to_airport = geodesic(flight_coordinates, destination).kilometers

    if distance_to_airport > 10:
        return False

    # Check if the altitude is decreasing over the last 5 trail points
    if len(trail_data) < 5:
        return False

    altitudes = [point['alt'] for point in trail_data[-5:]]

    if all(earlier > later for earlier, later in zip(altitudes, altitudes[1:])):
        return True

    return False
