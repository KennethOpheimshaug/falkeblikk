import threading
import time
from progress.spinner import Spinner
from script import collect_aircraft_coordinates, real_flights, generate_summary_and_write_files, snap_flight_info, stop_collecting, resume_collecting

iteration = 1 

def main():
    print('Starting Geosint application...')

    aircraft_type = input("Please insert aircraft type (jet, helikopter, propeller, all): ").strip().lower()
    if aircraft_type not in ["jet", "helikopter", "propeller", "all"]:
        print("Invalid input. Please try again.")
        return 

    resume_collecting.set()

    collecting_thread = threading.Thread(target=collect_aircraft_coordinates)
    collecting_thread.start()

    try:
        global iteration
        print(f"Iteration: {iteration}")
        print("Length of flightslist:", len(real_flights))

        spinner = Spinner("Processing ")
        for _ in range(30):
            spinner.next()
            time.sleep(0.1)

        snap_flight_info(aircraft_type)
        generate_summary_and_write_files()

        iteration += 1
        time.sleep(1)

        print("Done processing flights!")
        print("Program finished.")

    except KeyboardInterrupt:
        print("\nExiting program...")

    finally:
        stop_collecting.set()
        collecting_thread.join()
        generate_summary_and_write_files()

if __name__ == '__main__':
    main()