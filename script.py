from FlightRadar24 import FlightRadar24API
from datetime import datetime, timedelta, timezone
from dateutil import tz
from prettytable import PrettyTable
from progress.spinner import Spinner
import time
import sys
import os
import threading
import psycopg2
from requests.exceptions import ReadTimeout, ConnectionError
import backoff

sys.path.append(os.path.join(os.path.dirname(__file__), 'Utils'))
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

@backoff.on_exception(backoff.expo, (ReadTimeout, ConnectionError), max_tries=3)
def get_flights_with_retry(api, bounds):
    """Get flights with retry logic for timeouts and connection errors."""
    try:
        return api.get_flights(bounds=bounds)
    except (ReadTimeout, ConnectionError) as e:
        print(f"API call failed: {e}. Retrying...")
        raise  # Re-raise to trigger backoff

# Get initial flights with retry
try:
    flights = get_flights_with_retry(fr_api, norway_bounds)
except Exception as e:
    print(f"Failed to get initial flights after retries: {e}")
    flights = []

# Initialize lists
microflights, flight_info_list, norwegian_flights, helicopters, helicopters_, ground_units, gliders, non_flights, jets, propellers, ufos, detail_errors = ([] for _ in range(12))
aircraft_type = ""
summary = "########## FLIGHT SUMMARY ##########\n"

# Lambda functions
is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker or flight.registration.startswith('LN-Y')
is_helicopter = lambda flight: flight.registration.startswith('LN-O')
is_glider = lambda flight: flight.registration.startswith('LN-G') or flight.aircraft_code == 'GLID'
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker
luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}

# real_flights = [flight for flight in flights if flight.aircraft_code != 'GRND' and flight.on_ground != 1 and flight.altitude != 0 and not is_glider(flight)]

def get_flight_details(flight):
    try:
        details = fr_api.get_flight_details(flight)
    except Exception as e:
        return handle_flight_detail_error(flight, e)

    return process_flight_details(flight, details)

def handle_flight_detail_error(flight, error):
    datetime_utc = datetime.fromtimestamp(flight.time)
    local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
    print(f'Error occurred while getting flight details: {error}. Flight {flight}')
    flight_info = {
        'flight_id': flight.id,
        'aircraft_code': flight.aircraft_code,
        'coordinates': f'POINT({flight.longitude} {flight.latitude})',
        'heading': flight.heading,
        'altitude': flight.altitude,
        'groundspeed': flight.ground_speed,
        'registration': flight.registration,
        'timestamp': flight.time,
        'formatted_time': local_time,
        'closest_timestamps_info': []
    }
    detail_errors.append(flight_info)
    return flight_info

def process_flight_details(flight, details):
    datetime_utc = datetime.fromtimestamp(flight.time)
    local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
    model = details.get('aircraft', {}).get('model', {}).get('text', 'Unknown Model')
    trails = details.get('trail', [])
    timestamps = [trail['ts'] for trail in trails]

    if not timestamps:
        print(f'No timestamps found for flight {flight}.')
        return create_flight_info(flight, model, local_time, [], 'N/A')  # Pass 'N/A' for path_last_10

    last_registered_timestamp = timestamps[0]
    first_registered_timestamp = timestamps[-1]
    flight_longer_than_10_minutes = last_registered_timestamp - first_registered_timestamp > 600
    
    # Create LINESTRING from the last 10 minutes of trail data
    path_last_10 = []
    # for trail in trails:
    #     if (last_registered_timestamp - trail['ts']) <= 600:
    #         # Extract just the coordinate values (longitude latitude)
    #         path_last_10.append(f"{trail['lng']} {trail['lat']}")
    current_time = datetime.now(tz=timezone.utc)
    ten_minutes_ago = current_time - timedelta(minutes=10)

    for point in trails:
        timestamp = point["ts"]
        formatted_time = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime('%H:%M:%S')

        # Only write row if the timestamp is within the last 10 minutes
        if datetime.fromtimestamp(timestamp, tz=timezone.utc) >= ten_minutes_ago:
            # Append the point to the path_last_10 list
            path_last_10.append(f"{point['lng']} {point['lat']}")
    
    # Create LINESTRING if we have multiple points
    if len(path_last_10) > 1:
        path_last_10 = f"LINESTRING({', '.join(path_last_10)})"
    elif len(path_last_10) == 1:
        # If only one point, create a POINT
        path_last_10 = f"POINT({path_last_10[0]})"
    else:
        path_last_10 = 'N/A'

    if not flight_longer_than_10_minutes:
        return create_flight_info(flight, model, local_time, get_closest_timestamps_info(trails, timestamps, last_registered_timestamp), path_last_10)

    return create_flight_info(flight, model, local_time, get_closest_timestamps_info(trails, timestamps, last_registered_timestamp, [300, 600, 900, 1200]), path_last_10)

