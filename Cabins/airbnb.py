import datetime
import pyairbnb
import json
import time
import os
from datetime import date, timedelta
from collections import defaultdict
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed

def _daterange(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)
        
def _extract_candidates(results):
    if isinstance(results, dict):
        candidates = results.get("results") or results.get("data") or results.get("items") or []
        if isinstance(candidates, dict):
            candidates = candidates.get("results", [])
    elif isinstance(results, list):
        candidates = results
    else:
        candidates = []
    return candidates

def build_availability_from_search(
    tiles,
    start_date,
    end_date,
    stay_lengths=(1, 2, 3),
    currency="NOK",
    language="no",
    sleep_seconds=0.0,
    max_workers=6,
    max_retries=3,
    base_delay_seconds=0.25,
    min_request_interval_seconds=0.35,
    rate_limit_backoff_cap_seconds=120.0,
    zoom_value=2,
    price_min=0,
    price_max=0,
    place_type=None,
    amenities=None,
    free_cancellation=None,
    proxy_url="",
    availability_path="availability_from_search.json",
    
        # Define search parameters (common for all tiles)
    # currency = "NOK"  # Currency for the search
    # check_in = "2026-10-01"  # Check-in date
    # check_out = "2026-10-04"  # Check-out date
    # zoom_value = 2  # Zoom level for the map
    # price_min = 0
    # price_max = 0
    # place_type = "Entire home/apt"  # or empty
    # amenities = [51]  # Example: Filter for listings with WiFi and Pool or leave empty 51 = innsjekk uten vert
    # free_cancellation = False  # Filter for listings with free/flexible cancellation
    # language = "no"
    # proxy_url = "",
    # availability_path="availability_from_search.json",
):
    def _safe_load_availability(path: str) -> dict:
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                return loaded
            # Sometimes a prior run may have written [] or another shape.
            print(
                f"WARNING: {path} is not a JSON object (got {type(loaded).__name__}); "
                "starting from empty in-memory state but will not overwrite with empty output."
            )
            return {}
        except Exception as e:
            print(f"WARNING: Failed to load {path}: {e}. Starting empty.")
            return {}

    def _atomic_write_json(path: str, data: dict):
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)

    existing_availability = _safe_load_availability(availability_path)
    availability = defaultdict(dict, existing_availability)

    print("Building availability from search (robust + fast mode)…")

    total_days = (end_date - start_date).days + 1

    # Shared rate limiter across all worker threads in this function call.
    # This prevents bursty parallel requests which often triggers 429.
    import threading

    rate_lock = threading.Lock()
    next_allowed_time = 0.0
    adaptive_backoff_seconds = 0.0

    def _is_rate_limited_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return (
            "429" in msg
            or "too many request" in msg
            or "too many requests" in msg
            or "rate limit" in msg
            or "ratelimit" in msg
        )

    def _is_retryable_http_error(exc: Exception) -> bool:
        # pyairbnb sometimes throws generic Exception tuples containing status code + HTML.
        msg = str(exc).lower()
        return (
            _is_rate_limited_error(exc)
            or " 405" in msg
            or "405 not allowed" in msg
            or "not allowed" in msg
            or " 502" in msg
            or "bad gateway" in msg
            or " 503" in msg
            or "service unavailable" in msg
            or " 504" in msg
            or "gateway timeout" in msg
            or "timed out" in msg
            or "timeout" in msg
            or "connection" in msg
            or "reset" in msg
        )

    def _throttle_before_request():
        nonlocal next_allowed_time, adaptive_backoff_seconds
        while True:
            with rate_lock:
                now = time.time()
                earliest = max(next_allowed_time, now)
                wait = earliest - now
                if wait <= 0:
                    # Reserve the next slot.
                    next_allowed_time = now + max(0.0, float(min_request_interval_seconds))
                    # Apply any adaptive backoff (set when 429 happens).
                    extra = adaptive_backoff_seconds
                    break
            if wait > 0:
                time.sleep(min(wait, 1.0))

        if extra > 0:
            time.sleep(extra)

    def _increase_backoff():
        nonlocal adaptive_backoff_seconds
        with rate_lock:
            if adaptive_backoff_seconds <= 0:
                adaptive_backoff_seconds = max(0.5, base_delay_seconds)
            else:
                adaptive_backoff_seconds = min(adaptive_backoff_seconds * 2.0, float(rate_limit_backoff_cap_seconds))

    def _decrease_backoff():
        nonlocal adaptive_backoff_seconds
        # Gradually relax backoff when requests succeed.
        with rate_lock:
            adaptive_backoff_seconds = max(0.0, adaptive_backoff_seconds - 0.1)

    def _build_search_kwargs():
        kwargs = {
            "currency": currency,
            "language": language,
            "price_min": price_min,
            "price_max": price_max,
            "zoom_value": zoom_value,
        }
        # These are known-good in your test() function, but keep optional.
        if place_type is not None:
            kwargs["place_type"] = place_type
        if amenities is not None:
            kwargs["amenities"] = amenities
        if free_cancellation is not None:
            kwargs["free_cancellation"] = free_cancellation
        if proxy_url is not None:
            kwargs["proxy_url"] = proxy_url
        return kwargs

    search_kwargs = _build_search_kwargs()

    def _extract_room_id(item):
        payload = (
            item.get("listing")
            if isinstance(item, dict) and isinstance(item.get("listing"), dict)
            else item
        )
        if not isinstance(payload, dict):
            return None
        rid = (
            payload.get("room_id")
            or payload.get("roomId")
            or payload.get("id")
            or payload.get("listingId")
            or payload.get("listing_id")
        )
        return str(rid) if rid is not None else None

    def _search_ids_for_stay(day: date, nights: int, tile_bbox: dict):
        """Run one search_all call (with retries) and return a set of listing IDs found."""

        last_error = None
        for attempt in range(1, max_retries + 1):
            try:
                _throttle_before_request()
                results = pyairbnb.search_all(
                    check_in=day.isoformat(),
                    check_out=(day + timedelta(days=nights)).isoformat(),
                    ne_lat=tile_bbox["ne_lat"],
                    ne_long=tile_bbox["ne_long"],
                    sw_lat=tile_bbox["sw_lat"],
                    sw_long=tile_bbox["sw_long"],
                    **search_kwargs,
                )

                ids = set()
                for item in _extract_candidates(results):
                    rid = _extract_room_id(item)
                    if rid:
                        ids.add(rid)
                _decrease_backoff()
                return ids
            except Exception as e:
                last_error = e
                if not _is_retryable_http_error(e):
                    # Non-retryable errors should not loop; let caller log it.
                    return set()

                if _is_rate_limited_error(e) or "405" in str(e):
                    _increase_backoff()

                if attempt < max_retries:
                    # Wait longer on retryable HTTP errors; do not spam retries.
                    delay = min(float(rate_limit_backoff_cap_seconds), max(1.0, base_delay_seconds * (attempt + 1)))
                    delay += (hash(f"retry-{day.isoformat()}-{nights}-{attempt}") % 350) / 1000.0
                    time.sleep(delay)

        # Give up for this (day, stay) without crashing the whole run.
        if last_error is not None:
            print(f"    WARNING: giving up search for {day.isoformat()} nights={nights}: {last_error}")
        return set()

    debug_discovery_printed = False

    total_changes = 0

    # ---------- PREFLIGHT
    # If Airbnb starts returning 405 (nginx) consistently, it usually means the endpoint
    # is blocked/challenged for your IP or the library is being rejected.
    # Fail fast without overwriting existing output.
    if tiles:
        probe_tile = tiles[0]
        preflight_error = None
        for attempt in range(1, max_retries + 1):
            try:
                _throttle_before_request()
                _ = pyairbnb.search_all(
                    check_in=start_date.isoformat(),
                    check_out=(start_date + timedelta(days=max(stay_lengths))).isoformat(),
                    ne_lat=probe_tile["ne_lat"],
                    ne_long=probe_tile["ne_long"],
                    sw_lat=probe_tile["sw_lat"],
                    sw_long=probe_tile["sw_long"],
                    **search_kwargs,
                )
                preflight_error = None
                _decrease_backoff()
                break
            except Exception as e:
                preflight_error = e
                if _is_rate_limited_error(e) or "405" in str(e):
                    _increase_backoff()
                if attempt < max_retries and _is_retryable_http_error(e):
                    time.sleep(min(float(rate_limit_backoff_cap_seconds), max(2.0, base_delay_seconds * (attempt + 2))))
                    continue
                break

        if preflight_error is not None and "405" in str(preflight_error):
            print(
                "ERROR: Airbnb is responding with HTTP 405 (nginx) for search requests. "
                "This is usually a temporary block/challenge or a pyairbnb endpoint issue.\n"
                "- Try waiting 10-30 minutes and retry\n"
                "- Try setting proxy_url to a working proxy\n"
                "- Try updating/downgrading pyairbnb\n"
                "No output file will be overwritten."
            )
            return

    for tile_idx, tile in enumerate(tiles, 1):
        print(f"Tile {tile_idx}/{len(tiles)}")

        tile_changes = 0

        # ---------- DISCOVERY
        # Important: Airbnb search is date/availability filtered.
        # Using a hard-coded date can yield 0 listings even when the tile is valid.
        # Discover using the same period we will probe.
        # Discovery can fail (429/405/etc). Don't crash the whole run; probing can still learn IDs.
        discovery_results = []
        for attempt in range(1, max_retries + 1):
            try:
                _throttle_before_request()
                discovery_results = pyairbnb.search_all(
                    check_in=start_date.isoformat(),
                    check_out=(start_date + timedelta(days=max(stay_lengths))).isoformat(),
                    ne_lat=tile["ne_lat"],
                    ne_long=tile["ne_long"],
                    sw_lat=tile["sw_lat"],
                    sw_long=tile["sw_long"],
                    **search_kwargs,
                )
                _decrease_backoff()
                break
            except Exception as e:
                if _is_rate_limited_error(e) or "405" in str(e):
                    _increase_backoff()
                if attempt < max_retries and _is_retryable_http_error(e):
                    delay = min(float(rate_limit_backoff_cap_seconds), max(1.0, base_delay_seconds * (attempt + 1)))
                    delay += (hash(f"discovery-retry-{tile_idx}-{attempt}") % 350) / 1000.0
                    time.sleep(delay)
                    continue
                print(f"  WARNING: discovery failed for tile {tile_idx}: {e}")
                discovery_results = []
                break

        known_ids = set()
        for item in _extract_candidates(discovery_results):
            rid = _extract_room_id(item)
            if rid:
                known_ids.add(rid)

        discovered_count = len(known_ids)
        print(f"  Discovered {discovered_count} listings")

        # One-time debug help if discovery keeps returning 0
        if discovered_count == 0 and not debug_discovery_printed:
            candidates = _extract_candidates(discovery_results)
            if isinstance(discovery_results, dict):
                print(f"  DEBUG discovery_results keys: {list(discovery_results.keys())[:25]}")
            else:
                print(f"  DEBUG discovery_results type: {type(discovery_results).__name__}")
            print(f"  DEBUG extracted candidates: {len(candidates) if isinstance(candidates, list) else type(candidates).__name__}")
            if isinstance(candidates, list) and candidates:
                first = candidates[0]
                if isinstance(first, dict):
                    print(f"  DEBUG first candidate keys: {list(first.keys())[:25]}")
                    listing_val = first.get("listing")
                    print(
                        "  DEBUG first candidate listing type: "
                        f"{type(listing_val).__name__ if listing_val is not None else 'None'}"
                    )
                    if isinstance(listing_val, dict):
                        print(f"  DEBUG first listing keys: {list(listing_val.keys())[:25]}")
            debug_discovery_printed = True

        # ---------- PROBING (parallel per day across stay_lengths)
        # Reuse a thread pool per tile (much cheaper than creating it per day)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            for day_idx, day in enumerate(_daterange(start_date, end_date), start=1):
                if day_idx == 1 or day_idx % 5 == 0:
                    print(f"  Day {day_idx}/{total_days}: {day.isoformat()} (known_ids={len(known_ids)})")

                found_today = set()

                futures = [
                    executor.submit(_search_ids_for_stay, day, nights, tile)
                    for nights in stay_lengths
                ]
                for fut in as_completed(futures):
                    try:
                        found_today |= fut.result()
                    except Exception as e:
                        print(f"    Search failed for {day.isoformat()}: {e}")

                # If discovery returned 0, still learn IDs from the probing searches.
                # This prevents writing an empty availability file when the initial
                # discovery filters out everything (date/availability dependent).
                if found_today:
                    known_ids |= found_today

                # ---------- UPDATE (confidence-based)
                day_key = day.isoformat()
                for rid in known_ids:
                    entry = availability.setdefault(rid, {}).setdefault(
                        day_key, {"state": None, "confidence": 0}
                    )

                    before_state = (entry.get("state"), entry.get("confidence"))

                    if rid in found_today:
                        entry["confidence"] += 1
                        if entry["confidence"] >= 1:
                            entry["state"] = True
                    else:
                        entry["confidence"] -= 1
                        if entry["confidence"] <= -2:
                            entry["state"] = False

                    after_state = (entry.get("state"), entry.get("confidence"))
                    if after_state != before_state:
                        tile_changes += 1
                        total_changes += 1

                if sleep_seconds:
                    time.sleep(sleep_seconds)

        # ---------- SAVE (atomic + never overwrite non-empty with empty)
        availability_out = {rid: dict(days) for rid, days in availability.items()}
        if not availability_out:
            # If we didn't manage to find anything, don't destroy an existing file.
            if os.path.exists(availability_path) and existing_availability:
                print(
                    f"  WARNING: No availability entries produced for tile {tile_idx}; "
                    "keeping existing availability file unchanged."
                )
            else:
                print(
                    f"  WARNING: No availability entries produced for tile {tile_idx}; "
                    "not writing empty output."
                )
        else:
            _atomic_write_json(availability_path, availability_out)
            print(f"  Saved {len(availability_out)} listings (tile changes: {tile_changes}, total changes: {total_changes})")

    print("Availability build complete.")



