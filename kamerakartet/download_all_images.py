from __future__ import annotations

import concurrent.futures
import os
import pathlib
import sys
import time
import csv
import re
import hashlib
import json
from urllib.parse import urljoin, urlparse
from typing import List, Tuple, Dict, Optional

import requests
import urllib3
from urllib3.exceptions import InsecureRequestWarning
from requests.adapters import HTTPAdapter, Retry

BASE_URL = "https://kamera.atlas.vegvesen.no/api/images/{cam_id}{suffix}"
SUFFIXES = ["_3", "_2", "_1"]
CAM_ID_FILE = pathlib.Path(__file__).parent / "vegvesen_cam_id.txt"
OUTPUT_DIR = pathlib.Path(__file__).parent / "vegvesen_images"
UNIQUE_COORDS_CSV = pathlib.Path(__file__).parent / "unique_coordinates.csv"
KAMERAKARTET_IMAGES_DIR = pathlib.Path(__file__).parent / "kamerakartet_images"
KAMERAKARTET_SUBSTR = "https://multi.kamerakartet.no/"
JPG_IMAGES_DIR = pathlib.Path(__file__).parent / "jpg_images"

# Manual list of permanently or currently broken links.
# Edit this list manually to exclude problematic URLs from all processing.
broken_links: List[str] = [
	# Manually add problematic links here. Any URL present will be skipped in:
	#  * clean_links()
	#  * collect_kamerakartet_links()
	#  * kamerakartet_images()
	#  * jpg_images()
	# Example (uncomment & modify):
	# "http://example.com/broken.jpg",
	# "https://www.avinor.no/webcam/image.jpg?airport=svg",
	"http://ssbh.dynalias.net/snap.jpeg",
	"https://avinor.no/webcam/image.jpg?airport=trd",
	"https://avinor.no/webcam/image.jpg?airport=svg",
	"https://archive.itumnotodden.no/mte/bildet000M.jpg",
	


]

def is_broken(url: str) -> bool:
	"""Return True if URL is listed in manual broken_links (case-sensitive match)."""
	return url in broken_links

DEFAULT_TIMEOUT = 5  # seconds per request (updated per kamerakartet requirements)
CONNECT_TIMEOUT = 3
READ_TIMEOUT = 5
KAMERAKARTET_LIMIT: int | None = None
PROGRESS_EVERY = 10
MAX_WORKERS = 16
RETRY_TOTAL = 3
RETRY_BACKOFF = 0.5

# --- Vegvesen coordinate-based naming support ---
_VEGV_COORD_MAP: Dict[str, Tuple[str, str]] | None = None  # cam_id -> (lat, lon)
_LAST_JPG_LINKS: List[str] = []  # populated by clean_links() for jpg_images()
_JPG_COORD_CACHE: Dict[str, Tuple[str, str]] = {}
_JPG_COORD_CSV_MTIME: float | None = None

def load_vegvesen_coord_map(csv_path: pathlib.Path = UNIQUE_COORDS_CSV) -> None:
	"""Populate global cam_id -> (lat, lon) map by parsing the description column.

	CSV structure observed: latitude,longitude,filename,image_path,name,description
	The Vegvesen camera ID is embedded in the description HTML anchor as
	  <a href="https://www.vegvesen.no/trafikk/vaerveikamera/{cam_id}">...

	We extract cam_id with regex from the description column, then map to the
	corresponding latitude/longitude for coordinate-based filenames.
	"""
	global _VEGV_COORD_MAP
	if _VEGV_COORD_MAP is not None:
		return
	mapping: Dict[str, Tuple[str, str]] = {}
	if not csv_path.exists():
		_VEGV_COORD_MAP = mapping
		return
	pattern = re.compile(r"/vaerveikamera/(\d+)")
	with csv_path.open('r', encoding='utf-8', newline='') as f:
		reader = csv.DictReader(f)
		fields = reader.fieldnames or []
		# Normalize header names to lower for lookup
		lower = [h.lower() for h in fields]
		try:
			lat_idx = lower.index('latitude')
			lon_idx = lower.index('longitude')
			desc_idx = lower.index('description')
		except ValueError:
			_VEGV_COORD_MAP = mapping
			return
		for row in reader:
			# Access by original header names
			lat = (row[fields[lat_idx]] or '').strip()
			lon = (row[fields[lon_idx]] or '').strip()
			desc = (row[fields[desc_idx]] or '')
			if not lat or not lon or not desc:
				continue
			m = pattern.search(desc)
			if not m:
				continue
			cam_id = m.group(1)
			if not re.match(r'^-?\d+(?:\.\d+)?$', lat) or not re.match(r'^-?\d+(?:\.\d+)?$', lon):
				continue
			# Prefer first occurrence; skip if already mapped to avoid oscillation
			if cam_id not in mapping:
				mapping[cam_id] = (lat, lon)
	_VEGV_COORD_MAP = mapping

