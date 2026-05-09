r"""Fetch sunrise/sunset info for a list of Norwegian places using MET Norway Sunrise API.

Usage (PowerShell):
  python Weather/sun_times_places.py            # uses today's local date
  python Weather/sun_times_places.py 2025-08-14 # specific date (YYYY-MM-DD)

API docs: https://api.met.no/weatherapi/sunrise/3.0/documentation#!/data/get_sun

Notes:
* The API requires a proper User-Agent identifying the application and a contact.
* Date is local (not UTC) in YYYY-MM-DD format. We just pass the string; server interprets.
* Default response is XML unless we request JSON (format=json or Accept header). We use format=json.
"""

from __future__ import annotations

import sys
import os
import random
import warnings
import json
from datetime import date as _date, datetime, timezone
from typing import Dict, Any
try:
	from zoneinfo import ZoneInfo  # Python 3.9+
except ImportError:  # pragma: no cover
	ZoneInfo = None  # type: ignore
# lat / lon
PLACES = [
	("Oslo", 59.91273, 10.74609),
	("Kongsvinger", 60.19049, 11.99772),
	("Halden", 59.12478, 11.38754),
	("Kristiansand", 58.14671, 7.9956),
	("Trondheim", 63.43049, 10.39506),
	("Stavanger", 58.97005, 5.73332),
	("Bergen", 60.39299, 5.32415),
	("Sauda", 59.65059, 6.35415),
	("Geilo", 60.5166646, 8.1999992),
	("Hovden", 59.5603, 7.3568),
	("Sogndalsfjøra", 61.23139368, 7.10381869),
	("Hjemme (Osvegen 134)", 60.296041, 5.383637),
]

# First 50 cabin coordinate pairs reordered to (latitude, longitude).
# Source: 'cabins_all_coordinates_south_of_trondheim.csv'. Previously stored
# as (x, y) assumed (longitude, latitude) – now flipped for (lat, lon) usage.
CABINS_SOUTH_FIRST50: list[tuple[float, float]] = [
	(6793789.921289258, 266800.3049612496),
	(6902879.8623755025, 26270.58606356132),
	(6793753.325075395, 266641.1915506464),
	(6793799.13217269, 266667.5143883183),
	(6793655.0020342525, 266672.3316404246),
	(6793612.589217164, 266743.38516163814),
	(6793626.322823947, 266798.3058821745),
	(6793754.220162718, 266729.6964973093),
	(6792167.430038998, 264272.6574376317),
	(6793311.4364467515, 266802.4752758284),
	(6793364.464638917, 266772.1890791659),
	(6792135.138667287, 264301.43727211526),
	(6792070.104473123, 264301.6807206885),
	(6792039.355646706, 264368.2832545368),
	(6792129.842409569, 264378.6222294528),
	(6792071.7611965565, 264558.7651544948),
	(6792212.057962195, 264413.3203493202),
	(6792021.550626043, 264640.3062832798),
	(6792063.5354770655, 264695.06492106),
	(6792074.145384291, 264765.37383600837),
	(6792033.506727129, 264813.88342112204),
	(6792000.680649148, 264843.01585361373),
	(6791970.803639955, 264811.72894895496),
	(6791990.646005501, 264744.62511879206),
	(6793859.878050392, 266629.799973476),
	(6792905.375434393, 264951.51691562403),
	(6792827.573590454, 264923.45459224854),
	(6792817.984212941, 265004.3737658608),
	(6793229.551801626, 266796.9465541162),
	(6784234.080431724, 262116.69115341856),
	(6784350.559727968, 261994.1352930949),
	(6784294.233853416, 262030.78505305533),
	(6784226.230585702, 262256.6450439563),
	(6784240.487666613, 262309.2027257567),
	(6784252.625059507, 262285.39949112164),
	(6784287.090303041, 262322.5430876233),
	(6784429.208671982, 262289.38421168446),
	(6784520.044482262, 262366.4000010787),
	(6784434.77004047, 262425.54747376253),
	(6784451.410110383, 262452.1988439413),
	(6784486.455409318, 262464.46607508924),
	(6784420.235057397, 262463.398650821),
	(6784413.603252279, 262480.8754720753),
	(6784407.956009266, 262509.4959463841),
	(6784330.290437273, 262621.925842338),
	(6784335.695203757, 262650.5581156709),
	(6784962.922059895, 261151.77380824462),
	(6785235.071396424, 260214.17211091568),
	(6785138.904079832, 259249.7140828932),
	(6867256.276906165, 5233.145406095951),
]