def search_from_airbnb_url(url: str):
    """
    Try using pyairbnb’s ability to ingest a full Airbnb search URL (if supported).
    Some versions do not accept extra kwargs here, so pass only the URL.
    """
    try:
        return pyairbnb.search_all_from_url(url)
    except Exception as e:
        print("pyairbnb.search_all_from_url failed:", e)
        return None

def search_bbox(check_in: str, check_out: str, sw_lat: float, sw_long: float, ne_lat: float, ne_long: float, **kwargs):
    """
    Use pyairbnb.search_all to find listings in the given bounding box and date range.
    Returns a list or dict depending on library version.
    """
    return pyairbnb.search_all(
        check_in=check_in,
        check_out=check_out,
        sw_lat=sw_lat,
        sw_long=sw_long,
        ne_lat=ne_lat,
        ne_long=ne_long,
        **kwargs,
    )

def extract_coords(item: dict):
    """Extract latitude and longitude from a listing item, handling variant keys."""
    coords = None
    if isinstance(item, dict):
        payload = item.get("listing") if isinstance(item.get("listing"), dict) else item
        coords = payload.get("coordinates") if isinstance(payload.get("coordinates"), dict) else None
        if coords:
            lat = coords.get("latitude")
            # Some payloads use 'longitud' or 'longitude'
            lon = coords.get("longitude", coords.get("longitud"))
            return lat, lon
    return None, None

