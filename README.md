                       _       _   
   __ _  ___  ___  ___(_)_ __ | |_ 
  / _` |/ _ \/ _ \/ __| | '_ \| __|
 | (_| |  __/ (_) \__ \ | | | | |_ 
  \__, |\___|\___/|___/_|_| |_|\__|
  |___/  
                          

# Luftfartøyregister:
http://data.caa.no/nlr/norgesluftfartoyregister.json

    * LN-C__: Ballonger
    * LN-G__: Seglfly
    * LN-O__: Helikopter
    * LN-Y__: Mikrofly
Register over mikrofly blir ført av Norges Luftsportforbund (NLF).


# Includes: 
    List over all registered aircrafts from luftfartøyregisteret and registered private aircraft from mikroflyregisteret.  


# TODO:

# BUGS
    [] collect_aircraft_coordinates() are fawlty. However, the save_tracking_data() on line 368 appears to be correct. Need to implement the logic  over to collect_aircraft_coordinates. 
    [] Spinner is currently not showing - see commented out main() at bottom. 

# Priority:
    [X] When script.snap_flight_info() runs - auto insert in DB the aircraft-type that corresponds user input; jet, helikopter or propeller.
    [] Make trail work in QGIS.
    [X] When running script.collect_aircraft_coordinates() - the data must be continously inserted in DB table - tracking. 
    [] When running script.py - collect_aircraft_coordinates() should run continously while waiting for user prompt for activating snap_flight_info()

[] Add more info regarding FlightRadarAPI and project purpose. 

[X] Find a way to connect files and functions. When a UFO is found - add it in aircraftICAO.json. 
When a flight is updated, also uodate the DB. 

[X] Add live lightning-data from MET

[] When details fails - retry at end of rotation.
[X] Check for double entries. Made method in utils.py
[] Add "Owner" to micro-flights

Implement snapshot-logic for DB-insertion - new snapshot =  new entry in DB.
Add relevant coordinates for each relevant aircraft.

[X] Trackings-mode - tracks different flights in a selected area. 
    [X] Add previous coordinate in an expanding trail-list.
    [-] Seperate different aircraft-types

[] Snapshot-function: When activated - create a snapshot of current flights in a selected area. 
    [X] If an aircraft has a trail, it shows intervals in two different types:
        1) Show intervals for 300 and 600 seconds. 5 and 10 minutes. 
        2) Show intervals for 300, 600, 900 and 1200 seconds. 5, 10, 15 and 20 minutes. 
    [X] Create tables for jets, propellers and helicopters in DB. 
    [X] When snap-function is ran: put jets, helicopters and propeller-aircraft in separate tables.

[] Handle args. 
    [X] Type of aircraft 
    [] lightning etc. 
[X] Live-track continously
[X] Create a summary-logfile to collect and double vhech flights and details - including altitude and trail.
[] Connect and handle weatherdata from Frost-API. 
[] When UFO is found - add to new ufo-table with corresponding icon.


# FlightRadarAPI:
flights = fr_api.get_flights(...)  # Returns a list of Flight objects
airports = fr_api.get_airports(...)  # Returns a list of Airport objects
airlines = fr_api.get_airlines()
zones = fr_api.get_zones()

airport = fr_api.get_airport("KJFK")
distance = flight.get_distance_from(airport)

print(f"The flight is {distance} km away from the airport.")

Require premium subscribtion

history_data = fr_api.get_history_data(flight, file_type="csv", time=1706529600)
with open("history_data.csv", "w") as file:
file.write(history_data)
