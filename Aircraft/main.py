#!/home/kenneth/Desktop/prosjekt/geosint/bin/python
import time
import os
import sys
from progress.spinner import Spinner

# Ensure project root is on sys.path when running from the Aircraft subfolder
CURRENT_DIR = os.path.dirname(__file__)
ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, os.pardir))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from Utils.utils import enable_utf8_console

# Must happen before any worker thread starts: the tracking loop logs emoji, and a
# UnicodeEncodeError on the cp1252 console used to kill the thread outright.
enable_utf8_console()

from database.insert import insert_or_update_many_flights
from Aircraft.script import (
    generate_summary_and_write_files,
    snap_flight_info,
    start_continuous_save_to_db,
    stop_collecting,
)

def main():
    print('Starting Geosint application...')
    start_time = time.time()

    # Tracking runs continuously from the moment the app starts, independent of the
    # prompt below -- it keeps polling and saving to the `tracking` table while the
    # user is still deciding what to type. There is exactly one collector: earlier
    # this also started collect_aircraft_coordinates() directly in its own thread,
    # which duplicated the polling this loop already does and raced on the same
    # unlocked tracking_data/ufos globals.
    tracking_thread = start_continuous_save_to_db()

    try:
        aircraft_type = input("\nPlease insert aircraft type (jet, helikopter, propeller, all): ").strip().lower()
        if aircraft_type not in ["jet", "helikopter", "propeller", "all"]:
            print("Invalid input. Please try again.")
            return

        print("Tracking flights for:", aircraft_type)

        spinner = Spinner("Processing... ")  # Ensure the message is a properly formatted string
        for _ in range(30):
            spinner.next()
            time.sleep(0.1)
        snap_flight_info(aircraft_type)  # stops continuous tracking, then saves this category
        tracking_thread.join()  # wait for the tracking loop to actually exit before proceeding
        insert_or_update_many_flights()
        generate_summary_and_write_files()

        print("Done processing flights!")

    except KeyboardInterrupt:
        print("\nExiting program...")

    finally:
        stop_collecting.set()
        tracking_thread.join()
        generate_summary_and_write_files()
        print('Geosint application finished!')
        end_time = time.time()
        execution_time = end_time - start_time
        print('Execution time: {:.2f} seconds'.format(execution_time))

if __name__ == '__main__':
    main()