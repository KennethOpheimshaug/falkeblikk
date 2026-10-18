import os
import sys

import psycopg2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.config import load_config

locations = [
    {
        'id': 1,
        'year': 2023,
        'coordinates': 'POINT(7.858682 59.367688)', 
        'name': 'Tokke'
    },
    {
        'id': 2,
        'year': 2024,
        'coordinates': 'POINT(9.5794585 59.6596129)',
        'name': 'Kongsberg'
    },
]

def create_tidligere_funnsted_table():
    """ Create the tidligere_funnsted table if it doesn't exist """
    sql = """
    CREATE TABLE IF NOT EXISTS tidligere_funnsted (
        id SERIAL PRIMARY KEY,
        year INTEGER NOT NULL,
        coordinates GEOMETRY(Point, 25832) NOT NULL,
        name VARCHAR(255) NOT NULL
    )
    """
    
    config = load_config()
    config['sslmode'] = 'disable'
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
            conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("Failed to create tidligere_funnsted table:", error)


create_tidligere_funnsted_table()


def insert_or_update_locations():
    """ Insert or update former foundsites into the tidligere_funnsted table  """

    sql = """
    INSERT INTO tidligere_funnsted(id, year, coordinates, name) 
    VALUES(%(id)s, %(year)s ,ST_SetSRID(ST_GeomFromText(%(coordinates)s), 25832), %(name)s) 
    ON CONFLICT (id) DO UPDATE SET
    year = excluded.year,
    coordinates = excluded.coordinates,
    name = excluded.name
    RETURNING *
    """
    
    required_keys = {'id', 'year', 'coordinates', 'name'}
    
    
    config = load_config()
    config['sslmode'] = 'disable'
    try:
        with  psycopg2.connect(**config) as conn:
            with  conn.cursor() as cur:
                foundsites = locations # Call the function to retrieve site information
                for site in foundsites:  # Iterate over the site information
                    if not required_keys.issubset(site.keys()):
                        print(f"Missing keys in tidligere_funnsted: {required_keys - site.keys()}")
                        continue
                    cur.execute(sql, site)  # Pass the dictionary directly

            # commit the changes to the database
            conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("SOMETHING CRASHED!", error)   

if __name__ == '__main__':
    insert_or_update_locations()
    print("Data inserted successfully")