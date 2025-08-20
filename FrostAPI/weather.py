import requests
import os
import sys
import time
import psycopg2
import json
from psycopg2 import connect
from datetime import datetime, timedelta, UTC

"""
Denne henter ut nedbørsinfo for 600 værstasjoner som er sør for Trondheim. 

TODO:
    Opprette DB-tabell for solskinn - sunshine
    Opprette DB-tabell for temperatur - temperature

Usage: 
    C:/Users/KennethOpheimshaug/AppData/Local/Programs/Python/Python313/python.exe c:/Users/KennethOpheimshaug/Dev/geosint/FrostAPI/weather.py

Data-filer:
    PRECIPITATION_BASES_FILE
    SUNSHINE_BASES_FILE
    TEMPERATURE_BASES_FILE
"""

# Correctly add the Utils directory to the Python path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.append(parent_dir)

from Utils import paths, utils
from database.config import load_config
from dotenv import load_dotenv; load_dotenv()  # load .env in one line

# API credentials (minimal)
CLIENT_ID = os.getenv("FROST_API_KEY")  # expects key in .env or environment
if not CLIENT_ID:
    print("⚠️  Missing CLIENT_ID (set FROST_API_KEY in .env)")
if not CLIENT_ID:
    print("⚠️  Missing CLIENT_ID in environment/.env")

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

def sun_bases() -> int:
    """Print and return total count of sunshine bases (no per-base detail)."""
    total = len(sunshine_bases)
    print(f"Total sunshine bases: {total}")
    return total



