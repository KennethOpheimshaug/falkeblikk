from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
import json
import requests
import time


print("Starting Geosint application...")
start_time = time.time()


def update_luftfartoyregister():
    response = requests.get("http://data.caa.no/nlr/norgesluftfartoyregister.json")
    if response.status_code == 200:
        norgesluftfartoyregister = response.json()
        with open('Data/luftfartoyregister.json', 'w') as file:
            json.dump(norgesluftfartoyregister, file)
    else:
        print("Failed to retrieve data from luftfartøysregisteret.")

# Trenger bare å kjøre denne daglig - ikke hver gang. Lagrer den i fil: Data/luftfartoyregister.json
# update_luftfartoyregister()

with open('/home/kenneth/Desktop/prosjekt/geosint/Data/luftfartoyregister.json') as f:
    # with open('Data/luftfartoyregister.json') as f:
    
    private_flights = json.load(f)

norske_registreringsmerker = [flight['Registreringsmerke'] for flight in private_flights['data']]

with open('/home/kenneth/Desktop/prosjekt/geosint/Data/aircraft_codes.json') as f:
    # icao_data = {}
    icao_data = json.load(f)
    # for aircraft_code, details in aircrafts.items():
    #     # icao_data.append(details)
 
luftambulanse_fartøy = [
    {
        'Kategori': flight.get('Kategori', None),
        'Type': flight.get('Type', None),
        'Registreringsmerke': flight.get('Registreringsmerke', None)
    }
    for flight in private_flights['data']
    if 'Norsk Luftambulanse AS' in flight.get('Operatør', '')
]


with open('/home/kenneth/Desktop/prosjekt/geosint/Data/new_mikroflyregister.json', 'r') as file:
    mikro_registreringsmerker = []
    data = json.load(file)
    for flight in data:
        if 'Registreringsmerke' in flight:
                mikro_registreringsmerker.append(flight['Registreringsmerke'][:6])

fr_api = FlightRadar24API()
# zones = fr_api.get_zones()
# scandinavia_zone = zones['europe']['subzones']['scandinavia']

# scandi_bounds = fr_api.get_bounds(zones['europe']['subzones']['scandinavia'])
norway_bounds = fr_api.get_bounds({ "tl_y": 63.520434, "tl_x": 4.589385, "br_y": 58.08, "br_x": 12.66 })

# flights = fr_api.get_flights(bounds = scandi_bounds)
flights = fr_api.get_flights(bounds = norway_bounds)

microflights = []
flight_info_list = []
norwegian_flights = []
helicopters = []
ground_units = []
glider = []
non_flights = []

#####################################
jet = []
propeller = []
helicopter = []
#####################################
is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker
is_helicopter = lambda flight: flight.registration.startswith("LN-O")
is_glider = lambda flight: flight.registration.startswith("LN-G") or flight.aircraft_code == "GLID"
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker 


