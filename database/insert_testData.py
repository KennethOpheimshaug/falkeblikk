import psycopg2
import json
from config import load_config
from uts import Flight, calculate_flight_info

def create_testData_table():
    """ Create the testData and trail tables if they don't exist """
    test_data_sql = """
    CREATE TABLE IF NOT EXISTS testData (
        flight_id VARCHAR(30) PRIMARY KEY,
        model VARCHAR(250) NOT NULL,
        coordinates GEOGRAPHY NOT NULL,
        heading INTEGER NOT NULL,
        altitude INTEGER NOT NULL,
        groundspeed INTEGER NOT NULL,
        reverse_heading INTEGER NOT NULL,
        registration VARCHAR(10) NOT NULL,
        formatted_time VARCHAR(250) NOT NULL,
        closest_5 GEOGRAPHY NOT NULL,
        closest_10 GEOGRAPHY NOT NULL,
        closest_15 GEOGRAPHY NOT NULL,
        closest_20 GEOGRAPHY NOT NULL,
        closest_timestamps_info JSONB NOT NULL
    )
    """
    trail_sql = """
    CREATE TABLE IF NOT EXISTS trail (
        flight_id VARCHAR(30),
        ts INTEGER,
        coordinates GEOGRAPHY NOT NULL,
        alt INTEGER,
        spd INTEGER,
        hd INTEGER,
        PRIMARY KEY (flight_id, ts),
        FOREIGN KEY (flight_id) REFERENCES testData (flight_id) ON DELETE CASCADE
    )
    """
    config = load_config()
    config['sslmode'] = 'require'
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                cur.execute(test_data_sql)
                cur.execute(trail_sql)
            conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("Failed to create tables:", error)


create_testData_table()

def insert_or_update_testData():
    """ Insert or update multiple flights into the testData table and insert trails into the trail table """

    test_data_sql = """
    INSERT INTO testData(flight_id, model, coordinates, heading, altitude, groundspeed, reverse_heading, registration, formatted_time, closest_5, closest_10, closest_15, closest_20, closest_timestamps_info) 
    VALUES(%(flight_id)s, %(model)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(heading)s, %(altitude)s, %(groundspeed)s, %(reverse_heading)s, %(registration)s, %(formatted_time)s, ST_SetSRID(ST_GeomFromText(%(closest_5)s), 4326), ST_SetSRID(ST_GeomFromText(%(closest_10)s), 4326), ST_SetSRID(ST_GeomFromText(%(closest_15)s), 4326), ST_SetSRID(ST_GeomFromText(%(closest_20)s), 4326), %(closest_timestamps_info)s::jsonb) 
    ON CONFLICT (flight_id) DO UPDATE SET
    model = excluded.model,
    coordinates = excluded.coordinates,
    heading = excluded.heading,
    altitude = excluded.altitude,
    groundspeed = excluded.groundspeed,
    reverse_heading = excluded.reverse_heading,
    registration = excluded.registration,
    formatted_time = excluded.formatted_time,
    closest_5 = excluded.closest_5,
    closest_10 = excluded.closest_10,
    closest_15 = excluded.closest_15,
    closest_20 = excluded.closest_20,
    closest_timestamps_info = excluded.closest_timestamps_info
    RETURNING *
    """
    
    trail_sql = """
    INSERT INTO trail(flight_id, ts, coordinates, alt, spd, hd) 
    VALUES(%(flight_id)s, %(ts)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(alt)s, %(spd)s, %(hd)s)
    ON CONFLICT (flight_id, ts) DO NOTHING
    """
    
    required_keys = {'flight_id', 'model', 'coordinates', 'heading', 'altitude', 'groundspeed', 'reverse_heading', 'registration', 'formatted_time', 'closest_5', 'closest_10', 'closest_15', 'closest_20', 'closest_timestamps_info'}
    
    config = load_config()
    config['sslmode'] = 'require'
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                file_path = '/home/kenneth/Desktop/prosjekt/flightRadar/database/testData.json'
                with open(file_path) as f:
                    testData = json.load(f)
                all_flights = {flight_id: Flight(flight_id, data) for flight_id, data in testData.items()}
                for flight_id, flight in all_flights.items():
                    testDataFlights = calculate_flight_info(flight)
                    for flight_info in testDataFlights:  # Iterate over the flight information
                        if not required_keys.issubset(flight_info.keys()):
                            print(f"Missing keys in testData: {required_keys - flight_info.keys()}")
                            continue
                        # Ensure closest_timestamps_info is a JSON string
                        flight_info['closest_timestamps_info'] = json.dumps(flight_info['closest_timestamps_info'])
                        cur.execute(test_data_sql, flight_info)
                        
                        # Insert trail data
                        for trail_point in json.loads(flight_info['closest_timestamps_info']):
                            if 'lat' in trail_point and 'lng' in trail_point:
                                trail_data = {
                                    'flight_id': flight_info['flight_id'],
                                    'ts': trail_point['ts'],
                                    'coordinates': f"POINT({trail_point['lng']} {trail_point['lat']})",
                                    'alt': trail_point['alt'],
                                    'spd': trail_point['spd'],
                                    'hd': trail_point['hd']
                                }
                            else:
                                print(f"Missing 'lat' or 'lng' in trail_point: {trail_point}")
                            cur.execute(trail_sql, trail_data)

            # commit the changes to the database
            conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("SOMETHING CRASHED!", error)     

if __name__ == '__main__':
    insert_or_update_testData()
    print("Testdata inserted successfully")