# Dynamic loader for 50 RANDOM cabin coordinates from WGS84 CSV (lon,lat -> stored as (lat, lon))
def _load_cabins_south_first50(limit: int = 50, seed: int | None = None) -> list[tuple[float, float]]:
	"""Randomly sample N EXISTING cabin coordinates from 'cabins_all_coordinates_wgs84.csv'.

	File format (header then rows):
	  lon,lat
	  10.657598784099797,61.208755988625285
	  ...

	The file already contains geographic WGS84 coordinates in (longitude, latitude) order.
	We parse them and store each pair internally as (lat, lon) so the rest of the code
	can continue to assume 'assume_order="latlon"'. No CRS transformation is needed.

	If `seed` is provided, the random sample is reproducible. If the file has <= limit
	rows (excluding header) we return them all.
	"""
	if seed is not None:
		random.seed(seed)
	root_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
	csv_path = os.path.join(root_dir, "Data/cabins_all_coordinates_wgs84.csv")
	all_coords: list[tuple[float, float]] = []
	skipped_over_lat = 0
	with open(csv_path, "r", encoding="utf-8") as f:
		for line_idx, line in enumerate(f):
			if line_idx == 0:  # header 'lon,lat'
				continue
			parts = line.strip().split(",")
			if len(parts) != 2:
				continue
			try:
				lon = float(parts[0])
				lat = float(parts[1])
				if lat > 64:  # skip coordinates north of latitude 64
					skipped_over_lat += 1
					continue
				# Store as (lat, lon)
				all_coords.append((lat, lon))
			except Exception:
				continue
	# Optional: brief notice (only if something skipped and env var toggled)
	if skipped_over_lat and os.environ.get("CABINS_VERBOSE", "0") == "1":
		print(f"Skipped {skipped_over_lat} coordinates with latitude > 64")
	if not all_coords:
		return []
	if len(all_coords) <= limit:
		return all_coords
	return random.sample(all_coords, limit)

try:
	CABINS_SOUTH_RANDOM50: list[tuple[float, float]] = _load_cabins_south_first50()
except Exception as _e:  # fallback if file missing
	print(f"(Warning) dynamic cabin load failed: {_e}; using static CABINS_SOUTH_FIRST50")
	CABINS_SOUTH_RANDOM50 = CABINS_SOUTH_FIRST50

ENDPOINT = "https://api.met.no/weatherapi/sunrise/3.0/sun"

HEADERS = {
	# Provide a polite, identifying user-agent per MET Norway guidelines
	"User-Agent": "geosint/0.1 (sun_times_places.py contact: replace-with-email@example.com)",
	"Accept": "application/json",
}


def _build_generic_fetcher(timeout: int = 15):
	"""Return a callable to fetch JSON from the MET endpoint.

	Tries 'requests', falls back to urllib. If networking core modules missing, returns
	a fetcher that raises RuntimeError so caller can decide.
	"""
	try:
		import requests  # type: ignore

		def _fetch(p: Dict[str, str]):  # type: ignore[name-defined]
			r = requests.get(ENDPOINT, params=p, headers=HEADERS, timeout=timeout)
			r.raise_for_status()
			return r.json()

		return _fetch
	except ModuleNotFoundError:
		try:
			import socket  # noqa: F401
		except ModuleNotFoundError:
			def _no_net(_p):  # type: ignore
				raise RuntimeError("Networking not available in this Python environment (missing _socket module)")
			return _no_net
		import json, urllib.request, urllib.parse

		def _fetch(p: Dict[str, str]):  # type: ignore
			qs = urllib.parse.urlencode(p)
			url = ENDPOINT + "?" + qs
			req = urllib.request.Request(url, headers=HEADERS)
			with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
				return json.loads(resp.read().decode("utf-8"))

		return _fetch


