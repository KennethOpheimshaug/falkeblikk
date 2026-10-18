import os
import sys

import psycopg2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.config import load_config
from datetime import datetime
from dateutil import tz
import json
import time
import tracking

def create_tables():
    """Create tables and triggers in the PostgreSQL database"""
    commands = (
        """         
        CREATE TABLE IF NOT EXISTS tracking (
            flight_id VARCHAR(30) PRIMARY KEY,
            aircraft_code VARCHAR(20) NOT NULL,
            coordinates GEOGRAPHY NOT NULL,
            heading INTEGER NOT NULL,
            altitude INTEGER NOT NULL,
            groundspeed INTEGER NOT NULL,
            registration VARCHAR(20) NOT NULL,
            formatted_time VARCHAR(250) NOT NULL,
            time INTEGER NOT NULL,
            vertical_speed INTEGER NOT NULL,
            trail JSONB
        )
        """,
    )
    config = load_config()
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        for command in commands:
            cur.execute(command)
        conn.commit()

def fetch_existing_trail(cur, flight_id):
    """Fetch the existing trail for a flight from the database"""
    cur.execute("SELECT trail FROM tracking WHERE flight_id = %s", (flight_id,))
    result = cur.fetchone()
    if result:
        return result[0]
    return []

def insert_or_update_tracking_data(flights):
    """ Insert or update multiple flights into the tracking table """
    tracking_data_sql = """
    INSERT INTO tracking(flight_id, aircraft_code, coordinates, heading, altitude, groundspeed, registration, formatted_time, time, vertical_speed, trail) 
    VALUES(%(flight_id)s, %(aircraft_code)s, ST_SetSRID(ST_GeomFromText(%(coordinates)s), 4326), %(heading)s, %(altitude)s, %(groundspeed)s, %(registration)s, %(formatted_time)s, %(time)s, %(vertical_speed)s, %(trail)s::jsonb)
    ON CONFLICT (flight_id) DO UPDATE SET
    coordinates = excluded.coordinates,
    heading = excluded.heading,
    altitude = excluded.altitude,
    groundspeed = excluded.groundspeed,
    registration = excluded.registration,
    formatted_time = excluded.formatted_time,
    time = excluded.time,
    vertical_speed = excluded.vertical_speed,
    trail = excluded.trail
    RETURNING *
    """
    config = load_config()
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        for flight in flights:
            datetime_utc = datetime.fromtimestamp(flight.time)
            local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')
            trail_item = [flight.time, f'POINT({flight.longitude} {flight.latitude})', flight.altitude]
            
            existing_trail = fetch_existing_trail(cur, flight.id)
            if existing_trail is None:
                existing_trail = []
            existing_trail.append(trail_item)

            flight_info = {
                'flight_id': flight.id,
                'aircraft_code': flight.aircraft_code,
                'coordinates': f'POINT({flight.longitude} {flight.latitude})',
                'heading': flight.heading,
                'altitude': flight.altitude,
                'groundspeed': flight.ground_speed,
                'registration': flight.registration,
                'formatted_time': local_time,
                'time': flight.time,
                'vertical_speed': flight.vertical_speed,
                'trail': json.dumps(existing_trail)  # Convert to JSON string
            }
            cur.execute(tracking_data_sql, flight_info)
        conn.commit()

if __name__ == '__main__':
    while True:
        create_tables()
        print("Tables created successfully")
        all_flights = tracking.track_flights()
        print(f"Before filtration: {len(all_flights)} flights")

        # Use list comprehension to filter out unwanted flights
        filtered_flights = [
            flight for flight in all_flights
            if not (flight.on_ground == 1 or flight.altitude == 0 or flight.aircraft_code in ['GRND', 'GLID'])
        ]
        print(f"After filtration {len(filtered_flights)} flights")
        insert_or_update_tracking_data(filtered_flights)
        print("Data inserted successfully")
        time.sleep(10)