def create_flight_info(flight, model, local_time, closest_timestamps_info, path_last_10):
    closest_five = f"POINT({closest_timestamps_info[300]['lng']} {closest_timestamps_info[300]['lat']})" if 300 in closest_timestamps_info else 'N/A'
    closest_ten = f"POINT({closest_timestamps_info[600]['lng']} {closest_timestamps_info[600]['lat']})" if 600 in closest_timestamps_info else 'N/A'
    closest_fifteen = f"POINT({closest_timestamps_info[900]['lng']} {closest_timestamps_info[900]['lat']})" if 900 in closest_timestamps_info else 'N/A'
    closest_twenty = f"POINT({closest_timestamps_info[1200]['lng']} {closest_timestamps_info[1200]['lat']})" if 1200 in closest_timestamps_info else 'N/A'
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
        'closest_timestamps_info': list(closest_timestamps_info.values()) if closest_timestamps_info else 'N/A',
        'closest_five': closest_five,
        'closest_ten': closest_ten,
        'closest_fifteen': closest_fifteen,
        'closest_twenty': closest_twenty,
        'path_last_10': path_last_10
    }

def get_closest_timestamps_info(trails, timestamps, last_registered_timestamp, intervals=[300, 600]):
    def get_closest_timestamp(target):
        return min(timestamps, key=lambda x: abs(x - target))

    def get_info_at_timestamp(timestamp):
        return [trail for trail in trails if trail['ts'] == timestamp]

    closest_timestamps = {interval: get_closest_timestamp(last_registered_timestamp - interval) for interval in intervals}
    closest_timestamps_info = {interval: get_info_at_timestamp(ts)[0] for interval, ts in closest_timestamps.items() if get_info_at_timestamp(ts)}
    return closest_timestamps_info

