import psycopg2
import json
from config import load_config
from script import helicopters, jets, propellers

def insert_or_update_many_flights():
    """Insert or update multiple flights into the jets, propellers, and helicopters tables"""

    flight_sql = """
    INSERT INTO {table}(flight_id, coordinates, aircraft_code, model, heading, altitude, groundspeed, reverse_heading, registration, timestamp, formatted_time, closest_timestamps_info, closest_five, closest_ten, closest_fifteen, closest_twenty) 
    VALUES(%(flight_id)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(aircraft_code)s, %(model)s, %(heading)s, %(altitude)s, %(groundspeed)s, %(reverse_heading)s, %(registration)s,%(timestamp)s, %(formatted_time)s, %(closest_timestamps_info)s::jsonb, ST_SetSRID(ST_GeomFromText(%(closest_five)s), 4326),ST_SetSRID(ST_GeomFromText(%(closest_ten)s), 4326),ST_SetSRID(ST_GeomFromText(%(closest_fifteen)s), 4326),ST_SetSRID(ST_GeomFromText(%(closest_twenty)s), 4326)) 
    ON CONFLICT (flight_id) DO UPDATE SET
    aircraft_code = excluded.aircraft_code,
    model = excluded.model,
    coordinates = excluded.coordinates,
    heading = excluded.heading,
    altitude = excluded.altitude,
    groundspeed = excluded.groundspeed,
    reverse_heading = excluded.reverse_heading,
    registration = excluded.registration,
    timestamp = excluded.timestamp,
    formatted_time = excluded.formatted_time,
    closest_timestamps_info = excluded.closest_timestamps_info,
    closest_five = excluded.closest_five,
    closest_ten = excluded.closest_ten,
    closest_fifteen = excluded.closest_fifteen,
    closest_twenty = excluded.closest_twenty
    RETURNING *
    """

    config = load_config()
    config['sslmode'] = 'require'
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
        flight['closest_timestamps_info'] = json.dumps(flight['closest_timestamps_info'])  # Convert to JSON
        cur.execute(flight_sql, flight)
    except Exception as e:
        print(f"Error processing flight {flight['flight_id']}: {e}")

def insert_trail_data(cur, trail_sql, flight):
    """Insert trail data into the trail table"""
    try:
        trail_info = json.loads(flight['closest_timestamps_info'])
        if isinstance(trail_info, list):
            for trail_point in trail_info:
                if 'lat' in trail_point and 'lng' in trail_point:
                    trail_data = {
                        'flight_id': flight['flight_id'],
                        'ts': trail_point['ts'],
                        'coordinates': f"POINT({trail_point['lng']} {trail_point['lat']})",
                        'alt': trail_point['alt'],
                        'spd': trail_point['spd'],
                        'hd': trail_point['hd']
                    }
                    cur.execute(trail_sql, trail_data)
        else:
            print(f"Invalid trail_info format for flight {flight['flight_id']}: Not a list")
    except json.JSONDecodeError as e:
        print(f"Error decoding JSON for flight {flight['flight_id']}: {e}")
    except Exception as e:
        print(f"Error inserting trail data for flight {flight['flight_id']}: {e}")

if __name__ == '__main__':
    insert_or_update_many_flights()
    print("Data inserted successfully")
