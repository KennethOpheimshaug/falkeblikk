import requests
import pandas as pd
import os
import sys
import time

# TODO 
# Denne henter ut nedbørsinfo for 602 værstasjoner som er sør for Trondheim. 

# Må korrigere for tid - mistenker 2 timer diff i tidspunktet. 

# Kan legge til soltid og temperatur. Andre ting? 


# PRECIPITATION_BASES_FILE 
# SUNSHINE_BASES_FILE
# TEMPERATURE_BASES_FILE

sys.path.append(os.path.join(os.path.dirname(__file__), 'Utils'))
from Utils import paths, utils

# Frost API credentials
client_id = "2252f091-5d15-4b8b-a918-02faa432a0e3"

# Load weather station data
precipitation_bases = utils.load_json(paths.PRECIPITATION_BASES_FILE)["data"]
sunshine_bases = utils.load_json(paths.SUNSHINE_BASES_FILE)["data"]
temperature_bases = utils.load_json(paths.TEMPERATURE_BASES_FILE)["data"]


station_ids = []

def get_stations():
    """Get weather stations south of Trondheim (latitude < 64.0)"""
    errors = []
    for base in precipitation_bases:
        if 'geometry' in base and base['geometry']['coordinates'][-1] < 64.0:
            station_ids.append(base['id'])
        else:
            errors.append(base)

    print(f"Loaded {len(station_ids)} weather stations south of Trondheim")
    return station_ids

baseID_list = get_stations()

def get_rain_observations(batch):
    """Fetch rain observations from Frost API for a batch of stations"""
    # Define the endpoint and parameters
    endpoint = 'https://frost.met.no/observations/v0.jsonld'

    parameters = {
        'sources': ','.join(batch),  # Comma-separated list of station IDs
        'elements': 'sum(precipitation_amount PT1H)', 
        'referencetime': 'latest',  # Latest observation
        'qualities': '0,1'
    }

    # Issue an HTTP GET request
    try:
        r = requests.get(endpoint, parameters, auth=(client_id, ''))
        r.raise_for_status()  # Raise an exception for bad status codes
        json_response = r.json()

        if 'data' in json_response:
            data = json_response['data']
            print("TESTDATA: ",data[1])
            print(f"Data retrieved from Frost API for {len(batch)} stations")
        else:
            print(f"No data found for {len(batch)} stations")
            return  # Exit if there's no data

    except requests.exceptions.RequestException as e:
        print(f"Error fetching data: {e}")
        return

    # Create a DataFrame from the retrieved data
    df = pd.DataFrame()
    for entry in data:
        observations = pd.DataFrame(entry['observations'])
        observations['referenceTime'] = entry['referenceTime']
        observations['sourceId'] = entry['sourceId']
        df = pd.concat([df, observations], ignore_index=True)

    df = df.reset_index(drop=True)
    
    # Ensure all rows are printed (optional)
    pd.set_option('display.max_rows', None)
    
    # Filter columns of interest
    columns = ['sourceId', 'referenceTime', 'elementId', 'value', 'unit', 'timeOffset']
    df2 = df[columns].copy()
    df2['referenceTime'] = pd.to_datetime(df2['referenceTime'])

    # Append data to CSV file
    df2.to_csv('observations.csv', mode='a', header=not os.path.exists('observations.csv'), index=False)

def batch_sources(sources, batch_size=50):
    """Helper function to split sources into batches of batch_size"""
    for i in range(0, len(sources), batch_size):
        yield sources[i:i + batch_size]

# Iterate over batches and fetch observations
for batch in batch_sources(baseID_list, batch_size=50):
    get_rain_observations(batch)
    time.sleep(1)  # Optional: Add a delay to avoid overwhelming the API
