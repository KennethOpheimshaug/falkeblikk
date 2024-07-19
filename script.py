from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
import json
import requests
import time

print("Starting Geosint application...")
start_time = time.time()

# Constants for file paths
LUFTFARTOYREGISTER_FILE = '/home/kenneth/Desktop/prosjekt/geosint/Data/luftfartoyregister.json'
AIRCRAFT_CODES_FILE = '/home/kenneth/Desktop/prosjekt/geosint/Data/aircraft_codes.json'
MIKROFLYREGISTER_FILE = '/home/kenneth/Desktop/prosjekt/geosint/Data/new_mikroflyregister.json'
OUTPUT_FILE = '/home/kenneth/Desktop/prosjekt/geosint/output.txt'
LINKS_FILE = '/home/kenneth/Desktop/prosjekt/geosint/links.txt'

# Update luftfartoyregister data
def update_luftfartoyregister():
    response = requests.get("http://data.caa.no/nlr/norgesluftfartoyregister.json")
    if response.status_code == 200:
        with open(LUFTFARTOYREGISTER_FILE, 'w') as file:
            json.dump(response.json(), file)
    else:
        print("Failed to retrieve data from luftfartøysregisteret.")

# Load data from JSON files
def load_json(file_path):
    with open(file_path) as f:
        return json.load(f)

private_flights = load_json(LUFTFARTOYREGISTER_FILE)
norske_registreringsmerker = [flight['Registreringsmerke'] for flight in private_flights['data']]
icao_data = load_json(AIRCRAFT_CODES_FILE)
mikroflyregister = load_json(MIKROFLYREGISTER_FILE)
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
norway_bounds = fr_api.get_bounds({ "tl_y": 63.520434, "tl_x": 4.589385, "br_y": 58.08, "br_x": 12.66 })

flights = fr_api.get_flights(bounds=norway_bounds)

# Initialize data containers
microflights = []
flight_info_list = []
norwegian_flights = []
helicopters = []
ground_units = []
gliders = []
non_flights = []
jets = []
propellers = []
ufos = []

is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker
is_helicopter = lambda flight: flight.registration.startswith("LN-O")
is_glider = lambda flight: flight.registration.startswith("LN-G") or flight.aircraft_code == "GLID"
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker 
luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}

def get_flight_details(flight):
    try:
        details = fr_api.get_flight_details(flight)
        model = details['aircraft']['model']['text']
        link = details["aircraft"]["images"]["thumbnails"][0]["link"]
        trail = details["trail"]
    except Exception as e:
        print(f"Error occurred while getting flight details: {e}")
        model = "N/A"
        link = "N/A"
        trail = "N/A"
    return model, link, trail

def get_flight_info():
    for flight in flights:
        
        # Categorize the flight based on its status and type
        if flight.aircraft_code == "GRND":
            ground_units.append(flight)
            continue
        if flight.on_ground == 1 or flight.altitude == 0:
            non_flights.append(flight)
            continue
        if is_glider(flight):
            gliders.append(flight)
        
        # WIP GETTING THE TRAIL DATA FOR EACH INTERESTING FLIGHT
        flight_data = get_flight_details(flight)
        print("All flights: ", flight)
        if flight_data:
            print(f"FlightData SUCCESS for {flight.aircraft_code}")
            # print("Trail: ", flight_data)
        if not flight_data:
            print(f"Error on getting flight_data on {flight}")

        # Categorize the flight based on its engine type
        engine_type = icao_data.get(flight.aircraft_code, {}).get('engine')
        engine_categories = {
            "helikopter": helicopters,
            "jet": jets,
            "propeller": propellers
        }
        engine_categories.get(engine_type, ufos).append(flight)

        # Process specific flight categories
        if is_micro_registred(flight):
            model, _ = get_flight_details(flight)
            microflights.append(flight)
            continue
        if is_helicopter(flight) or engine_type == "helikopter":
            model, link, trail = get_flight_details(flight)
            if flight.registration in luftambulanse_registreringsmerker:
                print(f'{flight.registration} is a luftambulanse_fartøy')
            helicopters.append(flight)
            continue
        if is_norwegian_registred(flight):
            if flight.registration in luftambulanse_registreringsmerker:
                print(f'{flight.registration} is a luftambulanse_fartøy')
            norwegian_flights.append(flight)
            continue
        if flight.on_ground == 0 and flight.altitude > 0:
            _, _ , _= get_flight_details(flight)
            flight_info_list.append(flight)
    return flight_info_list

get_flight_info()
len_flights = len(flight_info_list)
len_norwegian_flights = len(norwegian_flights)
len_microflights = len(microflights)

# Print summary
print("Flights:", len_flights)
print("Norwegian flights:", len_norwegian_flights)
print("Microflights:", len_microflights)
print("#########################################")
print("Helicopters:", len(helicopters))
print("Jets:", len(jets))
print("Propellers:", len(propellers))
print("UFO's:", len(ufos))
if len(ufos) > 0:
    print("UFO REGISTERED: ", ufos)
print("#########################################")
print("Ground units:", len(ground_units))
print("#########################################")
print("Total flights:", len_flights + len_norwegian_flights + len_microflights + len(helicopters))

# Write data to output files
def write_to_file(file_path, data, title):
    with open(file_path, 'w') as file:
        file.write(f"{title}:\n")
        for item in data:
            file.write(str(item) + "\n")

write_to_file(OUTPUT_FILE, flight_info_list, "Flight Info")
write_to_file(OUTPUT_FILE, norwegian_flights, "Norwegian Flights")
write_to_file(OUTPUT_FILE, microflights, "Micro Flights")
write_to_file(OUTPUT_FILE, helicopters, "Helicopters")
write_to_file(OUTPUT_FILE, ground_units, "Ground Units")

with open(LINKS_FILE, 'w') as file:
    file.write("\nHelicopters:\n")
    for helicopter in helicopters:
        model, link, trail = get_flight_details(helicopter)
        file.write(f"Registration: {helicopter.registration}, Link: {link}\n")

print("Data written to output files")

print("Geosint application finished!")
end_time = time.time()
execution_time = end_time - start_time
print("Execution time:", execution_time, "seconds")