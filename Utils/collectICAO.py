import json
import os
import logging
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from script import ufos

######## This script is set to CRON-job every 5 minutes ########
######## It collects ICAO codes from the UFOs and stores them in a JSON file named aircraft_codes.json ########

# Set up logging
log_file = '/home/kenneth/Desktop/prosjekt/geosint/logs/collectICAO.txt'
logging.basicConfig(filename=log_file, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

aircraft_codes_path = '/home/kenneth/Desktop/prosjekt/geosint/Data/aircraft_codes.json'

# Try to load the aircraft codes from the JSON file
try:
    with open(aircraft_codes_path, 'r') as file:
        aircraft_codes = json.load(file)
        logging.info("Aircraft codes loaded from aircraft_codes.json")
except FileNotFoundError:
    logging.error("Error finding aircraft codes! Starting with an empty dictionary.")
    aircraft_codes = {}

# Function to add new aircraft code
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

# Initialize the counter for new entries
new_entries_count = 0
icao_codes = set(aircraft_codes.keys())

# Process flights and add aircraft codes
for flight_info in ufos:
    if add_aircraft_code(flight_info):
        new_entries_count += 1
        icao_codes.add(flight_info['aircraft_code'])

for flight in ufos:
    if add_aircraft_code({
        'aircraft_code': flight['aircraft_code'],
        'model': flight.get('model', 'N/A')
    }):
        new_entries_count += 1
        icao_codes.add(flight['aircraft_code'])

logging.info(f"New entries added in this iteration: {new_entries_count}")

# Ensure the directory for aircraft codes exists
directory = os.path.dirname(aircraft_codes_path)
if not os.path.exists(directory):
    logging.warning(f"Directory {directory} does not exist. Creating it.")
    os.makedirs(directory)

# Save the updated aircraft codes if there are new entries
if new_entries_count > 0:
    try:
        with open(aircraft_codes_path, 'w') as file:
            json.dump(aircraft_codes, file, indent=4)
        logging.info(f"Aircraft codes written to aircraft_codes.json. Total entries: {len(aircraft_codes)}")
    except Exception as e:
        logging.error(f"Error writing to file: {e}")
else:
    logging.info("No new entries added in this iteration.")

logging.info(f"Final number of aircraft codes: {len(aircraft_codes)}")