def create_table_with_date():
    """Creates the 'rain_observations' table with today's date if it does not exist."""
    config = load_config()
    config['sslmode'] = 'disable'  # Ensure SSL doesn't block the connection

    # Get today's date and format it as DDHHMM
    today_date = datetime.now().strftime("%d%H%M")

    # Create table name with today's date
    # table_name = f"rain_observations_{today_date}"
    # CREATE TABLE IF NOT EXISTS {table_name} (

    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS rain_observations (
        id SERIAL PRIMARY KEY,
        source_id TEXT NOT NULL,
        coordinates GEOMETRY(Point, 4326) NOT NULL,
        value DOUBLE PRECISION NOT NULL,
        unit TEXT NOT NULL,
        reference_time TIMESTAMP NOT NULL,
        time_resolution TEXT,
        time_offset TEXT,
        quality_code INT
    );
    """
    create_rain_rain_table_sql = f"""
    CREATE TABLE IF NOT EXISTS rain_rain (
        id SERIAL PRIMARY KEY,
        source_id TEXT NOT NULL,
        coordinates GEOMETRY(Point, 4326) NOT NULL,
        value DOUBLE PRECISION NOT NULL,
        unit TEXT NOT NULL,
        reference_time TIMESTAMP NOT NULL,
        time_resolution TEXT,
        time_offset TEXT,
        quality_code INT
    );
    """

    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE EXTENSION IF NOT EXISTS postgis;")  # Ensure PostGIS is enabled
                cur.execute(create_table_sql)
                cur.execute(create_rain_rain_table_sql)
                conn.commit()
        # print(f"✅ Table '{table_name}' is ready.")
    except (Exception, psycopg2.DatabaseError) as error:
        print(f"❌ Database error while creating table: {error}")

def save_rain_observations_to_db(observations):
    """Save rain observations to the database"""
    config = load_config()
    config['sslmode'] = 'disable'  # Ensure SSL doesn't block the connection

    # Get today's date and format it as DDHHMM
    # today_date = datetime.now().strftime("%d%H%M")

    # Create table name with today's date
    # table_name = f"rain_observations_{today_date}"

    insert_sql = f"""
    INSERT INTO rain_observations (
        source_id, coordinates, value, unit, reference_time, time_resolution, time_offset, quality_code
    ) VALUES (%s, ST_SetSRID(ST_GeomFromText(%s), 4326), %s, %s, %s, %s, %s, %s);
    """
    insert_rain_rain_sql = """
    INSERT INTO rain_rain (
        source_id, coordinates, value, unit, reference_time, time_resolution, time_offset, quality_code
    ) VALUES (%s, ST_SetSRID(ST_GeomFromText(%s), 4326), %s, %s, %s, %s, %s, %s);
    """
    try:
        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cur:
                for observation in observations:
                    cur.execute(insert_sql, (
                        observation['sourceId'],
                        f"POINT({observation['coordinates'][0]} {observation['coordinates'][1]})",
                        observation['value'],
                        observation['unit'],
                        observation['referenceTime'],
                        observation['timeResolution'],
                        observation['timeOffset'],
                        observation['qualityCode']
                    ))
                    cur.execute(insert_rain_rain_sql, (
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
        print("✅ Rain observations inserted successfully.")
    except (Exception, psycopg2.DatabaseError) as error:
        print(f"❌ Database error while inserting data: {error}")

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
        # Frost API uses HTTP Basic: username=CLIENT_ID, password=CLIENT_ID (or blank if legacy)
        r = requests.get(endpoint, params=parameters, auth=(CLIENT_ID or '', CLIENT_ID or ''))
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



def fetch_sunshine_duration_last_24h(batch_size: int = 50):
    """Fetch last 24h sunshine duration for all sunshine bases and print a summary table.

    Strategy:
        1) Primary request uses elements=sum(duration_of_sunshine PT1H) letting the element expression define aggregation.
        2) On 400 errors for a batch, fallback to raw element duration_of_sunshine with explicit timeresolutions=PT1H then sum client-side.

    Notes:
        - Uses timezone aware datetimes (UTC) to avoid deprecation warnings.
        - Prints debug info when a batch fails to aid troubleshooting.
    """
    endpoint = 'https://frost.met.no/observations/v0.jsonld'
    end_time = datetime.now(UTC).replace(microsecond=0)
    start_time = end_time - timedelta(hours=24)
    # Frost expects inclusive interval start/end in UTC ISO format
    reference_interval = f"{start_time.isoformat().replace('+00:00','Z')}/{end_time.isoformat().replace('+00:00','Z')}"

    # Collect source IDs from sunshine bases
    sunshine_ids = [b.get('id') for b in sunshine_bases if b.get('id')]
    if not sunshine_ids:
        print("No sunshine station IDs found.")
        return

    agg: dict[str, dict] = {}

    def do_batch(batch):
        # First attempt: aggregated element expression + ISO8601 timeResolution
        primary_params = {
            'sources': ','.join(batch),
            'elements': 'sum(duration_of_sunshine PT1H)',  # aggregated hourly sums
            'referencetime': reference_interval,
        }
        fallback_params = {
            'sources': ','.join(batch),
            'elements': 'duration_of_sunshine',  # raw hourly values
            'referencetime': reference_interval,
            'timeresolutions': 'PT1H'
        }

        def run(params, label):
            try:
                r = requests.get(endpoint, params=params, auth=(CLIENT_ID or '', CLIENT_ID or ''))
                r.raise_for_status()
                return r.json(), None
            except requests.exceptions.HTTPError as he:
                # Capture error body for debugging
                body = None
                try:
                    body = r.json()
                except Exception:
                    body = r.text if 'r' in locals() else ''
                return None, (he, body, label, params)
            except requests.exceptions.RequestException as e:
                return None, (e, None, label, params)

        js, err = run(primary_params, 'primary')
        if err:
            # Log and fallback
            exc, body, label, params_dbg = err
            print(f"Primary request failed for batch {batch[0]}..{batch[-1]}: {exc} | params={params_dbg} | body={body}")
            js, err = run(fallback_params, 'fallback')
            if err:
                exc2, body2, label2, params_dbg2 = err
                print(f"Fallback request failed for batch {batch[0]}..{batch[-1]}: {exc2} | params={params_dbg2} | body={body2}")
                return

        data = js.get('data', [])
        for entry in data:
            source_id = entry.get('sourceId', '')[:-2]
            for o in entry.get('observations', []):
                val = o.get('value')
                unit = o.get('unit')
                if val is None:
                    continue
                rec = agg.setdefault(source_id, {'total': 0.0, 'unit': unit, 'count': 0})
                rec['total'] += val
                rec['count'] += 1

    for i in range(0, len(sunshine_ids), batch_size):
        do_batch(sunshine_ids[i:i + batch_size])
        time.sleep(0.1)

    if not agg:
        print("No sunshine data retrieved in last 24h.")
        return

    # Build table
    headers = ["Station", "ObsCount", "Total (sec)", "Total (min)"]
    rows = []
    for sid, rec in sorted(agg.items()):
        total_sec = rec['total']
        rows.append([
            sid,
            str(rec['count']),
            f"{total_sec:.0f}",
            f"{(total_sec/60):.2f}"
        ])

    col_widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    sep = '+' + '+'.join('-'*(w+2) for w in col_widths) + '+'
    def fmt_row(cells):
        return '| ' + ' | '.join(cells[i].ljust(col_widths[i]) for i in range(len(cells))) + ' |'

    print(f"Sunshine duration (last 24h UTC interval {reference_interval})")
    print(sep)
    print(fmt_row(headers))
    print(sep)
    for r in rows:
        print(fmt_row(r))
    print(sep)
    print(f"Stations with data: {len(rows)} / {len(sunshine_ids)}")

def main():
    """Main entry point: call sun_bases then fetch sunshine stats."""
    create_table_with_date()

    # Iterate over batches and fetch observations
    for batch in batch_sources(baseID_list, batch_size=50):
        get_rain_observations(batch)
        time.sleep(0.1)  # Optional: Add a delay to avoid overwhelming the API
    sun_bases()
    fetch_sunshine_duration_last_24h()

if __name__ == "__main__":
    main()
    

