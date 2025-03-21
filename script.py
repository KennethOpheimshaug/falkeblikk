from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
from prettytable import PrettyTable
from progress.spinner import Spinner

import time
import sys
import os
import threading
import psycopg2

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

fr_api = FlightRadar24API()
norway_bounds = fr_api.get_bounds({'tl_y': 63.520434, 'tl_x': 4.589385, 'br_y': 58.08, 'br_x': 12.66})
flights = fr_api.get_flights(bounds=norway_bounds)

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

real_flights = [flight for flight in flights if flight.aircraft_code != 'GRND' and flight.on_ground != 1 and flight.altitude != 0 and not is_glider(flight)]

def get_flight_details(flight):
    try:
        details = fr_api.get_flight_details(flight)
    except Exception as e:
        return handle_flight_detail_error(flight, e)

    return process_flight_details(flight, details)

def handle_flight_detail_error(flight, error):
    datetime_utc = datetime.fromtimestamp(flight.time)
    local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
    reverse_heading = (flight.heading + 180) % 360
    print(f'Error occurred while getting flight details: {error}. Flight {flight}')
    flight_info = {
        'flight_id': flight.id,
        'aircraft_code': flight.aircraft_code,
        'coordinates': f'POINT({flight.longitude} {flight.latitude})',
        'heading': flight.heading,
        'reverse_heading': reverse_heading,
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
    reverse_heading = (flight.heading + 180) % 360
    model = details.get('aircraft', {}).get('model', {}).get('text', 'Unknown Model')
    trails = details.get('trail', [])
    timestamps = [trail['ts'] for trail in trails]

    if not timestamps:
        print(f'No timestamps found for flight {flight}.')
        return create_flight_info(flight, model, local_time, reverse_heading, [])

    last_registered_timestamp = timestamps[0]
    first_registered_timestamp = timestamps[-1]
    flight_longer_than_10_minutes = last_registered_timestamp - first_registered_timestamp > 600

    if not flight_longer_than_10_minutes:
        return create_flight_info(flight, model, local_time, reverse_heading, get_closest_timestamps_info(trails, timestamps, last_registered_timestamp))

    return create_flight_info(flight, model, local_time, reverse_heading, get_closest_timestamps_info(trails, timestamps, last_registered_timestamp, [300, 600, 900, 1200]))

def create_flight_info(flight, model, local_time, reverse_heading, closest_timestamps_info):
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
        'reverse_heading': reverse_heading,
        'altitude': flight.altitude,
        'groundspeed': flight.ground_speed,
        'registration': flight.registration,
        'timestamp': flight.time,
        'formatted_time': local_time,
        'closest_timestamps_info': list(closest_timestamps_info.values()) if closest_timestamps_info else 'N/A',
        'closest_five': closest_five,
        'closest_ten': closest_ten,
        'closest_fifteen': closest_fifteen,
        'closest_twenty': closest_twenty
    }

def get_closest_timestamps_info(trails, timestamps, last_registered_timestamp, intervals=[300, 600]):
    def get_closest_timestamp(target):
        return min(timestamps, key=lambda x: abs(x - target))

    def get_info_at_timestamp(timestamp):
        return [trail for trail in trails if trail['ts'] == timestamp]

    closest_timestamps = {interval: get_closest_timestamp(last_registered_timestamp - interval) for interval in intervals}
    closest_timestamps_info = {interval: get_info_at_timestamp(ts)[0] for interval, ts in closest_timestamps.items() if get_info_at_timestamp(ts)}
    return closest_timestamps_info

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

        # Get the current date and time
        current_datetime = datetime.now()

        # Format it as DayMonthHourMinute
        formatted_datetime = current_datetime.strftime('%d%m%H%M')

        # Store it in a variable
        # qgis_timestamp = formatted_datetime
        flight_data['qgis_timestamp'] = formatted_datetime
        # print(f"QGIS Timestamp: {qgis_timestamp}")


        if flight_data:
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
                        
                        engine_categories[engine_type].append(flight_data)
                    else:
                        print(f"Unknown or missing engine type for flight: {flight_data}")
                        continue

            elif aircraft_type != engine_type:
                # print(f"Skipping {engine_type} aircraft: {flight}")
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

    fr_api = FlightRadar24API()
    flights = fr_api.get_flights(bounds=norway_bounds)
    print("\n#####################################")
    print(f"Iteration: {iteration}")

    if tracking_data is None:
        tracking_data = {}

    for flight in flights:
        if flight.aircraft_code == 'GRND' or flight.on_ground == 1 or flight.altitude == 0 or is_glider(flight):
            continue
        
        flight_id = flight.id
        current_coordinates = f'POINT({flight.longitude} {flight.latitude})'
        
        if flight_id in tracking_data:
            if current_coordinates not in tracking_data[flight_id]:
                tracking_data[flight_id].append(current_coordinates)
        else:
            tracking_data[flight_id] = [current_coordinates]
    
    iteration += 1
    return tracking_data

