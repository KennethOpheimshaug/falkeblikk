                       _       _

** \_ \_** **\_ \_**(_)_ ** | |_
/ _` |/ _ \/ _ \/ **| | '_ \| \_\_|
| (_| | **/ (\_) \__ \ | | | | |_
\_\_, |\_**|\_**/|\_**/_|_| |\_|\_\_|
|\_\_\_/

# About:

QGIS:
This is a collection of scripts that implement QGIS and handles ,as of for now, weather fro MET API.
Main objective is that it collects from the API and saves it in directories - and then updates QGIS.
You need QGIS, OSGeo4W and GDal installed whith the paths and enviroment set up correctly. It's a painfull
task to to that - and I'm not quite sure how it worsk in details, but google is your friend.
It needs to be run by the OSGeo4W python interpreter, see how to run from terminal down below.

    About QGIS:
        QGIS is a geographic information system (GIS) software that is free and open-source.
        QGIS supports Windows, macOS, and Linux. It supports viewing, editing, printing, and analysis
        of geospatial data in a range of data formats. Its name comes from an abbreviation of its previous name, Quantum GIS.

    Although it seems pretty straight forward to implement .png to QGIS, its not. The scripts
    also reproject, add customized ground control points (GCP) and add coordinate reference systems (CRS), EPSG:25832, before
    converting the .png to .tif for correctly displaying in the map.

    Todo:
        Automaticly download radar images to Radar directory
        Run overlay.py on current and been files
        Implement those in MET API-group
            -> current
            -> been {file_day 1, file_day 2, file_day 3}


    Tree directory:
        Frost API
            -> logs
                -> radar
                    -> current
                        *file - overlay of latest image
                    -> been
                        *file - overlay of accumulated images
    Main objective:
        Automaticly download and convert .png from MET API.
        Implement correctly in group and layer-name in QGIS.
        Continously update the data.


    Scripts in play (so far) are:
        convertion.py
        handle_overlay.py


    ### DEPRECATED - USE PYQGIS FOR THIS ###
    How to run from terminal:
        C:\OSGeo4W\apps\Python312\python.exe c:/Users/KennethOpheimshaug/Dev/geosint/Qgis/convertion.py
        C:\OSGeo4W\apps\Python312\python.exe c:/Users/KennethOpheimshaug/Dev/geosint/Qgis/handle_overlay.py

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

    Create a search-function that retrieves all the aircrafts (by flight.id) in the last 10 minutes. Also need to fetch all the trail-data for that flight. Compare the list with current_flights and print diff with coords.

# BUGS

    [X] Spinner is currently not showing correctly.

# Priority:

    [X] Add altitude, heading and aircraft_type for tracking-table.
    [] In tracking-QGIS add aircraft-icon in corrected heading. Check how to implement altitude coloring.

    [] When running snap-function - sort by aircraft-type and only snap wanted aircraft-type and continously track the rest. For this one need flight_detail(). Can maybe be done one time for each flight_id, and when there is i new entry.
    [] Tracking need an "out-of-bounds"-logic implemented. For when an aircraft is over ocean or lands?
    [X] When using snap-function, the table-name or session-data must be timestamped. So that next snap-function completion, the data is not overwritten but in a new table or tagged so that it is possible to differentiate in QGIS.

[] Add more info regarding FlightRadarAPI and project purpose.

[] When details fails - retry at end of rotation.
[X] Check for double entries. Made method in utils.py
[] Add "Owner" to micro-flights

Implement snapshot-logic for DB-insertion - new snapshot = new entry in DB.
Add relevant coordinates for each relevant aircraft.

[X] Trackings-mode - tracks different flights in a selected area.
[X] Add previous coordinate in an expanding trail-list.
[-] Seperate different aircraft-types

[X] Snapshot-function: When activated - create a snapshot of current flights in a selected area.
[X] If an aircraft has a trail, it shows intervals in two different types: 1) Show intervals for 300 and 600 seconds. 5 and 10 minutes. 2) Show intervals for 300, 600, 900 and 1200 seconds. 5, 10, 15 and 20 minutes.
[X] Create tables for jets, propellers and helicopters in DB.
[X] When snap-function is ran: put jets, helicopters and propeller-aircraft in separate tables.

[] Handle args.
[X] Type of aircraft
[] lightning etc.
[X] Connect and handle weatherdata from Frost-API.
[X] When UFO is found - add to new ufo-table with corresponding icon.
[] Add meny-functionality so that user can tabdown in a meny for what one wants to do when? See AX-testbed for tips and implementation.

# FlightRadarAPI:

flights = fr_api.get_flights(...) # Returns a list of Flight objects
airports = fr_api.get_airports(...) # Returns a list of Airport objects
airlines = fr_api.get_airlines()
zones = fr_api.get_zones()

airport = fr_api.get_airport("KJFK")
distance = flight.get_distance_from(airport)

print(f"The flight is {distance} km away from the airport.")

Require premium subscribtion

history_data = fr_api.get_history_data(flight, file_type="csv", time=1706529600)
with open("history_data.csv", "w") as file:
file.write(history_data)
