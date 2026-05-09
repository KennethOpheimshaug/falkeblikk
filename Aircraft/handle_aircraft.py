import time
from typing import Dict, List, Optional, Tuple
from FlightRadar24 import FlightRadar24API
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from Utils import utils, paths
from datetime import datetime, timedelta, timezone
from dateutil import tz
from database.config import load_config
import psycopg2

# Initialize API and set Norway bounds
fr_api = FlightRadar24API()
norway_bounds = fr_api.get_bounds({'tl_y': 63.520434, 'tl_x': 4.589385, 'br_y': 58.08, 'br_x': 12.66})

private_flights = utils.load_json(paths.LUFTFARTOYREGISTER_FILE)
norske_registreringsmerker = [flight['Registreringsmerke'] for flight in private_flights.get('data', [])]
mikroflyregister = utils.load_json(paths.MIKROFLYREGISTER_FILE)
mikro_registreringsmerker = [flight['Registreringsmerke'][:6] for flight in mikroflyregister if 'Registreringsmerke' in flight]
icao_data = utils.load_json(paths.AIRCRAFT_CODES_FILE)

luftambulanse_fartøy = [
	{
		'Kategori': flight.get('Kategori', None),
		'Type': flight.get('Type', None),
		'Registreringsmerke': flight.get('Registreringsmerke', None)
	}
	for flight in private_flights.get('data', [])
	if 'Norsk Luftambulanse AS' in flight.get('Operatør', '')
]
luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}

# Load fylker GeoJSON once
FYLKER_PATH = os.path.join(paths.BASE_DIR, 'Data', 'fylker.geojson')
_fylker_geo = utils.load_json(FYLKER_PATH)


def _parse_wkt_point(wkt: Optional[str]) -> Optional[Tuple[float, float]]:
	if not wkt or not isinstance(wkt, str):
		return None
	# Expected format: POINT(lon lat)
	try:
		inner = wkt[wkt.index('(')+1:wkt.index(')')]
		lon_s, lat_s = inner.strip().split()
		return float(lat_s), float(lon_s)
	except Exception:
		return None


def _point_in_ring(x: float, y: float, ring: List[List[float]]) -> bool:
	# Ray casting algorithm for a linear ring [ [lon,lat], ... ]
	inside = False
	n = len(ring)
	if n < 3:
		return False
	for i in range(n):
		x1, y1 = ring[i][0], ring[i][1]
		x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
		intersects = ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-16) + x1)
		if intersects:
			inside = not inside
	return inside


def _point_in_polygon(x: float, y: float, polygon: List[List[List[float]]]) -> bool:
	# polygon: [ outer_ring, hole1, hole2, ... ]; each ring is [[lon,lat], ...]
	if not polygon:
		return False
	outer = polygon[0]
	if not _point_in_ring(x, y, outer):
		return False
	# If inside any hole, consider it outside
	for hole in polygon[1:]:
		if _point_in_ring(x, y, hole):
			return False
	return True


def _point_in_multipolygon(x: float, y: float, multipolygon: List[List[List[List[float]]]]) -> bool:
	# multipolygon: [ polygon1, polygon2, ... ] where polygon is like above
	for polygon in multipolygon:
		if _point_in_polygon(x, y, polygon):
			return True
	return False

# Lambda functions
is_micro_registred = lambda flight: flight.registration in mikro_registreringsmerker or flight.registration.startswith('LN-Y')
is_helicopter = lambda flight: flight.registration.startswith('LN-O')
is_glider = lambda flight: flight.registration.startswith('LN-G') or flight.aircraft_code == 'GLID'
is_norwegian_registred = lambda flight: flight.registration in norske_registreringsmerker
luftambulanse_registreringsmerker = {fartøy['Registreringsmerke'] for fartøy in luftambulanse_fartøy}

