import psycopg2
import json
from config import load_config
from script import helicopters, jets, propellers

def insert_or_update_many_flights():
    """Insert or update multiple flights into the jets, propellers, and helicopters tables"""

    flight_sql = """
    INSERT INTO {table}(flight_id, coordinates, aircraft_code, heading, altitude, groundspeed, reverse_heading, registration, formatted_time, closest_timestamps_info) 
    VALUES(%(flight_id)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(aircraft_code)s, %(heading)s, %(altitude)s, %(groundspeed)s, %(reverse_heading)s, %(registration)s, %(formatted_time)s, %(closest_timestamps_info)s::jsonb) 
    ON CONFLICT (flight_id) DO UPDATE SET
    aircraft_code = excluded.aircraft_code,
    model = excluded.model,
    coordinates = excluded.coordinates,
    heading = excluded.heading,
    altitude = excluded.altitude,
    groundspeed = excluded.groundspeed,
    reverse_heading = excluded.reverse_heading,
    registration = excluded.registration,
    formatted_time = excluded.formatted_time,
    closest_timestamps_info = excluded.closest_timestamps_info
    RETURNING *
    """

    # trail_sql = """
    # INSERT INTO trail(flight_id, ts, coordinates, alt, spd, hd) 
    # VALUES(%(flight_id)s, %(ts)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(alt)s, %(spd)s, %(hd)s)
    # ON CONFLICT (flight_id, ts) DO NOTHING
    # """

    config = load_config()
    config['sslmode'] = 'require'
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                # Insert jets
                for flight in jets:
                    # process_flight(cur, flight, flight_sql.format(table='jets'), trail_sql)
                    process_flight(cur, flight, flight_sql.format(table='jets'))
                
                # Insert propellers
                for flight in propellers:
                    # process_flight(cur, flight, flight_sql.format(table='propellers'), trail_sql)
                    process_flight(cur, flight, flight_sql.format(table='propellers'))
                
                # Insert helicopters
                for flight in helicopters:
                    # process_flight(cur, flight, flight_sql.format(table='helicopters'), trail_sql)
                    process_flight(cur, flight, flight_sql.format(table='helicopters'))
                
                # Commit the changes to the database
                conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("SOMETHING CRASHED!", error)
# def process_flight(cur, flight, flight_sql, trail_sql):
def process_flight(cur, flight, flight_sql):
    try:
        flight['closest_timestamps_info'] = json.dumps(flight['closest_timestamps_info'])
        cur.execute(flight_sql, flight)
        # insert_trail_data(cur, trail_sql, flight)
    except Exception as e:
        print(f"Error processing flight {flight['flight_id']}: {e}")

def insert_trail_data(cur, trail_sql, flight):
    """Insert trail data into the trail table"""
    try:
        trail_info = json.loads(flight['closest_timestamps_info'])
        print(type(trail_info))
        if isinstance(trail_info, list):
            print("This is a list", trail_info)
        else:
            print("This is not a list", trail_info)
            print(type(trail_info))
        # print(f"Processing trail_info: {trail_info}")
        # for trail_point in trail_info:
        #     # Add debug print to inspect the trail_point content
        #     print(f"Processing trail_point: {trail_point}")
        # if 'lat' in trail_info and 'lng' in trail_info:
        #     trail_data = {
        #         'flight_id': flight['flight_id'],
        #         'ts': trail_info['ts'],
        #         'coordinates': f"POINT({trail_info['lng']} {trail_info['lat']})",
        #         'alt': trail_info['alt'],
        #         'spd': trail_info['spd'],
        #         'hd': trail_info['hd']
        #     }
        #     cur.execute(trail_sql, trail_data)
        # else:
        #     print(f"Missing 'lat' or 'lng' in trail_point: {trail_info}")
    except json.JSONDecodeError as e:
        print(f"Error decoding JSON for flight {flight['flight_id']}: {e}")
    except Exception as e:
        print(f"Error inserting trail data for flight {flight['flight_id']}: {e}")

if __name__ == '__main__':
    insert_or_update_many_flights()
    print("Data inserted successfully")