def save_tracking_data_to_db(tracking_data):
    try:
        # Load database configuration and establish connection
        config = load_config()
        config['sslmode'] = 'disable'
        
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cursor:
                # Ensure the tracking table has the necessary schema
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS tracking (
                        flight_id VARCHAR(30) PRIMARY KEY,
                        coordinates GEOGRAPHY NOT NULL,
                        current_coordinates GEOGRAPHY NOT NULL,
                        engine_type VARCHAR(50) DEFAULT 'Unknown',
                        heading INTEGER DEFAULT 0 NOT NULL
                    );
                ''')

                new_entries_count = 0
                real_flight_ids = {flight.id for flight in real_flights}  # Current flights being tracked

                # Dictionary to store last known heading for each flight
                last_known_heading = {}
                
                # Fetch existing headings from database
                cursor.execute("SELECT flight_id, heading FROM tracking;")
                for flight_id, heading in cursor.fetchall():
                    last_known_heading[flight_id] = heading

                # Process each flight in the tracking data
                for flight_id, coordinates in tracking_data.items():
                    if isinstance(coordinates, list) and coordinates:
                        # Prepare coordinates for database insertion
                        current_coordinates = coordinates[-1]  # Use the most recent coordinate
                        coordinates_str = (coordinates[0] if len(coordinates) == 1 else 
                                           f"LINESTRING({', '.join(coord[6:-1] for coord in coordinates)})")

                        # Extract heading, aircraft type, and engine type
                        heading, aircraft_type, engine_type = last_known_heading.get(flight_id, 0), 'Unknown', 'Unknown'
                        for flight in real_flights:
                            if flight.id == flight_id:
                                heading = flight.heading if flight.heading is not None else heading
                                aircraft_type = icao_data.get(flight.aircraft_code, {}).get('engine', 'Unknown')
                                break

                        # Store the last known heading for future reference
                        last_known_heading[flight_id] = heading

                        # Insert or update tracking table
                        cursor.execute('''
                            INSERT INTO tracking (flight_id, coordinates, current_coordinates, aircraft_type, heading)
                            VALUES (%s, ST_GeogFromText(%s), ST_GeogFromText(%s), %s, %s)
                            ON CONFLICT (flight_id) DO UPDATE
                            SET coordinates = EXCLUDED.coordinates,
                                current_coordinates = EXCLUDED.current_coordinates,
                                aircraft_type = EXCLUDED.aircraft_type,
                                heading = EXCLUDED.heading
                            RETURNING (xmax IS DISTINCT FROM xmin);
                        ''', (flight_id, coordinates_str, current_coordinates, aircraft_type, heading))
                        result = cursor.fetchone()
                        if result and result[0]:
                            new_entries_count += cursor.rowcount

                        # Insert or update the flight entry in the icon table
                        cursor.execute('''
                            INSERT INTO icon (flight_id, coordinates, aircraft_type, heading)
                            VALUES (%s, ST_GeogFromText(%s), %s, %s)
                            ON CONFLICT (flight_id) DO UPDATE
                            SET coordinates = EXCLUDED.coordinates,
                                aircraft_type = EXCLUDED.aircraft_type,
                                heading = EXCLUDED.heading;
                        ''', (flight_id, current_coordinates, aircraft_type, heading))

                # Remove entries from the icon table that are not in the current flights
                cursor.execute('''
                    DELETE FROM icon
                    WHERE flight_id NOT IN %s;
                ''', (tuple(real_flight_ids),))

                # Notify QGIS of changes to the layer
                cursor.execute("NOTIFY qgis_channel, 'Layer updated';")

                # Commit transaction and log results
                conn.commit()
                cursor.execute('SELECT COUNT(*) FROM tracking')
                total_entries = cursor.fetchone()[0]
                print(f"\nNew entries added to tracking table: {new_entries_count}")
                print(f"Total entries in tracking table: {total_entries}")
                print("#####################################")
    except psycopg2.Error as db_error:
        print(f"Database error: {db_error}")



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