def check_type(flight) -> Dict[str, bool | str]:
	"""
	Classify a flight by registration/code.

	Returns dict with boolean flags and a 'classification' string.
	"""
	# accept either FR24 Flight object or our dict
	get = (lambda key: (flight.get(key) if isinstance(flight, dict) else getattr(flight, key, None)))

	registration = get('registration') or ''
	registration = str(registration) if registration is not None else ''
	aircraft_code = get('aircraft_code') or ''

	is_micro = (registration in mikro_registreringsmerker) or registration.startswith('LN-Y')
	is_heli = registration.startswith('LN-O')
	is_glid = registration.startswith('LN-G') or aircraft_code == 'GLID'
	is_no_reg = registration in norske_registreringsmerker
	is_amb = registration in luftambulanse_registreringsmerker

	# choose a primary classification label
	classification = (
		'luftambulanse' if is_amb else
		'helicopter' if is_heli else
		'glider' if is_glid else
		'microflight' if is_micro else
		'norwegian' if is_no_reg else
		'unknown'
	)

	return {
		'is_micro_registred': is_micro,
		'is_helicopter': is_heli,
		'is_glider': is_glid,
		'is_norwegian_registred': is_no_reg,
		'is_luftambulanse': is_amb,
		'classification': classification,
	}


def get_aircrafts() -> List[Dict]:
	"""
	Fetch aircraft inside provided bounds and return list of dicts with required fields.

	Fields:
	  - flight_id
	  - aircraft_code
	  - coordinates (WKT POINT lat lon)
	  - heading
	  - altitude
	  - groundspeed
	  - registration
	  - timestamp
	"""
	flights = fr_api.get_flights(bounds=norway_bounds)
	results: List[Dict] = []

	# Filter: exclude ground units, on-ground, zero-altitude, and gliders
	filtered_flights = [
		flight for flight in flights
		if getattr(flight, 'aircraft_code', None) != 'GRND'
		and getattr(flight, 'on_ground', 0) != 1
		and getattr(flight, 'altitude', 0) != 0
		and not is_glider(flight)
	]

	for flight in filtered_flights:
		# Some properties can be None; guard where needed
		lat = getattr(flight, 'latitude', None)
		lon = getattr(flight, 'longitude', None)
		# WKT expects POINT(lon lat)
		coordinates = f"POINT({lon} {lat})" if lon is not None and lat is not None else None
		datetime_utc = datetime.fromtimestamp(flight.time)
		local_time = datetime_utc.astimezone(tz.tzlocal()).strftime('%H:%M:%S %d %B')

		results.append({
			'flight_id': flight.id,
			'aircraft_code': getattr(flight, 'aircraft_code', None),
			'coordinates': coordinates,
			'heading': getattr(flight, 'heading', None),
			'altitude': getattr(flight, 'altitude', None),
			'groundspeed': getattr(flight, 'ground_speed', None),
			'registration': getattr(flight, 'registration', None),
			'timestamp': local_time,
		})

	return results