def in_bbox(lat, lon, sw_lat, sw_lon, ne_lat, ne_lon):
    try:
        return lat is not None and lon is not None and (sw_lat <= float(lat) <= ne_lat) and (sw_lon <= float(lon) <= ne_lon)
    except Exception:
        return False

def get_region_bbox(region: str):
    """Return (sw_lat, sw_lon, ne_lat, ne_lon) for supported regions."""
    region = (region or "").lower()
    if region in ("south", "south_norway", "southern_norway"):
        return 58.08, 4.589385, 63.520434, 12.66
    # Default: mainland Norway
    return 57.8, 4.0, 71.5, 31.5

def filter_cabins(listings, cabin_keywords=None):
    """
    Heuristic filter: keep listings whose name or property_type contains a cabin-like keyword.
    Accepts either a list of listings or a dict with results/data/items.
    """
    # if cabin_keywords is None:
    #     cabin_keywords = [
    #         "cabin", "hut", "hytte", "cottage", "log cabin", "chalet",
    #         "skogshytte", "fjellhytte", "koie", "fritidsbolig", "fritidshus"
    #     ]

    # Normalize candidates from different response shapes
    if isinstance(listings, dict):
        candidates = listings.get("results") or listings.get("data") or listings.get("items") or []
        if isinstance(candidates, dict):
            candidates = candidates.get("results", [])
    elif isinstance(listings, list):
        candidates = listings
    else:
        candidates = []

    filtered = []
    for l in candidates:
        item = l.get("listing") if isinstance(l, dict) else None
        if not item:
            item = l if isinstance(l, dict) else {}

        name = (
            item.get("name")
            or item.get("listingName")
            or item.get("title")
            or item.get("public_title")
            or ""
        ).lower()

        prop = (
            item.get("property_type")
            or item.get("propertyType")
            or item.get("room_type")
            or item.get("roomType")
            or item.get("type")
            or ""
        )
        prop = prop.lower() if isinstance(prop, str) else str(prop).lower()

        # if any(kw in name for kw in cabin_keywords) or any(kw in prop for kw in cabin_keywords):
        filtered.append(l)
    return filtered


