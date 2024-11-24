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
    [] Spinner is currently not showing correctly.

# Priority:
    [] Add altitude, heading and aircraft_type for tracking-table.
    [] In tracking-QGIS add aircraft-icon in corrected heading. Check how to implement altitude coloring.

    [] When running snap-function - sort by aircraft-type and only snap wanted aircraft-type and continously track the rest. For this one need flight_detail(). Can maybe be done one time for each flight_id, and when there is i new entry. 
    [] Tracking need an "out-of-bounds"-logic implemented. For when an aircraft is over ocean or lands?
    [] When using snap-function, the table-name or session-data must be timestamped. So that next snap-function completion, the data is not overwritten but in a new table or tagged so that it is possible to differentiate in QGIS. 

[] Add more info regarding FlightRadarAPI and project purpose. 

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
[] Connect and handle weatherdata from Frost-API. 
[] When UFO is found - add to new ufo-table with corresponding icon.
[] Add meny-functionality so that user can tabdown in a meny for what one wants to do when? See AX-testbed for tips and implementation. 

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