def retrieve_flight_info():
    try:
        print("🔍 Comparing live flights with database flights...")

        # Get all live flight IDs
        live_flight_ids = {flight.id for flight in flights}
        print(f"✅ Live flights retrieved: {len(live_flight_ids)}")

        # Get the current time and calculate the time 10 minutes ago
        current_time = datetime.now()
        ten_minutes_ago = current_time - timedelta(minutes=10)

        # Get all flight IDs from the database within the last 10 minutes (inclusive of 10 minutes ago)
        config = load_config()
        config['sslmode'] = 'disable'
        with psycopg2.connect(**config) as conn:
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
        missing_flights = db_flight_ids - live_flight_ids
        if missing_flights:
            print(f"📋 Flights in the database but not in live flights ({len(missing_flights)}): {missing_flights}")

            # Save missing flights to the missing_flights table
            with psycopg2.connect(**config) as conn:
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
    # TODO!!!
    # [X] Ta nåværende koordinater av fly
    # [X] Sortere på type fly
    # [] Finne hele trail på alle flyene i {table_name}
    # [] Kutte ut fra 10 minutter og utover fra snap
    # [] Legge det inn i {table_name}
    # [] 
    # []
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
    
    try:
        config = load_config()
        config['sslmode'] = 'disable'
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cursor:
                cursor.execute(f'''
                    CREATE TABLE IF NOT EXISTS {table_name} (
                        flight_id VARCHAR(30) PRIMARY KEY,
                        coordinates GEOGRAPHY NOT NULL,
                        current_coordinates GEOGRAPHY NOT NULL,
                        aircraft_type VARCHAR(50) DEFAULT 'ufo',
                        heading INTEGER NOT NULL,
                        timestamp TIMESTAMP NOT NULL,
                        closest_five GEOGRAPHY,
                        closest_ten GEOGRAPHY,
                        closest_fifteen GEOGRAPHY,
                        closest_twenty GEOGRAPHY,
                        path_last_10 GEOGRAPHY
                    );
                ''')
                conn.commit()
                print(f"Created new table: {table_name}")
    except psycopg2.Error as db_error:
        print(f"Database error while creating table: {db_error}")
        return []

    spinner = Spinner(f"Processing {aircraft_type} aircrafts ")
    for _ in range(30):
        spinner.next()
        time.sleep(0.1)
    global summary
    global collecting_thread

    sanity_counter = 0
    for flight in flights:
        sanity_counter += 1

        if flight.aircraft_code == 'GRND':
            ground_units.append(flight)
            continue
        if flight.on_ground == 1 or flight.altitude == 0:
            non_flights.append(flight)
            continue
        if is_glider(flight):
            gliders.append(flight)
            continue

        flight_data = get_flight_details(flight)
        # current_timestamp = flight.time  # Get current timestamp from flight data

        # # Update coordinate history for this flight
        # current_coordinate = f'POINT({flight.longitude} {flight.latitude})'
        # if flight.id not in flight_coordinate_history:
        #     flight_coordinate_history[flight.id] = []
        # flight_coordinate_history[flight.id].append((current_timestamp, current_coordinate))

        # # Get coordinates from the last 10 minutes
        # coordinates = [coord for ts, coord in flight_coordinate_history[flight.id]]
        # coordinates_string = get_10_minutes_coordinates_string(coordinates, current_timestamp)

        # # Create flight path LINESTRING from coordinates in the last 10 minutes
        # flight_path = None
        # if len(flight_coordinate_history[flight.id]) > 0:
        #     # Filter coordinates from the last 10 minutes
        #     ten_minutes_ago = current_timestamp - 600
        #     recent_coords = [(ts, coord) for ts, coord in flight_coordinate_history[flight.id] if ts >= ten_minutes_ago]
            
        #     if recent_coords:
        #         # Sort by timestamp (oldest first)
        #         recent_coords.sort(key=lambda x: x[0])
        #         # Extract just the coordinate values (longitude latitude)
        #         coord_values = [coord[6:-1] for ts, coord in recent_coords]
                
        #         if len(coord_values) > 1:
        #             flight_path = f"LINESTRING({', '.join(coord_values)})"
        #         else:
        #             # If only one coordinate, use it as a POINT
        #             flight_path = recent_coords[0][1]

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
                    if flight_data['flight_id'] not in [f['flight_id'] for f in engine_categories[engine_type]]:
                        if flight.on_ground == 0 and flight.altitude > 0:
                            flight_info_list.append(flight_data)
                            # Save to the new dynamic table
                            try:
                                with psycopg2.connect(**config) as conn:
                                    with conn.cursor() as cursor:
                                        cursor.execute(f'''
                                            INSERT INTO {table_name} 
                                            (flight_id, coordinates, current_coordinates, aircraft_type, heading, timestamp,
                                             closest_five, closest_ten, closest_fifteen, closest_twenty, path_last_10)
                                            VALUES (%s, ST_GeogFromText(%s), ST_GeogFromText(%s), %s, %s, %s,
                                                    ST_GeogFromText(%s), ST_GeogFromText(%s), ST_GeogFromText(%s), ST_GeogFromText(%s),
                                                    ST_GeogFromText(%s))
                                        ''', (
                                            flight_data['flight_id'],
                                            flight_data['coordinates'],
                                            flight_data['coordinates'],
                                            engine_type,
                                            flight_data['heading'],
                                            datetime.fromtimestamp(flight_data['timestamp']),
                                            flight_data['closest_five'] if flight_data['closest_five'] != 'N/A' else None,
                                            flight_data['closest_ten'] if flight_data['closest_ten'] != 'N/A' else None,
                                            flight_data['closest_fifteen'] if flight_data['closest_fifteen'] != 'N/A' else None,
                                            flight_data['closest_twenty'] if flight_data['closest_twenty'] != 'N/A' else None,
                                            flight_data['path_last_10'] if flight_data['path_last_10'] != 'N/A' else None
                                        ))
                                        conn.commit()
                            except psycopg2.Error as db_error:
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
tracking_data = {}

