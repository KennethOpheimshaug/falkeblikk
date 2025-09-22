# from FlightRadar24 import FlightRadar24API
# from datetime import datetime
# from dateutil import tz
# import time
# import os
# import sys

# # Ensure project root is on sys.path when running from the Aircraft subfolder
# CURRENT_DIR = os.path.dirname(__file__)
# ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, os.pardir))
# if ROOT_DIR not in sys.path:
#     sys.path.insert(0, ROOT_DIR)

# import Aircraft.script as script

# print('Starting Geosint application...')
# iteration = 1

# # Initialize data containers
# microflights = []
# flight_info_list = []
# norwegian_flights = []
# helicopters = []
# ground_units = []
# gliders = []
# non_flights = []
# jets = []
# propellers = []
# ufos = []
# detail_errors = []
# flight_data = {}


# # Utilize functions from script.py
# # is_micro_registred = script.is_micro_registred
# # is_helicopter = script.is_helicopter
# # # is_glider = script.is_glider
# # is_norwegian_registred = script.is_norwegian_registred
# # luftambulanse_registreringsmerker = script.luftambulanse_registreringsmerker

# def track_flights():
#     global iteration
#     print('Starting Tracking...')
#     start_time = time.time()

#     fr_api = FlightRadar24API()
#     norway_bounds = fr_api.get_bounds({'tl_y': 63.520434, 'tl_x': 4.589385, 'br_y': 58.08, 'br_x': 12.66})

#     flights = fr_api.get_flights(bounds=norway_bounds)
#     # print(f"Number of flights fetched: {len(flights)}")

#     for flight in flights:
#         print(f"Processing flight ID: {flight.id}, Aircraft code: {flight.aircraft_code}")
#         datetime_utc = datetime.fromtimestamp(flight.time)
#         local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
#         trail_item = [flight.time, flight.longitude, flight.latitude, flight.altitude]

#         if flight.id not in flight_data:
#             # Initialize flight info with trail
#             flight_info = {
#                 'flight_id': flight.id,
#                 'aircraft_code': flight.aircraft_code,
#                 'coordinates': f'POINT({flight.longitude} {flight.latitude})',
#                 'heading': flight.heading,
#                 'altitude': flight.altitude,
#                 'groundspeed': flight.ground_speed,
#                 'registration': flight.registration,
#                 'formatted_time': local_time,
#                 'time': flight.time,
#                 'vertical_speed': flight.vertical_speed,
#                 'trail': [trail_item]
#             }
#             flight_data[flight.id] = flight_info
#         else:
#             flight_info = flight_data[flight.id]
#             flight_info['trail'].append(trail_item)
#             flight_info.update({
#                 'coordinates': f'POINT({flight.longitude} {flight.latitude})',
#                 'heading': flight.heading,
#                 'altitude': flight.altitude,
#                 'groundspeed': flight.ground_speed,
#                 'registration': flight.registration,
#                 'formatted_time': local_time,
#                 'time': flight.time,
#                 'vertical_speed': flight.vertical_speed,
#             })

#         # Determine engine type and categorize flights
#         if script.is_glider(flight):
#             gliders.append(flight)
#             continue

#         if flight.aircraft_code == 'GRND':
#             ground_units.append(flight)
#             continue

#         if flight.on_ground == 1 or flight.altitude == 0:
#             non_flights.append(flight)
#             continue

#         engine_type = script.icao_data.get(flight.aircraft_code, {}).get('engine')
#         engine_categories = {
#             'helikopter': helicopters,
#             'jet': jets,
#             'propeller': propellers
#         }
#         if engine_type in engine_categories:
#             # print(f"Flight ID {flight.id} aircraft code: {flight.aircraft_code} - is categorized as {engine_type}.")
#             if flight_info['flight_id'] not in [f['flight_id'] for f in engine_categories[engine_type]]:
#                 engine_categories[engine_type].append(flight_info)
#             else:
#                 for i, engine_flight in enumerate(engine_categories[engine_type]):
#                     if engine_flight['flight_id'] == flight_info['flight_id']:
#                         if trail_item[0] not in engine_flight['trail']:
#                             engine_flight['trail'].append(trail_item)
#                         engine_categories[engine_type][i].update(flight_info)
#                         break
#         else:
#             # print(f"Flight ID {flight.id} is categorized as UFO.")
#             for i, ufo in enumerate(ufos):
#                 if ufo['flight_id'] == flight_info['flight_id']:
#                     ufo['trail'].append(trail_item)
#                     ufos[i].update(flight_info)
#                     break
#             else:
#                 ufos.append(flight_info)

#     print("This is the first jet in jets: ", jets[0] if jets else "No jets")
#     print("###############################################")
#     print(f"Iteration # {iteration}")
#     print("Jets", len(jets))
#     print("Propellers", len(propellers))
#     print("Helicopters", len(helicopters))
#     if ufos:
#         print("UFOs", len(ufos))
#         print("UFOs", ufos)
#     print(f"Number of flights: {len(jets) + len(propellers) + len(helicopters)}")
#     print(f"Tracking took {time.time() - start_time:.2f} seconds")
#     print("///////////////////////////////////////////////")
    
#     iteration += 1
#     return flights

# if __name__ == "__main__":
#     while True:
#         track_flights()
#         time.sleep(10)
