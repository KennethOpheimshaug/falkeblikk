from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
import time
import sys
import os
from progress.spinner import Spinner
import json

sys.path.append(os.path.join(os.path.dirname(__file__), 'Utils'))
# sys.path.append(os.path.join(os.path.dirname(__file__), 'database'))
import paths
import utils

from database.config import load_config
import psycopg2
import threading



print('Starting Geosint application...')
start_time = time.time()


stop_collecting = threading.Event()
resume_collecting = threading.Event()
resume_collecting.set()  # Start in a collect-enabled state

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

# polygon = '4.557437 57.911653, 11.182559 58.019786, 12.791317 59.484268, 13.060178 61.52028, 14.001193 63.895814, 8.55675 64.103301, 5.66649 62.582059, 4.389399 61.043912, 4.927122 59.066456, 4.557437 57.911653'
# test = fr_api.get_polygon_bounds(polygon)
# print('Norway bounds:', test)

# zones = fr_api.get_zones()
# scandinavia_zone = zones['europe']['subzones']['scandinavia']
# scandi_bounds = fr_api.get_bounds(zones['europe']['subzones']['scandinavia'])

flights = fr_api.get_flights(bounds=norway_bounds)
# print(flights[0].time)

microflights = []
flight_info_list = []
norwegian_flights = []
helicopters = []
helicopters_ = []
ground_units = []
gliders = []
non_flights = []
jets = []
propellers = []
ufos = []
detail_errors = []
aircraft_type = ""
summary = "########## FLIGHT SUMMARY ##########\n"

is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker or flight.registration.startswith('LN-Y')
is_helicopter = lambda flight: flight.registration.startswith('LN-O')
is_glider = lambda flight: flight.registration.startswith('LN-G') or flight.aircraft_code == 'GLID'
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker
luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}