def build_vegvesen_filename(cam_id: str) -> str:
	"""Return coordinate-based filename (no suffix) or fallback.

	Required format: {lat}_{lon} - HHMM.jpg
	If coords missing, fallback to cam_id - HHMM.jpg
	"""
	ts = time.strftime('%H%M', time.localtime())
	if _VEGV_COORD_MAP and cam_id in _VEGV_COORD_MAP:
		lat, lon = _VEGV_COORD_MAP[cam_id]
		return f"{lat}_{lon} - {ts}.jpg"
	return f"{cam_id} - {ts}.jpg"

def vegvesen_file_exists(cam_id: str) -> bool:
	"""Check if coordinate-based (or fallback) single file already exists for cam."""
	if not OUTPUT_DIR.exists():
		return False
	patterns: List[str] = []
	if _VEGV_COORD_MAP and cam_id in _VEGV_COORD_MAP:
		lat, lon = _VEGV_COORD_MAP[cam_id]
		patterns.append(f"{lat}_{lon} - *.jpg")
	patterns.append(f"{cam_id} - *.jpg")
	for pat in patterns:
		if list(OUTPUT_DIR.glob(pat)):
			return True
	# legacy per-suffix names
	for suf in SUFFIXES:
		if (OUTPUT_DIR / f"{cam_id}{suf}.jpg").exists():
			return True
	return False


def read_cam_ids(path: pathlib.Path) -> List[str]:
	"""Read camera IDs from a text file (one per line)."""
	with path.open("r", encoding="utf-8") as f:
		return [line.strip() for line in f if line.strip() and not line.startswith("#")]


def _build_session() -> requests.Session:
	"""Create a Session with retry strategy (simplified for both vegvesen & kamerakartet)."""
	sess = requests.Session()
	retries = Retry(total=2, backoff_factor=0.3, status_forcelist=[500, 502, 503, 504], allowed_methods=["GET"], raise_on_status=False)
	adapter = HTTPAdapter(max_retries=retries, pool_connections=MAX_WORKERS, pool_maxsize=MAX_WORKERS)
	sess.mount("http://", adapter)
	sess.mount("https://", adapter)
	sess.headers.update({"User-Agent": "geosint-downloader/1.0"})
	return sess


def fetch_image(session: requests.Session, cam_id: str, suffix: str) -> Tuple[str, str, bool, str | None]:
	"""Attempt to download a single image.

	Returns tuple: (cam_id, suffix, success, error_message)
	"""
	url = BASE_URL.format(cam_id=cam_id, suffix=suffix)
	try:
		resp = session.get(url, timeout=DEFAULT_TIMEOUT)
		if resp.status_code == 200 and resp.content:
			OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
			fname = build_vegvesen_filename(cam_id)
			out_path = OUTPUT_DIR / fname
			if out_path.exists():
				return cam_id, suffix, True, None
			with out_path.open("wb") as f:
				f.write(resp.content)
			return cam_id, suffix, True, None
		else:
			return cam_id, suffix, False, f"HTTP {resp.status_code} or empty body"
	except Exception as e:
		return cam_id, suffix, False, str(e)


def process_cam_id(session: requests.Session, cam_id: str) -> Dict[str, object]:
	"""Attempt suffixes in priority order until first success; save a single coordinate-named file.


	"""
	results: List[Dict[str, object]] = []
	if vegvesen_file_exists(cam_id):
		results.append({
			"cam_id": cam_id,
			"suffix": None,
			"success": True,
			"error": None,
			"skipped": True,
		})
		return {"cam_id": cam_id, "successes": 1, "results": results}
	for suffix in SUFFIXES:
		cam_id_ret, suffix_ret, ok, err = fetch_image(session, cam_id, suffix)
		results.append({
			"cam_id": cam_id_ret,
			"suffix": suffix_ret,
			"success": ok,
			"error": err,
			"skipped": False,
		})
		if ok:
			return {"cam_id": cam_id, "successes": 1, "results": results}
	return {"cam_id": cam_id, "successes": 0, "results": results}