def get_flight_info():



    

    luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}
    for flight in flights:

        # If flight is a ground-unit or flight is on the ground.
        if flight.aircraft_code == "GRND":
            ground_units.append(flight)
            continue

        # If flight is not in the air
        if flight.on_ground == 1 or flight.altitude == 0:
            non_flights.append(flight)
            continue

        # If flight is a glider
        if is_glider(flight):
            glider.append(flight)
            continue

        if icao_data.get(flight.aircraft_code, {}).get('engine') == "helikopter":
            helicopter.append(flight)
            
        elif icao_data.get(flight.aircraft_code, {}).get('engine') == "jet":
            jet.append(flight)
            
        elif icao_data.get(flight.aircraft_code, {}).get('engine') == "propeller":
            propeller.append(flight)
            
        # If flight is a microflight
        if is_micro_registred(flight):
            try:
                model = fr_api.get_flight_details(flight)['aircraft']['model']['text']
            except Exception as e:
                print(f"Error occurred while getting flight details: {e}")
                model = "N/A"

            flight_info = {
                'registration': flight.registration,
                'flight_id': flight.id,
                'coordinates': f"POINT({flight.longitude} {flight.latitude})",
                'heading': flight.heading,
                'reverse_heading': reverse_heading,
                'altitude': flight.altitude,
                'groundspeed': flight.ground_speed,
                'formated_time': time,
                'onGround': flight.on_ground,
                'uts_time': uts_time,
                'icao_24bit': flight.icao_24bit,
                'aircraft_code': flight.aircraft_code,
                'model': model
                }

            microflights.append(flight_info)
            continue

        # If flight is a helicopter
        if is_helicopter(flight) and icao_data.get(flight.aircraft_code, {}).get('engine') == "helikopter":
            try:
                model = fr_api.get_flight_details(flight)['aircraft']['model']['text']
                link = fr_api.get_flight_details(flight)["aircraft"]["images"]["thumbnails"][0]["link"]
            except Exception as e:
                print(f"Error occurred while getting flight details: {e}")
                model = "N/A"
                link = "N/A"
            
            if flight.registration in luftambulanse_registreringsmerker:
                print(f'{flight.registration} is a luftambulanse_fartøy')

            reverse_heading = (flight.heading + 180) % 360
            datetime_utc = datetime.fromtimestamp(flight.time)
            time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
            uts_time = int(datetime_utc.timestamp())

            flight_info = {
                'registration': flight.registration,
                'flight_id': flight.id,
                'coordinates': f"POINT({flight.longitude} {flight.latitude})",
                'heading': flight.heading,
                'reverse_heading': reverse_heading,
                'altitude': flight.altitude,
                'groundspeed': flight.ground_speed,
                'formated_time': time,
                'onGround': flight.on_ground,
                'uts_time': uts_time,
                'icao_24bit': flight.icao_24bit,
                'aircraft_code': flight.aircraft_code,
                'model': model,
                'link': link
                }
                        
            helicopters.append(flight_info)
            continue

        if is_norwegian_registred(flight):
            if flight.registration in luftambulanse_registreringsmerker:
                print(f'{flight.registration} is a luftambulanse_fartøy')
                
            norwegian_flights.append(flight)
            continue

        if flight.on_ground == 0 and flight.altitude > 0:
            datetime_utc = datetime.fromtimestamp(flight.time)
            try:
                model = fr_api.get_flight_details(flight)['aircraft']['model']['text'] # Error-handling!
            except Exception as e:
                print(f"Error occurred while getting flight details: {e}")
                model = "N/A"
            # trail = fr_api.get_flight_details(flight)['trail']
            time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
            reverse_heading = (flight.heading + 180) % 360
            uts_time = int(datetime_utc.timestamp())
            
            
            flight_info = {
                'registration': flight.registration,
                'flight_id': flight.id,
                'coordinates': f"POINT({flight.longitude} {flight.latitude})",
                'heading': flight.heading,
                'reverse_heading': reverse_heading,
                'altitude': flight.altitude,
                'groundspeed': flight.ground_speed,
                'formated_time': time,
                'onGround': flight.on_ground,
                'uts_time': uts_time,
                'icao_24bit': flight.icao_24bit,
                'aircraft_code': flight.aircraft_code,
                'model': model,
                # 'trail': trail
            }
            flight_info_list.append(flight_info)
    return flight_info_list


get_flight_info()
len_flights = len(flight_info_list)
len_norwegian_flights = len(norwegian_flights)
len_microflights = len(microflights)




print("Flights: ", len_flights) 
print("Norwegian flights: ", len_norwegian_flights)
print("Microflights: ", len_microflights)
print("Helicopters: ", len(helicopters))
print("----------------------------------------------")
print("Total flights: ", len_flights + len_norwegian_flights + len_microflights + len(helicopters))
print("Ground units: ", len(ground_units))
print("----------------------------------------------")
print("----------------------------------------------")
print("Number of jets: ", len(jet))
print("Number of propellers: ", len(propeller))
print("Number of helicopters: ", len(helicopter))
print("----------------------------------------------")
print("----------------------------------------------")

# Write all flight information to a .txt file
with open('/home/kenneth/Desktop/prosjekt/geosint/output.txt', 'w') as file:
    file.write("Flight Info:\n")
    for flight_info in flight_info_list:
        file.write(str(flight_info) + "\n")

    file.write("\nNorwegian Flights:\n")
    for norwegian_flight in norwegian_flights:
        file.write(str(norwegian_flight) + "\n")

    file.write("\nMicro Flights:\n")
    for micro_flight in microflights:
        file.write(str(micro_flight) + "\n")
    
    file.write("\nHelicopters:\n")
    for helicopter in helicopters:
        file.write(str(helicopter) + "\n")

    file.write("\nGround Units:\n")
    for ground_unit in ground_units:
        file.write(str(ground_unit) + "\n")
    
print("Data written to output.txt")

with open ('/home/kenneth/Desktop/prosjekt/geosint/links.txt', 'w') as file:
    file.write("\nHelicopters:\n")
    for helicopter in helicopters:
        file.write(f"Registration: {helicopter['registration']}, {helicopter['link']}\n")

print("Data written to links.txt")


print("Geosint application finished!")
end_time = time.time()
execution_time = end_time - start_time
print("Execution time:", execution_time, "seconds")