def sun_times_for_coords(
	coords: list[tuple[float, float]] | tuple[tuple[float, float], ...],
	date: str | None = None,
	assume_order: str = "latlon",
	timeout: int = 15,
	print_results: bool = True,
	return_raw: bool = False,
) -> list[Dict[str, Any]]:
	"""Fetch sunrise/sunset for given coordinate pairs.

	Parameters
	----------
	coords : sequence of (lat, lon) or (lon, lat)
		Coordinates in WGS84 (decimal degrees). Order controlled by 'assume_order'.
	date : str | None
		Date in YYYY-MM-DD. Defaults to today if None.
	assume_order : {'latlon','lonlat'}
		Interpretation of each tuple provided.
	timeout : int
		HTTP timeout seconds.
	print_results : bool
		If True print a concise table line per coordinate.
	return_raw : bool
		If True include full raw API 'properties' dict; else only core subset.

	Returns
	-------
	list of dict
		Each dict has: index, lat, lon, sunrise, sunset (+ optionally raw_properties).
	"""
	if date is None:
		date = _date.today().isoformat()
	if assume_order not in {"latlon", "lonlat"}:
		raise ValueError("assume_order must be 'latlon' or 'lonlat'")

	# Determine timezone offset for Europe/Oslo at midday of the date
	offset_str = None
	if ZoneInfo is not None:
		try:
			tz_dt = datetime.fromisoformat(date + "T12:00:00").replace(tzinfo=ZoneInfo("Europe/Oslo"))
			offset = tz_dt.utcoffset()
			if offset is not None:
				total_minutes = int(offset.total_seconds() // 60)
				sign = "+" if total_minutes >= 0 else "-"
				total_minutes = abs(total_minutes)
				hours, minutes = divmod(total_minutes, 60)
				offset_str = f"{sign}{hours:02d}:{minutes:02d}"
		except Exception:
			offset_str = None
	if not offset_str:
		m = int(date[5:7])
		offset_str = "+02:00" if 4 <= m <= 9 else "+01:00"

	fetch = _build_generic_fetcher(timeout)

	results: list[Dict[str, Any]] = []
	for idx, pair in enumerate(coords, start=1):
		if len(pair) != 2:  # type: ignore[arg-type]
			continue
		a, b = pair
		if assume_order == "latlon":
			lat, lon = a, b
		else:
			lon, lat = a, b
		params = {
			"lat": f"{lat:.8f}",
			"lon": f"{lon:.8f}",
			"date": date,
			"offset": offset_str,
		}
		try:
			data = fetch(params)
			props = data.get("properties", {}) if isinstance(data, dict) else {}
			sunrise_raw = extract(props, "sunrise")
			sunset_raw = extract(props, "sunset")
			sunrise = just_time(sunrise_raw)
			sunset = just_time(sunset_raw)
			entry: Dict[str, Any] = {
				"index": idx,
				"lat": lat,
				"lon": lon,
				"sunrise": sunrise,
				"sunset": sunset,
			}
			if return_raw:
				entry["raw_properties"] = props
		except Exception as e:  # network or parsing issues
			entry = {
				"index": idx,
				"lat": lat,
				"lon": lon,
				"sunrise": None,
				"sunset": None,
				"error": str(e),
			}
		results.append(entry)
		if print_results:
			if "error" in entry:
				print(f"#{idx:02d} lat {lat:.5f} lon {lon:.5f} ERROR {entry['error']}")
			else:
				print(f"#{idx:02d} lat {lat:.5f} lon {lon:.5f} | Sunrise {entry['sunrise']} | Sunset {entry['sunset']}")
	return results


def extract(props: Dict[str, Any], key: str) -> str:
	"""Helper to format a time section if present."""
	sec = props.get(key)
	if not isinstance(sec, dict):
		return "-"
	return sec.get("time", "-")


def just_time(ts: str) -> str:
	"""Return HH:MM from an ISO8601 timestamp string; fallback to original if unexpected."""
	if not ts or ts == "-":
		return ts
	# Expected formats like 2025-08-14T05:24+02:00 or 2025-08-14T05:24:33+02:00
	if 'T' in ts:
		time_part = ts.split('T', 1)[1]
		# Remove offset
		for sep in ['+', '-', 'Z']:
			if sep in time_part and not time_part.startswith(sep):
				time_part = time_part.split(sep, 1)[0]
				break
		# Keep only HH:MM
		if len(time_part) >= 5:
			return time_part[:5]
	return ts


def iso_to_hhmm(ts: str | None) -> str:
	"""Extract HH:MM from an ISO8601 string (UTC or with offset)."""
	if not ts or not isinstance(ts, str):
		return "-"
	try:
		# Split date/time
		if 'T' not in ts:
			return ts
		_time = ts.split('T', 1)[1]
		# Strip timezone/offset
		for sep in ['+', 'Z', '-']:
			if sep in _time and not _time.startswith(sep):
				_time = _time.split(sep, 1)[0]
				break
		if len(_time) >= 5:
			return _time[:5]
		return _time
	except Exception:
		return ts


def _add_hours_hhmm(hhmm: str, add_hours: int = 2) -> str:
	"""Return HH:MM string with hours increased by add_hours (wrap at 24)."""
	if not hhmm or hhmm == "-" or len(hhmm) < 5:
		return hhmm
	try:
		h = int(hhmm[0:2])
		m = int(hhmm[3:5])
		h = (h + add_hours) % 24
		return f"{h:02d}:{m:02d}"
	except Exception:
		return hhmm


def compute_offset(query_date: str) -> str:
	"""Compute timezone offset string for Europe/Oslo (DST aware)."""
	offset_str = None
	if ZoneInfo is not None:
		try:
			_tz_dt = datetime.fromisoformat(query_date + "T12:00:00").replace(tzinfo=ZoneInfo("Europe/Oslo"))
			offset = _tz_dt.utcoffset()
			if offset is not None:
				total_minutes = int(offset.total_seconds() // 60)
				sign = "+" if total_minutes >= 0 else "-"
				total_minutes = abs(total_minutes)
				hours, minutes = divmod(total_minutes, 60)
				offset_str = f"{sign}{hours:02d}:{minutes:02d}"
		except Exception:
			offset_str = None
	if not offset_str:
		m = int(query_date[5:7])
		offset_str = "+02:00" if 4 <= m <= 9 else "+01:00"
	return offset_str


def sun_times_for_cabins_south(
	date: str | None = None,
	timeout: int = 15,
	print_results: bool = True,
	return_raw: bool = False,
	assume_order: str = "latlon",
	transform_from_utm: bool = False,
	utm_epsg: str = "25832",
) -> list[Dict[str, Any]]:
	"""Fetch sunrise/sunset times for the first 50 cabin coordinates.

	Parameters
	----------
	date : str | None
		Date (YYYY-MM-DD). Defaults to today.
	timeout : int
		HTTP timeout seconds.
	print_results : bool
		Print a line per cabin.
	return_raw : bool
		Include raw API response properties.
	assume_order : {'latlon','lonlat'}
		Order of coordinates if not transforming.
	transform_from_utm : bool
		If True, attempt to treat stored values as (northing, easting) from a projected CRS
		(we stored them as (northing, easting) after the earlier swap) and transform to
		WGS84 using pyproj (EPSG:4326). Requires pyproj. If pyproj unavailable, falls back
		to raw order with a warning.
	utm_epsg : str
		 EPSG code (without 'EPSG:') for source projected CRS (default 25832).

	Returns
	-------
	list of dict
		Per-cabin result entries.

	Notes
	-----
	The current numeric values look like projected meters (northing ~ 6.7M). Without
	transformation the API call will fail (lat must be within +/-90). Use
	transform_from_utm=True to auto-convert if you know the EPSG code is correct.
	"""
	query_date = date or _date.today().isoformat()
	offset_str = compute_offset(query_date)
	fetch = _build_generic_fetcher(timeout)

	transformer = None
	if transform_from_utm:
		try:
			import pyproj  # type: ignore
			transformer = pyproj.Transformer.from_crs(f"EPSG:{utm_epsg}", "EPSG:4326", always_xy=True)
		except Exception as e:  # pragma: no cover - optional dependency
			print(f"(pyproj unavailable or failed ({e}); proceeding without transformation)")
			transform_from_utm = False

	results: list[Dict[str, Any]] = []
	for idx, pair in enumerate(CABINS_SOUTH_RANDOM50, start=1):
		if len(pair) != 2:
			continue

		if transform_from_utm and transformer is not None:
			# Stored as (northing, easting) currently; need (easting, northing) for transform
			northing, easting = pair
			lon, lat = transformer.transform(easting, northing)  # returns lon, lat
		else:
			# Fallback: interpret according to assume_order (will likely be invalid)
			a, b = pair
			if assume_order == "latlon":
				lat, lon = a, b
			else:
				lon, lat = a, b

		# Basic sanity check; skip clearly invalid latitudes if not transformed
		if not transform_from_utm and (lat < -90 or lat > 90 or lon < -180 or lon > 180):
			results.append({
				"index": idx,
				"lat": lat,
				"lon": lon,
				"sunrise": None,
				"sunset": None,
				"error": "Invalid lat/lon (likely projected CRS; enable transform_from_utm)",
			})
			if print_results:
				print(f"Cabin#{idx:02d} invalid lat/lon -> projected? (lat={lat}, lon={lon})")
			continue

		params = {"lat": f"{lat:.8f}", "lon": f"{lon:.8f}", "date": query_date, "offset": offset_str}
		try:
			data = fetch(params)
			props = data.get("properties", {}) if isinstance(data, dict) else {}
			sunrise_raw = extract(props, "sunrise")
			sunset_raw = extract(props, "sunset")
			sunrise = just_time(sunrise_raw)
			sunset = just_time(sunset_raw)
			entry: Dict[str, Any] = {"index": idx, "lat": lat, "lon": lon, "sunrise": sunrise, "sunset": sunset}
			if return_raw:
				entry["raw_properties"] = props
		except Exception as e:  # network or parsing
			entry = {"index": idx, "lat": lat, "lon": lon, "sunrise": None, "sunset": None, "error": str(e)}
		results.append(entry)
		if print_results:
			if "error" in entry:
				print(f"Cabin#{idx:02d} lat {lat:.5f} lon {lon:.5f} ERROR {entry['error']}")
			else:
				print(f"Cabin#{idx:02d} lat {lat:.5f} lon {lon:.5f} | Sunrise {entry['sunrise']} | Sunset {entry['sunset']}")

	return results


def suncalc(
	date: str | None = None,
	places: list[tuple[str, float, float]] | None = None,
	print_results: bool = True,
	position_time_utc: str = "12:00:00",
	include_phases: bool = True,
	convert_to_local: bool = True,
	local_tz: str = "Europe/Oslo",
	pretty: bool = True,
) -> list[Dict[str, Any]]:
	"""Compute sun position (azimuth, altitude) and sunlight phase times for given places.

	Adds an extra spacing gap after the Alt column (before Dawn) when pretty-printing.
	All printed phase times are HH:MM with +2 hours applied numerically (wrap at 24).
	"""
	if places is None:
		places = PLACES
	try:
		from suncalc import get_position, get_times  # type: ignore
	except Exception as e:  # pragma: no cover
		raise RuntimeError("suncalc package not installed. Install with 'pip install suncalc'.") from e

	query_date = date or _date.today().isoformat()
	try:
		pos_dt = datetime.fromisoformat(query_date + "T" + position_time_utc).replace(tzinfo=timezone.utc)
	except Exception:
		pos_dt = datetime.fromisoformat(query_date + "T12:00:00").replace(tzinfo=timezone.utc)

	phase_order_for_table = [
		"dawn", "sunrise", "sunrise_end", "solar_noon", "sunset_start", "sunset", "dusk",
		"nautical_dawn", "nautical_dusk", "night_end", "night"
	]
	phase_key_mapping = {
		"sunrise_end": "sunriseEnd",
		"sunset_start": "sunsetStart",
		"nautical_dawn": "nauticalDawn",
		"nautical_dusk": "nauticalDusk",
		"night_end": "nightEnd",
	}
	results: list[Dict[str, Any]] = []
	printed_header = False
	alt_gap = "   "  # extra gap between Alt and first phase

	for name, lat, lon in places:
		pos = get_position(pos_dt, lon, lat)
		entry: Dict[str, Any] = {
			"name": name,
			"lat": lat,
			"lon": lon,
			"azimuth": float(pos.get("azimuth", float("nan"))),
			"altitude": float(pos.get("altitude", float("nan"))),
		}
		if include_phases:
			with warnings.catch_warnings():
				warnings.simplefilter("ignore", RuntimeWarning)
				phases = get_times(pos_dt, lon, lat)
			_tz_obj = None
			if convert_to_local and ZoneInfo is not None:
				try:
					_tz_obj = ZoneInfo(local_tz)
				except Exception:
					_tz_obj = None
			for k, v in phases.items():
				try:
					if hasattr(v, 'isoformat'):
						utc_iso = v.isoformat()
						entry[k + "_utc"] = utc_iso
						if _tz_obj is not None and hasattr(v, 'astimezone'):
							v_local = v.astimezone(_tz_obj)
							entry[k] = v_local.isoformat()
						else:
							entry[k] = utc_iso
				except Exception:
					pass
		results.append(entry)

		if not print_results:
			continue

		if include_phases:
			if pretty:
				if not printed_header:
					name_col = "Place"
					header = [name_col.ljust(25), "Az".rjust(6), ("Alt".rjust(6) + alt_gap)]
					for ph in phase_order_for_table:
						header.append(ph.replace('_','').title()[:11].ljust(11))
					print(" ".join(header))
					print("-" * (25 + 1 + 6 + 1 + 6 + len(alt_gap) + len(phase_order_for_table)*12))
					printed_header = True
				row = [name.ljust(25), f"{entry['azimuth']:.2f}".rjust(6), (f"{entry['altitude']:.2f}".rjust(6) + alt_gap)]
				for ph in phase_order_for_table:
					_raw_key = phase_key_mapping.get(ph, ph)
					val = (entry.get(_raw_key) or entry.get(_raw_key + "_utc") or entry.get(ph) or entry.get(ph + "_utc"))
					display_time = iso_to_hhmm(val) if val else "-"
					if display_time and display_time != "-":
						display_time = _add_hours_hhmm(display_time, 2)
					row.append(display_time.ljust(11))
				print(" ".join(row))
			else:
				parts = [f"[suncalc] {name}: Az {entry['azimuth']:.3f} Alt {entry['altitude']:.3f}"]
				for ph in phase_order_for_table:
					_raw_key = phase_key_mapping.get(ph, ph)
					val = (entry.get(_raw_key) or entry.get(_raw_key + "_utc") or entry.get(ph) or entry.get(ph + "_utc"))
					if val:
						_display = iso_to_hhmm(val)
						if _display and _display != "-":
							_display = _add_hours_hhmm(_display, 2)
						parts.append(f"{ph} {_display}")
					else:
						parts.append(f"{ph} -")
				print(" | ".join(parts))
		else:
			print(f"[suncalc] {name}: Az {entry['azimuth']:.3f} Alt {entry['altitude']:.3f}")

	return results


def write_suncalc_for_place(
	place_name: str = "Hjemme (Osvegen 134)",
	date: str | None = None,
	output_file: str | None = None,
	include_phases: bool = True,
	convert_to_local: bool = True,
	local_tz: str = "Europe/Oslo",
	position_time_utc: str = "12:00:00",
	pretty_json: bool = True,
) -> tuple[str, Dict[str, Any]]:
	"""Write full SunCalc info (position + all phases) for a single place to a JSON file.

	Parameters
	----------
	place_name : str
		Name of the place (must exist in global PLACES).
	date : str | None
		Date (YYYY-MM-DD). Defaults to today if None.
	output_file : str | None
		Explicit output path. If None, one is auto-generated: suncalc_<slug>_<date>.json
	include_phases : bool
		Whether to include phase times (recommended True for "all info").
	convert_to_local : bool
		Convert phase times to local_tz while also storing *_utc versions.
	local_tz : str
		IANA timezone for local conversion.
	position_time_utc : str
		UTC time-of-day for instantaneous position (azimuth/altitude).
	pretty_json : bool
		If True, write indented JSON.

	Returns
	-------
	(path, data_dict)
		The output file path actually written and the data dict.

	Raises
	------
	ValueError
		If the place_name is not found in PLACES or no data produced.
	RuntimeError
		If suncalc computation fails (propagated from suncalc()).
	"""
	# Filter PLACES for the requested place
	filtered = [p for p in PLACES if p[0] == place_name]
	if not filtered:
		raise ValueError(f"Place '{place_name}' not found in PLACES")

	query_date = date or _date.today().isoformat()

	# Run suncalc without printing; request only the desired place
	results = suncalc(
		date=query_date,
		places=filtered,
		print_results=False,
		position_time_utc=position_time_utc,
		include_phases=include_phases,
		convert_to_local=convert_to_local,
		local_tz=local_tz,
		pretty=False,
	)
	if not results:
		raise ValueError("No SunCalc results produced")
	data = results[0]

	# Add metadata
	data_out = {
		"generated_at": datetime.utcnow().isoformat() + "Z",
		"query_date": query_date,
		"position_time_utc": position_time_utc,
		"place": place_name,
		"data": data,
	}

	def _slug(s: str) -> str:
		return "".join(ch.lower() if ch.isalnum() else "_" for ch in s).strip("_")

	if output_file is None:
		slug = _slug(place_name)
		output_file = f"suncalc_{slug}_{query_date}.json"

	with open(output_file, "w", encoding="utf-8") as f:
		if pretty_json:
			json.dump(data_out, f, ensure_ascii=False, indent=2, sort_keys=True)
		else:
			json.dump(data_out, f, ensure_ascii=False, separators=(",", ":"))

	return output_file, data_out


def print_suncalc_for_place(
	place_name: str = "Hjemme (Osvegen 134)",
	date: str | None = None,
	include_phases: bool = True,
	convert_to_local: bool = True,
	local_tz: str = "Europe/Oslo",
	position_time_utc: str = "12:00:00",
) -> Dict[str, Any]:
	"""(Legacy) Detailed phase table printer (kept for reference)."""
	filtered = [p for p in PLACES if p[0] == place_name]
	if not filtered:
		raise ValueError(f"Place '{place_name}' not found in PLACES")
	query_date = date or _date.today().isoformat()
	results = suncalc(
		date=query_date,
		places=filtered,
		print_results=False,
		position_time_utc=position_time_utc,
		include_phases=include_phases,
		convert_to_local=convert_to_local,
		local_tz=local_tz,
		pretty=False,
	)
	if not results:
		raise RuntimeError("SunCalc returned no data")
	entry = results[0]
	return entry


def print_full_suncalc_json_for_place(
	place_name: str = "Hjemme (Osvegen 134)",
	date: str | None = None,
	position_time_utc: str = "12:00:00",
	include_phases: bool = True,
	utc_only: bool = True,
) -> Dict[str, Any]:
	"""Print full JSON-style SunCalc info for a place (no file write).

	Parameters
	----------
	utc_only : bool
		If True, include only *_utc phase keys (mirrors earlier JSON example).

	Returns
	-------
	The dict structure printed (same shape as earlier JSON file output).
	"""
	filtered = [p for p in PLACES if p[0] == place_name]
	if not filtered:
		raise ValueError(f"Place '{place_name}' not found in PLACES")
	query_date = date or _date.today().isoformat()
	results = suncalc(
		date=query_date,
		places=filtered,
		print_results=False,
		position_time_utc=position_time_utc,
		include_phases=include_phases,
		convert_to_local=True,  # we capture both, filter later if needed
		local_tz="Europe/Oslo",
		pretty=False,
	)
	if not results:
		raise RuntimeError("SunCalc returned no data")
	data = results[0]
	# Build data subset
	data_out: Dict[str, Any] = {
		"name": data.get("name"),
		"lat": data.get("lat"),
		"lon": data.get("lon"),
		"azimuth": data.get("azimuth"),
		"altitude": data.get("altitude"),
	}
	for k, v in data.items():
		if k.endswith("_utc"):
			data_out[k] = v
		elif not utc_only and k not in data_out and any(s in k for s in ("dawn","sun","solar","dusk","nautical","night","rise","set")):
			data_out[k] = v

	full = {
		"generated_at": datetime.utcnow().isoformat() + "Z",
		"query_date": query_date,
		"position_time_utc": position_time_utc,
		"place": place_name,
		"data": data_out,
	}
	# Pretty print JSON
	print("\n" + json.dumps(full, ensure_ascii=False, indent=2, sort_keys=True))
	return full


def print_full_suncalc_table_for_place(
	place_name: str = "Hjemme (Osvegen 134)",
	date: str | None = None,
	position_time_utc: str = "12:00:00",
) -> Dict[str, Any]:
	"""Print a table listing all SunCalc UTC phases for a place with derived HH:MM and HH:MM(+2)."""
	data = print_full_suncalc_json_for_place(
		place_name=place_name,
		date=date,
		position_time_utc=position_time_utc,
		utc_only=True,
	)
	phases = data.get("data", {})
	# Collect phase rows (keys ending with _utc and whose value not None)
	rows: list[tuple[str, str, str, str]] = []
	for k, v in sorted(phases.items()):
		if not k.endswith("_utc"):
			continue
		val = v if isinstance(v, str) else None
		# Normalize NaT or empty
		if not val or val == "NaT":
			hhmm = "-"
			adj = "-"
		else:
			hhmm = iso_to_hhmm(val)
			adj = _add_hours_hhmm(hhmm, 2) if hhmm and hhmm != '-' else '-'
		phase_name = k[:-4]  # strip _utc
		rows.append((phase_name, val or '-', hhmm, adj))
	# Determine column widths
	col1 = max(5, max((len(r[0]) for r in rows), default=5))
	col2 = max(7, 26)  # ISO length ~ 26-27
	col3 = 5
	col4 = 7
	print("\nSunCalc phases table (UTC) for", place_name)
	print(f"{'Phase'.ljust(col1)}  {'UTC ISO'.ljust(col2)}  {'HH:MM'.ljust(col3)}  {'HH:MM+2'.ljust(col4)}")
	print("-" * (col1 + col2 + col3 + col4 + 6))
	for phase_name, iso_ts, hhmm, adj in rows:
		print(f"{phase_name.ljust(col1)}  {iso_ts[:col2].ljust(col2)}  {hhmm.ljust(col3)}  {adj.ljust(col4)}")
	return data


def main():
	# Pick date argument or default to today's local date
	# Simple arg parsing: if --cabins-south appears, run cabin mode.
	if len(sys.argv) > 1:
		query_date = sys.argv[1]
	else:
		query_date = _date.today().isoformat()

	print(f"Fetching sunrise data for date: {query_date}\n")

	# Determine timezone offset
	offset_str = compute_offset(query_date)

	# Sort from east (largest longitude) to west (smallest)
	# Delay import of requests until needed
	# We'll craft a lightweight fetcher supporting both requests and urllib
	try:
		import requests  # type: ignore
		def _fetch(params: Dict[str, str]):  # type: ignore[name-defined]
			return requests.get(ENDPOINT, params=params, headers=HEADERS, timeout=15).json()
	except ModuleNotFoundError:
		import json, urllib.request, urllib.parse
		print("(requests not installed; using urllib)")
		def _fetch(params: Dict[str, str]):  # type: ignore[no-redef]
			qs = urllib.parse.urlencode(params)
			url = ENDPOINT + "?" + qs
			req = urllib.request.Request(url, headers=HEADERS)
			with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 (controlled URL)
				return json.loads(resp.read().decode("utf-8"))

	# Collect MET sunrise times for later comparison
	met_sunrise: Dict[str, str] = {}
	met_sunset: Dict[str, str] = {}
	for name, lat, lon in sorted(PLACES, key=lambda x: x[2], reverse=True):
		params = {
			"lat": f"{lat:.8f}",
			"lon": f"{lon:.8f}",
			"date": query_date,
			"offset": offset_str,
		}
		try:
			data = _fetch(params)
		except Exception as e:  # broad to catch network/json errors in fallback
			print(f"{name}: ERROR {e}")
			continue

		# API returns a GeoJSON Feature
		props = data.get("properties", {}) if isinstance(data, dict) else {}
		sunrise_raw = extract(props, "sunrise")
		sunset_raw = extract(props, "sunset")
		sunrise = just_time(sunrise_raw)
		sunset = just_time(sunset_raw)

		print(f"{name}: Sunrise {sunrise} | Sunset {sunset}")
		met_sunrise[name] = sunrise or "-"
		met_sunset[name] = sunset or "-"

	# Call SunCalc once after listing all places (avoid repeated blocks)
	print("\nSunCalc (noon UTC) data for PLACES:")
	sc_results = suncalc(date=query_date, print_results=True, include_phases=True)

	# Build mapping for SunCalc sunrise/sunset (+2h like table display) and sunsetStart
	sc_sunrise: Dict[str, str] = {}
	sc_sunset: Dict[str, str] = {}
	sc_sunset_start: Dict[str, str] = {}
	for entry in sc_results:
		name = entry.get("name")
		if not name:
			continue
		_raw = entry.get("sunrise") or entry.get("sunrise_utc")
		if _raw:
			# Extract HH:MM then add 2 hours (same adjustment as table)
			_base = iso_to_hhmm(_raw)
			if _base and _base != "-":
				_base = _add_hours_hhmm(_base, 2)
			sc_sunrise[name] = _base
		else:
			sc_sunrise[name] = "-"
		_raw_s = entry.get("sunset") or entry.get("sunset_utc")
		if _raw_s:
			_base_s = iso_to_hhmm(_raw_s)
			if _base_s and _base_s != "-":
				_base_s = _add_hours_hhmm(_base_s, 2)
			sc_sunset[name] = _base_s
		else:
			sc_sunset[name] = "-"
		_raw_ss = (entry.get("sunset_start") or entry.get("sunset_start_utc") or
		            entry.get("sunsetStart") or entry.get("sunsetStart_utc"))
		if _raw_ss:
			_base_ss = iso_to_hhmm(_raw_ss)
			if _base_ss and _base_ss != "-":
				_base_ss = _add_hours_hhmm(_base_ss, 2)
			sc_sunset_start[name] = _base_ss
		else:
			sc_sunset_start[name] = "-"

	print("\nSunrise/Sunset comparison (MET vs SunCalc +2h):")
	# Build table header
	name_width = max(len(n) for n, *_ in PLACES)
	name_width = max(name_width, 25)  # extra padding for Place column
	cols = [
		("Place", name_width),
		("Sunrise MET", 12),
		("Sunrise SC", 12),
		("SunsetStart SC", 15),
		("Sunset MET", 11),
		("Sunset SC", 11),
	]
	header = " ".join(title.ljust(width) for title, width in cols)
	print(header)
	print("-" * len(header))
	for name, _, _ in PLACES:
		row_vals = [
			name.ljust(name_width),
			met_sunrise.get(name, "-").ljust(12),
			sc_sunrise.get(name, "-").ljust(12),
			sc_sunset_start.get(name, "-").ljust(15),
			met_sunset.get(name, "-").ljust(11),
			sc_sunset.get(name, "-").ljust(11),
		]
		print(" ".join(row_vals))

	# Print full SunCalc JSON + table for home location
	try:
		print_full_suncalc_table_for_place(place_name="Hjemme (Osvegen 134)", date=query_date)
	except Exception as e:
		print(f"\nFailed to produce SunCalc full table data: {e}")

	# print("\nCabin sunrise/sunset (random 50 south of Trondheim):")
	# # Coordinates already in WGS84 (lat, lon) from cabins_all_coordinates_wgs84.csv
	# sun_times_for_cabins_south(date=query_date, transform_from_utm=False, print_results=True, assume_order="latlon")


if __name__ == "__main__":
	main()

