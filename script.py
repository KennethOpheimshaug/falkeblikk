from FlightRadar24 import FlightRadar24API
from datetime import datetime
from dateutil import tz
import json

with open('Data/luftfartoyregister.json') as f:
    data = f.read()
private_flights = json.loads(data)

norske_registreringsmerker = [flight['Registreringsmerke'] for flight in private_flights['data']]


with open('Data/formatted_mfr.txt', 'r') as file:
    data = file.read()
microflights = json.loads(data)
print(microflights[0])
mikro_registreringsmerker = [flight['registration'] for flight in microflights]

print("Starting Geosint application...")
fr_api = FlightRadar24API()

# flights = fr_api.get_flights(...)  # Returns a list of Flight objects
# airports = fr_api.get_airports(...)  # Returns a list of Airport objects
# airlines = fr_api.get_airlines()
# zones = fr_api.get_zones()

norway_bounds = fr_api.get_bounds({ "tl_y": 61.64, "tl_x": 3.58, "br_y": 58.08, "br_x": 12.66 })
flights = fr_api.get_flights(bounds = norway_bounds)

# http://data.caa.no/nlr/norgesluftfartoyregister.json // returnerer JSON


# def get_microflights():
#     microflights = []  
#     for flight in flights:
#         is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker # Check if the flight is Norwegian registered
#         if is_micro_registred(flight):
#             datetime_utc = datetime.fromtimestamp(flight.time)
#             time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
#             reverse_heading = (flight.heading + 180) % 360

#             # Find the flight in the dataset and get the "Eier(e)"
#             for data_flight in microflights:
#                 if data_flight['registration'] == flight.registration:
#                     owner = data_flight['owner']
#                     break

#             flight_info = {
#                 'flight_id': flight.id,
#                 'coordinates': f"POINT({flight.longitude} {flight.latitude})",
#                 'heading': flight.heading,
#                 'reverse_heading': reverse_heading,
#                 'altitude': flight.altitude,
#                 'groundspeed': flight.ground_speed,
#                 'registration': flight.registration,
#                 'formated_time': time,
#                 'owner': owner
#             }
#             microflights.append(flight_info)
#     print(microflights[0])
#     return microflights

def get_norwegian_flights():
    norwegian_flights = []  
    for flight in flights:
        is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker # Check if the flight is Norwegian registered
        if is_norwegian_registred(flight):
            datetime_utc = datetime.fromtimestamp(flight.time)
            time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
            reverse_heading = (flight.heading + 180) % 360

            # Find the flight in the dataset and get the "Eier(e)"
            for data_flight in private_flights['data']:
                if data_flight['Registreringsmerke'] == flight.registration:
                    owner = data_flight['Eier(e)'][0]['Navn']
                    break

            flight_info = {
                'flight_id': flight.id,
                'coordinates': f"POINT({flight.longitude} {flight.latitude})",
                'heading': flight.heading,
                'reverse_heading': reverse_heading,
                'altitude': flight.altitude,
                'groundspeed': flight.ground_speed,
                'registration': flight.registration,
                'formated_time': time,
                'owner': owner
            }
            norwegian_flights.append(flight_info)
    return norwegian_flights


def get_flight_info():
    flight_info_list = []
    print("Getting flight info")
    is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker # Check if the flight is Norwegian registered
    # is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker # Check if the flight is micro registered
    for flight in flights:

        # if is_norwegian_registred(flight):
        #     break
        
        if flight.on_ground == False and flight.altitude > 0 and not is_norwegian_registred(flight):
        # if flight.on_ground == False and flight.altitude > 0 and not is_norwegian_registred(flight) or not is_micro_registred(flight):
            datetime_utc = datetime.fromtimestamp(flight.time)
            # try:
            #     flight_details = fr_api.get_flight_details(flight)['aircraft']['model']['text'] # Error-handling!
            # except Exception as e:
            #     print(f"Error occurred while getting flight details: {e}")
            #     flight_details = "N/A"
            # trail = fr_api.get_flight_details(flight)['trail']
            time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
            reverse_heading = (flight.heading + 180) % 360
            uts_time = int(datetime_utc.timestamp())
            
            
            flight_info = {
                'flight_id': flight.id,
                'coordinates': f"POINT({flight.longitude} {flight.latitude})",
                'heading': flight.heading,
                'reverse_heading': reverse_heading,
                'altitude': flight.altitude,
                'groundspeed': flight.ground_speed,
                'registration': flight.registration,
                'formated_time': time,
                'onGround': flight.on_ground,
                'uts_time': uts_time,
            }
            flight_info_list.append(flight_info)
    print(len(flight_info_list))
    return flight_info_list


get_flight_info()
get_norwegian_flights()
# get_microflights()


len_flights = len(get_flight_info())
len_norwegian_flights = len(get_norwegian_flights())
# len_microflights = len(get_microflights())

print("Flights: ", len_flights) 
print("Norwegian flights: ", len_norwegian_flights)
# print("Microflights: ", len_microflights)
print("Total flights: ", len_flights + len_norwegian_flights )
# print("Total flights: ", len_flights + len_norwegian_flights + len_microflights)

# Write get_flight_info and get_norwegian_flights() to a .txt file
with open('/home/kenneth/Desktop/prosjekt/geosint/output.txt', 'w') as file:
    file.write("Flight Info:\n")
    flight_info_list = get_flight_info()
    for flight_info in flight_info_list:
        file.write(str(flight_info) + "\n")

    file.write("\nNorwegian Flights:\n")
    norwegian_flights = get_norwegian_flights()
    for norwegian_flight in norwegian_flights:
        file.write(str(norwegian_flight) + "\n")

print("Data written to output.txt")


# def private_or_helicopter(flight_info_list):
#     private_aircraft = []
#     for flight in flight_info_list:
#         if flight.registration == flight['model']:
#             private_aircraft.append(flight)
#     return private_aircraft

# Converts UTC timestamp to datetime
    # Example:
        # Timestamp:  1716281100
        # Flight time (UTC): 2024-05-21 10:45:00
# timestamp = flight_details['status']
# timestamp = flight_details['status']['eventTime']['utc']
# timestamp = flight_details['time']['scheduled']['departure']
# print("Timestamp: ", timestamp)
# datetime_utc = datetime.fromtimestamp(timestamp)
# print("Flight time (UTC):", datetime_utc)
# flights.set_flight_details(flight_details)

# print("Flying to", flights.destination_airport_name)

# print("Flights: ", flight_details)
# Example: 
    # [
    # <(DH8D) LN-WDT - Altitude: 0 - Ground Speed: 13 - Heading: 81>, 
    # <(S92) LN-OIF - Altitude: 0 - Ground Speed: 10 - Heading: 306>, 
    # <(A20N) SE-RZZ - Altitude: 0 - Ground Speed: 11 - Heading: 261>, 
    # <(E195) SE-RSP - Altitude: 0 - Ground Speed: 0 - Heading: 157>
    # ]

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