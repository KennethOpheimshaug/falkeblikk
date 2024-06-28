# geosint

http://data.caa.no/nlr/norgesluftfartoyregister.json
Luftfartøyregister:   
* LN-C__: Ballongar
* LN-G__: Seglfly
* LN-O__: Helikopter
* LN-Y__: Mikrofly
Register over mikrofly blir ført av Norges Luftsportforbund (NLF).


Includes: 
    List over all registered aircrafts from luftfartøyregisteret and registered private aircraft from mikroflyregisteret.  


TODO
Add more info regarding FlightRadarAPI and project purpose. 


FlightRadarAPI:
# flights = fr_api.get_flights(...)  # Returns a list of Flight objects
# airports = fr_api.get_airports(...)  # Returns a list of Airport objects
# airlines = fr_api.get_airlines()
# zones = fr_api.get_zones()

# airport = fr_api.get_airport("KJFK")
# distance = flight.get_distance_from(airport)

# print(f"The flight is {distance} km away from the airport.")

# Require premium subscribtion
#
# history_data = fr_api.get_history_data(flight, file_type="csv", time=1706529600)
# with open("history_data.csv", "w") as file:
# file.write(history_data)