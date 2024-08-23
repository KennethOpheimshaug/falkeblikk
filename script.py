from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
import time
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), 'Utils'))
import paths
import utils

print('Starting Geosint application...')
start_time = time.time()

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
            'formatted_time': local_time,
            'closest_timestamps_info': closest_timestamps_info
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
            'formatted_time': local_time,
            'closest_timestamps_info': list(closest_timestamps_info.values()) if closest_timestamps_info else 'N/A'
        }
        return flight_info
    except Exception as e:
        print(f'Error occurred while constructing flight info: {e}. Flight {flight}')
        return None

def snap_flight_info():
    # Step 1: Get user input and standardize to lowercase
    # aircraft_type = input("Enter aircraft type (jet, helikopter, propeller or all): ").lower()
    
    # # # Step 2: Validate input
    # allowed_categories = ['jet', 'helikopter', 'propeller', 'all']
    # if aircraft_type not in allowed_categories:
    #     print(f"Invalid input: {aircraft_type}. Please enter 'jet', 'helikopter', 'propeller' or 'all.")
    #     return []
    
    # print(f"Processing {aircraft_type} aircrafts...")
    global summary

    # Load aircraft codes (assuming this is working in your environment)
    import collectICAO
    AIRCRAFT_CODES_PATH = '/home/kenneth/Desktop/prosjekt/geosint/Data/aircraft_codes.json'
    aircraft_codes = collectICAO.load_aircraft_codes(AIRCRAFT_CODES_PATH)
    new_entries_count = 0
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

            # Step 3: Process only the flights that match the user input engine category
            # if aircraft_type == 'all' or engine_type == aircraft_type:
            if engine_type in engine_categories:


                if flight_data['flight_id'] not in [f['flight_id'] for f in engine_categories[engine_type]]:
                    if flight.on_ground == 0 and flight.altitude > 0:
                        flight_info_list.append(flight_data)
                    
                    engine_categories[engine_type].append(flight_data)

            elif is_micro_registred(flight):
                microflights.append(flight_data)
                continue
            
            else:
                ufos.append(flight_data)
                print("UFO found: ", flight)
                if collectICAO.add_aircraft_code(flight_data['aircraft_code'], flight_data.get('model', 'N/A'), aircraft_codes):
                    new_entries_count += 1

                # Save any new aircraft codes discovered
                if new_entries_count > 0:
                    collectICAO.save_aircraft_codes(aircraft_codes)

        else:
            print(f'Incomplete flight data for flight: {flight}')
            detail_errors.append(flight)
                
    print("Done processing flights!")
    
    summary += f"Aircraft counts: {sanity_counter}\n"
    return flight_info_list

snap_flight_info()

# Continue appending to the summary
summary += f"Jets: {len(jets)}\n"
summary += f"Propellers: {len(propellers)}\n"
summary += f"Helicopters: {len(helicopters)}\n"
summary += f"UFOs: {len(ufos)}\n"
if len(ufos) > 0:
    summary += f"UFO REGISTERED: {ufos}\n"
summary += "#########################################\n"
summary += f"Gliders: {len(gliders)}\n"
summary += f"Ground Units: {len(ground_units)}\n"
summary += f"Non-flights: {len(non_flights)}\n"
summary += "#########################################\n"
total_flights = len(jets) + len(propellers) + len(microflights) + len(helicopters) + len(ufos)
summary += f"Total Flights: {total_flights}\n"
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