def test():
    # Define search parameters (common for all tiles)
    currency = "NOK"  # Currency for the search
    check_in = "2026-10-01"  # Check-in date
    check_out = "2026-10-04"  # Check-out date
    zoom_value = 2  # Zoom level for the map
    price_min = 0
    price_max = 0
    place_type = "Entire home/apt"  # or empty
    amenities = [51]  # Example: Filter for listings with WiFi and Pool or leave empty 51 = innsjekk uten vert
    free_cancellation = False  # Filter for listings with free/flexible cancellation
    language = "no"
    proxy_url = ""

    # Sixteen smaller tiles within the original bbox
    tiles_16 = [
        # tile 1.1 (NW)
        {
            "ne_lat": 63.67723,
            "ne_long": 6.81550975,
            "sw_lat": 62.30161775,
            "sw_long": 4.896198,
        },

        # tile 1.2 (NE)
        {
            "ne_lat": 63.67723,
            "ne_long": 8.7348215,
            "sw_lat": 62.30161775,
            "sw_long": 6.81550975,
        },

        # tile 1.3 (SW)
        {
            "ne_lat": 62.30161775,
            "ne_long": 6.81550975,
            "sw_lat": 60.9260055,
            "sw_long": 4.896198,
        },

        # tile 1.4 (SE)
        {
            "ne_lat": 62.30161775,
            "ne_long": 8.7348215,
            "sw_lat": 60.9260055,
            "sw_long": 6.81550975,
        },
        # tile 2.1 (NW)
        {
            "ne_lat": 63.67723,
            "ne_long": 10.65413325,
            "sw_lat": 62.30161775,
            "sw_long": 8.7348215,
        },

        # tile 2.2 (NE)
        {
            "ne_lat": 63.67723,
            "ne_long": 12.573445,
            "sw_lat": 62.30161775,
            "sw_long": 10.65413325,
        },

        # tile 2.3 (SW)
        {
            "ne_lat": 62.30161775,
            "ne_long": 10.65413325,
            "sw_lat": 60.9260055,
            "sw_long": 8.7348215,
        },

        # tile 2.4 (SE)
        {
            "ne_lat": 62.30161775,
            "ne_long": 12.573445,
            "sw_lat": 60.9260055,
            "sw_long": 10.65413325,
        },

        # tile 3.1 (NW)
        {
            "ne_lat": 60.9260055,
            "ne_long": 6.81550975,
            "sw_lat": 59.55039325,
            "sw_long": 4.896198,
        },

        # tile 3.2 (NE)
        {
            "ne_lat": 60.9260055,
            "ne_long": 8.7348215,
            "sw_lat": 59.55039325,
            "sw_long": 6.81550975,
        },

        # tile 3.3 (SW)
        {
            "ne_lat": 59.55039325,
            "ne_long": 6.81550975,
            "sw_lat": 58.174781,
            "sw_long": 4.896198,
        },

        # tile 3.4 (SE)
        {
            "ne_lat": 59.55039325,
            "ne_long": 8.7348215,
            "sw_lat": 58.174781,
            "sw_long": 6.81550975,
        },

        # tile 4.1 (NW)
        {
            "ne_lat": 60.9260055,
            "ne_long": 10.65413325,
            "sw_lat": 59.55039325,
            "sw_long": 8.7348215,
        },

        # tile 4.2 (NE)
        {
            "ne_lat": 60.9260055,
            "ne_long": 12.573445,
            "sw_lat": 59.55039325,
            "sw_long": 10.65413325,
        },

        # tile 4.3 (SW)
        {
            "ne_lat": 59.55039325,
            "ne_long": 10.65413325,
            "sw_lat": 58.174781,
            "sw_long": 8.7348215,
        },

        # tile 4.4 (SE)
        {
            "ne_lat": 59.55039325,
            "ne_long": 12.573445,
            "sw_lat": 58.174781,
            "sw_long": 10.65413325,
        }

    ]

    def subdivide_tile(tile):
        ne_lat = tile["ne_lat"]
        ne_long = tile["ne_long"]
        sw_lat = tile["sw_lat"]
        sw_long = tile["sw_long"]

        mid_lat = (ne_lat + sw_lat) / 2
        mid_long = (ne_long + sw_long) / 2

        return [
            # NW
            {
                "ne_lat": ne_lat,
                "ne_long": mid_long,
                "sw_lat": mid_lat,
                "sw_long": sw_long,
            },
            # NE
            {
                "ne_lat": ne_lat,
                "ne_long": ne_long,
                "sw_lat": mid_lat,
                "sw_long": mid_long,
            },
            # SW
            {
                "ne_lat": mid_lat,
                "ne_long": mid_long,
                "sw_lat": sw_lat,
                "sw_long": sw_long,
            },
            # SE
            {
                "ne_lat": mid_lat,
                "ne_long": ne_long,
                "sw_lat": sw_lat,
                "sw_long": mid_long,
            },
        ]


    # Local helper to normalize result structure
    def _extract_candidates(results):
        if isinstance(results, dict):
            candidates = (
                results.get("results")
                or results.get("data")
                or results.get("items")
                or []
            )
            if isinstance(candidates, dict):
                candidates = candidates.get("results", [])
        elif isinstance(results, list):
            candidates = results
        else:
            candidates = []
        return candidates
    
    # Use all 16 base tiles, subdivide each, and fetch entries from all sub-tiles
    print("Searching all tiles and their sub-tiles…")
    all_candidates = []
    for base_idx, base_tile in enumerate(tiles_16, start=1):
        print(f"  Processing base tile {base_idx}/{len(tiles_16)}…")
        subtiles = subdivide_tile(base_tile)
        for sub_idx, tile in enumerate(subtiles, start=1):
            search_results = pyairbnb.search_all(
                check_in=check_in,
                check_out=check_out,
                ne_lat=tile["ne_lat"],
                ne_long=tile["ne_long"],
                sw_lat=tile["sw_lat"],
                sw_long=tile["sw_long"],
                zoom_value=zoom_value,
                price_min=price_min,
                price_max=price_max,
                place_type=place_type,
                amenities=amenities,
                free_cancellation=free_cancellation,
                currency=currency,
                language=language,
                proxy_url=proxy_url,
            )

            candidates_for_tile = _extract_candidates(search_results)
            print(
                f"    Sub-tile {sub_idx}/{len(subtiles)} in base tile {base_idx}: "
                f"{len(candidates_for_tile)} candidates (running total {len(all_candidates) + len(candidates_for_tile)})"
            )
            all_candidates.extend(candidates_for_tile)

    candidates = all_candidates
    # first_ten = candidates[:10]

    # Helper to recursively collect body texts from any "primaryLine" blocks
    def _primaryline_bodies(obj):
        bodies = []

        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(k, str) and k.lower() == "primaryline" and isinstance(v, list):
                    for entry in v:
                        if isinstance(entry, dict):
                            body_text = entry.get("body")
                            if body_text:
                                bodies.append(body_text)
                # Recurse into nested structures
                bodies.extend(_primaryline_bodies(v))
        elif isinstance(obj, list):
            for item in obj:
                bodies.extend(_primaryline_bodies(item))

        return bodies

    # Build simplified objects with only the requested fields
    simplified = []
    for item in candidates:
        payload = item.get("listing") if isinstance(item, dict) and isinstance(item.get("listing"), dict) else item
        if not isinstance(payload, dict):
            continue

        room_id = (
            payload.get("room_id")
            or payload.get("roomId")
            or payload.get("id")
            or payload.get("listingId")
            or payload.get("listing_id")
        )

        # Body: prefer bodies nested anywhere in "primaryLine" structures
        body_candidates = _primaryline_bodies(payload)
        if body_candidates:
            body = body_candidates
        else:
            # Fallbacks if primaryLine-style structures are not present
            body = (
                payload.get("body")
                or payload.get("description")
                or payload.get("summary")
            )

        name = (
            payload.get("name")
            or payload.get("listingName")
            or payload.get("public_title")
        )

        title = (
            payload.get("title")
            or payload.get("public_title")
            or payload.get("name")
        )

        images = (
            payload.get("images")
            or payload.get("pictures")
            or payload.get("picture_urls")
            or payload.get("pictureUrl")
            or payload.get("picture_url")
        )

        coords = payload.get("coordinates")
        if not isinstance(coords, dict):
            lat = payload.get("lat") or payload.get("latitude")
            lng = payload.get("lng") or payload.get("longitude")
            if lat is not None and lng is not None:
                coords = {"latitude": lat, "longitude": lng}
            else:
                coords = None

        simplified.append(
            {
                "room_id": room_id,
                "body": body,
                "name": name,
                "title": title,
                "images": images,
                "coordinates": coords,
            }
        )

    # Save all simplified results
    out_name = "search_results_all.json"
    with open(out_name, "w", encoding="utf-8") as f:
        json.dump(simplified, f, ensure_ascii=False)

    print(
        f"Total {len(candidates)} raw places from all tiles, "
        f"saved {len(simplified)} simplified entries with selected fields",
    )