def vegvesen_images() -> None:
	"""Download images for all camera IDs using module constants.

	Simplified: no function parameters. Adjust constants in file if needed.
	"""
	cam_id_file = CAM_ID_FILE
	progress_interval = 5.0
	max_workers = MAX_WORKERS

	if not cam_id_file.exists():
		raise FileNotFoundError(f"Camera ID file not found: {cam_id_file}")

	cam_ids = read_cam_ids(cam_id_file)
	if not cam_ids:
		print("No camera IDs found.")
		return

	total = len(cam_ids)
	print(f"Processing {total} camera IDs (workers={max_workers})...")

	camera_summaries: List[Dict[str, object]] = []
	completed = 0
	last_report = time.time()

	session = _build_session()

	# Load coordinate map once
	load_vegvesen_coord_map()

	def _wrapper(cid: str):
		return process_cam_id(session, cid)

	with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
		futures = [executor.submit(_wrapper, cid) for cid in cam_ids]
		for future in concurrent.futures.as_completed(futures):
			summary = future.result()
			camera_summaries.append(summary)
			completed += 1
			now = time.time()
			if now - last_report >= progress_interval:
				pct = (completed / total) * 100
				sys.stdout.write(f"\rProgress: {completed}/{total} ({pct:5.1f}%)")
				sys.stdout.flush()
				last_report = now
		sys.stdout.write(f"\rProgress: {completed}/{total} (100.0%)\n")

	total_images_downloaded = sum(s["successes"] for s in camera_summaries)
	cams_with_success = [s["cam_id"] for s in camera_summaries if s["successes"] > 0]
	cams_failed = [s["cam_id"] for s in camera_summaries if s["successes"] == 0]

	cams_failed.sort()

	print("\n=== Vegvesen Image Download Summary ===")
	print(f"Total camera IDs: {total}")
	print(f"Total images downloaded (or skipped existing): {total_images_downloaded}")
	print(f"Cameras with at least one image: {len(cams_with_success)}")
	print(f"Cameras failed (0 images): {len(cams_failed)}")
	if cams_failed:
		print("Failed camera IDs (sorted):")
		line = []
		for i, cid in enumerate(cams_failed, 1):
			line.append(cid)
			if i % 15 == 0:
				print(", ".join(line))
				line = []
		if line:
			print(", ".join(line))

	failed_errors = []
	for s in camera_summaries:
		if s["successes"] == 0:
			for r in s["results"]:
				if not r["success"] and r.get("error"):
					failed_errors.append(f"{s['cam_id']}: {r['error']}")
					break
	if failed_errors:
		print("\nSample errors (first per failed cam, up to 20):")
		for line in failed_errors[:20]:
			print("  "+line)

def safe_filename(url: str, prefix: str = "img") -> str:
	sha = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
	base = os.path.basename(url.split("?")[0].rstrip("/"))
	root, ext = os.path.splitext(base)
	if not ext or len(ext) > 6:
		ext = ".jpg"
	return f"{prefix}_{sha}{ext}"