def aircraft_over_counties(fylker: Optional[List[str]] = None) -> None:
	"""
	Count current airborne aircraft over given fylker and print counts.

	Args:
	  fylker: list of county names (matching GeoJSON 'fylkesnavn'). If None, all.
	"""
	# Prepare features
	features = _fylker_geo.get('features', [])

	def norm(s: str) -> str:
		return (
			s.lower()
			.replace(' ', '')
			.replace('-', '')
			.replace('ø', 'o')
			.replace('å', 'a')
			.replace('æ', 'ae')
		)

	# Build map of official fylkesnavn -> geometry and normalized key map
	official_to_geom: Dict[str, Dict] = {}
	official_norm_map: Dict[str, str] = {}
	for feat in features:
		props = feat.get('properties', {})
		name = props.get('fylkesnavn') or props.get('name')
		if not name:
			continue
		official_to_geom[name] = feat.get('geometry', {})
		official_norm_map[norm(name)] = name

	# Alias/group mapping (normalized keys)
	alias_map: Dict[str, List[str]] = {
		'vestland': ['Vestland'],
		'rogaland': ['Rogaland'],
		'agder': ['Agder'],
		'telemark': ['Telemark'],
		'osloakershusvestfoldostfold': ['Oslo', 'Akershus', 'Vestfold', 'Østfold'],
		'moreogromsdal': ['Møre og Romsdal'],
		'trondelag': ['Trøndelag'],
		'innlandet': ['Innlandet'],
	}

	# Determine which official names are needed and how to label output
	request_labels: List[str] = []
	label_to_officials: Dict[str, List[str]] = {}

	if fylker:
		for label in fylker:
			key = norm(label)
			if key in alias_map:
				officials = [n for n in alias_map[key] if n in official_to_geom]
			else:
				# try to match to an official name by normalization
				off = official_norm_map.get(key)
				officials = [off] if off and off in official_to_geom else []
			if officials:
				request_labels.append(label)
				label_to_officials[label] = officials
	else:
		# No filter provided; use all official names as individual labels
		for off in official_to_geom.keys():
			request_labels.append(off)
			label_to_officials[off] = [off]

	if not request_labels:
		print("No fylker matched.")
		return

	# Fetch current filtered aircrafts
	current = get_aircrafts()

	# Build counters per official
	official_counters: Dict[str, int] = {off: 0 for offs in label_to_officials.values() for off in offs}

	for item in current:
		pt = _parse_wkt_point(item.get('coordinates'))
		if not pt:
			continue
		x, y = pt  # lon, lat
		for off in official_counters.keys():
			geom = official_to_geom.get(off, {})
			gtype = geom.get('type')
			coords = geom.get('coordinates')
			if not gtype or coords is None:
				continue
			try:
				if gtype == 'Polygon' and _point_in_polygon(x, y, coords):
					official_counters[off] += 1
				elif gtype == 'MultiPolygon' and _point_in_multipolygon(x, y, coords):
					official_counters[off] += 1
			except Exception:
				# Skip malformed geometries
				continue

	# Aggregate and print by requested labels
	for label in request_labels:
		total = sum(official_counters.get(off, 0) for off in label_to_officials[label])
		print(f"{label}: {total} aircraft")





def snap_aircrafts():
	""" 
		TODO: 
			- Koble til QGIS-prosjektet
			- Lag til gruppe
			- Legge til lag i gruppen
			- Auto styling av lag
				- Katgorisere basert på aircraft_type
				- Sette ikoner basert på aircraft_type
			- Lagre prosjekt
			- Multi-valg av områder / fylker som skal overvåkes?
	"""
	"""Snap current aircraft into a timestamped table and insert full rows.

	Creates table `flight_DD_HHMM` if needed with columns:
		flight_id, aircraft_code, registration, coordinates, aircraft_type,
		heading, altitude, groundspeed, timestamp

	Then inserts/updates all current flights using ON CONFLICT on flight_id.
	"""

	# Build table name and fetch current flights
	todays_date = datetime.now().strftime("%d_%H%M")
	table_name = f"flight_{todays_date}"
	current = get_aircrafts()

	# Enrich each flight with engine-based aircraft_type
	for item in current:
		code = item.get('aircraft_code')
		engine = None
		if code and isinstance(icao_data, dict) and code in icao_data:
			engine = icao_data[code].get('engine')
		item['aircraft_type'] = engine or 'unknown'

	try:
		config = load_config()
		config['sslmode'] = 'disable'
		with psycopg2.connect(**config) as conn, conn.cursor() as cursor:
			# Ensure table exists
			cursor.execute(f'''
				CREATE TABLE IF NOT EXISTS {table_name} (
					flight_id VARCHAR(30) PRIMARY KEY,
					aircraft_code VARCHAR(10),
					registration VARCHAR(10),
					coordinates GEOGRAPHY(POINT, 4326) NOT NULL,
					aircraft_type VARCHAR(50) DEFAULT 'ufo',
					heading INTEGER NOT NULL,
					altitude INTEGER NOT NULL,
					groundspeed INTEGER NOT NULL,
					timestamp TIMESTAMP NOT NULL
				);
			''')

			# Prepare insert with upsert to avoid duplicate PK errors
			insert_sql = f'''
				INSERT INTO {table_name}
					(flight_id, aircraft_code, registration, coordinates, aircraft_type, heading, altitude, groundspeed, timestamp)
				VALUES
					(%s, %s, %s, ST_GeogFromText(%s), %s, %s, %s, %s, %s)
				ON CONFLICT (flight_id) DO UPDATE SET
					aircraft_code = EXCLUDED.aircraft_code,
					registration = EXCLUDED.registration,
					coordinates = EXCLUDED.coordinates,
					aircraft_type = EXCLUDED.aircraft_type,
					heading = EXCLUDED.heading,
					altitude = EXCLUDED.altitude,
					groundspeed = EXCLUDED.groundspeed,
					timestamp = EXCLUDED.timestamp
			'''

			inserted = 0
			for item in current:
				coords_wkt = item.get('coordinates')
				if not coords_wkt:
					continue
				pt = _parse_wkt_point(coords_wkt)  # returns (lat, lon) or None
				if not pt:
					continue
				lat, lon = pt
				# Build proper geography WKT with lon lat order and SRID
				geog_wkt = f"SRID=4326;POINT({lon} {lat})"

				cursor.execute(
					insert_sql,
					(
						item.get('flight_id'),
						item.get('aircraft_code'),
						item.get('registration'),
						geog_wkt,
						item.get('aircraft_type'),
						item.get('heading') or 0,
						item.get('altitude') or 0,
						item.get('groundspeed') or 0,
						datetime.now(),  # snapshot time
					),
				)
				inserted += 1

			conn.commit()
			print(f"Upserted {inserted} rows into {table_name}")
	except psycopg2.Error as db_error:
		print(f"Database error while creating/inserting: {db_error}")
		return []

