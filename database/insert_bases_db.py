import os
import sys

import psycopg2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.config import load_config
from Utils import paths, utils

json_file_path = os.path.join(os.path.dirname(__file__), 'bases.json')

precipitation_bases = utils.load_json(paths.PRECIPITATION_BASES_FILE)["data"]
temperature_bases = utils.load_json(paths.TEMPERATURE_BASES_FILE)["data"]
sunshine_bases = utils.load_json(paths.SUNSHINE_BASES_FILE)["data"]

locations_p = [
    {
        'id': base.get('id'),
        'coordinates': base.get('geometry', {}).get('coordinates', [])
    }
    for base in precipitation_bases if base.get('geometry', {}).get('coordinates')
]

locations_t = [
    {
        'id': base.get('id'),
        'coordinates': base.get('geometry', {}).get('coordinates', [])
    }
    for base in temperature_bases if base.get('geometry', {}).get('coordinates')
]

locations_s = [
    {
        'id': base.get('id'),
        'coordinates': base.get('geometry', {}).get('coordinates', [])
    }
    for base in sunshine_bases if base.get('geometry', {}).get('coordinates')
]

def create_tables():
    """Create tables and triggers in the PostgreSQL database"""
    commands = [
        """         
        CREATE TABLE IF NOT EXISTS pbases (
            id VARCHAR(30) PRIMARY KEY,
            coordinates GEOGRAPHY(POINT, 4326) NOT NULL
        )
        """,
        """         
        CREATE TABLE IF NOT EXISTS tbases (
            id VARCHAR(30) PRIMARY KEY,
            coordinates GEOGRAPHY(POINT, 4326) NOT NULL
        )
        """,
        """         
        CREATE TABLE IF NOT EXISTS sbases (
            id VARCHAR(30) PRIMARY KEY,
            coordinates GEOGRAPHY(POINT, 4326) NOT NULL
        )
        """
    ]

    config = load_config()
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        for command in commands:
            cur.execute(command)
        conn.commit()

def insert_or_update_bases(bases, table_name):
    """ Insert or update sites into the given table """

    sql = f"""
    INSERT INTO {table_name}(id, coordinates) 
    VALUES(%(id)s, ST_SetSRID(ST_GeomFromText('POINT(%(longitude)s %(latitude)s)'), 4326)) 
    ON CONFLICT (id) DO UPDATE SET
    coordinates = excluded.coordinates
    RETURNING *
    """
    
    required_keys = {'id', 'coordinates'}
    
    config = load_config()
    config['sslmode'] = 'disable'
    
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                for site in bases:  # Iterate over the site information
                    if not required_keys.issubset(site.keys()):
                        print(f"Missing keys in bases: {required_keys - site.keys()}")
                        continue

                    # Extract coordinates as separate latitude and longitude
                    coordinates = site['coordinates']
                    if len(coordinates) == 2:
                        if coordinates[1] < 64.0:
                            site['longitude'], site['latitude'] = coordinates[0], coordinates[1]
                        else:
                            continue  # Skip if latitude >= 64.0
                    else:
                        print(f"Invalid coordinates for {site['id']}")
                        continue

                    cur.execute(sql, site)  # Pass the dictionary with longitude and latitude

            conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print("SOMETHING CRASHED!", error)

if __name__ == '__main__':
    create_tables()
    print("Tables created successfully")
    
    # Insert or update precipitation bases
    insert_or_update_bases(locations_p, 'pbases')
    print("Precipitation data inserted successfully")
    
    # Insert or update temperature bases
    insert_or_update_bases(locations_t, 'tbases')
    print("Temperature data inserted successfully")
    
    # Insert or update sunshine bases
    insert_or_update_bases(locations_s, 'sbases')
    print("Sunshine data inserted successfully")
