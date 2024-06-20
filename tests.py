from uts import Flight


import json

file_path = '/home/kenneth/Desktop/prosjekt/geosint/database/testData.json'
with open(file_path) as f:
    testData = json.load(f)
all_flights = {flight_id: Flight(flight_id, data) for flight_id, data in testData.items()}

def test_flight_coordinates():
    for flight_id, flight in all_flights.items():
        initial_longitude = flight.get_initial_longitude()
        initial_latitude = flight.get_initial_latitude()
        assert initial_longitude != 0, f"Initial longitude for flight {flight_id} is incorrect."
        assert initial_latitude != 0, f"Initial latitude for flight {flight_id} is incorrect."
        print(f"Flight {flight_id} initial coordinates are correct.")

def test_closest_timestamps():
    for flight_id, flight in all_flights.items():
        timestamps = flight.get_timestamps()
        if not timestamps:
            print(f"No timestamps found for flight {flight_id}.")
            continue

        first_timestamp = timestamps[0]
        intervals = [300, 600, 900, 1200]
        closest_timestamps = {interval: flight.get_closest_timestamp(first_timestamp + interval) for interval in intervals}
        
        for interval, ts in closest_timestamps.items():
            expected_time = first_timestamp + interval
            assert abs(expected_time - ts) <= min(timestamps), f"Closest timestamp for interval {interval} in flight {flight_id} is incorrect."
            print(f"Closest timestamp for interval {interval} in flight {flight_id} is correct.")

test_flight_coordinates()
test_closest_timestamps()


