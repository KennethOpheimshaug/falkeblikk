from FlightRadar24 import FlightRadar24API
# from datetime import datetime
# from dateutil import tz
import time
import sys
import os

# Add the Utils directory to the Python path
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
print(len(norske_registreringsmerker))

fr_api = FlightRadar24API()
norway_bounds = fr_api.get_bounds({ "tl_y": 63.520434, "tl_x": 4.589385, "br_y": 58.08, "br_x": 12.66 })

# flights = fr_api.get_flights(bounds=norway_bounds, details=True)
flights = fr_api.get_flights(bounds=norway_bounds)

# Initialize data containers
microflights = []
flight_info_list = []
norwegian_flights = []
helicopters = []
helicopters_ =[]
ground_units = []
gliders = []
non_flights = []
jets = []
propellers = []
ufos = []

is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker or flight.registration.startswith("LN-Y")
is_helicopter = lambda flight: flight.registration.startswith("LN-O")
is_glider = lambda flight: flight.registration.startswith("LN-G") or flight.aircraft_code == "GLID"
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker 
luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}

# This should be moved to utils.py in Utils directory
def get_flight_details(flight):
    try:
        details = fr_api.get_flight_details(flight)
        model = details.get('aircraft', {}).get('model', {}).get('text', 'Unknown Model')
        trail = details.get('trail', [])
    except Exception as e:
        print(f"Error occurred while getting flight details: {e}. Flight {flight}")
        model = "N/A"
        trail = "N/A"
    return model, trail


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
        
        if flight_data and len(flight_data) > 1:
            trail = flight_data[1]
            if trail:
                trail_trail += 1
            else:
                no_trail += 1
        else:
            no_trail += 1

        engine_type = icao_data.get(flight.aircraft_code, {}).get('engine')
        engine_categories = {
            "helikopter": helicopters_,
            "jet": jets,
            "propeller": propellers
        }
        engine_categories.get(engine_type, ufos).append(flight)

        if is_micro_registred(flight):
            model, _ = get_flight_details(flight)
            microflights.append(flight)
            continue

        if is_helicopter(flight) or engine_type == "helikopter":
            model, trail = get_flight_details(flight)
            helicopters.append(flight)
            # print(f'Trail for helicopter - {flight.registration}:',trail)
            continue

        if is_norwegian_registred(flight):
            norwegian_flights.append(flight)
            continue

        if flight.on_ground == 0 and flight.altitude > 0:
            _, _ = get_flight_details(flight)
            flight_info_list.append(flight)
            continue
        ufos.append(flight)

    print("---------------------------------------------")
    print("# no trail:", no_trail)
    print("# trail:", trail_trail)
    print("---------------------------------------------")
    return flight_info_list

get_flight_info()

# Print summary
# This should be moved to utils.py in Utils directory
len_flights = len(flight_info_list)
len_norwegian_flights = len(norwegian_flights)
len_microflights = len(microflights)
len_helicopters = len(helicopters)
print("Flights:", len_flights)
print("Norwegian flights:", len_norwegian_flights)
print("Microflights:", len_microflights)
print("Helicopters:", len(helicopters))
print("#########################################")
print("Helikocopters_:", len(helicopters_))
print("Jets:", len(jets))
print("Propellers:", len(propellers))
print("UFO's:", len(ufos))
if len(ufos) > 0:
    print("UFO REGISTERED: ", ufos)
print("#########################################")
print("Ground units:", len(ground_units))
print("Non flights:", len(non_flights))
print("#########################################")
print("Total flights:", len_flights + len_norwegian_flights + len_microflights + len_helicopters)

utils.write_to_file(paths.FLIGHTS_FILE, flight_info_list, "Flight Info")
utils.write_to_file(paths.NORWEGIAN_FLIGHTS, norwegian_flights, "Norwegian Flights")
utils.write_to_file(paths.MICROFLIGHTS_FILE, microflights, "Micro Flights")
utils.write_to_file(paths.GROUND_UNITS_FILE, ground_units, "Ground Units")
utils.write_to_file(paths.HELICOPTERS_FILE, helicopters, "Helicopters")
utils.write_to_file(paths.NONFLIGHTS_FILE, non_flights, "Non flights")
print("Data written to output files")

print("Geosint application finished!")
end_time = time.time()
execution_time = end_time - start_time
print("Execution time:", execution_time, "seconds")