def fetch_and_save(session: requests.Session, url: str, coord_map: Dict[str, Tuple[str, str]]) -> Tuple[str, int, List[str]]:
	"""Fetch kamerakartet page and try to save ALL usable images.
	Improvements:
	  * Ensures output directory exists early
	  * Uses (connect, read) tuple timeouts everywhere
	  * Expanded NorwayLive logic: multi-host + extra variants
	  * Classifies SSL errors distinctly ("ssl error")
	  * Wraps file writes to avoid uncaught FileNotFoundError
	Returns: (page_url, num_downloaded, errors[])
	"""
	errors: List[str] = []
	downloaded = 0

	# Ensure directory exists upfront (idempotent)
	try:
		KAMERAKARTET_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
	except Exception as e:
		return url, 0, [f"mkdir error: {e}"]

	try:
		resp = session.get(url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
	except Exception as e:
		return url, 0, [f"Request error: {e}"]

	if resp.status_code != 200:
		return url, 0, [f"HTTP {resp.status_code}"]

	ct = resp.headers.get("Content-Type", "").lower()

	# Determine coordinate naming (if available)
	def coord_base_name(idx: int) -> Optional[str]:
		# Try exact, then stripped slash variant
		key = url
		if key not in coord_map and key.endswith('/'):
			key = key.rstrip('/')
		elif key not in coord_map and not key.endswith('/'):
			alt = key + '/'
			if alt in coord_map:
				key = alt
		if key not in coord_map:
			return None
		lat_str, lon_str = coord_map[key]
		tstamp = time.strftime("%H%M", time.localtime())
		base = f"{lat_str}_{lon_str} - {tstamp}"
		if idx > 1:
			base = f"{base}_{idx}"
		return base + ".jpg"

	saved_count = 0  # per-page image counter for naming

	# Direct image
	if ct.startswith("image/"):
		fname = coord_base_name(1) or safe_filename(url)
		try:
			(KAMERAKARTET_IMAGES_DIR / fname).write_bytes(resp.content)
		except Exception as e:
			return url, 0, [f"write error: {e}"]
		return url, 1, []

	html = resp.text

	# --- 1. NorwayLive special case (UUID in snapshots path) ---
	m = re.search(r'snapshots/([0-9a-fA-F\-]{36})/', html)
	if m:
		uuid = m.group(1)
		# Multi-host attempt list
		hosts = ["cdn.norwaylive.tv", "aws-cdn.norwaylive.tv"]
		base_variants = [
			"kam1.jpg", "kam2.jpg", "kam3.jpg",
			"kam1utsnitt1.jpg", "kam1utsnitt2.jpg", "kam1utsnitt3.jpg",
			"kam2utsnitt1.jpg", "kam2utsnitt2.jpg", "kam2utsnitt3.jpg",
			"kam3utsnitt1.jpg", "kam3utsnitt2.jpg", "kam3utsnitt3.jpg",
		]
		for host in hosts:
			for fname_variant in base_variants:
				img_url = f"https://{host}/snapshots/{uuid}/{fname_variant}"
				try:
					img_resp = session.get(img_url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
					if img_resp.status_code == 200 and len(img_resp.content) > 500:
						saved_count += 1
						out_name = coord_base_name(saved_count) or safe_filename(img_url, "norwaylive")
						try:
							(KAMERAKARTET_IMAGES_DIR / out_name).write_bytes(img_resp.content)
							downloaded += 1
						except Exception as io_err:
							errors.append(f"{img_url}: write error: {io_err}")
				except requests.exceptions.SSLError:
					# Return early for SSL issue to avoid spamming same error per variant
					return url, downloaded, ["ssl error"] if downloaded == 0 else errors
				except Exception as e:
					errors.append(f"{img_url}: {e}")
		if downloaded == 0:
			errors.append("NorwayLive no snapshots")

	# --- 2. Meta/OpenGraph fallbacks ---
	meta_re = re.compile(
		r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']',
		re.I,
	)
	for m in meta_re.finditer(html):
		img_url = urljoin(url, m.group(1))
		try:
			img_resp = session.get(img_url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
			if img_resp.status_code == 200 and len(img_resp.content) > 500:
				saved_count += 1
				out_name = coord_base_name(saved_count) or safe_filename(img_url, "meta")
				try:
					(KAMERAKARTET_IMAGES_DIR / out_name).write_bytes(img_resp.content)
					downloaded += 1
				except Exception as io_err:
					errors.append(f"{img_url}: write error: {io_err}")
		except Exception as e:
			errors.append(f"{img_url}: {e}")

	# --- 3. JSON-embedded URLs ---
	# Use double quotes for outer Python string and single quotes inside the regex character class to avoid premature termination
	json_like = re.findall(r"\"(https?://[^\"']+\.(?:jpg|jpeg|png|webp))\"", html, re.I)
	for img_url in set(json_like):
		try:
			img_resp = session.get(img_url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
			if img_resp.status_code == 200 and len(img_resp.content) > 500:
				saved_count += 1
				out_name = coord_base_name(saved_count) or safe_filename(img_url, "json")
				try:
					(KAMERAKARTET_IMAGES_DIR / out_name).write_bytes(img_resp.content)
					downloaded += 1
				except Exception as io_err:
					errors.append(f"{img_url}: write error: {io_err}")
		except Exception as e:
			errors.append(f"{img_url}: {e}")

	# --- 4. Plain <img> tags ---
	candidates = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html, re.I)
	for img_url in set(candidates):
		if img_url.startswith("//"):
			img_url = "https:" + img_url
		elif img_url.startswith("/"):
			img_url = urljoin(url, img_url)
		try:
			img_resp = session.get(img_url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
			if img_resp.status_code == 200 and len(img_resp.content) > 500:
				saved_count += 1
				out_name = coord_base_name(saved_count) or safe_filename(img_url, "img")
				try:
					(KAMERAKARTET_IMAGES_DIR / out_name).write_bytes(img_resp.content)
					downloaded += 1
				except Exception as io_err:
					errors.append(f"{img_url}: write error: {io_err}")
		except Exception as e:
			errors.append(f"{img_url}: {e}")

	if downloaded == 0:
		errors.append("no usable image")

	# Deduplicate errors while preserving order
	seen = set()
	deduped = []
	for e in errors:
		if e not in seen:
			seen.add(e)
			deduped.append(e)

	return url, downloaded, deduped



def kamerakartet_images(links: List[str]) -> None:
	session = _build_session()
	coord_map = build_coord_map()
	total_downloaded, fails = 0, []

	# Skip manual broken links
	active_links = [u for u in links if not is_broken(u)]
	skipped = len(links) - len(active_links)
	if skipped:
		print(f"Skipping {skipped} manual broken links.")

	with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
		futures = {pool.submit(fetch_and_save, session, u, coord_map): u for u in active_links}
		for fut in concurrent.futures.as_completed(futures):
			u = futures[fut]
			try:
				url, num, errs = fut.result()
				if num > 0:
					total_downloaded += num
					print(f"[OK] {u} -> {num} images")
				else:
					print(f"[FAIL] {u} -> {errs}")
					fails.append((u, errs))
			except Exception as e:
				print(f"[EXC] {u} -> {e}")
				fails.append((u, [str(e)]))

	print("\n=== Kamerakartet Download Summary ===")
	print(f"Links processed: {len(links)}")
	print(f"Total images downloaded: {total_downloaded}")
	print(f"Failed pages: {len(fails)}")
	if fails:
		for u, errs in fails[:20]:
			print(f"  {u} -> {errs}")


def collect_kamerakartet_links(csv_path: pathlib.Path = UNIQUE_COORDS_CSV) -> List[str]:
	"""Collect kamerakartet links from the CSV (re-using previous extraction logic)."""
	if not csv_path.exists():
		print(f"CSV not found: {csv_path}")
		return []
	pattern = re.compile(r'href=["\'](https?://[^"\']+)["\']', re.IGNORECASE)
	links: List[str] = []
	with csv_path.open("r", encoding="utf-8", newline="") as f:
		reader = csv.DictReader(f)
		field_map = {name.strip(): name for name in reader.fieldnames or []}
		desc_key = None
		for k in field_map:
			if k.lower() == "description":
				desc_key = field_map[k]
				break
		if desc_key is None:
			print("No 'description' column found.")
			return []
		for row in reader:
			desc = (row.get(desc_key) or "").strip()
			if not desc:
				continue
			for match in pattern.findall(desc):
				if KAMERAKARTET_SUBSTR in match and match not in links and not is_broken(match):
					links.append(match)
	return links


def build_coord_map(csv_path: pathlib.Path = UNIQUE_COORDS_CSV) -> Dict[str, Tuple[str, str]]:
	"""Build mapping from kamerakartet link URL to (latitude, longitude) strings.

	Looks for 'latitude', 'longitude', and 'description' columns (case-insensitive).
	Each href within a description row inherits the row's coordinates.
	Stores both with and without trailing slash for robust lookup.
	"""
	mapping: Dict[str, Tuple[str, str]] = {}
	if not csv_path.exists():
		return mapping
	href_re = re.compile(r'href=["\'](https?://[^"\']+)["\']', re.I)
	with csv_path.open("r", encoding="utf-8", newline="") as f:
		reader = csv.DictReader(f)
		if not reader.fieldnames:
			return mapping
		headers = {h.lower(): h for h in reader.fieldnames}
		lat_key = headers.get("latitude")
		lon_key = headers.get("longitude")
		desc_key = headers.get("description")
		if not (lat_key and lon_key and desc_key):
			return mapping
		for row in reader:
			lat_raw = (row.get(lat_key) or "").strip()
			lon_raw = (row.get(lon_key) or "").strip()
			desc = (row.get(desc_key) or "").strip()
			if not (lat_raw and lon_raw and desc):
				continue
			if not re.match(r'^-?\d+(?:\.\d+)?$', lat_raw) or not re.match(r'^-?\d+(?:\.\d+)?$', lon_raw):
				continue
			for m in href_re.findall(desc):
				if KAMERAKARTET_SUBSTR in m:
					mapping[m] = (lat_raw, lon_raw)
					if m.endswith('/'):
						mapping[m.rstrip('/')] = (lat_raw, lon_raw)
					else:
						mapping[m + '/'] = (lat_raw, lon_raw)
	return mapping


# --- JPG direct link -> coordinate mapping (mirrors clean_links classification) ---
def build_jpg_coord_map(csv_path: pathlib.Path = UNIQUE_COORDS_CSV) -> Dict[str, Tuple[str, str]]:
	"""Return mapping from a direct jpg-like link (as appears in description href) to (lat, lon).

	A *jpg-like* href is one that contains '.jpg' / '.jpeg' or '/jpg/' (case-insensitive) and is
	not a Vegvesen or kamerakartet page link. This replicates the logic used when classifying
	links inside `clean_links()`, so `jpg_images()` can reconstruct coordinates independently
	without altering previous extraction code.
	"""
	global _JPG_COORD_CACHE, _JPG_COORD_CSV_MTIME
	if not csv_path.exists():
		return {}
	mtime = csv_path.stat().st_mtime
	if _JPG_COORD_CACHE and _JPG_COORD_CSV_MTIME == mtime:
		return _JPG_COORD_CACHE
	mapping: Dict[str, Tuple[str, str]] = {}
	href_re = re.compile(r'href=["\'](https?://[^"\']+)["\']', re.I)
	vegvesen_sub = "https://www.vegvesen.no/trafikk/vaerveikamera/"
	kamerakartet_sub = KAMERAKARTET_SUBSTR.lower()
	with csv_path.open("r", encoding="utf-8", newline="") as f:
		reader = csv.DictReader(f)
		if not reader.fieldnames:
			return mapping
		headers = {h.lower(): h for h in reader.fieldnames}
		lat_key = headers.get("latitude")
		lon_key = headers.get("longitude")
		desc_key = headers.get("description")
		if not (lat_key and lon_key and desc_key):
			return mapping
		for row in reader:
			lat_raw = (row.get(lat_key) or '').strip()
			lon_raw = (row.get(lon_key) or '').strip()
			desc = (row.get(desc_key) or '').strip()
			if not (lat_raw and lon_raw and desc):
				continue
			if not re.match(r'^-?\d+(?:\.\d+)?$', lat_raw) or not re.match(r'^-?\d+(?:\.\d+)?$', lon_raw):
				continue
			for href in href_re.findall(desc):
				low = href.lower()
				if low.startswith(vegvesen_sub) or (KAMERAKARTET_SUBSTR in href):
					continue
				if ('.jpg' in low or '.jpeg' in low or '/jpg/' in low) and not is_broken(href):
					if href not in mapping:
						mapping[href] = (lat_raw, lon_raw)
					# If http variant, also store https mirror to avoid lookup miss after normalization
					if href.startswith('http://'):
						https_variant = 'https://' + href[len('http://'):]
						if https_variant not in mapping:
							mapping[https_variant] = (lat_raw, lon_raw)
	_JPG_COORD_CACHE = mapping
	_JPG_COORD_CSV_MTIME = mtime
	return _JPG_COORD_CACHE


# --- County (fylke) lookup utilities ---
_FYLKER: Optional[List[Dict[str, object]]] = None  # cached geo features
_FYLKER_BBOXES: Optional[List[Tuple[str, List[List[List[Tuple[float, float]]]], Tuple[float, float, float, float]]]] = None
_COUNTY_CACHE: Dict[Tuple[str, str], Optional[str]] = {}

def _load_fylker_geojson(path: pathlib.Path = pathlib.Path(__file__).parent.parent / 'Data' / 'fylker.geojson') -> None:
	"""Load county polygons from geojson into memory.

	Stores a list of dicts: {'name': <county_name>, 'polys': [ [ [ (lon, lat), ... ] ] ] }
	Where 'polys' is a list of polygons; each polygon is list of rings; ring is list of (lon,lat).
	"""
	global _FYLKER, _FYLKER_BBOXES
	if _FYLKER is not None and _FYLKER_BBOXES is not None:
		return
	_FYLKER = []
	_FYLKER_BBOXES = []
	if not path.exists():
		return
	try:
		data = json.loads(path.read_text(encoding='utf-8'))
	except Exception:
		return
	features = data.get('features') if isinstance(data, dict) else None
	if not isinstance(features, list):
		return
	for feat in features:
		if not isinstance(feat, dict):
			continue
		props = feat.get('properties', {}) or {}
		geom = feat.get('geometry', {}) or {}
		gtype = geom.get('type')
		coords = geom.get('coordinates')
		name = None
		# Flexible property name detection
		for key in props.keys():
			kl = key.lower()
			if kl in {'navn', 'name', 'fylkesnavn', 'fylkenavn'}:
				val = props.get(key)
				if isinstance(val, str) and val.strip():
					name = val.strip()
					break
		if not name:
			# fallback: first string property
			for key, val in props.items():
				if isinstance(val, str) and val.strip():
					name = val.strip()
					break
		if not name:
			name = 'Unknown'
		polys: List[List[List[Tuple[float, float]]]] = []  # list of polygons -> rings -> points
		try:
			if gtype == 'Polygon':
				polys.append([[ (float(x), float(y)) for x, y in ring ] for ring in coords])  # type: ignore[arg-type]
			elif gtype == 'MultiPolygon':
				for poly in coords:  # type: ignore[assignment]
					polys.append([[ (float(x), float(y)) for x, y in ring ] for ring in poly])
		except Exception:
			continue
		if polys:
			_FYLKER.append({'name': name, 'polys': polys})
			# Compute bbox for feature from outer rings
			min_lon = min_lat = float('inf')
			max_lon = max_lat = float('-inf')
			for poly in polys:
				if not poly or not poly[0]:
					continue
				for x, y in poly[0]:
					if x < min_lon: min_lon = x
					if x > max_lon: max_lon = x
					if y < min_lat: min_lat = y
					if y > max_lat: max_lat = y
			_FYLKER_BBOXES.append((name, polys, (min_lon, min_lat, max_lon, max_lat)))

def _point_in_ring(lon: float, lat: float, ring: List[Tuple[float, float]]) -> bool:
	"""Ray casting point-in-ring (lon,lat)."""
	inside = False
	n = len(ring)
	if n < 3:
		return False
	for i in range(n):
		x1, y1 = ring[i]
		x2, y2 = ring[(i + 1) % n]
		# Check if edge crosses horizontal ray at lat
		if ((y1 > lat) != (y2 > lat)):
			# Compute intersection lon of the segment with the ray
			x_int = (x2 - x1) * (lat - y1) / (y2 - y1 + 1e-12) + x1
			if x_int > lon:
				inside = not inside
	return inside

def _point_in_polygon(lon: float, lat: float, poly: List[List[Tuple[float, float]]]) -> bool:
	"""Return True if point inside polygon (outer ring + holes)."""
	if not poly:
		return False
	outer = poly[0]
	if not _point_in_ring(lon, lat, outer):
		return False
	# If inside any hole -> outside polygon
	for hole in poly[1:]:
		if _point_in_ring(lon, lat, hole):
			return False
	return True

def county_for(lat: float, lon: float) -> Optional[str]:
	"""Return county name for given WGS84 coordinates (lat, lon) using cache + bbox pruning."""
	key = (f"{lat}", f"{lon}")
	if key in _COUNTY_CACHE:
		return _COUNTY_CACHE[key]
	_load_fylker_geojson()
	if not _FYLKER_BBOXES:
		_COUNTY_CACHE[key] = None
		return None
	for name, polys, (min_lon, min_lat, max_lon, max_lat) in _FYLKER_BBOXES:
		if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
			continue
		for poly in polys:
			if _point_in_polygon(lon, lat, poly):
				_COUNTY_CACHE[key] = name
				return name
	_COUNTY_CACHE[key] = None
	return None


def clean_links(csv_path: pathlib.Path = UNIQUE_COORDS_CSV) -> List[str]:
	"""Extract links from the 'description' column and filter out Vegvesen camera links.

	Steps:
	1. Parse CSV and extract all href URLs in description field.
	2. De-duplicate while preserving order.
	3. Remove any URL containing either Vegvesen or Kamerakartet substrings:
	    - https://www.vegvesen.no/trafikk/vaerveikamera/
	    - https://multi.kamerakartet.no/
	4. Print counts: total extracted, vegvesen filtered, kamerakartet filtered, remaining, and list remaining.
	5. Return remaining list (non-vegvesen, non-kamerakartet).
	"""
	if not csv_path.exists():
		print(f"CSV not found: {csv_path}")
		return []

	link_list: List[str] = []
	pattern = re.compile(r'href=["\'](https?://[^"\']+)["\']', re.IGNORECASE)

	with csv_path.open("r", encoding="utf-8", newline="") as f:
		reader = csv.DictReader(f)
		# normalize field names in case of BOM or spaces
		field_map = {name.strip(): name for name in reader.fieldnames or []}
		desc_key = None
		for k in field_map:
			if k.lower() == "description":
				desc_key = field_map[k]
				break
		if desc_key is None:
			print("No 'description' column found.")
			return []

		for row in reader:
			desc = (row.get(desc_key) or "").strip()
			if not desc:
				continue
			for match in pattern.findall(desc):
				if match not in link_list:
					link_list.append(match)

	vegvesen_substr = "https://www.vegvesen.no/trafikk/vaerveikamera/"
	kamerakartet_substr = "https://multi.kamerakartet.no/"
	# Remove this: https://avinor.no/webcam/image.jpg?airport=svg
	total_extracted = len(link_list)
	vegvesen_links: List[str] = []
	kamerakartet_links: List[str] = []
	jpg_links: List[str] = []
	remaining: List[str] = []

	for url in link_list:
		if is_broken(url):
			continue
		low = url.lower()
		if vegvesen_substr in low:
			vegvesen_links.append(url)
		elif kamerakartet_substr in low:
			kamerakartet_links.append(url)
		# Treat as JPG link if it contains a direct .jpg/.jpeg file reference OR a '/jpg/' path segment (e.g., axis-cgi/jpg/image.cgi)
		elif ('.jpg' in low or '.jpeg' in low or '/jpg/' in low):
			jpg_links.append(url)
		else:
			remaining.append(url)

	vegvesen_count = len(vegvesen_links)
	kamerakartet_count = len(kamerakartet_links)
	jpg_count = len(jpg_links)

	# Persist jpg_links for later jpg_images() invocation
	global _LAST_JPG_LINKS
	_LAST_JPG_LINKS = list(jpg_links)


# 216 + 8 = 224
	print(f"Remaining links: {len(remaining)}")
	if remaining:
		print("Remaining link list:")
		for url in remaining:
			print(url)
	print(f"Total unique links extracted: {total_extracted}")
	print(f"Vegvesen links (filtered out): {vegvesen_count}")
	print(f"Kamerakartet links (filtered out): {kamerakartet_count}")
	print(f"JPG links (filtered out): {jpg_count}")
	print(f"Remaining links: {len(remaining)}")
	return remaining


def jpg_images(links: Optional[List[str]] = None, *, include_county: bool = False) -> None:
	"""Download JPG-like image URLs with logic mirroring vegvesen/kamerakartet initial fetch.

	Features:
	- Coordinate-based naming: {lat}_{lon} - HHMM.jpg when coords known
	- Fallback hashed naming when coords missing (was previously skipped)
	- Uniqueness within same minute via _2, _3 suffix
	- Optional county subfolders if include_county=True (uses cached polygons)
	- Retains special-case handling for infotec (http→https) and sonhavn.rj45.no cert

	Args:
		links: Optional explicit list of jpg-like links
		include_county: Place images into county subfolders (default False)
	"""
	global _LAST_JPG_LINKS
	if links is None:
		if not _LAST_JPG_LINKS:
			clean_links()
		links = _LAST_JPG_LINKS
	if not links:
		print("No jpg-like links to process.")
		return

	coord_map = build_jpg_coord_map()
	active: List[str] = []
	broken = 0
	for u in links:
		if is_broken(u):
			broken += 1
			continue
		active.append(u)
	if broken:
		print(f"Skipping {broken} manual broken jpg links.")
	if not active:
		print("No usable jpg-like links after filtering.")
		return

	if include_county:
		_load_fylker_geojson()

	JPG_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
	minute_stamp = time.strftime('%H%M', time.localtime())
	# Preload existing names for the minute to reduce FS hits
	existing_current = {p.name for p in JPG_IMAGES_DIR.rglob(f"* - {minute_stamp}*.jpg")}

	def resolve_coords(url: str) -> Optional[Tuple[str, str]]:
		if url in coord_map:
			return coord_map[url]
		if url.startswith('http://webcam.infotec.no/'):
			https_u = 'https://' + url[len('http://'):]
			return coord_map.get(url) or coord_map.get(https_u)
		return None

	def build_filename(url: str) -> str:
		coords = resolve_coords(url)
		if coords:
			lat, lon = coords
			base = f"{lat}_{lon} - {minute_stamp}"
		else:
			sha = hashlib.sha1(url.encode('utf-8')).hexdigest()[:10]
			base = f"jpg_{sha} - {minute_stamp}"
		candidate = base + '.jpg'
		idx = 2
		while candidate in existing_current:
			candidate = f"{base}_{idx}.jpg"
			idx += 1
		existing_current.add(candidate)
		return candidate

	session = _build_session()

	def fetch(url: str) -> Tuple[str, bool, str | None]:
		req_url = url
		if req_url.startswith('http://webcam.infotec.no/'):
			req_url = 'https://' + req_url[len('http://'):]
			if 'Accept' not in session.headers:
				session.headers['Accept'] = 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8'
		try:
			if 'sonhavn.rj45.no:9997' in req_url:
				if 'Accept' not in session.headers:
					session.headers['Accept'] = 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8'
				urllib3.disable_warnings(category=InsecureRequestWarning)
				resp = session.get(req_url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT), stream=True, verify=False)
			else:
				resp = session.get(req_url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT), stream=True)
		except Exception as e:
			return url, False, f"request error: {e}"
		if resp.status_code != 200:
			return url, False, f"HTTP {resp.status_code}"
		ct = resp.headers.get('Content-Type', '').lower()
		buf = bytearray()
		max_bytes = 512 * 1024
		try:
			for chunk in resp.iter_content(chunk_size=8192):
				if not chunk:
					break
				buf.extend(chunk)
				if len(buf) >= max_bytes:
					break
			if not ct.startswith('image/'):
				data_head = bytes(buf[:16]).lower()
				if not (data_head.startswith(b'\xff\xd8') or b'jfif' in data_head or b'exif' in data_head):
					if len(buf) < 1024:
						return url, False, f"non-image content-type ({ct or 'none'})"
			fname = build_filename(url)
			if include_county:
				coords = resolve_coords(url)
				if coords:
					lat, lon = coords
					cname = county_for(float(lat), float(lon)) or 'Unknown'
					target_dir = JPG_IMAGES_DIR / cname.replace(' ', '_')
				else:
					target_dir = JPG_IMAGES_DIR / 'Unknown'
				target_dir.mkdir(parents=True, exist_ok=True)
				(target_dir / fname).write_bytes(buf)
			else:
				(JPG_IMAGES_DIR / fname).write_bytes(buf)
			return url, True, None
		except Exception as e:
			return url, False, f"stream error: {e}"

	start = time.time()
	print(f"Downloading {len(active)} jpg-like links (workers={MAX_WORKERS}) with coordinate/fallback naming ...")
	success = 0
	fails: List[Tuple[str, str]] = []
	with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
		fut_map = {pool.submit(fetch, u): u for u in active}
		for i, fut in enumerate(concurrent.futures.as_completed(fut_map), 1):
			u = fut_map[fut]
			try:
				_, ok, err = fut.result()
			except Exception as e:
				ok = False
				err = str(e)
			if ok:
				success += 1
			else:
				fails.append((u, err or 'unknown error'))
			if i % 25 == 0 or i == len(active):
				print(f"\tProgress: {i}/{len(active)} ({(i/len(active))*100:4.1f}%) - ok={success}")
	if success + len(fails) == len(active) and (len(active) % 25) != 0:
		print(f"\tProgress: {len(active)}/{len(active)} (100.0%) - ok={success}")
	dur = time.time() - start
	with_coords = sum(1 for u in active if resolve_coords(u))
	print("\n=== JPG Images Download Summary ===")
	print(f"Links attempted: {len(active)} (with coordinates: {with_coords}, without: {len(active)-with_coords})")
	print(f"Successful downloads: {success}")
	print(f"Failures: {len(fails)}")
	print(f"Elapsed: {dur:.1f}s")
	if fails:
		print("Sample failures (up to 20):")
		for u, e in fails[:20]:
			print(f"  {u} -> {e}")


if __name__ == "__main__":
	# Example usage: collect links then download.
	# vegvesen_images() # This works good now.
	# clean_links()
	# links = collect_kamerakartet_links()
	# print(f"Collected {len(links)} kamerakartet links.")
	# if links:
	# 	kamerakartet_images(links)
	jpg_images()

"""
TODO:
Total unique links extracted: 1162
Vegvesen links (filtered out): 379
Kamerakartet links (filtered out): 139
Remaining links: 644


Total unique links extracted: 1162
Vegvesen links (filtered out): 379
Kamerakartet links (filtered out): 139
JPG links (filtered out): 215
Remaining links: 429


"""