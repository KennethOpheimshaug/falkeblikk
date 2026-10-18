import contextlib

import psycopg2
import json
from database.config import load_config
from database.create_tables import create_tables
from Aircraft.script import helicopters, jets, propellers

def insert_or_update_many_flights():
    """Insert or update multiple flights into the jets, propellers, and helicopters tables"""

    # jets/propellers/helicopters are only ever created by create_tables(); a database
    # that has never had it run reports "relation ... does not exist" for every row.
    try:
        create_tables()
    except Exception as error:
        print(f"Could not ensure flight tables exist: {error}")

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
        # psycopg2's connection context manager ends the transaction but does NOT close
        # the socket, so wrap it in closing() to avoid leaking a backend per call.
        with contextlib.closing(psycopg2.connect(**config)) as conn, conn:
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
    # Each row gets its own savepoint: without one, the first failing INSERT aborts the
    # whole transaction and every later row fails with "current transaction is aborted",
    # hiding the real error and losing rows that would have inserted fine.
    cur.execute("SAVEPOINT flight_row")
    try:
        cur.execute(flight_sql, flight)
    except Exception as e:
        cur.execute("ROLLBACK TO SAVEPOINT flight_row")
        print(f"Error processing flight {flight['flight_id']}: {e}")
        print(flight)
    else:
        cur.execute("RELEASE SAVEPOINT flight_row")

if __name__ == '__main__':
    insert_or_update_many_flights()
    print("Data inserted successfully")
