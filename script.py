from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
import json
import requests

response = requests.get("http://data.caa.no/nlr/norgesluftfartoyregister.json")
if response.status_code == 200:
    norgesluftfartoyregister = response.json()
else:
    print("Failed to retrieve data from luftfartøysregisteret.")

# with open('Data/luftfartoyregister.json') as f:
#     data = f.read()
# private_flights = json.loads(data)

norske_registreringsmerker = [flight['Registreringsmerke'] for flight in norgesluftfartoyregister['data']]


with open('Data/new_mikroflyregister.json', 'r') as file:
    mikro_registreringsmerker = []
    data = json.load(file)
    for flight in data:
        if 'Registreringsmerke' in flight:
                mikro_registreringsmerker.append(flight['Registreringsmerke'][:6])

print("Starting Geosint application...")
fr_api = FlightRadar24API()

# flights = fr_api.get_flights(...)  # Returns a list of Flight objects
# airports = fr_api.get_airports(...)  # Returns a list of Airport objects
# airlines = fr_api.get_airlines()
# zones = fr_api.get_zones()

norway_bounds = fr_api.get_bounds({ "tl_y": 61.64, "tl_x": 3.58, "br_y": 58.08, "br_x": 12.66 })
flights = fr_api.get_flights(bounds = norway_bounds)

# http://data.caa.no/nlr/norgesluftfartoyregister.json // returnerer JSON






microflights = []
flight_info_list = []
norwegian_flights = []
helicopters = []
ground_units = []
glider = []

is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker
is_helicopter = lambda flight: flight.registration.startswith("LN-O")
is_glider = lambda flight: flight.registration.startswith("LN-G")
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker 


# def get_microflights():
#     for flight in flights:
#         if is_micro_registred(flight):
#             print("MICROREGISTRED!!!", flight)
#             datetime_utc = datetime.fromtimestamp(flight.time)
#             time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
#             reverse_heading = (flight.heading + 180) % 360

#             for microflight in microflights:
#                 if flight.registration == microflight['registration']:

#                         # Todo - Get the registration fro flight and compare with microflight[registration]
#                         # Then - set the flight info to owner.
#                         # append to microflights



#                 # if flight['registration'] == flight.registration:
#                 #     owner = data_flight['owner']
#                 #     break

#                     flight_info = {
#                         'Registreringsmerke': 'Registreringsmerke',
#                         'Eier': 'Eier'
#                     }
#                     microflights.append(flight_info)
#     print("MicroFlights List: ", microflights)
#     return microflights


# def get_norwegian_flights():
#     for flight in flights:
        
#         if is_helicopter:
#             helicopters.append(flight)
#         print("Registration: ", flight.registration)
#         if flight.registration == "":
#             print("NONE reg.: ",flight)
#             break
#         if is_norwegian_registred(flight) and not is_helicopter:
                

#             datetime_utc = datetime.fromtimestamp(flight.time)
#             time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
#             reverse_heading = (flight.heading + 180) % 360

#             # Find the flight in the dataset and get the "Eier(e)"
#             for data_flight in private_flights['data']:
#                 if data_flight['Registreringsmerke'] == flight.registration:
#                     owner = data_flight['Eier(e)'][0]['Navn']
#                     # break

#             flight_info = {
#                 'flight_id': flight.id,
#                 'coordinates': f"POINT({flight.longitude} {flight.latitude})",
#                 'heading': flight.heading,
#                 'reverse_heading': reverse_heading,
#                 'altitude': flight.altitude,
#                 'groundspeed': flight.ground_speed,
#                 'registration': flight.registration,
#                 'formated_time': time,
#                 'owner': owner,
#                 'onGround': flight.on_ground,
#             }
#             norwegian_flights.append(flight_info)
#     return norwegian_flights


def get_flight_info():
    
    # print("Getting flight info")
    for flight in flights:

        if is_glider(flight):
            glider.append(flight)
            continue

        if flight.on_ground == 1 or flight.altitude == 0:
            ground_units.append(flight)
            continue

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

        if is_helicopter(flight):
            try:
                model = fr_api.get_flight_details(flight)['aircraft']['model']['text']
            except Exception as e:
                print(f"Error occurred while getting flight details: {e}")
                model = "N/A"
            link = fr_api.get_flight_details(flight)["aircraft"]["images"]["thumbnails"][0]["link"]
            airAmbulance = [
                "Airbus H135 T3",
                "Airbus H145 T2",
                "Agusta Westland AW139",
                "Airbus H135",
                "Airbus H145",
                "Augusta Westland",
                "Airbus Helicopters H135",
                "Airbus Helicopters H145",
            ]
            # Airambulance registration: LN-OOX, 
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
            
            # if any(ambulance_model in model for ambulance_model in airAmbulance):
            if any(ambulance_model in model for ambulance_model in airAmbulance):
                print("Flight is an air ambulance")

            
            helicopters.append(flight_info)
            continue

        if is_norwegian_registred(flight):
            norwegian_flights.append(flight)
            continue




        # If flight is on ground the flight.on_ground is 1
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
                'model': model
            }
            flight_info_list.append(flight_info)
    return flight_info_list


get_flight_info()
# 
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


# airport = fr_api.get_airport("KJFK")
# distance = flight.get_distance_from(airport)

# print(f"The flight is {distance} km away from the airport.")

# Require premium subscribtion
#
# history_data = fr_api.get_history_data(flight, file_type="csv", time=1706529600)

# with open("history_data.csv", "w") as file:
# file.write(history_data)


# # tl_y = 61.64
# # tl_x = 3.58
# # br_y = 58.08
# # br_x = 12.66
# norwayCoords = { 61.64, 3.58, 58.08,12.66 }
# bounds = fr_api.get_bounds(norwayCoords)
# #   let bounds = frApi.getBoundsByPoint(norway);
# flights = fr_api.get_flights(bounds)

# print("Flights: ", flights)