def get_10_listings():
    """Return up to 10 room IDs (as strings) from tile 1.3.

    Uses the same search parameters and bounding box as test(), but only
    extracts the room_id field and returns it as a list of strings.
    """

    # Same search parameters as in test()
    currency = "NOK"
    check_in = "2026-10-01"
    check_out = "2026-10-04"
    zoom_value = 2
    price_min = 0
    price_max = 0
    place_type = "Entire home/apt"
    amenities = [51]
    free_cancellation = False
    language = "no"
    proxy_url = ""

    # Tile 1.3 (SW) from tiles_16
    tile_1_3 = {
        "ne_lat": 62.30161775,
        "ne_long": 6.81550975,
        "sw_lat": 60.9260055,
        "sw_long": 4.896198,
    }

    # Local helper to normalize result structure
    def _extract_candidates(results):
        if isinstance(results, dict):
            candidates = (
                results.get("results")
                or results.get("data")
                or results.get("items")
                or []
            )
            if isinstance(candidates, dict):
                candidates = candidates.get("results", [])
        elif isinstance(results, list):
            candidates = results
        else:
            candidates = []
        return candidates

    search_results = pyairbnb.search_all(
        check_in=check_in,
        check_out=check_out,
        ne_lat=tile_1_3["ne_lat"],
        ne_long=tile_1_3["ne_long"],
        sw_lat=tile_1_3["sw_lat"],
        sw_long=tile_1_3["sw_long"],
        zoom_value=zoom_value,
        price_min=price_min,
        price_max=price_max,
        place_type=place_type,
        amenities=amenities,
        free_cancellation=free_cancellation,
        currency=currency,
        language=language,
        proxy_url=proxy_url,
    )

    candidates = _extract_candidates(search_results)

    room_ids: list[str] = []
    for item in candidates:
        payload = item.get("listing") if isinstance(item, dict) and isinstance(item.get("listing"), dict) else item
        if not isinstance(payload, dict):
            continue

        room_id = (
            payload.get("room_id")
            or payload.get("roomId")
            or payload.get("id")
            or payload.get("listingId")
            or payload.get("listing_id")
        )
        if room_id is not None:
            room_ids.append(str(room_id))

        # if len(room_ids) >= 10:
        #     break

    return room_ids


