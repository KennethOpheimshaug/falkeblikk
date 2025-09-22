import psycopg2
import json
from database.config import load_config
from Aircraft.script import helicopters, jets, propellers

def insert_or_update_many_flights():
    """Insert or update multiple flights into the jets, propellers, and helicopters tables"""

    flight_sql = """
    INSERT INTO {table}(flight_id, coordinates, aircraft_code, model, heading, altitude, groundspeed, registration, timestamp, formatted_time) 
    VALUES(%(flight_id)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(aircraft_code)s, %(model)s, %(heading)s, %(altitude)s, %(groundspeed)s, %(registration)s,%(timestamp)s, %(formatted_time)s) 
    ON CONFLICT (flight_id) DO UPDATE SET
    aircraft_code = excluded.aircraft_code,
    model = excluded.model,
    coordinates = excluded.coordinates,
    heading = excluded.heading,
    altitude = excluded.altitude,
    groundspeed = excluded.groundspeed,
    registration = excluded.registration,
    timestamp = excluded.timestamp
    RETURNING *
    """

    config = load_config()
    config['sslmode'] = 'disable'
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:              
                # Insert jets
                for flight in jets:
                    process_flight(cur, flight, flight_sql.format(table='jets'))
                
                # Insert propellers
                for flight in propellers:
                    process_flight(cur, flight, flight_sql.format(table='propellers'))
                
                # Insert helicopters
                for flight in helicopters:
                    process_flight(cur, flight, flight_sql.format(table='helicopters'))
                
                # Commit the changes to the database
                conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("SOMETHING CRASHED!", error)

def process_flight(cur, flight, flight_sql):
    try:
        # for key in ['closest_five', 'closest_ten', 'closest_fifteen', 'closest_twenty']:
        #     if flight[key] == 'N/A':
        #         flight[key] = None
        cur.execute(flight_sql, flight)
    except Exception as e:
        print(f"Error processing flight {flight['flight_id']}: {e}")
        print(flight)

if __name__ == '__main__':
    insert_or_update_many_flights()
    print("Data inserted successfully")
