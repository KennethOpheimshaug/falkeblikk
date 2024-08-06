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

flights = fr_api.get_flights(bounds=norway_bounds)

# Initialize data containers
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
    no_trail = 0
    trail_trail = 0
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
            trail = flight_data.get('closest_timestamps_info', None)
            if trail and trail != 'N/A' or trail != {}:
                trail_trail += 1
            else:
                no_trail += 1
                print('This flight is missing trail-info: ', flight)

            engine_type = icao_data.get(flight.aircraft_code, {}).get('engine')
            engine_categories = {
                'helikopter': helicopters,
                'jet': jets,
                'propeller': propellers
            }
            if engine_type in engine_categories:
                if flight_data['flight_id'] not in [f['flight_id'] for f in engine_categories[engine_type]]:
                    if is_helicopter(flight):
                        helicopters.append(flight_data)
                        continue
                    if is_micro_registred(flight):
                        microflights.append(flight_data)
                        continue
                    if is_norwegian_registred(flight):
                        norwegian_flights.append(flight_data)
                    if flight.on_ground == 0 and flight.altitude > 0:
                        flight_info_list.append(flight_data)
                    
                    engine_categories[engine_type].append(flight_data)

            elif is_micro_registred(flight):
                microflights.append(flight_data)
                continue
            
            else:
                # LN-HAU gir ofte "TRIN" som aircraft_code og derfor feiler med søk i aircraft_codes.json
                if flight.registration == 'LN-HAU':
                    propellers.append(flight_data)
                    continue
                ufos.append(flight_data)

            # ufos.append(flight)

        else:
            print(f'Incomplete flight data for flight: {flight}')
            detail_errors.append(flight)

    print('#########################################')
    print('# no trail:', no_trail)
    print('# trail:', trail_trail)
    print('#########################################')
    print('#########################################')
    print('######### Aircraft counts:###############',sanity_counter)
    print('#########################################')
    print('#########################################')
    return flight_info_list

# Generate flight info list
snap_flight_info()

# Print summary
print('Jets:', len(jets))
print('Propellers:', len(propellers))
print('Helicopters:', len(helicopters))
print('UFO`s:', len(ufos))
if len(ufos) > 0:
    print('UFO REGISTERED: ', ufos)
print('#########################################')
print('Gliders:', len(gliders))
print('Ground units:', len(ground_units))
print('Non flights:', len(non_flights))
print('#########################################')
print('Total flights:', len(jets) + len(propellers) + len(microflights) + len(helicopters) + len(ufos))
print('#########################################')
print('#########################################')
print("######### Sanity after check:############",len(jets) + len(propellers) + len(microflights) + len(helicopters) + len(ufos) + len(non_flights) + len(ground_units) + len(gliders))
print('#########################################')
print('#########################################')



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
print('Data written to output files')

print('Geosint application finished!')
end_time = time.time()
execution_time = end_time - start_time
print('Execution time: {:.2f} seconds'.format(execution_time))