def get_flight_details(flight):
    try:
        details = fr_api.get_flight_details(flight)
    except Exception as e:
        datetime_utc = datetime.fromtimestamp(flight.time)
        local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
        reverse_heading = (flight.heading + 180) % 360
        print(f'Error occurred while getting flight details: {e}. Flight {flight}')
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

    datetime_utc = datetime.fromtimestamp(flight.time)
    local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
    reverse_heading = (flight.heading + 180) % 360
    model = details.get('aircraft', {}).get('model', {}).get('text', 'Unknown Model')
    trails = details.get('trail', [])
    timestamps = [trail['ts'] for trail in trails]

    if not timestamps:
        print(f'No timestamps found for flight {flight}.')
        return {
            'flight_id': flight.id,
            'model': model,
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

    last_registered_timestamp = timestamps[0]
    first_registered_timestamp = timestamps[-1]
    flight_longer_than_10_minutes = last_registered_timestamp - first_registered_timestamp > 600

    if not flight_longer_than_10_minutes:
        intervals = [300, 600]

        def get_closest_timestamp(target):
            closest_timestamp = min(timestamps, key=lambda x: abs(x - target))
            return closest_timestamp

        def get_info_at_timestamp(timestamp):
            return [trail for trail in trails if trail['ts'] == timestamp]

        closest_timestamps = {interval: get_closest_timestamp(last_registered_timestamp - interval) for interval in intervals}

        closest_timestamps_info = []
        for interval, ts in closest_timestamps.items():
            info = get_info_at_timestamp(ts)
            if info:
                trail_info = info[0]
                if 'lat' in trail_info and 'lng' in trail_info:
                    closest_timestamps_info.append(trail_info)
        
        closest_five = f"POINT({closest_timestamps_info[300]['lng']} {closest_timestamps_info[300]['lat']})" if 300 in closest_timestamps_info else 'N/A'
        closest_ten = f"POINT({closest_timestamps_info[600]['lng']} {closest_timestamps_info[600]['lat']})" if 600 in closest_timestamps_info else 'N/A'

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
            'closest_timestamps_info': closest_timestamps_info,
            'closest_five': closest_five,
            'closest_ten': closest_ten,

        }

    def get_closest_timestamp(target):
        closest_timestamp = min(timestamps, key=lambda x: abs(x - target))
        return closest_timestamp

    def get_info_at_timestamp(timestamp):
        return [trail for trail in trails if trail['ts'] == timestamp]

    intervals = [300, 600, 900, 1200]
    closest_timestamps = {interval: get_closest_timestamp(last_registered_timestamp - interval) for interval in intervals}

    closest_timestamps_info = {}
    for interval, ts in closest_timestamps.items():
        info = get_info_at_timestamp(ts)
        if info:
            closest_timestamps_info[interval] = info[0]

    try:
        closest_five = f"POINT({closest_timestamps_info[300]['lng']} {closest_timestamps_info[300]['lat']})" if 300 in closest_timestamps_info else 'N/A'
        closest_ten = f"POINT({closest_timestamps_info[600]['lng']} {closest_timestamps_info[600]['lat']})" if 600 in closest_timestamps_info else 'N/A'
        closest_fifteen = f"POINT({closest_timestamps_info[900]['lng']} {closest_timestamps_info[900]['lat']})" if 900 in closest_timestamps_info else 'N/A'
        closest_twenty = f"POINT({closest_timestamps_info[1200]['lng']} {closest_timestamps_info[1200]['lat']})" if 1200 in closest_timestamps_info else 'N/A'
        flight_info = {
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
        return flight_info
    except Exception as e:
        print(f'Error occurred while constructing flight info: {e}. Flight {flight}')
        return None

def snap_flight_info(prompt):
    import collectICAO

    global aircraft_type
    aircraft_type = prompt
    # aircraft_type = input("Enter aircraft type (jet, helikopter, propeller or all): ").lower()
    
    allowed_categories = ['jet', 'helikopter', 'propeller', 'all']
    if aircraft_type not in allowed_categories:
        print(f"Invalid input: {aircraft_type}. Please enter 'jet', 'helikopter', 'propeller' or 'all.")
        return []
    
    print(f"Processing {aircraft_type} aircrafts...")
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
                        # Handle unknown or missing engine types
                        print(f"Unknown or missing engine type for flight: {flight_data}")
                        continue

            # elif is_micro_registred(flight):
            #     microflights.append(flight_data)
            #     continue

            elif aircraft_type != engine_type:
                print(f"Skipping {engine_type} aircraft: {flight}")  # Skip this flight
                continue
            
            else:
                ufos.append(flight_data)
                print("UFO found: ", flight)
                if collectICAO.add_aircraft_code(flight_data['aircraft_code'], flight_data.get('model', 'N/A'), icao_data):
                    collectICAO.save_aircraft_codes(icao_data)
        else:
            print(f'Incomplete flight data for flight: {flight}')
            detail_errors.append(flight)
    print("Done processing flights!")
    
    summary += f"User input: {aircraft_type}\n"
    summary += f"Aircraft counts: {sanity_counter}\n"
    stop_collecting.set()    
    return flight_info_list

# iteration = 0

def load_tracking_data(filepath):
    """
    Loads the tracking data from a file and returns it as a dictionary.
    """
    if not os.path.exists(filepath):
        return {}

    with open(filepath, 'r') as file:
        tracking_data = file.readlines()

    tracking_dict = {}
    for line in tracking_data:
        flight_info = json.loads(line.strip().replace("'", '"'))  # Convert to proper JSON format
        tracking_dict[flight_info['id']] = flight_info['coordinates']

    return tracking_dict

def save_tracking_data(filepath, tracking_data):
    """
    Saves the updated tracking data to the file.
    """
    with open(filepath, 'w') as file:
        for flight_id, coordinates in tracking_data.items():
            entry = {'id': flight_id, 'coordinates': coordinates}
            file.write(json.dumps(entry) + '\n')

iteration = 1

def collect_aircraft_coordinates():
    """
    Collects the current coordinates of all aircraft and updates the tracking file.
    If the flight ID exists, append the current coordinates to the existing list of coordinates.
    If it's a new flight, create a new entry.
    """
    fr_api = FlightRadar24API()
    global norway_bounds
    # norway_bounds = fr_api.get_bounds({'tl_y': 63.520434, 'tl_x': 4.589385, 'br_y': 58.08, 'br_x': 12.66})
    flights = fr_api.get_flights(bounds=norway_bounds)
    global iteration

    tracking_data = {}

    if not flights:
        print("No flights available for tracking.")
        return tracking_data  # Return an empty dictionary if no flights are found

    while not stop_collecting.is_set():
        # Wait until resume_collecting is set, effectively pausing when cleared
        resume_collecting.wait()


        print(f"Iteration: {iteration}")
        print("Length of flightslist: ", len(flights))

        tracking_file = paths.TRACKING_FILE
        tracking_data = load_tracking_data(tracking_file)
        
        for flight in flights:
            
            # Skips certain aircrafts that are not interesting. 
            if flight.aircraft_code == 'GRND' or flight.on_ground == 1 or flight.altitude == 0 or is_glider(flight):
                continue
            flight_id = flight.id
            current_coordinates = f'POINT({flight.longitude} {flight.latitude})'
            
            if flight_id in tracking_data:
                if current_coordinates not in tracking_data[flight_id]:
                    tracking_data[flight_id].append(current_coordinates)
            else:
                # New flight, create an entry
                tracking_data[flight_id] = [current_coordinates]
        
        # Save the updated tracking data back to the file
        save_tracking_data(tracking_file, tracking_data)
        iteration += 1
        return tracking_data

def save_tracking_data_to_db(tracking_data):
    """
    Saves tracking data to the database, using POINT for single coordinates and LINESTRING for multiple.
    Prints the number of new entries added and the total number of entries in the tracking table.
    """
    config = load_config()
    config['sslmode'] = 'require'
    conn = psycopg2.connect(**config)
    cursor = conn.cursor()

    new_entries_count = 0  # Counter for new entries added
    print(f"Total number of flights: {len(flights)}")
    for flight_id, coordinates in tracking_data.items():
        print(f"Flight ID: {flight_id}, Coordinates count: {len(coordinates)}")
        
    for flight_id, coordinates in list(tracking_data.items())[:5]:
        if isinstance(coordinates, list) and coordinates:
            # Define coordinate format
            coordinates_str = coordinates[0] if len(coordinates) == 1 else f"LINESTRING({', '.join(coord[6:-1] for coord in coordinates)})"
            
            # Insert or update the tracking data
            cursor.execute('''
                INSERT INTO tracking (flight_id, coordinates)
                VALUES (%s, ST_GeogFromText(%s))
                ON CONFLICT (flight_id) DO UPDATE
                SET coordinates = EXCLUDED.coordinates
                RETURNING (xmax IS DISTINCT FROM xmin);  -- Check if entry is new
            ''', (flight_id, coordinates_str))
            
            if cursor.fetchone()[0]:  # If True, it’s a new entry
                new_entries_count += 1

    # Commit transaction
    conn.commit()

    # Retrieve the total count of entries in the tracking table
    cursor.execute('SELECT COUNT(*) FROM tracking')
    total_entries = cursor.fetchone()[0]

    # Print results
    print(f"New entries added to tracking table: {new_entries_count}")
    
    cursor.execute('SELECT flight_id FROM tracking LIMIT 5')
    flight_ids = cursor.fetchall()
    print("First 5 flight IDs in tracking table:", [fid[0] for fid in flight_ids])
    print(f"Total entries in tracking table: {total_entries}")

    # Close the connection
    conn.close()

def continuous_save_to_db():
    """
    Continuously saves the tracking data to the database at specified intervals.
    """
    while not stop_collecting.is_set():
        tracking_data = collect_aircraft_coordinates()
        
        # Check if tracking_data is valid
        if tracking_data:
            save_tracking_data_to_db(tracking_data)
        else:
            print("No tracking data to save at this time.")
            
        while True:
            tracking_data = collect_aircraft_coordinates()
            save_tracking_data_to_db(tracking_data)
            time.sleep(10)

# Start the continuous saving process in a separate thread
thread_db = threading.Thread(target=continuous_save_to_db)
thread_db.start()

# Continue appending to the summary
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

print('Geosint application finished!')
end_time = time.time()
execution_time = end_time - start_time
print('Execution time: {:.2f} seconds'.format(execution_time))

state = "loading"

# def loading_spinner(duration):
#     spinner = Spinner("Waiting")
#     end_time = time.time() + duration
#     while time.time() < end_time:
#         spinner.next()
#         time.sleep(0.1)


def log_detail_error(flight, error):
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


def main():
    # Start flight data collection in a separate thread
    collecting_thread = threading.Thread(target=collect_aircraft_coordinates)
    collecting_thread.start()

    try:
        # Main processing loop
        while True:
            # Prompt for aircraft type
            aircraft_type = input("Please insert aircraft type (jet, helikopter, propeller, all): ").strip().lower()
            if aircraft_type not in ["jet", "helikopter", "propeller", "all"]:
                print("Invalid input. Please try again.")
                continue
            
            # Clear the resume flag to pause collecting if needed
            resume_collecting.clear()
            
            # Display spinner while processing aircraft type
            print(f"Processing | Aircraft type: {aircraft_type.capitalize()}")
            spinner = Spinner("Processing ")
            for _ in range(30):
                spinner.next()
                time.sleep(0.1)

            # Process the specified aircraft type
            snap_flight_info(aircraft_type)
            
            # Resume collection after processing
            resume_collecting.set()
            print("Data collection resumed.")
            
            # Increment iteration count or continue with the loop for next aircraft type
            if input("Continue processing? (yes to continue, any key to exit): ").strip().lower() != 'yes':
                print("Finishing up data collection.")
                stop_collecting.set()
                collecting_thread.join()
                print("Program finished.")
                break

    except KeyboardInterrupt:
        print("\nExiting program...")
    
    finally:
        # Ensure thread termination
        stop_collecting.set()
        collecting_thread.join()

if __name__ == '__main__':
    main()



# def main():
#     # Start message
#     print('Starting Geosint application...')

#     # User input for aircraft type
#     aircraft_type = input("Please insert aircraft type (jet, helikopter, propeller, all): ").strip().lower()
#     if aircraft_type not in ["jet", "helikopter", "propeller", "all"]:
#         print("Invalid input. Please try again.")
#         return  # Exit if input is invalid

#     # Resume collecting set to enabled for starting the process
#     resume_collecting.set()

#     # Start flight collection thread
#     collecting_thread = threading.Thread(target=collect_aircraft_coordinates)
#     collecting_thread.start()

#     try:
#         # Iterative processing
#         global iteration
#         # while iteration <= 3:  # Example iteration limit
#         print(f"Iteration: {iteration}")
#         print("Length of flightslist:", len(flights))
#         print(f"Aircraft type: {aircraft_type.capitalize()}")  # Show aircraft type each iteration

#         # Processing spinner
#         spinner = Spinner("Processing ")
#         for _ in range(30):
#             spinner.next()
#             time.sleep(0.1)

#         # Process the flights based on type
#         snap_flight_info(aircraft_type)

#         # Prepare for next iteration or exit after 3 iterations
#         iteration += 1
#         time.sleep(1)  # Optional delay for readability

#         print("Done processing flights!")
#         print("Program finished.")

#     except KeyboardInterrupt:
#         print("\nExiting program...")

#     finally:
#         # Set the stop flag and wait for thread termination
#         stop_collecting.set()
#         collecting_thread.join()

# # Run the main function if executed directly
# if __name__ == '__main__':
#     main()