def main() -> None:
	# Registry of flights we've seen: flight_id -> data dict
	registry: Dict[str, Dict] = {}

	print("Tracking aircraft every 10s within Norway bounds. Ctrl+C to stop.")

	try:
		while True:
			try:
				current = get_aircrafts()
			except Exception as err:
				# Transient network/API issues
				print(f"Error fetching aircrafts: {err}")
				time.sleep(10)
				continue

			# Annotate engine type from aircraft codes before printing
			for item in current:
				code = item.get('aircraft_code')
				engine = None
				if code and isinstance(icao_data, dict) and code in icao_data:
					engine = icao_data[code].get('engine')
				item['type'] = engine or 'unknown'
				
				# TODO - add to table here #



			# # Print types for the first 5 aircraft this cycle
			# preview = []
			# for item in current[:5]:
			# 	info = check_type(item)
			# 	preview.append(info.get('classification', 'unknown'))
			# print("First 5 types:", ", ".join(preview) if preview else "(none)")

			# # Print full info for the first 5 flights
			# if current:
			# 	print("First 5 flight details:")
			# 	for idx, item in enumerate(current[:5], start=1):
			# 		print(
			# 			f"{idx}. id={item.get('flight_id')} registration={item.get('registration')} "
			# 			f"engine={item.get('type')} code={item.get('aircraft_code')} alt={item.get('altitude')} "
			# 			f"groundspeed={item.get('groundspeed')} heading={item.get('heading')} coords={item.get('coordinates')} "
			# 			f"time={item.get('timestamp')}"
			# 		)

			# Print per-county aircraft counts for requested regions
			aircraft_over_counties([
				'vestland',
				'rogaland',
				'agder',
				'telemark',
				'osloAkershusVestfoldOstfold',
				'moreOgRomsdal',
				'trondelag',
				'innlandet',
			])

			new_count = 0
			updated_count = 0

			for item in current:
				fid = item['flight_id']
				if not fid:
					continue

				if fid not in registry:
					# New flight: store full data
					registry[fid] = item
					new_count += 1
				else:
					# Existing: update only selected fields
					reg_item = registry[fid]
					reg_item['coordinates'] = item['coordinates']
					reg_item['heading'] = item['heading']
					reg_item['altitude'] = item['altitude']
					reg_item['groundspeed'] = item['groundspeed']
					reg_item['timestamp'] = item['timestamp']
					updated_count += 1

			print(f"Cycle: new={new_count}, updated={updated_count}, total_tracked={len(registry)}")
			time.sleep(1)
	except KeyboardInterrupt:
		print("Stopped.")


if __name__ == "__main__":
	main()

