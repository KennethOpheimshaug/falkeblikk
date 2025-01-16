import requests
import pandas as pd
import os
import sys
import time
import psycopg2
from psycopg2 import connect
from datetime import datetime

# TODO 
# Denne henter ut nedbørsinfo for 602 værstasjoner som er sør for Trondheim. 

# Må korrigere for tid - mistenker 2 timer diff i tidspunktet. 

# Kan legge til soltid og temperatur. Andre ting? 


# PRECIPITATION_BASES_FILE 
# SUNSHINE_BASES_FILE
# TEMPERATURE_BASES_FILE

sys.path.append(os.path.join(os.path.dirname(__file__), 'Utils'))
from Utils import paths, utils
from database.config import load_config

# Frost API credentials
client_id = "2252f091-5d15-4b8b-a918-02faa432a0e3"

# Load weather station data
precipitation_bases = utils.load_json(paths.PRECIPITATION_BASES_FILE)["data"]
sunshine_bases = utils.load_json(paths.SUNSHINE_BASES_FILE)["data"]
temperature_bases = utils.load_json(paths.TEMPERATURE_BASES_FILE)["data"]


station_ids = []
stations = []
# station_coordinates = []

def get_stations():
    """Get weather stations south of Trondheim (latitude < 64.0)"""
    errors = []
    for base in precipitation_bases:
        if 'geometry' in base and base['geometry']['coordinates'][-1] < 64.0:
            stations.append({
                'id': base['id'],
                'coordinates': base['geometry']['coordinates']
            })
            station_ids.append(base['id'])
            # station_coordinates.append(base['geometry']['coordinates'])
        else:
            errors.append(base)

    print(f"Loaded {len(station_ids)} weather stations south of Trondheim")
    return station_ids, stations

baseID_list , stations = get_stations()


def save_rain_observations_to_db(observations):
    """Save rain observations to the database"""
    config = load_config()
    config['sslmode'] = 'require'
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                for observation in observations:
                    cur.execute('''
                        INSERT INTO rain_observations (source_id, coordinates, value, unit, reference_time, time_resolution, time_offset, quality_code)
                        VALUES (%s, ST_SetSRID(ST_GeomFromText(%s), 4326), %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (source_id, reference_time) DO UPDATE SET
                        value = EXCLUDED.value,
                        unit = EXCLUDED.unit,
                        time_resolution = EXCLUDED.time_resolution,
                        time_offset = EXCLUDED.time_offset,
                        quality_code = EXCLUDED.quality_code;
                    ''', (
                        observation['sourceId'],
                        f"POINT({observation['coordinates'][0]} {observation['coordinates'][1]})",
                        observation['value'],
                        observation['unit'],
                        observation['referenceTime'],
                        observation['timeResolution'],
                        observation['timeOffset'],
                        observation['qualityCode']
                    ))
                conn.commit()
    except (Exception, psycopg2.DatabaseError) as error:
        print(f"Database error: {error}")

def get_rain_observations(batch):
    """Fetch rain observations from Frost API for a batch of stations"""
    endpoint = 'https://frost.met.no/observations/v0.jsonld'

    parameters = {
        'sources': ','.join(batch),
        'elements': 'sum(precipitation_amount PT1H)',
        'referencetime': 'latest',
        'qualities': '0,1'
    }

    try:
        r = requests.get(endpoint, parameters, auth=(client_id, ''))
        r.raise_for_status()
        json_response = r.json()

        if 'data' not in json_response:
            print("No data returned for batch:", batch)
            return

        data = json_response['data']
        print(f"Data retrieved from Frost API for {len(batch)} stations")

        station_lookup = {station['id']: station for station in stations}
        missing_stations = []
        observations = []
        for entry in data:
            source_id = entry['sourceId'][:-2]
            station = station_lookup.get(source_id)
            if not station:
                missing_stations.append(source_id)
                print(f"Warning: Station with sourceId {source_id} not found in lookup")
                continue

            for observation in entry['observations']:
                if observation['value'] > 0:
                    observations.append({
                        'sourceId': source_id,
                        'coordinates': station['coordinates'],
                        'value': observation['value'],
                        'unit': observation['unit'],
                        'referenceTime': entry['referenceTime'],
                        'timeResolution': observation['timeResolution'],
                        'timeOffset': observation['timeOffset'],
                        'qualityCode': observation['qualityCode']
                    })

        if missing_stations:
            print(f"Missing stations: {missing_stations}")

        if observations:
            save_rain_observations_to_db(observations)

    except requests.exceptions.RequestException as e:
        print(f"Error fetching data: {e}")
        return

def batch_sources(sources, batch_size=50):
    """Helper function to split sources into batches of batch_size"""
    for i in range(0, len(sources), batch_size):
        yield sources[i:i + batch_size]

# Iterate over batches and fetch observations
for batch in batch_sources(baseID_list, batch_size=50):
    get_rain_observations(batch)
    # time.sleep(0.1)  # Optional: Add a delay to avoid overwhelming the API
