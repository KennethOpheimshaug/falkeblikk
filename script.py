from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
import time
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), 'Utils'))
import paths
import utils

print("Starting Geosint application...")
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
norway_bounds = fr_api.get_bounds({"tl_y": 63.520434, "tl_x": 4.589385, "br_y": 58.08, "br_x": 12.66})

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

is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker or flight.registration.startswith("LN-Y")
is_helicopter = lambda flight: flight.registration.startswith("LN-O")
is_glider = lambda flight: flight.registration.startswith("LN-G") or flight.aircraft_code == "GLID"
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker
luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}


def get_flight_details(flight):
    try:
        details = fr_api.get_flight_details(flight)
    except Exception as e:
        print(f"Error occurred while getting flight details: {e}. Flight {flight}")
        detail_errors.append(flight)
        return None

    datetime_utc = datetime.fromtimestamp(flight.time)
    local_time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
    reverse_heading = (flight.heading + 180) % 360
    model = details.get('aircraft', {}).get('model', {}).get('text', 'Unknown Model')
    trails = details.get('trail', [])
    timestamps = [trail['ts'] for trail in trails]

    if not timestamps:
        print(f"No timestamps found for flight {flight}.")
        return {
            'flight_id': flight.id,
            'model': model,
            'coordinates': f"POINT({flight.longitude} {flight.latitude})",
            'heading': flight.heading,
            'reverse_heading': reverse_heading,
            'altitude': flight.altitude,
            'groundspeed': flight.ground_speed,
            'registration': flight.registration,
            'formatted_time': local_time,
            'closest_timestamps_info': "N/A"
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

        closest_timestamps_info = {}
        for interval, ts in closest_timestamps.items():
            info = get_info_at_timestamp(ts)
            if info:
                closest_timestamps_info[interval] = info[0]

        return {
            'flight_id': flight.id,
            'model': model,
            'coordinates': f"POINT({flight.longitude} {flight.latitude})",
            'heading': flight.heading,
            'reverse_heading': reverse_heading,
            'altitude': flight.altitude,
            'groundspeed': flight.ground_speed,
            'registration': flight.registration,
            'formatted_time': local_time,
            'closest_timestamps_info': closest_timestamps_info if closest_timestamps_info else "N/A"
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
            'model': model,
            'coordinates': f"POINT({flight.longitude} {flight.latitude})",
            'heading': flight.heading,
            'reverse_heading': reverse_heading,
            'altitude': flight.altitude,
            'groundspeed': flight.ground_speed,
            'registration': flight.registration,
            'formatted_time': local_time,
            'closest_timestamps_info': list(closest_timestamps_info.values()) if closest_timestamps_info else "N/A"
        }
        return flight_info
    except Exception as e:
        print(f"Error occurred while constructing flight info: {e}. Flight {flight}")
        return None


def get_flight_info():
    no_trail = 0
    trail_trail = 0

    for flight in flights:
        if flight.aircraft_code == "GRND":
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
            if trail and trail != "N/A":
                trail_trail += 1
            else:
                no_trail += 1
                print("This flight is missing trail-info: ", flight)
                print("Trail: ", trail)


        engine_type = icao_data.get(flight.aircraft_code, {}).get('engine')
        engine_categories = {
            "helikopter": helicopters_,
            "jet": jets,
            "propeller": propellers
        }
        engine_categories.get(engine_type, ufos).append(flight)

        if is_micro_registred(flight):
            microflights.append(flight_data)
            continue

        if is_helicopter(flight) or engine_type == "helikopter":
            helicopters.append(flight_data)
            continue

        if is_norwegian_registred(flight):
            norwegian_flights.append(flight_data)
            continue

        if flight.on_ground == 0 and flight.altitude > 0:
            flight_info_list.append(flight_data)
            continue
        ufos.append(flight)

    print("---------------------------------------------")
    print("# no trail:", no_trail)
    print("# trail:", trail_trail)
    print("---------------------------------------------")
    return flight_info_list

get_flight_info()

# Print summary
len_flights = len(flight_info_list)
len_norwegian_flights = len(norwegian_flights)
len_microflights = len(microflights)
len_helicopters = len(helicopters)
print("Flights:", len_flights)
print("Norwegian flights:", len_norwegian_flights)
print("Microflights:", len_microflights)
print("Helicopters:", len(helicopters))
print("#########################################")
print("Jets:", len(jets))
print("Propellers:", len(propellers))
print("Helicopters:", len(helicopters_))
print("UFO's:", len(ufos))
if len(ufos) > 0:
    print("UFO REGISTERED: ", ufos)
print("#########################################")
print("Ground units:", len(ground_units))
print("Non flights:", len(non_flights))
print("#########################################")
print("Total flights:", len_flights + len_norwegian_flights + len_microflights + len_helicopters)




utils.write_to_file(paths.FLIGHTS_FILE, flight_info_list, f"Flight Info ({len(flight_info_list)} )")
utils.write_to_file(paths.NORWEGIAN_FLIGHTS, norwegian_flights, f"Norwegian Flights ({len(norwegian_flights)} )")
utils.write_to_file(paths.MICROFLIGHTS_FILE, microflights, f"Micro Flights ({len(microflights)} )")
utils.write_to_file(paths.GROUND_UNITS_FILE, ground_units, f"Ground Units ({len(ground_units)} )")
utils.write_to_file(paths.HELICOPTERS_FILE, helicopters, f"Helicopters ({len(helicopters)} )")
utils.write_to_file(paths.NONFLIGHTS_FILE, non_flights, f"Non flights ({len(non_flights)} )")
utils.write_to_file(paths.ERRORS_FILE, detail_errors, f"Detail_errors ({len(detail_errors)} )")
print("Data written to output files")

print("Geosint application finished!")
end_time = time.time()
execution_time = end_time - start_time
print("Execution time: {:.2f} seconds".format(execution_time))