import json
import os
import logging
import sys

# Ensure paths module exists
try:
    import paths
    LOG_FILE = paths.LOG_FILE 
    AIRCRAFT_CODES_PATH = paths.AIRCRAFT_CODES_PATH
except ImportError:
    LOG_FILE = os.path.join(os.path.dirname(__file__), 'log.txt')
    AIRCRAFT_CODES_PATH = os.path.join(os.path.dirname(__file__), 'Data', 'aircraft_codes.json')
    print("Warning: paths module not found. Using default paths.")

# Set up script path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
try:
    from script import ufos
except ImportError:
    print("Error: Could not import 'ufos' from script. Ensure script.py exists and contains ufos data.")
    ufos = []

# Logging Configuration
def setup_logging(log_file):
    logging.basicConfig(filename=log_file, level=logging.INFO,
                        format='%(asctime)s - %(levelname)s - %(message)s')
    logging.info("Logging is set up.")

# Load aircraft codes
def load_aircraft_codes(aircraft_codes_path):
    if os.path.exists(aircraft_codes_path):
        try:
            with open(aircraft_codes_path, 'r') as file:
                logging.info("Aircraft codes loaded from aircraft_codes.json")
                return json.load(file)
        except Exception as e:
            logging.error(f"Error loading aircraft codes: {e}")
            return {}
    else:
        logging.warning("No aircraft codes file found. Starting with an empty dictionary.")
        return {}

# Add a new aircraft code
def add_aircraft_code(aircraft_code, model, aircraft_codes):
    aircraft_code = aircraft_code.strip()
    
    if aircraft_code and aircraft_code not in aircraft_codes:
        aircraft_codes[aircraft_code] = {
            'aircraft_code': aircraft_code,
            'model': model.strip() if model else 'N/A',
            'engine': ""
        }
        return True
    return False

# Process flights
def process_flights(ufos, aircraft_codes):
    new_entries_count = 0
    for flight in ufos:
        if add_aircraft_code(flight.get('aircraft_code', '').strip(), flight.get('model', 'N/A'), aircraft_codes):
            new_entries_count += 1
    logging.info(f"New entries added in this iteration: {new_entries_count}")
    return new_entries_count

# Save aircraft codes
def save_aircraft_codes(aircraft_codes):
    try:
        print("Saving UFO to aircraft_codes")
        directory = os.path.dirname(AIRCRAFT_CODES_PATH)
        
        if not os.path.exists(directory):
            logging.warning(f"Directory {directory} does not exist. Creating it.")
            os.makedirs(directory)
        
        with open(AIRCRAFT_CODES_PATH, 'w') as file:
            json.dump(aircraft_codes, file, indent=4)
        logging.info(f"Aircraft codes written to {AIRCRAFT_CODES_PATH}. Total entries: {len(aircraft_codes)}")
    except Exception as e:
        logging.error(f"Error writing to file: {e}")

# Main function
def main():
    setup_logging(LOG_FILE)
    aircraft_codes = load_aircraft_codes(AIRCRAFT_CODES_PATH)
    new_entries_count = process_flights(ufos, aircraft_codes)
    
    if new_entries_count > 0:
        save_aircraft_codes(aircraft_codes)
    else:
        logging.info("No new entries added in this iteration.")
    
    logging.info(f"Final number of aircraft codes: {len(aircraft_codes)}")

if __name__ == '__main__':
    main()
