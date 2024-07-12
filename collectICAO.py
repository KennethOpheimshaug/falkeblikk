import json
from script import flight_info_list, norwegian_flights

# Load existing aircraft codes JSON if it exists
aircraft_codes_path = '/home/kenneth/Desktop/prosjekt/geosint/Data/aircraft_codes.json'
try:
    with open(aircraft_codes_path, 'r') as file:
        aircraft_codes = json.load(file)
        print("Aircraft codes loaded from aircraft_codes.json")
except FileNotFoundError:
    print("Error finding aircraft codes!")
    aircraft_codes = {}

# Function to add aircraft codes
def add_aircraft_code(flight_info):
    aircraft_code = flight_info.get('aircraft_code')
    if aircraft_code and aircraft_code not in aircraft_codes:
        aircraft_codes[aircraft_code] = {
            'aircraft_code': aircraft_code,
            'model': flight_info.get('model', 'N/A'),
            'engine': ""
        }
        return True
    return False

# Main loop to run iterations until the length of aircraft_codes is at least 100
# while len(aircraft_codes) < 100:
new_entries_count = 0
    
# Add aircraft codes from flight_info_list and norwegian_flights
for flight_info in flight_info_list:
    if add_aircraft_code(flight_info):
        new_entries_count += 1

# Final number of aircraft codes: 60. Line 302 in json-file

for flight in norwegian_flights:
    if add_aircraft_code({
        'aircraft_code': flight.aircraft_code,
        'model': flight.model if hasattr(flight, 'model') else 'N/A'
    }):
        new_entries_count += 1

print(f"New entries added in this iteration: {new_entries_count}")

# Write updated aircraft codes to JSON file only if new entries were added
if new_entries_count > 0:
    with open(aircraft_codes_path, 'w') as file:
        json.dump(aircraft_codes, file, indent=4)
    print(f"Aircraft codes written to aircraft_codes.json. Total entries: {len(aircraft_codes)}")
else:
    print("No new entries added in this iteration.")

# Final output
print("Final number of aircraft codes:", len(aircraft_codes))