def get_calendar_for_listing():
    """Benchmark get_calendar over the first 100 IDs in ALL_IDS.

    Imports ALL_IDS from all_ids.py (generated by extract_all_ids()), then
    calls pyairbnb.get_calendar for the first up to 100 IDs and prints the
    elapsed time per ID and in total.
    """

    proxy_url = ""  # Proxy URL (if needed)

    try:
        from all_ids import ALL_IDS
    except ImportError:
        print("Could not import ALL_IDS from all_ids.py. Run extract_all_ids() first.")
        return

    if not ALL_IDS:
        print("ALL_IDS is empty; nothing to test.")
        return

    max_to_test = len(ALL_IDS)
    # houndred_ids = ALL_IDS[:100]
    # # print(f"Testing get_calendar for all {max_to_test} IDs in ALL_IDS…")
    # print(f"Testing get_calendar for all {len(houndred_ids)} IDs in ALL_IDS…")
    
#######################################
    failed_ids = [
  "1007174889689814800",
  "1411642844148667600",
  "574393339422031800",
  "1559456204414379500",
  "1482578146774517800",
  "1272573184647401500",
    ]
#######################################

    # Ensure output directory for per-listing calendar JSON files
    calendar_dir = os.path.join(os.path.dirname(__file__), "calendar")
    os.makedirs(calendar_dir, exist_ok=True)

    start_total = time.time()
    for idx, room_id in enumerate(failed_ids, start=1):
    # for idx, room_id in enumerate(ALL_IDS, start=1):
        t0 = time.time()
        try:
            # Let pyairbnb obtain the API key internally by passing an empty api_key
            calendar_data = pyairbnb.get_calendar(
                api_key="",
                room_id=str(room_id),
                proxy_url=proxy_url,
            )

            # Treat completely empty responses as failures (no useful calendar)
            if (isinstance(calendar_data, (list, dict)) and not calendar_data) or calendar_data is None:
                elapsed = time.time() - t0
                print(
                    f"  [{idx}/{max_to_test}] room_id {room_id}: FAILED (empty calendar) "
                    f"after {elapsed:.2f}s"
                )
                continue

            # Save each calendar response as its own JSON file
            out_path = os.path.join(calendar_dir, f"{room_id}.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(calendar_data, f, ensure_ascii=False)
        except Exception as e:
            elapsed = time.time() - t0
            print(f"  [{idx}/{max_to_test}] room_id {room_id}: FAILED after {elapsed:.2f}s -> {e}")
            continue

        elapsed = time.time() - t0
        print(f"  [{idx}/{max_to_test}] room_id {room_id}: {elapsed:.2f}s (saved to {out_path})")

    total_elapsed = time.time() - start_total
    print(f"Total time for {max_to_test} get_calendar calls: {total_elapsed:.2f} seconds")


def get_details_for_listing():
    # Use same currency/proxy for all detail calls
    currency = "NOK"
    proxy_url = ""

    # Get up to 10 room IDs from the search helper
    room_ids = get_10_listings()
    print(f"Fetching details for {len(room_ids)} listings…") 

    # --- Helpers to pull specific fields out of an arbitrary nested response ---

    def find_first_by_keys(obj, keys):
        """Depth-first search for the first value whose key is in keys."""
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in keys:
                    return v
            for v in obj.values():
                result = find_first_by_keys(v, keys)
                if result is not None:
                    return result
        elif isinstance(obj, list):
            for item in obj:
                result = find_first_by_keys(item, keys)
                if result is not None:
                    return result
        return None

    def find_coordinates(obj):
        """Look for a dict containing latitude/longitude (or lat/lng)."""
        if isinstance(obj, dict):
            has_lat = any(k in ("latitude", "lat") for k in obj.keys())
            has_lng = any(k in ("longitude", "lng") for k in obj.keys())
            if has_lat and has_lng:
                lat = obj.get("latitude", obj.get("lat"))
                lng = obj.get("longitude", obj.get("lng"))
                return {"latitude": lat, "longitude": lng}
            for v in obj.values():
                result = find_coordinates(v)
                if result is not None:
                    return result
        elif isinstance(obj, list):
            for item in obj:
                result = find_coordinates(item)
                if result is not None:
                    return result
        return None

    def find_house_rules_checkin_titles(obj):
        """Return list of titles where icon == SYSTEM_CHECK_IN under house_rules.general."""
        titles = []

        if isinstance(obj, dict):
            if "house_rules" in obj and isinstance(obj["house_rules"], dict):
                house_rules = obj["house_rules"]
                general = house_rules.get("general")
                if isinstance(general, list):
                    for section in general:
                        values = section.get("values") if isinstance(section, dict) else None
                        if isinstance(values, list):
                            for v in values:
                                if (
                                    isinstance(v, dict)
                                    and v.get("icon") == "SYSTEM_CHECK_IN"
                                    and v.get("title")
                                ):
                                    titles.append(v["title"])

            # Recurse into nested structures
            for v in obj.values():
                titles.extend(find_house_rules_checkin_titles(v))

        elif isinstance(obj, list):
            for item in obj:
                titles.extend(find_house_rules_checkin_titles(item))

        return titles

    # --- Extract and accumulate only the requested pieces for each listing ---

    all_simplified = []

    for room_id in room_ids:
        try:
            data = pyairbnb.get_details(
                room_id=room_id,
                currency=currency,
                proxy_url=proxy_url,
                adults=1,
                language="no",
            )

            description = find_first_by_keys(
                data,
                {"description", "summary", "body"},
            )

            title = find_first_by_keys(
                data,
                {"title", "name", "listingName", "public_title"},
            )

            coordinates = find_coordinates(data)

            room_type = find_first_by_keys(
                data,
                {"room_type", "roomType"},
            )

            person_capacity = find_first_by_keys(
                data,
                {"person_capacity", "personCapacity", "maxGuests", "guestCount"},
            )

            images = find_first_by_keys(
                data,
                {"images", "pictures", "picture_urls", "pictureUrl", "picture_url"},
            )

            checkin_titles = find_house_rules_checkin_titles(data)

            simplified = {
                "room_id": str(room_id),
                "description": description,
                "title": title,
                "coordinates": coordinates,
                "room_type": room_type,
                "person_capacity": person_capacity,
                "images": images,
                "house_rules": {
                    "general_check_in_titles": checkin_titles,
                },
            }

            all_simplified.append(simplified)
        except TypeError as e:
            # If we hit a 'NoneType' object is not subscriptable error,
            # stop processing further room_ids but still save what we have.
            if "NoneType" in str(e) and "not subscriptable" in str(e):
                print(
                    f"Stopping details fetch due to TypeError for room_id {room_id}: {e}. "
                    "Writing collected results so far."
                )
                break
            # Re-raise other TypeErrors so they are not silently hidden
            raise


    # Save all simplified details to a JSON file in a single write
    with open("details_data_all.json", "w", encoding="utf-8") as f:
        json.dump(all_simplified, f, ensure_ascii=False, indent=2)


def extract_all_ids():
    """Read search_results_all.json and write all room_ids to Cabins/all_ids.py.

    The output file defines a Python list named ALL_IDS containing all
    room IDs as strings.
    """

    input_path = "search_results_all.json"

    try:
        with open(input_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"File not found: {input_path}. Run test() first to generate it.")
        return
    except json.JSONDecodeError as e:
        print(f"Failed to parse {input_path} as JSON: {e}")
        return

    if not isinstance(data, list):
        print(f"Unexpected format in {input_path}: expected a JSON list at top level.")
        return

    room_ids: list[str] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        room_id = item.get("room_id")
        if room_id is not None:
            room_ids.append(str(room_id))

    output_dir = os.path.dirname(__file__)
    output_path = os.path.join(output_dir, "all_ids.py")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("# Auto-generated by extract_all_ids() in airbnb.py\n")
        f.write("# Contains all room IDs from search_results_all.json as strings.\n\n")
        f.write("ALL_IDS = [\n")
        for rid in room_ids:
            f.write(f"    \"{rid}\",\n")
        f.write("]\n")

    print(f"Wrote {len(room_ids)} room IDs to {output_path}")


def get_failed_details():
    failed_ids = [
        "1007174889689814800",
        "1411642844148667600",
        "574393339422031800",
        "1559456204414379500",
        "1482578146774517800",
        "1272573184647401500",
    ]

    proxy_url = ""
    collected = []
    permanently_failed = []

    # Variations that ACTUALLY matter
    guest_variants = [1, 2, 4]
    language_variants = ["no", "en"]
    currency_variants = ["NOK", "EUR"]

    # A valid future date window (important)
    check_in = "2026-02-10"
    check_out = "2026-02-12"

    for room_id in failed_ids:
        print(f"\nTrying room_id {room_id}")
        success = False

        for adults in guest_variants:
            if success:
                break

            for language in language_variants:
                if success:
                    break

                for currency in currency_variants:
                    try:
                        details = pyairbnb.get_details(
                            room_id=room_id,
                            currency=currency,
                            proxy_url=proxy_url,
                            adults=adults,
                            language=language,
                            check_in=check_in,
                            check_out=check_out,
                        )

                        # pyairbnb sometimes returns {} or None silently
                        if not details or not isinstance(details, dict):
                            raise TypeError("Empty or invalid details payload")

                        collected.append(
                            {
                                "room_id": room_id,
                                "currency": currency,
                                "language": language,
                                "adults": adults,
                                "details": details,
                            }
                        )

                        print(
                            f"  ✔ success (adults={adults}, lang={language}, cur={currency})"
                        )
                        success = True
                        break

                    except TypeError as e:
                        # Known pyairbnb failure mode
                        if "NoneType" in str(e) or "invalid details" in str(e):
                            print(
                                f"  ✖ failed (adults={adults}, lang={language}, cur={currency})"
                            )
                            time.sleep(0.3)
                        else:
                            print(f"  ✖ unexpected TypeError: {e}")
                    except Exception as e:
                        print(f"  ✖ exception: {e}")
                        time.sleep(0.3)

        if not success:
            print(f"  ❌ permanently failed: {room_id}")
            permanently_failed.append(room_id)

    # Ensure output directory exists
    os.makedirs("details", exist_ok=True)

    out_path = os.path.join("details", "failed_details.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(collected, f, ensure_ascii=False, indent=2)

    if permanently_failed:
        fail_path = os.path.join("details", "permanently_failed_ids.json")
        with open(fail_path, "w", encoding="utf-8") as f:
            json.dump(permanently_failed, f, indent=2)

    print(
        f"\nDone. Success: {len(collected)}, "
        f"permanently failed: {len(permanently_failed)}"
    )


def main():
    # test() # got 9392 listings
    # get_calendar_for_listing()

    # build_availability_from_search(
    #     tiles=tiles_test,               # reuse your existing tiles
    #     start_date=date(2026, 10, 1),
    #     end_date=date(2026, 10, 31),
    #     stay_lengths=(1, 2, 3),
    #     availability_path="availability_search.json",
    # )
    
    #### 
    # TEST
    get_failed_details()  
  



    # extract_all_ids() # DOne once, no need to repeat
    
    # start_time = time.time()
    # get_details_for_listing()
    # elapsed = time.time() - start_time
    # print(f"get_details_for_listing took {elapsed:.2f} seconds")
    


    ## dates
    # today = datetime.date.today()
    # tomorrow = today + datetime.timedelta(days=1)
    # check_in = today.isoformat()
    # check_out = tomorrow.isoformat()

    # # Base URL to use (provided)
    # url = "https://www.airbnb.no/norway/stays/cabins"

    # # Choose region for bounding-box fallback/validation
    # # Set via env AIRBNB_REGION to "south" or "norway" (default: norway)
    # region = os.environ.get("AIRBNB_REGION", "norway")
    # sw_lat, sw_long, ne_lat, ne_long = get_region_bbox(region)

    # # Try URL-based search first (no kwargs as some versions don't accept them)
    # results = search_from_airbnb_url(url)

    # # If URL-based search isn't supported, fall back to a bounding-box search
    # if results is None:
    #     print(f"Falling back to bounding-box search ({region})…")
    #     bbox_kwargs = {
    #         "price_min": 0,
    #         "price_max": 0,  # 0 means no maximum
    #         "place_type": "Entire home/apt",
    #         "currency": "NOK",
    #         "language": "no",
    #         "zoom_value": 6,
    #         "proxy_url": "",
    #     }
    #     try:
    #         results = search_bbox(check_in, check_out, sw_lat, sw_long, ne_lat, ne_long, **bbox_kwargs)
    #     except Exception as e:
    #         print("Bounding-box search failed:", e)
    #         return
    # else:
    #     # If URL results exist, verify they are actually within our Norway bounds; if not, fall back
    #     # Normalize candidate list similarly to filter
    #     if isinstance(results, dict):
    #         candidates = results.get("results") or results.get("data") or results.get("items") or []
    #         if isinstance(candidates, dict):
    #             candidates = candidates.get("results", [])
    #     elif isinstance(results, list):
    #         candidates = results
    #     else:
    #         candidates = []

    #     norway_hits = 0
    #     for it in candidates[:50]:  # sample first 50 to decide
    #         lat, lon = extract_coords(it)
    #         if in_bbox(lat, lon, sw_lat, sw_long, ne_lat, ne_long):
    #             norway_hits += 1
    #     if norway_hits == 0 and candidates:
    #         print(f"URL results appear outside {region}; falling back to bounding-box search…")
    #         bbox_kwargs = {
    #             "price_min": 0,
    #             "price_max": 0,
    #             "place_type": "Entire home/apt",
    #             "currency": "NOK",
    #             "language": "no",
    #             "zoom_value": 6,
    #             "proxy_url": "",
    #         }
    #         try:
    #             results = search_bbox(check_in, check_out, sw_lat, sw_long, ne_lat, ne_long, **bbox_kwargs)
    #         except Exception as e:
    #             print("Bounding-box search failed:", e)
    #             return

    # # Filter for cabin-like listings
    # cabins = filter_cabins(results)

    # # Print concise output: count and first full entry
    # total = len(cabins)
    # print(f"Found {total} cabin-like listings")
    # if total:
    #     print("First cabin (full info):")
    #     print(json.dumps(cabins[0], indent=2, ensure_ascii=False))
    # else:
    #     print("No cabins found in the specified area/date range.")

if __name__ == "__main__":
    main()



# Fetching details for 280 listings…
# get_details_for_listing took 1226.18 seconds 20 minutes

# Total time for 9392 get_calendar calls: 8152.14 seconds 2,26 timer