import psycopg2
import time
from config import load_config
from script import get_flight_info

def insert_or_update_many_flights(get_flight_info):
    """ Insert or update multiple flights into the flightRadar_infos table  """

    sql = """
    INSERT INTO flightRadar_infos(flight_id, coordinates, heading, altitude, groundspeed, reverse_heading, registration, formated_time, closest_timestamps_info) 
    VALUES(%(flight_id)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(heading)s, %(altitude)s, %(groundspeed)s, %(reverse_heading)s, %(registration)s, %(formated_time)s, %(closest_timestamps_info)s::jsonb) 
    ON CONFLICT (flight_id) DO UPDATE SET
    coordinates = excluded.coordinates,
    heading = excluded.heading,
    altitude = excluded.altitude,
    groundspeed = excluded.groundspeed,
    reverse_heading = excluded.reverse_heading,
    registration = excluded.registration,
    formated_time = excluded.formated_time,
    closest_timestamps_info = excluded.closest_timestamps_info
    RETURNING *
    """
    
    required_keys = {'flight_id', 'coordinates', 'heading', 'altitude', 'groundspeed', 'reverse_heading', 'registration', 'formated_time', 'closest_timestamps_info'}
    
    config = load_config()
    config['sslmode'] = 'require'
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                flight_info = get_flight_info()  # Call the function to retrieve flight information
                for flight in flight_info:  # Iterate over the flight information
                    if not required_keys.issubset(flight.keys()):
                        print(f"Missing keys in flight_info: {required_keys - flight.keys()}")
                        continue
                    cur.execute(sql, flight)  # Pass the dictionary directly

            # commit the changes to the database
            conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("SOMETHING CRASHED!", error)   

# if __name__ == '__main__':
while True:
    insert_or_update_many_flights(get_flight_info)
    print("Data inserted successfully")
    time.sleep(10)
    print('Get', len(get_flight_info()), 'data')
