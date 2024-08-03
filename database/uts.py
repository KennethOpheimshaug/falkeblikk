# import datetime
# import json
# from dateutil import tz
# import os

# file_path = '/home/kenneth/Desktop/prosjekt/geosint/database/testData.json'
# if os.path.exists(file_path):
#     with open(file_path) as f:
#         testData = json.load(f)
# else:
#     print("File testData.json does not exist.")
#     testData = {}

# class Flight:
#     def __init__(self, flight_id, data):
#         self.flight_id = flight_id
#         self.trail = [trail for trail in data.get('trail', []) if 'ts' in trail]
#         self.on_ground = data.get('status', {}).get('live', True)
#         self.altitude = self.get_initial_altitude()
#         # self.time = data.get('time', {}).get('real', {}).get('departure', 0)
#         self.time = datetime.datetime.now(datetime.UTC)
#         self.heading = self.get_initial_heading()
#         self.longitude = self.get_initial_longitude()
#         self.latitude = self.get_initial_latitude()
#         self.ground_speed = self.get_initial_speed()
#         self.registration = data.get('aircraft', {}).get('registration', 'N/A')
#         self.model = data.get('aircraft', {}).get('model', {}).get('text', 'N/A')

#     def get_initial_altitude(self):
#         if self.trail:
#             return self.trail[0].get('alt', 0)
#         return 0

#     def get_initial_heading(self):
#         if self.trail:
#             return self.trail[0].get('hd', 0)
#         return 0

#     def get_initial_longitude(self):
#         if self.trail:
#             return self.trail[0].get('lng', 0)
#         return 0

#     def get_initial_latitude(self):
#         if self.trail:
#             return self.trail[0].get('lat', 0)
#         return 0

#     def get_initial_speed(self):
#         if self.trail:
#             return self.trail[0].get('spd', 0)
#         return 0

#     def get_timestamps(self):
#         return [trail['ts'] for trail in self.trail]
#         # return sorted([trail['ts'] for trail in self.trail])

#     def get_closest_timestamp(self, target):
#         timestamps = self.get_timestamps()
#         return min(timestamps, key=lambda x: abs(x - target))

#     def get_info_at_timestamp(self, timestamp):
#         return [trail for trail in self.trail if trail['ts'] == timestamp]

#     def __repr__(self):
#         return f"Flight(flight_id={self.flight_id}, model={self.model}, altitude={self.altitude}, registration={self.registration})"

# all_flights = {flight_id: Flight(flight_id, data) for flight_id, data in testData.items()}

# def calculate_flight_info(flight):
#     timestamps = flight.get_timestamps()
#     if not timestamps:
#         print(f"No timestamps found for flight {flight.flight_id}.")
#         return

#     first_timestamp = timestamps[0]

#     intervals = [300, 600, 900, 1200]
#     closest_timestamps = {interval: flight.get_closest_timestamp(first_timestamp - interval) for interval in intervals}

#     closest_timestamps_info = {}
#     for interval, ts in closest_timestamps.items():
#         info = flight.get_info_at_timestamp(ts)
#         if info:
#             closest_timestamps_info[interval] = info[0]  # assuming there is always one item per timestamp

#     flight_info_list = []
#     # datetime_utc = datetime.datetime.fromtimestamp(flight.time)
#     if flight.time is not None:
#         datetime_utc = datetime.datetime.fromtimestamp(flight.time)
#     else:
#         raise ValueError("flight.time is None, cannot convert to datetime")


#     local_time = datetime_utc.astimezone(tz.tzlocal()).strftime("%H:%M:%S %d %B")
#     reverse_heading = (flight.heading + 180) % 360

#     flight_info = {
#         'flight_id': flight.flight_id,
#         'model': flight.model,
#         'coordinates': f"POINT({flight.longitude} {flight.latitude})",
#         'heading': flight.heading,
#         'reverse_heading': reverse_heading,
#         'altitude': flight.altitude,
#         'groundspeed': flight.ground_speed,
#         'registration': flight.registration,
#         'formatted_time': local_time,
#         'closest_5': f"POINT({closest_timestamps_info[300]['lng']} {closest_timestamps_info[300]['lat']})",
#         'closest_10': f"POINT({closest_timestamps_info[600]['lng']} {closest_timestamps_info[600]['lat']})",
#         'closest_15': f"POINT({closest_timestamps_info[900]['lng']} {closest_timestamps_info[900]['lat']})",
#         'closest_20': f"POINT({closest_timestamps_info[1200]['lng']} {closest_timestamps_info[1200]['lat']})",
#         'closest_timestamps_info': list(closest_timestamps_info.values())
#     }
#     flight_info_list.append(flight_info)
#     return flight_info_list

# flight_info_collection = []
# for flight_id, flight in all_flights.items():
#     flight_info_list = calculate_flight_info(flight)
#     if flight_info_list:
#         flight_info_collection.extend(flight_info_list)

# for flight_info in flight_info_collection:
#     print(flight_info)