def collect_aircraft_coordinates():
    global norway_bounds
    global iteration
    global tracking_data
    import collectICAO

    try:
        # Get flights with retry logic
        flights = get_flights_with_retry(fr_api, norway_bounds)
        print("\n#####################################")
        print(f"Iteration: {iteration}")

        if tracking_data is None:
            tracking_data = {}

        for flight in flights:
            if flight.aircraft_code == 'GRND' or flight.on_ground == 1 or flight.altitude == 0 or is_glider(flight):
                continue
            
            engine_type = icao_data.get(flight.aircraft_code, {}).get('engine', 'ufo')
            if engine_type == 'ufo':
                print(f"UFO found: {flight}")
                if collectICAO.add_aircraft_code(flight.aircraft_code, "Unknown Model", icao_data):
                    collectICAO.save_aircraft_codes(icao_data)
                    print(f"UFO added to icao")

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

# def get_last_known_headings(cursor):
#     last_known_heading = {}
#     cursor.execute("SELECT flight_id, heading FROM tracking;")
#     for flight_id, heading in cursor.fetchall():
#         if heading != 0:  # Only store non-zero headings
#             last_known_heading[flight_id] = heading
#     return last_known_heading

def prepare_coordinates_string(coordinates):
    if len(coordinates) == 1:
        return coordinates[0]
    return f"LINESTRING({', '.join(coord[6:-1] for coord in coordinates)})"

# def get_flight_heading_and_type(flight, last_heading):
#     if not flight:
#         return -1, 'Unknown'
    
    # heading = flight.heading if flight.heading not in (None, 0) else last_heading
    # heading = -1 if heading is None else heading
    # aircraft_type = icao_data.get(flight.aircraft_code, {}).get('engine', 'Ufo')
    
    # return heading, aircraft_type

def get_local_time(timestamp):
    datetime_utc = datetime.fromtimestamp(timestamp)
    return datetime_utc.astimezone(tz.tzlocal()).strftime('%Y-%m-%d %H:%M:%S')

# TODO - insert path_last_10 into tracking table
def insert_tracking_data(cursor, flight_id, coordinates_str, current_coordinates, aircraft_type, heading):
    cursor.execute('''
        INSERT INTO tracking (flight_id, coordinates, current_coordinates, aircraft_type, heading)
        VALUES (%s, ST_GeogFromText(%s), ST_GeogFromText(%s), %s, %s)
        ON CONFLICT (flight_id) DO UPDATE
        SET coordinates = EXCLUDED.coordinates,
            current_coordinates = EXCLUDED.current_coordinates,
            aircraft_type = EXCLUDED.aircraft_type,
            heading = EXCLUDED.heading;
    ''', (flight_id, coordinates_str, current_coordinates, aircraft_type, heading))

def insert_trackingv2_data(cursor, flight_id, coordinates_str, current_coordinates, aircraft_type, heading, timestamp):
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

def log_results(cursor):
    cursor.execute('SELECT COUNT(*) FROM tracking')
    total_entries = cursor.fetchone()[0]
    print(f"\nTotal entries in tracking table: {total_entries}")
    print("#####################################")

def save_tracking_data_to_db(tracking_data):
    try:
        config = load_config()
        config['sslmode'] = 'disable'
        with psycopg2.connect(**config) as conn:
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

def continuous_save_to_db():
    while not stop_collecting.is_set():
        tracking_data = collect_aircraft_coordinates()

        if tracking_data:
            save_tracking_data_to_db(tracking_data)
        else:
            print("No tracking data to save at this time.")

        while not stop_collecting.is_set():
            tracking_data = collect_aircraft_coordinates()
            save_tracking_data_to_db(tracking_data)
            time.sleep(10)

thread_db = threading.Thread(target=continuous_save_to_db)
thread_db.start()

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