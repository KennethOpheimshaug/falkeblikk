import datetime
import pyairbnb
import json
import time
import os
import html
import importlib.util
import re
import sys
import requests
import subprocess
from functools import lru_cache
from datetime import date, timedelta
from collections import defaultdict
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse
import pyairbnb.api as pyairbnb_api
import pyairbnb.calendarinfo as pyairbnb_calendarinfo
import pyairbnb.host_details as pyairbnb_host_details
import pyairbnb.parse as pyairbnb_parse
import pyairbnb.price as pyairbnb_price
import pyairbnb.reviews as pyairbnb_reviews
import pyairbnb.search as pyairbnb_search
import pyairbnb.standardize as pyairbnb_standardize
import pyairbnb.utils as pyairbnb_utils

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from Utils.utils import prompt_for_date
from Utils.utils import prompt_for_numeric_choice
from Utils import paths

try:
    import msvcrt  # type: ignore
    MSVCRT_AVAILABLE = True
except ImportError:
    msvcrt = None  # type: ignore
    MSVCRT_AVAILABLE = False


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


_AIRBNB_DETAILS_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}


class AirbnbListingNotFoundError(RuntimeError):
    """Raised when an Airbnb room page resolves to a 404 page."""


class AirbnbDetailsParseError(RuntimeError):
    """Raised when Airbnb details HTML no longer matches the parser shape."""


AIRBNB_WINDOW_DAYS = 3
AIRBNB_PICKER_FORMAT = "%d.%m.%Y"
AIRBNB_DEFAULT_SEARCH_ZOOM = 5
AIRBNB_SELECTED_AREA_SEARCH_ZOOM = 5
AIRBNB_CHECK_IN_HOMES_LAYER_NAME = "check_in_homes"
AIRBNB_ALL_ENTRIES_LAYER_NAME = "all_entries"
AIRBNB_UNAVAILABLE_CHECK_IN_HOMES_LAYER_NAME = "check_in_homes_not_available"
AIRBNB_AREA_CHOICES = (
    ("vestland", "Vestland", ("Vestland",)),
    ("rogaland", "Rogaland", ("Rogaland",)),
    ("agder", "Agder", ("Agder",)),
    ("telemark", "Telemark", ("Telemark",)),
    ("buskerud", "Buskerud", ("Buskerud",)),
    (
        "osloAkershusVestfoldOstfold",
        "Oslo/Akershus/Vestfold/Østfold",
        ("Oslo", "Akershus", "Vestfold", "Østfold"),
    ),
    ("moreOgRomsdal", "Møre og Romsdal", ("Møre og Romsdal",)),
    ("trondelag", "Trøndelag", ("Trøndelag",)),
    ("innlandet", "Innlandet", ("Innlandet",)),
)
AIRBNB_AREA_BY_KEY = {key: {"label": label, "counties": counties} for key, label, counties in AIRBNB_AREA_CHOICES}


def _env_worker_count(name: str, default: int) -> int:
    raw_value = os.getenv(name, str(default))
    try:
        return max(1, int(raw_value))
    except (TypeError, ValueError):
        return default


AIRBNB_SUBTILE_SEARCH_WORKERS = _env_worker_count("AIRBNB_SUBTILE_SEARCH_WORKERS", 4)
AIRBNB_SEARCH_REQUEST_CONCURRENCY = _env_worker_count("AIRBNB_SEARCH_REQUEST_CONCURRENCY", 1)
AIRBNB_SEARCH_RATE_LIMIT_RETRIES = _env_worker_count("AIRBNB_SEARCH_RATE_LIMIT_RETRIES", 5)
AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS = max(
    0.0,
    float(os.getenv("AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS", "2.0")),
)
AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_CAP_SECONDS = max(
    AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS,
    float(os.getenv("AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_CAP_SECONDS", "30.0")),
)
AIRBNB_SEARCH_MIN_REQUEST_INTERVAL_SECONDS = max(
    0.0,
    float(os.getenv("AIRBNB_SEARCH_MIN_REQUEST_INTERVAL_SECONDS", "0.25")),
)
AIRBNB_SEARCH_HTTP_TIMEOUT_SECONDS = max(
    1.0,
    float(os.getenv("AIRBNB_SEARCH_HTTP_TIMEOUT_SECONDS", "20.0")),
)
AIRBNB_CALENDAR_WORKERS = _env_worker_count("AIRBNB_CALENDAR_WORKERS", 12)
AIRBNB_CALENDAR_REQUEST_CONCURRENCY = _env_worker_count("AIRBNB_CALENDAR_REQUEST_CONCURRENCY", 4)
AIRBNB_CALENDAR_RATE_LIMIT_RETRIES = _env_worker_count("AIRBNB_CALENDAR_RATE_LIMIT_RETRIES", 5)
AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_SECONDS = max(
    0.0,
    float(os.getenv("AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_SECONDS", "2.0")),
)
AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_CAP_SECONDS = max(
    AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_SECONDS,
    float(os.getenv("AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_CAP_SECONDS", "30.0")),
)
LAST_SEARCH_USED_CACHED_IDS = False


def _airbnb_proxies(proxy_url: str):
    return {"http": proxy_url, "https": proxy_url} if proxy_url else {}


def _coerce_detail_date(value, field_name: str):
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise TypeError(f"{field_name} must be a date, datetime, or ISO date string; got {type(value).__name__}")


def _extract_room_id_from_url(room_url: str) -> str:
    path = urlparse(room_url).path.rstrip("/")
    room_id = path.split("/")[-1]
    if not room_id:
        raise ValueError(f"Could not extract room_id from {room_url!r}")
    return room_id


def _resolve_date_window(start_date: date = None, end_date: date = None) -> tuple[date, date]:
    resolved_start = start_date or date.today()
    resolved_end = end_date or (resolved_start + timedelta(days=AIRBNB_WINDOW_DAYS))
    if resolved_end < resolved_start:
        raise ValueError("end_date must be on or after start_date")
    return resolved_start, resolved_end


def _prompt_for_airbnb_date_window() -> tuple[date, date] | None:
    default_start = date.today()
    selected_start = prompt_for_date(
        year=default_start.year,
        title="Airbnb start date",
        result_label="Using start date",
        default_date=default_start,
    )
    if selected_start is None:
        return None

    start_date = datetime.datetime.strptime(selected_start, AIRBNB_PICKER_FORMAT).date()
    end_date = start_date + timedelta(days=AIRBNB_WINDOW_DAYS)
    print(f"Using Airbnb window: {start_date.isoformat()} -> {end_date.isoformat()}")
    return start_date, end_date


def _normalize_area_name(value: str) -> str:
    return " ".join(str(value or "").replace("_", " ").split()).casefold()


def _airbnb_area_label(selected_area: str | None) -> str:
    if not selected_area:
        return "All areas"
    return AIRBNB_AREA_BY_KEY.get(selected_area, {}).get("label", selected_area)


def _resolve_airbnb_area_counties(selected_area: str) -> tuple[str, ...]:
    area_definition = AIRBNB_AREA_BY_KEY.get(selected_area)
    if area_definition is None:
        raise ValueError(f"Unknown Airbnb area: {selected_area}")
    return tuple(area_definition["counties"])


def _clear_airbnb_menu_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def _display_airbnb_area_menu(options: list[str], selected_index: int, print_func=print) -> None:
    _clear_airbnb_menu_screen()
    print_func("Falke+Blikk Airbnb area selection")
    print_func("=" * 50)
    print_func("Choose an area of interest for performing cabin search on:")
    print_func("")

    for index, option in enumerate(options):
        if index == selected_index:
            print_func(f"  ► {option} ◄")
        else:
            print_func(f"    {option}")

    print_func("")
    print_func("Use ↑/↓ arrow keys to navigate, Enter to confirm, Esc to go back.")


def _prompt_for_airbnb_area_with_arrows(print_func=print) -> str | None:
    options = [label for _area_key, label, _counties in AIRBNB_AREA_CHOICES]
    selected_index = 0

    while True:
        _display_airbnb_area_menu(options, selected_index, print_func=print_func)
        key = msvcrt.getch()
        if key in (b"\x00", b"\xe0"):
            key = msvcrt.getch()
            if key == b"H":
                selected_index = (selected_index - 1) % len(options)
            elif key == b"P":
                selected_index = (selected_index + 1) % len(options)
            continue

        if key in (b"\r", b"\n"):
            selected_area, label, _counties = AIRBNB_AREA_CHOICES[selected_index]
            _clear_airbnb_menu_screen()
            print_func(f"Using Airbnb area: {label}")
            return selected_area

        if key == b"\x1b":
            print_func("Going back.")
            return None


def _prompt_for_airbnb_area(input_func=input, print_func=print) -> str | None:
    if (
        input_func is input
        and print_func is print
        and os.name == "nt"
        and MSVCRT_AVAILABLE
        and sys.stdin.isatty()
    ):
        return _prompt_for_airbnb_area_with_arrows(print_func=print_func)

    print_func("Airbnb area picker")
    for index, (_area_key, label, _counties) in enumerate(AIRBNB_AREA_CHOICES, start=1):
        print_func(f"  {index}. {label}")

    selected_index = prompt_for_numeric_choice(
        "Area",
        minimum=1,
        maximum=len(AIRBNB_AREA_CHOICES),
        default=1,
        allow_back=True,
        input_func=input_func,
        print_func=print_func,
    )
    if selected_index is None:
        print_func("Going back.")
        return None

    selected_area, label, _counties = AIRBNB_AREA_CHOICES[selected_index - 1]
    print_func(f"Using Airbnb area: {label}")
    return selected_area


def _iter_geometry_positions(coordinates):
    if not isinstance(coordinates, list) or not coordinates:
        return

    first_item = coordinates[0]
    if isinstance(first_item, (int, float)) and len(coordinates) >= 2:
        yield float(coordinates[0]), float(coordinates[1])
        return

    for part in coordinates:
        yield from _iter_geometry_positions(part)


def _geometry_bbox(geometry: dict) -> dict[str, float]:
    positions = list(_iter_geometry_positions((geometry or {}).get("coordinates")))
    if not positions:
        raise ValueError("geometry did not contain any coordinates")

    longitudes = [position[0] for position in positions]
    latitudes = [position[1] for position in positions]
    return {
        "min_lon": min(longitudes),
        "max_lon": max(longitudes),
        "min_lat": min(latitudes),
        "max_lat": max(latitudes),
    }


def _point_on_segment(px: float, py: float, x1: float, y1: float, x2: float, y2: float, *, epsilon: float = 1e-9) -> bool:
    cross = (py - y1) * (x2 - x1) - (px - x1) * (y2 - y1)
    if abs(cross) > epsilon:
        return False

    dot = (px - x1) * (px - x2) + (py - y1) * (py - y2)
    return dot <= epsilon


def _point_in_ring(px: float, py: float, ring: list) -> bool:
    if not ring:
        return False

    inside = False
    ring_length = len(ring)
    for index in range(ring_length):
        x1, y1 = ring[index]
        x2, y2 = ring[(index + 1) % ring_length]

        if _point_on_segment(px, py, x1, y1, x2, y2):
            return True

        intersects = ((y1 > py) != (y2 > py)) and (
            px < (x2 - x1) * (py - y1) / ((y2 - y1) or 1e-12) + x1
        )
        if intersects:
            inside = not inside
    return inside


def _polygon_contains_point(px: float, py: float, polygon_coordinates: list) -> bool:
    if not polygon_coordinates:
        return False

    outer_ring = polygon_coordinates[0]
    if not _point_in_ring(px, py, outer_ring):
        return False

    for hole_ring in polygon_coordinates[1:]:
        if _point_in_ring(px, py, hole_ring):
            return False

    return True


def _geometry_contains_point(geometry: dict, longitude: float, latitude: float) -> bool:
    geometry_type = (geometry or {}).get("type")
    coordinates = (geometry or {}).get("coordinates", [])

    if geometry_type == "Polygon":
        return _polygon_contains_point(longitude, latitude, coordinates)
    if geometry_type == "MultiPolygon":
        return any(_polygon_contains_point(longitude, latitude, polygon) for polygon in coordinates)
    return False


@lru_cache(maxsize=1)
def _load_county_geometries() -> dict[str, dict]:
    with open(paths.FYLKER_GEOJSON_FILE, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    features = data.get("features") if isinstance(data, dict) else None
    if not features:
        raise ValueError(f"County GeoJSON is missing features: {paths.FYLKER_GEOJSON_FILE}")

    county_geometries: dict[str, dict] = {}
    for feature in features:
        if not isinstance(feature, dict):
            continue
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        county_name = (
            properties.get("fylkesnavn")
            or properties.get("Fylkesnavn")
            or properties.get("navn")
            or properties.get("NAME")
        )
        if not county_name or not geometry:
            continue

        county_geometries[_normalize_area_name(county_name)] = {
            "name": str(county_name),
            "geometry": geometry,
            "bbox": _geometry_bbox(geometry),
        }

    return county_geometries


@lru_cache(maxsize=None)
def _build_selected_area_context(selected_area: str) -> dict:
    selected_counties = _resolve_airbnb_area_counties(selected_area)
    county_geometries = _load_county_geometries()

    selected_geometries = []
    bbox = None
    for county_name in selected_counties:
        county_entry = county_geometries.get(_normalize_area_name(county_name))
        if county_entry is None:
            raise ValueError(f"County '{county_name}' was not found in {paths.FYLKER_GEOJSON_FILE}")

        selected_geometries.append(county_entry)
        county_bbox = county_entry["bbox"]
        if bbox is None:
            bbox = dict(county_bbox)
        else:
            bbox["min_lon"] = min(bbox["min_lon"], county_bbox["min_lon"])
            bbox["max_lon"] = max(bbox["max_lon"], county_bbox["max_lon"])
            bbox["min_lat"] = min(bbox["min_lat"], county_bbox["min_lat"])
            bbox["max_lat"] = max(bbox["max_lat"], county_bbox["max_lat"])

    return {
        "selected_area": selected_area,
        "label": _airbnb_area_label(selected_area),
        "counties": selected_counties,
        "county_geometries": tuple(selected_geometries),
        "bbox": bbox,
    }


def _bbox_contains_point(bbox: dict | None, latitude: float, longitude: float) -> bool:
    if not bbox:
        return True
    return (
        bbox["min_lat"] <= latitude <= bbox["max_lat"]
        and bbox["min_lon"] <= longitude <= bbox["max_lon"]
    )


def _tile_overlaps_bbox(tile: dict, bbox: dict | None) -> bool:
    if not bbox:
        return True
    return not (
        tile["ne_long"] < bbox["min_lon"]
        or tile["sw_long"] > bbox["max_lon"]
        or tile["ne_lat"] < bbox["min_lat"]
        or tile["sw_lat"] > bbox["max_lat"]
    )


def _candidate_matches_selected_area(item, area_context: dict | None) -> bool:
    if area_context is None:
        return True

    latitude, longitude = extract_coords(item)
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return False

    if not _bbox_contains_point(area_context["bbox"], latitude, longitude):
        return False

    for county_geometry in area_context["county_geometries"]:
        county_bbox = county_geometry["bbox"]
        if not _bbox_contains_point(county_bbox, latitude, longitude):
            continue
        if _geometry_contains_point(county_geometry["geometry"], longitude, latitude):
            return True
    return False


def _filter_candidates_to_selected_area(candidates: list, selected_area: str | None) -> list:
    if not selected_area:
        return list(candidates)

    area_context = _build_selected_area_context(selected_area)
    return [item for item in candidates if _candidate_matches_selected_area(item, area_context)]


def _selected_base_tiles(selected_area: str | None) -> list[dict]:
    if not selected_area:
        return list(AIRBNB_TILES_16)

    area_context = _build_selected_area_context(selected_area)
    refined_tiles = []
    for tile in AIRBNB_TILES_16:
        if not _tile_overlaps_bbox(tile, area_context["bbox"]):
            continue
        refined_tiles.extend(
            subtile
            for subtile in subdivide_tile_grid(tile, steps_per_axis=4)
            if _tile_overlaps_bbox(subtile, area_context["bbox"])
        )
    return refined_tiles


def _iter_month_starts(start_date: date, end_date: date):
    current = date(start_date.year, start_date.month, 1)
    last = date(end_date.year, end_date.month, 1)
    while current <= last:
        yield current
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)


def _build_airbnb_search_config(
    start_date: date = None,
    end_date: date = None,
    selected_area: str | None = None,
    include_all_entries: bool = False,
) -> dict:
    resolved_start, resolved_end = _resolve_date_window(start_date, end_date)
    config = {
        **AIRBNB_TILE_SEARCH_OPTIONS,
        "zoom_value": AIRBNB_SELECTED_AREA_SEARCH_ZOOM if selected_area else AIRBNB_DEFAULT_SEARCH_ZOOM,
        "check_in": resolved_start.isoformat(),
        "check_out": resolved_end.isoformat(),
    }
    if include_all_entries:
        config["amenities"] = []
    return config


def _bounded_worker_count(configured_count: int, item_count: int) -> int:
    if item_count <= 0:
        return 1
    return max(1, min(configured_count, item_count))


def _is_airbnb_rate_limited_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return (
        "429" in message
        or "405" in message
        or "not allowed" in message
        or "nginx" in message
        or "not corret status code" in message
        or "too many request" in message
        or "too many requests" in message
        or "rate limit" in message
        or "ratelimit" in message
    )


_PYAIRBNB_SEARCH_TIMEOUT_PATCHED = False


def _ensure_pyairbnb_search_request_timeouts() -> None:
    global _PYAIRBNB_SEARCH_TIMEOUT_PATCHED
    if _PYAIRBNB_SEARCH_TIMEOUT_PATCHED:
        return

    original_post = pyairbnb_search.requests.post
    original_get = pyairbnb_search.requests.get

    def _post_with_timeout(*args, **kwargs):
        kwargs.setdefault("timeout", AIRBNB_SEARCH_HTTP_TIMEOUT_SECONDS)
        return original_post(*args, **kwargs)

    def _get_with_timeout(*args, **kwargs):
        kwargs.setdefault("timeout", AIRBNB_SEARCH_HTTP_TIMEOUT_SECONDS)
        return original_get(*args, **kwargs)

    pyairbnb_search.requests.post = _post_with_timeout
    pyairbnb_search.requests.get = _get_with_timeout
    _PYAIRBNB_SEARCH_TIMEOUT_PATCHED = True


def _search_all_with_shared_api_key(
    api_key: str,
    *,
    check_in: str,
    check_out: str,
    ne_lat: float,
    ne_long: float,
    sw_lat: float,
    sw_long: float,
    zoom_value: int,
    price_min: int,
    price_max: int,
    place_type: str = "",
    amenities: list | None = None,
    free_cancellation: bool = False,
    adults: int = 0,
    children: int = 0,
    infants: int = 0,
    min_bedrooms: int = 0,
    min_beds: int = 0,
    min_bathrooms: int = 0,
    currency: str = "USD",
    language: str = "en",
    proxy_url: str = "",
    hash_value: str = "",
):
    _ensure_pyairbnb_search_request_timeouts()

    all_results = []
    cursor = ""
    amenities = amenities or []

    while True:
        results_raw = pyairbnb_search.get(
            api_key,
            cursor,
            check_in,
            check_out,
            ne_lat,
            ne_long,
            sw_lat,
            sw_long,
            zoom_value,
            currency,
            place_type,
            price_min,
            price_max,
            amenities,
            free_cancellation,
            adults,
            children,
            infants,
            min_bedrooms,
            min_beds,
            min_bathrooms,
            language,
            proxy_url,
            hash_value,
        )
        pagination_info = pyairbnb_utils.get_nested_value(
            results_raw,
            "data.presentation.staysSearch.results.paginationInfo",
            {},
        )
        results = pyairbnb_standardize.from_search(results_raw)
        all_results.extend(results)
        if not results or pagination_info.get("nextPageCursor") is None:
            break
        cursor = pagination_info["nextPageCursor"]

    return all_results


def _merge_calendar_month_payloads(calendar_payloads):
    merged_months = {}
    month_order = []

    for month_data in calendar_payloads:
        if not isinstance(month_data, dict):
            continue

        month_key = (month_data.get("year"), month_data.get("month"))
        if month_key not in merged_months:
            month_copy = dict(month_data)
            month_copy["days"] = list(month_data.get("days", [])) if isinstance(month_data.get("days"), list) else []
            if isinstance(month_data.get("conditionRanges"), list):
                month_copy["conditionRanges"] = list(month_data["conditionRanges"])
            merged_months[month_key] = month_copy
            month_order.append(month_key)
            continue

        merged = merged_months[month_key]
        existing_days = {
            day.get("calendarDate"): day
            for day in merged.get("days", [])
            if isinstance(day, dict) and day.get("calendarDate")
        }
        for day in month_data.get("days", []):
            if isinstance(day, dict) and day.get("calendarDate"):
                existing_days[day["calendarDate"]] = day
        merged["days"] = [existing_days[calendar_date] for calendar_date in sorted(existing_days)]

        if isinstance(month_data.get("conditionRanges"), list):
            merged_ranges = {}
            for condition_range in merged.get("conditionRanges", []):
                if isinstance(condition_range, dict):
                    merged_ranges[json.dumps(condition_range, sort_keys=True)] = condition_range
            for condition_range in month_data["conditionRanges"]:
                if isinstance(condition_range, dict):
                    merged_ranges[json.dumps(condition_range, sort_keys=True)] = condition_range
            merged["conditionRanges"] = list(merged_ranges.values())

    return [merged_months[month_key] for month_key in month_order]


def _calendar_date_in_range(day_payload, start_date: date, end_date: date) -> bool:
    if not isinstance(day_payload, dict):
        return False
    calendar_date = day_payload.get("calendarDate")
    if not isinstance(calendar_date, str):
        return False
    try:
        day_date = date.fromisoformat(calendar_date)
    except ValueError:
        return False
    return start_date <= day_date <= end_date


def _condition_range_overlaps_window(condition_range, start_date: date, end_date: date) -> bool:
    if not isinstance(condition_range, dict):
        return False

    start_value = condition_range.get("startDate")
    end_value = condition_range.get("endDate")
    if not isinstance(start_value, str) or not isinstance(end_value, str):
        return False

    try:
        range_start = date.fromisoformat(start_value)
        range_end = date.fromisoformat(end_value)
    except ValueError:
        return False

    return range_start <= end_date and range_end >= start_date


def get_airbnb_details(
    room_url: str = None,
    room_id: int = None,
    domain: str = "www.airbnb.com",
    check_in: str = None,
    check_out: str = None,
    adults: int = 1,
    currency: str = "USD",
    language: str = "en",
    proxy_url: str = "",
    include_calendar: bool = True,
):
    """
    Fetch Airbnb details without relying on pyairbnb.get_details(), which is
    currently broken for priced stays in the installed pyairbnb version.
    """
    if not room_url and room_id is None:
        raise ValueError("Either room_url or room_id must be provided.")

    if not room_url:
        room_url = f"https://{domain}/rooms/{room_id}"

    if room_id is None:
        room_id = _extract_room_id_from_url(room_url)

    headers = dict(_AIRBNB_DETAILS_HEADERS)
    headers["Accept-Language"] = language

    response = requests.get(
        room_url,
        headers=headers,
        proxies=_airbnb_proxies(proxy_url),
        timeout=30,
    )
    response.raise_for_status()

    final_path = urlparse(response.url).path.rstrip("/")
    expected_path = f"/rooms/{room_id}"
    if final_path != expected_path:
        raise AirbnbListingNotFoundError(
            f"Listing {room_id} redirected to {response.url}"
        )

    page_title_match = re.search(r"<title>(.*?)</title>", response.text, re.IGNORECASE | re.DOTALL)
    page_title = html.unescape(page_title_match.group(1).strip()) if page_title_match else ""
    page_text = response.text.lower()
    if (
        "404 page not found" in page_title.lower()
        or "we can't seem to find the page you're looking for" in page_text
    ):
        raise AirbnbListingNotFoundError(
            f"Listing {room_id} is unavailable or no longer public on Airbnb"
        )

    try:
        data, price_input = pyairbnb_parse.parse_body_details_wrapper(response.text)
    except TypeError as exc:
        unavailable_markers = (
            '"stayproductdetailpage"' in page_text
            and '"errordata"' in page_text
            and '"pagetitle":null' in page_text
        )
        if unavailable_markers:
            raise AirbnbListingNotFoundError(
                f"Listing {room_id} is unavailable or no longer public on Airbnb"
            ) from exc
        raise AirbnbDetailsParseError(
            f"Listing {room_id} page no longer matches the installed pyairbnb parser: {exc}"
        ) from exc

    cookies = response.cookies
    api_key = price_input["api_key"]
    product_id = price_input["product_id"]

    data["reviews"] = pyairbnb_reviews.get(api_key, product_id, currency, language, proxy_url)
    if include_calendar:
        data["calendar"] = pyairbnb.get_calendar(api_key, str(room_id), proxy_url)

    if check_in and check_out:
        data["price"] = pyairbnb_price.get(
            room_id=str(room_id),
            check_in=_coerce_detail_date(check_in, "check_in"),
            check_out=_coerce_detail_date(check_out, "check_out"),
            adults=adults,
            currency=currency,
            language=language,
            impresion_id=price_input["impression_id"],
            api_key=api_key,
            cookies=cookies,
            proxy_url=proxy_url,
        )

    host_id = (data.get("host") or {}).get("id")
    data["host_details"] = (
        pyairbnb_host_details.get(api_key, cookies, host_id, language, proxy_url)
        if host_id
        else {}
    )

    return data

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


AIRBNB_TILE_SEARCH_OPTIONS = {
    "currency": "NOK",
    "zoom_value": AIRBNB_DEFAULT_SEARCH_ZOOM,
    "price_min": 0,
    "price_max": 0,
    "place_type": "Entire home/apt",
    "amenities": [51],
    "free_cancellation": False,
    "language": "no",
    "proxy_url": "",
}


AIRBNB_TILES_16 = [
    {"ne_lat": 63.67723, "ne_long": 6.81550975, "sw_lat": 62.30161775, "sw_long": 4.896198},
    {"ne_lat": 63.67723, "ne_long": 8.7348215, "sw_lat": 62.30161775, "sw_long": 6.81550975},
    {"ne_lat": 62.30161775, "ne_long": 6.81550975, "sw_lat": 60.9260055, "sw_long": 4.896198},
    {"ne_lat": 62.30161775, "ne_long": 8.7348215, "sw_lat": 60.9260055, "sw_long": 6.81550975},
    {"ne_lat": 63.67723, "ne_long": 10.65413325, "sw_lat": 62.30161775, "sw_long": 8.7348215},
    {"ne_lat": 63.67723, "ne_long": 12.573445, "sw_lat": 62.30161775, "sw_long": 10.65413325},
    {"ne_lat": 62.30161775, "ne_long": 10.65413325, "sw_lat": 60.9260055, "sw_long": 8.7348215},
    {"ne_lat": 62.30161775, "ne_long": 12.573445, "sw_lat": 60.9260055, "sw_long": 10.65413325},
    {"ne_lat": 60.9260055, "ne_long": 6.81550975, "sw_lat": 59.55039325, "sw_long": 4.896198},
    {"ne_lat": 60.9260055, "ne_long": 8.7348215, "sw_lat": 59.55039325, "sw_long": 6.81550975},
    {"ne_lat": 59.55039325, "ne_long": 6.81550975, "sw_lat": 58.174781, "sw_long": 4.896198},
    {"ne_lat": 59.55039325, "ne_long": 8.7348215, "sw_lat": 58.174781, "sw_long": 6.81550975},
    {"ne_lat": 60.9260055, "ne_long": 10.65413325, "sw_lat": 59.55039325, "sw_long": 8.7348215},
    {"ne_lat": 60.9260055, "ne_long": 12.573445, "sw_lat": 59.55039325, "sw_long": 10.65413325},
    {"ne_lat": 59.55039325, "ne_long": 10.65413325, "sw_lat": 58.174781, "sw_long": 8.7348215},
    {"ne_lat": 59.55039325, "ne_long": 12.573445, "sw_lat": 58.174781, "sw_long": 10.65413325},
]


def _cabins_dir() -> str:
    return os.path.dirname(__file__)


def _search_results_path() -> str:
    return os.path.join(_cabins_dir(), "search_results_all.json")


def _search_results_metadata_path() -> str:
    return os.path.join(_cabins_dir(), "search_results_all.meta.json")


def _all_entries_search_results_path() -> str:
    return os.path.join(_cabins_dir(), "search_results_all_entries.json")


def _all_entries_metadata_path() -> str:
    return os.path.join(_cabins_dir(), "search_results_all_entries.meta.json")


def _unavailable_check_in_homes_search_results_path() -> str:
    return os.path.join(_cabins_dir(), "search_results_check_in_homes_not_available.json")


def _unavailable_check_in_homes_metadata_path() -> str:
    return os.path.join(_cabins_dir(), "search_results_check_in_homes_not_available.meta.json")


def _all_ids_path() -> str:
    return os.path.join(_cabins_dir(), "all_ids.py")


def _calendar_dir() -> str:
    return os.path.join(_cabins_dir(), "calendar")


def _test_listing_calendars_dir() -> str:
    return os.path.join(_cabins_dir(), "test_listing_calendars")


def _extract_listing_room_id(item):
    payload = item.get("listing") if isinstance(item, dict) and isinstance(item.get("listing"), dict) else item
    if not isinstance(payload, dict):
        return None
    room_id = (
        payload.get("room_id")
        or payload.get("roomId")
        or payload.get("id")
        or payload.get("listingId")
        or payload.get("listing_id")
    )
    return str(room_id) if room_id is not None else None


def subdivide_tile(tile):
    ne_lat = tile["ne_lat"]
    ne_long = tile["ne_long"]
    sw_lat = tile["sw_lat"]
    sw_long = tile["sw_long"]

    mid_lat = (ne_lat + sw_lat) / 2
    mid_long = (ne_long + sw_long) / 2

    return [
        {"ne_lat": ne_lat, "ne_long": mid_long, "sw_lat": mid_lat, "sw_long": sw_long},
        {"ne_lat": ne_lat, "ne_long": ne_long, "sw_lat": mid_lat, "sw_long": mid_long},
        {"ne_lat": mid_lat, "ne_long": mid_long, "sw_lat": sw_lat, "sw_long": sw_long},
        {"ne_lat": mid_lat, "ne_long": ne_long, "sw_lat": sw_lat, "sw_long": mid_long},
    ]


def subdivide_tile_grid(tile: dict, steps_per_axis: int = 4) -> list[dict]:
    if steps_per_axis < 1:
        raise ValueError("steps_per_axis must be at least 1")

    ne_lat = tile["ne_lat"]
    ne_long = tile["ne_long"]
    sw_lat = tile["sw_lat"]
    sw_long = tile["sw_long"]

    lat_step = (ne_lat - sw_lat) / steps_per_axis
    long_step = (ne_long - sw_long) / steps_per_axis
    subtiles = []

    for row_index in range(steps_per_axis):
        row_ne_lat = ne_lat - (row_index * lat_step)
        row_sw_lat = ne_lat - ((row_index + 1) * lat_step)
        for col_index in range(steps_per_axis):
            col_sw_long = sw_long + (col_index * long_step)
            col_ne_long = sw_long + ((col_index + 1) * long_step)
            subtiles.append(
                {
                    "ne_lat": row_ne_lat,
                    "ne_long": col_ne_long,
                    "sw_lat": row_sw_lat,
                    "sw_long": col_sw_long,
                }
            )

    return subtiles


def _write_all_ids_module(room_ids: list[str]):
    output_path = _all_ids_path()
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("# Auto-generated by extract_all_ids() in airbnb.py\n")
        f.write("# Contains all room IDs from search_results_all.json as strings.\n\n")
        f.write("ALL_IDS = [\n")
        for room_id in room_ids:
            f.write(f"    \"{room_id}\",\n")
        f.write("]\n")
    return output_path


def _atomic_write_json_file(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def _build_simplified_search_results(candidates: list) -> list[dict]:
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
                bodies.extend(_primaryline_bodies(v))
        elif isinstance(obj, list):
            for item in obj:
                bodies.extend(_primaryline_bodies(item))

        return bodies

    simplified = []
    for item in candidates:
        payload = item.get("listing") if isinstance(item, dict) and isinstance(item.get("listing"), dict) else item
        if not isinstance(payload, dict):
            continue

        room_id = _extract_listing_room_id(payload)
        body_candidates = _primaryline_bodies(payload)
        if body_candidates:
            body = body_candidates
        else:
            body = payload.get("body") or payload.get("description") or payload.get("summary")

        name = payload.get("name") or payload.get("listingName") or payload.get("public_title")
        title = payload.get("title") or payload.get("public_title") or payload.get("name")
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
    return simplified


def _format_airbnb_result_subgroup_name(selected_area: str | None) -> str:
    label = _airbnb_area_label(selected_area).replace("/", "-")
    label = re.sub(r"\s+", " ", label).strip()
    return f"{label}-airbnb"


def _write_search_run_metadata(
    *,
    selected_area: str | None,
    search_results_path: str,
    room_ids: list[str],
    simplified_count: int,
    metadata_path: str | None = None,
    all_ids_path: str | None = None,
    layer_name: str = "airbnb-cabins",
) -> dict:
    metadata = {
        "run_id": datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ"),
        "generated_at": datetime.datetime.now(datetime.UTC).isoformat(),
        "selected_area": selected_area,
        "selected_area_label": _airbnb_area_label(selected_area),
        "selected_counties": list(_resolve_airbnb_area_counties(selected_area)) if selected_area else [],
        "subgroup_name": _format_airbnb_result_subgroup_name(selected_area),
        "search_results_path": search_results_path,
        "all_ids_path": all_ids_path or "",
        "room_id_count": len(room_ids),
        "feature_count": simplified_count,
        "layer_name": layer_name,
    }
    _atomic_write_json_file(metadata_path or _search_results_metadata_path(), metadata)
    return metadata


def _trigger_qgis_airbnb_layer_update(metadata_path: str) -> None:
    bat_path = paths.QGIS_LTR_BAT
    qgis_script = paths.QGIS_AIRBNB_CABINS_SCRIPT
    if not os.path.isfile(bat_path):
        print(f"WARNING: QGIS launcher not found; skipping Airbnb QGIS update: {bat_path}")
        return
    if not os.path.isfile(qgis_script):
        print(f"WARNING: Airbnb QGIS updater not found; skipping project update: {qgis_script}")
        return

    command = f'"{bat_path}" "{qgis_script}" --metadata "{metadata_path}"'
    try:
        rc = subprocess.call(command, shell=True, cwd=REPO_ROOT)
    except Exception as error:
        print(f"WARNING: Failed to start Airbnb QGIS updater: {error}")
        return

    if rc != 0:
        print(f"WARNING: Airbnb QGIS updater exited with code {rc}. Search results were still saved.")


def _persist_search_outputs(
    candidates: list,
    room_ids: list[str],
    selected_area: str | None,
    *,
    output_path: str | None = None,
    metadata_path: str | None = None,
    write_all_ids: bool = True,
    layer_name: str = AIRBNB_CHECK_IN_HOMES_LAYER_NAME,
) -> tuple[int, int]:
    simplified = _build_simplified_search_results(candidates)

    out_name = output_path or _search_results_path()
    _atomic_write_json_file(out_name, simplified)

    all_ids_path = _all_ids_path() if write_all_ids else ""
    if write_all_ids:
        _write_all_ids_module(room_ids)

    _write_search_run_metadata(
        selected_area=selected_area,
        search_results_path=out_name,
        room_ids=room_ids,
        simplified_count=len(simplified),
        metadata_path=metadata_path,
        all_ids_path=all_ids_path,
        layer_name=layer_name,
    )
    _trigger_qgis_airbnb_layer_update(metadata_path or _search_results_metadata_path())
    return len(candidates), len(simplified)


def _persist_unavailable_check_in_homes_layer(
    candidates: list,
    kept_room_ids: list[str],
    selected_area: str | None,
) -> tuple[int, int]:
    kept_room_id_set = {str(room_id) for room_id in kept_room_ids}
    unavailable_candidates = [
        item for item in candidates if _extract_listing_room_id(item) in kept_room_id_set
    ]
    return _persist_search_outputs(
        unavailable_candidates,
        sorted(kept_room_id_set),
        selected_area,
        output_path=_unavailable_check_in_homes_search_results_path(),
        metadata_path=_unavailable_check_in_homes_metadata_path(),
        write_all_ids=False,
        layer_name=AIRBNB_UNAVAILABLE_CHECK_IN_HOMES_LAYER_NAME,
    )


def _search_and_persist_airbnb_layers(
    *,
    start_date: date = None,
    end_date: date = None,
    selected_area: str | None = None,
) -> dict:
    filtered_candidates, filtered_room_ids = _search_all_tile_candidates(
        start_date=start_date,
        end_date=end_date,
        selected_area=selected_area,
    )
    filtered_used_cached_ids = LAST_SEARCH_USED_CACHED_IDS

    if filtered_candidates and not filtered_used_cached_ids:
        _persist_search_outputs(
            filtered_candidates,
            filtered_room_ids,
            selected_area,
            layer_name=AIRBNB_CHECK_IN_HOMES_LAYER_NAME,
        )

    all_candidates, all_room_ids = _search_all_tile_candidates(
        start_date=start_date,
        end_date=end_date,
        selected_area=selected_area,
        include_all_entries=True,
    )
    all_entries_used_cached_ids = LAST_SEARCH_USED_CACHED_IDS

    if all_candidates and not all_entries_used_cached_ids:
        _persist_search_outputs(
            all_candidates,
            all_room_ids,
            selected_area,
            output_path=_all_entries_search_results_path(),
            metadata_path=_all_entries_metadata_path(),
            write_all_ids=False,
            layer_name=AIRBNB_ALL_ENTRIES_LAYER_NAME,
        )

    return {
        "filtered_candidates": filtered_candidates,
        "filtered_room_ids": filtered_room_ids,
        "filtered_used_cached_ids": filtered_used_cached_ids,
        "all_candidates": all_candidates,
        "all_room_ids": all_room_ids,
        "all_entries_used_cached_ids": all_entries_used_cached_ids,
    }


def _load_room_ids_from_search_results(input_path: str = None, selected_area: str = None) -> list[str]:
    input_path = input_path or _search_results_path()

    try:
        with open(input_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"File not found: {input_path}. Run search first to generate it.")
        return []
    except json.JSONDecodeError as e:
        print(f"Failed to parse {input_path} as JSON: {e}")
        return []

    if not isinstance(data, list):
        print(f"Unexpected format in {input_path}: expected a JSON list at top level.")
        return []

    room_ids = []
    seen_room_ids = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        if selected_area and not _candidate_matches_selected_area(item, _build_selected_area_context(selected_area)):
            continue
        room_id = item.get("room_id")
        if room_id is None:
            continue
        room_id = str(room_id)
        if room_id in seen_room_ids:
            continue
        seen_room_ids.add(room_id)
        room_ids.append(room_id)
    return room_ids


def _search_all_tile_candidates(
    max_retries: int = 3,
    retry_delay_seconds: float = 1.5,
    start_date: date = None,
    end_date: date = None,
    selected_area: str = None,
    include_all_entries: bool = False,
):
    global LAST_SEARCH_USED_CACHED_IDS
    import threading

    LAST_SEARCH_USED_CACHED_IDS = False
    search_config = _build_airbnb_search_config(
        start_date,
        end_date,
        selected_area=selected_area,
        include_all_entries=include_all_entries,
    )
    area_context = _build_selected_area_context(selected_area) if selected_area else None
    base_tiles = _selected_base_tiles(selected_area)
    all_candidates = []
    unique_room_ids = []
    seen_room_ids = set()
    request_semaphore = threading.BoundedSemaphore(
        _bounded_worker_count(
            AIRBNB_SEARCH_REQUEST_CONCURRENCY,
            max(1, len(base_tiles) * 4),
        )
    )
    rate_limit_lock = threading.Lock()
    next_search_request_time = 0.0
    adaptive_backoff_seconds = 0.0

    def _wait_for_search_request_slot() -> None:
        nonlocal next_search_request_time
        while True:
            with rate_limit_lock:
                now = time.time()
                wait_seconds = next_search_request_time - now
                if wait_seconds <= 0:
                    next_search_request_time = now + AIRBNB_SEARCH_MIN_REQUEST_INTERVAL_SECONDS
                    return
            time.sleep(min(wait_seconds, 1.0))

    def _increase_search_backoff(attempt: int) -> None:
        nonlocal adaptive_backoff_seconds, next_search_request_time
        with rate_limit_lock:
            base_delay = max(
                AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS,
                AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS * attempt,
            )
            if adaptive_backoff_seconds <= 0:
                adaptive_backoff_seconds = base_delay
            else:
                adaptive_backoff_seconds = min(
                    AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_CAP_SECONDS,
                    max(base_delay, adaptive_backoff_seconds * 1.5),
                )
            next_search_request_time = max(
                next_search_request_time,
                time.time() + adaptive_backoff_seconds,
            )

    def _decrease_search_backoff() -> None:
        nonlocal adaptive_backoff_seconds
        with rate_limit_lock:
            adaptive_backoff_seconds = max(
                0.0,
                adaptive_backoff_seconds - AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS / 2.0,
            )

    try:
        _ensure_pyairbnb_search_request_timeouts()
        search_api_key = pyairbnb_api.get(search_config["proxy_url"])
    except Exception as error:
        cached_room_ids, cached_source = _load_best_cached_room_ids(selected_area=selected_area)
        if cached_room_ids:
                LAST_SEARCH_USED_CACHED_IDS = True
                print(
                    "Airbnb search is unavailable right now; "
                    f"using {len(cached_room_ids)} cached listing IDs from {cached_source} instead ({error})."
                )
                return [], cached_room_ids
        raise

    if not base_tiles:
        print(f"No Airbnb tiles overlap the selected area: {_airbnb_area_label(selected_area)}")
        return [], []

    if selected_area:
        print(
            f"Using Airbnb search zoom {search_config['zoom_value']} for {_airbnb_area_label(selected_area)}"
        )
        if include_all_entries:
            print("Using unfiltered Airbnb amenities for all_entries discovery")
        print(f"Searching {_airbnb_area_label(selected_area)} tiles and their sub-tiles…")
    else:
        print("Searching all tiles and their sub-tiles…")
    for base_idx, base_tile in enumerate(base_tiles, start=1):
        print(f"  Processing base tile {base_idx} of {len(base_tiles)}")
        subtiles = subdivide_tile(base_tile)
        if area_context is not None:
            subtiles = [tile for tile in subtiles if _tile_overlaps_bbox(tile, area_context["bbox"])]
        if not subtiles:
            continue

        def _search_subtile(sub_idx: int, tile: dict):
            last_error = None
            search_results = None
            max_attempts = max(max_retries, AIRBNB_SEARCH_RATE_LIMIT_RETRIES)
            for attempt in range(1, max_attempts + 1):
                try:
                    with request_semaphore:
                        _wait_for_search_request_slot()
                        search_results = _search_all_with_shared_api_key(
                            search_api_key,
                            check_in=search_config["check_in"],
                            check_out=search_config["check_out"],
                            ne_lat=tile["ne_lat"],
                            ne_long=tile["ne_long"],
                            sw_lat=tile["sw_lat"],
                            sw_long=tile["sw_long"],
                            zoom_value=search_config["zoom_value"],
                            price_min=search_config["price_min"],
                            price_max=search_config["price_max"],
                            place_type=search_config["place_type"],
                            amenities=search_config["amenities"],
                            free_cancellation=search_config["free_cancellation"],
                            currency=search_config["currency"],
                            language=search_config["language"],
                            proxy_url=search_config["proxy_url"],
                        )
                    last_error = None
                    _decrease_search_backoff()
                    break
                except Exception as e:
                    last_error = e
                    if _is_airbnb_rate_limited_error(e):
                        _increase_search_backoff(attempt)
                    if attempt < max_attempts:
                        if _is_airbnb_rate_limited_error(e):
                            time.sleep(min(AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_CAP_SECONDS, max(1.0, adaptive_backoff_seconds)))
                        else:
                            time.sleep(retry_delay_seconds * attempt)

            return {
                "sub_idx": sub_idx,
                "error": last_error,
                "rate_limited": _is_airbnb_rate_limited_error(last_error) if last_error is not None else False,
                "candidates": [] if last_error is not None else _extract_candidates(search_results),
            }

        worker_count = _bounded_worker_count(AIRBNB_SUBTILE_SEARCH_WORKERS, len(subtiles))
        results_by_index = {}
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = {
                executor.submit(_search_subtile, sub_idx, tile): sub_idx
                for sub_idx, tile in enumerate(subtiles, start=1)
            }
            for future in as_completed(futures):
                result = future.result()
                results_by_index[result["sub_idx"]] = result

        for sub_idx in range(1, len(subtiles) + 1):
            result = results_by_index[sub_idx]
            if result["error"] is not None:
                print(
                    f"    Sub-tile {sub_idx}/{len(subtiles)} in base tile {base_idx}: "
                    f"FAILED after {max_retries} attempts -> {result['error']}"
                )
                continue

            candidates_for_tile = result["candidates"]
            if selected_area:
                candidates_for_tile = [
                    item for item in candidates_for_tile
                    if _candidate_matches_selected_area(item, area_context)
                ]
            print(
                f"    Sub-tile {sub_idx}/{len(subtiles)} in base tile {base_idx}: "
                f"{len(candidates_for_tile)} candidates (running total {len(all_candidates) + len(candidates_for_tile)})"
            )
            all_candidates.extend(candidates_for_tile)

            for item in candidates_for_tile:
                room_id = _extract_listing_room_id(item)
                if room_id and room_id not in seen_room_ids:
                    seen_room_ids.add(room_id)
                    unique_room_ids.append(room_id)

        blocked_subtiles = sum(1 for result in results_by_index.values() if result["rate_limited"])
        if blocked_subtiles == len(subtiles):
            cached_room_ids, cached_source = _load_best_cached_room_ids()
            if cached_room_ids:
                LAST_SEARCH_USED_CACHED_IDS = True
                print(
                    "Airbnb search endpoint is blocked or throttled; "
                    f"falling back to {len(cached_room_ids)} cached listing IDs from {cached_source}."
                )
                return all_candidates, cached_room_ids

    return all_candidates, unique_room_ids


def _has_saved_calendar(path: str) -> bool:
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception:
        return False
    if payload is None:
        return False
    if isinstance(payload, (list, dict)) and not payload:
        return False
    return True


def _load_cached_all_ids() -> list[str]:
    module_path = _all_ids_path()
    if not os.path.exists(module_path):
        return []

    spec = importlib.util.spec_from_file_location("cabins_all_ids", module_path)
    if spec is None or spec.loader is None:
        return []

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    room_ids = getattr(module, "ALL_IDS", [])
    if not isinstance(room_ids, list):
        return []
    return [str(room_id) for room_id in room_ids if room_id is not None]


def _load_room_ids_from_calendar_dir() -> list[str]:
    calendar_dir = _calendar_dir()
    if not os.path.isdir(calendar_dir):
        return []

    reserved_names = {"failed_ids.json", "failed_diagnostics.json", "summary.json"}
    room_ids = []
    for name in os.listdir(calendar_dir):
        if not name.lower().endswith(".json") or name in reserved_names:
            continue
        room_ids.append(os.path.splitext(name)[0])
    return sorted(room_ids)


def _load_best_cached_room_ids(selected_area: str = None) -> tuple[list[str], str]:
    if selected_area:
        sources = [
            (
                "Cabins\\search_results_all.json",
                _load_room_ids_from_search_results(selected_area=selected_area),
            ),
        ]
    else:
        sources = [
            ("Cabins\\calendar", _load_room_ids_from_calendar_dir()),
            ("Cabins\\all_ids.py", _load_cached_all_ids()),
            ("Cabins\\search_results_all.json", _load_room_ids_from_search_results()),
        ]

    best_source = ""
    best_room_ids: list[str] = []
    for source_name, room_ids in sources:
        if len(room_ids) > len(best_room_ids):
            best_source = source_name
            best_room_ids = room_ids

    return best_room_ids, best_source


def _fetch_calendar_for_room_id(
    room_id: str,
    start_date: date = None,
    end_date: date = None,
    proxy_url: str = "",
    api_key: str = None,
):
    start_date, end_date = _resolve_date_window(start_date, end_date)
    api_key = api_key or pyairbnb_api.get(proxy_url)
    calendar_payloads = []
    for month_start in _iter_month_starts(start_date, end_date):
        calendar_data = pyairbnb_calendarinfo.get(
            api_key,
            str(room_id),
            month_start.month,
            month_start.year,
            proxy_url,
        )
        if isinstance(calendar_data, list):
            calendar_payloads.extend(calendar_data)
        elif calendar_data is not None:
            calendar_payloads.append(calendar_data)
    return _merge_calendar_month_payloads(calendar_payloads)


def _filter_calendar_data_to_date_range(calendar_data, start_date: date, end_date: date):
    start_date, end_date = _resolve_date_window(start_date, end_date)
    filtered_months = []

    if not isinstance(calendar_data, list):
        raise ValueError(f"unexpected calendar payload type: {type(calendar_data).__name__}")

    for month_data in calendar_data:
        if not isinstance(month_data, dict):
            continue

        matching_days = [
            day
            for day in month_data.get("days", [])
            if _calendar_date_in_range(day, start_date, end_date)
        ]
        if not matching_days:
            continue

        month_copy = dict(month_data)
        month_copy["days"] = matching_days
        if isinstance(month_copy.get("conditionRanges"), list):
            month_copy["conditionRanges"] = [
                condition_range
                for condition_range in month_copy["conditionRanges"]
                if _condition_range_overlaps_window(condition_range, start_date, end_date)
            ]
        filtered_months.append(month_copy)

    if not filtered_months:
        raise ValueError(
            "calendar payload did not contain dates between "
            f"{start_date.isoformat()} and {end_date.isoformat()}"
        )

    return filtered_months


def _iter_calendar_day_payloads(calendar_data):
    if isinstance(calendar_data, dict):
        nested_calendar = calendar_data.get("calendar")
        if nested_calendar is not None:
            for day_payload in _iter_calendar_day_payloads(nested_calendar):
                yield day_payload
            return

        days = calendar_data.get("days")
        if isinstance(days, list):
            for day_payload in days:
                if isinstance(day_payload, dict):
                    yield day_payload
        return

    if isinstance(calendar_data, list):
        for month_data in calendar_data:
            for day_payload in _iter_calendar_day_payloads(month_data):
                yield day_payload


def _calendar_has_unavailable_day_in_range(calendar_data, start_date: date, end_date: date) -> bool:
    start_date, end_date = _resolve_date_window(start_date, end_date)
    for day_payload in _iter_calendar_day_payloads(calendar_data):
        if not _calendar_date_in_range(day_payload, start_date, end_date):
            continue
        if day_payload.get("available") is False:
            return True
    return False


def _saved_calendar_matches_unavailable_filter(path: str, start_date: date, end_date: date) -> bool:
    try:
        with open(path, "r", encoding="utf-8") as f:
            calendar_data = json.load(f)
    except Exception:
        return False
    return _calendar_has_unavailable_day_in_range(calendar_data, start_date, end_date)


def _clear_json_output_dir(output_dir: str):
    if not os.path.isdir(output_dir):
        return
    for name in os.listdir(output_dir):
        if not name.lower().endswith(".json"):
            continue
        path = os.path.join(output_dir, name)
        if os.path.isfile(path):
            os.remove(path)


def _save_calendars_for_room_ids(
    room_ids: list[str],
    output_dir: str,
    resume: bool = True,
    start_date: date = None,
    end_date: date = None,
    include_listing_details: bool = False,
    clear_output_dir: bool = False,
):
    start_date, end_date = _resolve_date_window(start_date, end_date)
    search_config = _build_airbnb_search_config(start_date, end_date)
    proxy_url = search_config["proxy_url"]
    room_ids = [str(room_id) for room_id in room_ids]

    if not room_ids:
        print("No room IDs supplied for calendar fetch.")
        return

    os.makedirs(output_dir, exist_ok=True)
    if clear_output_dir:
        _clear_json_output_dir(output_dir)

    failed_ids = []
    failure_details = {}
    saved_count = 0
    skipped_count = 0
    filtered_available_count = 0
    max_to_test = len(room_ids)
    kept_room_ids = []

    start_total = time.time()
    pending_jobs = []
    ordered_job_indices = []
    completed_results = {}
    for idx, room_id in enumerate(room_ids, start=1):
        out_path = os.path.join(output_dir, f"{room_id}.json")
        ordered_job_indices.append(idx)

        if resume and _has_saved_calendar(out_path):
            if _saved_calendar_matches_unavailable_filter(out_path, start_date, end_date):
                skipped_count += 1
                completed_results[idx] = {
                    "idx": idx,
                    "room_id": room_id,
                    "status": "skipped",
                }
                continue

        pending_jobs.append((idx, room_id, out_path))

    calendar_api_key = None
    if pending_jobs:
        try:
            calendar_api_key = pyairbnb_api.get(proxy_url)
        except Exception as error:
            print(f"WARNING: failed to fetch shared calendar API key; falling back to per-room lookup: {error}")

    import threading

    request_semaphore = threading.BoundedSemaphore(
        _bounded_worker_count(AIRBNB_CALENDAR_REQUEST_CONCURRENCY, len(pending_jobs))
    )
    rate_limit_lock = threading.Lock()
    next_calendar_request_time = 0.0
    adaptive_backoff_seconds = 0.0

    def _wait_for_calendar_request_slot() -> None:
        nonlocal next_calendar_request_time
        while True:
            with rate_limit_lock:
                now = time.time()
                wait_seconds = next_calendar_request_time - now
                if wait_seconds <= 0:
                    next_calendar_request_time = now
                    return
            time.sleep(min(wait_seconds, 1.0))

    def _increase_calendar_backoff(attempt: int) -> None:
        nonlocal adaptive_backoff_seconds, next_calendar_request_time
        with rate_limit_lock:
            base_delay = max(
                AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_SECONDS,
                AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_SECONDS * attempt,
            )
            if adaptive_backoff_seconds <= 0:
                adaptive_backoff_seconds = base_delay
            else:
                adaptive_backoff_seconds = min(
                    AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_CAP_SECONDS,
                    max(base_delay, adaptive_backoff_seconds * 1.5),
                )
            next_calendar_request_time = time.time() + adaptive_backoff_seconds

    def _decrease_calendar_backoff() -> None:
        nonlocal adaptive_backoff_seconds
        with rate_limit_lock:
            adaptive_backoff_seconds = max(
                0.0,
                adaptive_backoff_seconds - AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_SECONDS / 2.0,
            )

    def _process_room_calendar(job_idx: int, room_id: str, out_path: str) -> dict:
        t0 = time.time()
        last_error = None

        max_attempts = max(3, AIRBNB_CALENDAR_RATE_LIMIT_RETRIES)
        for attempt in range(1, max_attempts + 1):
            try:
                with request_semaphore:
                    _wait_for_calendar_request_slot()
                    calendar_data = _fetch_calendar_for_room_id(
                        room_id=str(room_id),
                        start_date=start_date,
                        end_date=end_date,
                        proxy_url=proxy_url,
                        api_key=calendar_api_key,
                    )

                if (isinstance(calendar_data, (list, dict)) and not calendar_data) or calendar_data is None:
                    raise ValueError("empty calendar payload")

                calendar_data = _filter_calendar_data_to_date_range(calendar_data, start_date, end_date)
                if not _calendar_has_unavailable_day_in_range(calendar_data, start_date, end_date):
                    if os.path.exists(out_path):
                        os.remove(out_path)
                    return {
                        "idx": job_idx,
                        "room_id": room_id,
                        "status": "filtered_available",
                        "elapsed": time.time() - t0,
                    }

                payload_to_save = calendar_data
                if include_listing_details:
                    details_data = get_airbnb_details(
                        room_id=room_id,
                        currency=search_config["currency"],
                        language=search_config["language"],
                        proxy_url=proxy_url,
                        check_in=search_config["check_in"],
                        check_out=search_config["check_out"],
                        include_calendar=False,
                    )
                    details_data["room_id"] = str(room_id)
                    details_data["calendar"] = calendar_data
                    details_data["start_date"] = start_date.isoformat()
                    details_data["end_date"] = end_date.isoformat()
                    payload_to_save = details_data

                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(payload_to_save, f, ensure_ascii=False, indent=2)

                _decrease_calendar_backoff()
                return {
                    "idx": job_idx,
                    "room_id": room_id,
                    "status": "saved",
                    "elapsed": time.time() - t0,
                    "out_path": out_path,
                }
            except Exception as e:
                last_error = e
                if _is_airbnb_rate_limited_error(e):
                    _increase_calendar_backoff(attempt)
                if attempt < max_attempts:
                    if _is_airbnb_rate_limited_error(e):
                        time.sleep(min(AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_CAP_SECONDS, max(1.0, adaptive_backoff_seconds)))
                    else:
                        time.sleep(float(attempt))

        return {
            "idx": job_idx,
            "room_id": room_id,
            "status": "failed",
            "elapsed": time.time() - t0,
            "error": str(last_error),
        }

    worker_count = _bounded_worker_count(AIRBNB_CALENDAR_WORKERS, len(pending_jobs))
    next_print_pointer = 0

    def _flush_ready_results() -> None:
        nonlocal next_print_pointer, saved_count, filtered_available_count
        while (
            next_print_pointer < len(ordered_job_indices)
            and ordered_job_indices[next_print_pointer] in completed_results
        ):
            ready_idx = ordered_job_indices[next_print_pointer]
            ready_result = completed_results.pop(ready_idx)
            next_print_pointer += 1

            if ready_result["status"] == "skipped":
                kept_room_ids.append(ready_result["room_id"])
                print(f"  [{ready_idx}/{max_to_test}] room_id {ready_result['room_id']}: skipped existing calendar")
                continue

            if ready_result["status"] == "saved":
                saved_count += 1
                kept_room_ids.append(ready_result["room_id"])
                print(
                    f"  [{ready_idx}/{max_to_test}] room_id {ready_result['room_id']}: "
                    f"{ready_result['elapsed']:.2f}s (saved to {ready_result['out_path']})"
                )
                continue

            if ready_result["status"] == "filtered_available":
                filtered_available_count += 1
                print(
                    f"  [{ready_idx}/{max_to_test}] room_id {ready_result['room_id']}: "
                    "skipped available calendar"
                )
                continue

            failed_ids.append(ready_result["room_id"])
            failure_details[ready_result["room_id"]] = ready_result["error"]
            print(
                f"  [{ready_idx}/{max_to_test}] room_id {ready_result['room_id']}: "
                f"FAILED after {ready_result['elapsed']:.2f}s -> {ready_result['error']}"
            )

    _flush_ready_results()

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {
            executor.submit(_process_room_calendar, idx, room_id, out_path): idx
            for idx, room_id, out_path in pending_jobs
        }
        for future in as_completed(futures):
            result = future.result()
            completed_results[result["idx"]] = result
            _flush_ready_results()

    _flush_ready_results()

    if failed_ids:
        failed_ids_path = os.path.join(output_dir, "failed_ids.json")
        with open(failed_ids_path, "w", encoding="utf-8") as f:
            json.dump(failed_ids, f, ensure_ascii=False, indent=2)

        failed_diagnostics_path = os.path.join(output_dir, "failed_diagnostics.json")
        with open(failed_diagnostics_path, "w", encoding="utf-8") as f:
            json.dump(failure_details, f, ensure_ascii=False, indent=2)

    summary_path = os.path.join(output_dir, "summary.json")
    summary = {
        "discovered_room_ids": max_to_test,
        "saved": saved_count,
        "skipped_existing": skipped_count,
        "filtered_available": filtered_available_count,
        "failed": len(failed_ids),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    total_elapsed = time.time() - start_total
    print(
        f"Total time for {max_to_test} get_calendar calls: {total_elapsed:.2f} seconds "
        f"(saved={saved_count}, skipped={skipped_count}, filtered_available={filtered_available_count}, failed={len(failed_ids)})"
    )
    summary["kept_room_ids"] = kept_room_ids
    return summary


def get_all_listing_ids_from_tiles(
    write_all_ids: bool = True,
    start_date: date = None,
    end_date: date = None,
    selected_area: str = None,
) -> list[str]:
    candidates, room_ids = _search_all_tile_candidates(
        start_date=start_date,
        end_date=end_date,
        selected_area=selected_area,
    )
    if write_all_ids and room_ids and not LAST_SEARCH_USED_CACHED_IDS:
        _persist_search_outputs(candidates, room_ids, selected_area)
        print(f"Wrote {len(room_ids)} room IDs to {_all_ids_path()}")
    return room_ids


def test(selected_area: str = None):
    search_result_sets = _search_and_persist_airbnb_layers(selected_area=selected_area)
    filtered_candidates = search_result_sets["filtered_candidates"]
    filtered_room_ids = search_result_sets["filtered_room_ids"]
    all_candidates = search_result_sets["all_candidates"]
    all_room_ids = search_result_sets["all_room_ids"]

    print(
        f"Total {len(filtered_candidates)} filtered places and {len(all_candidates)} all entries "
        f"from {_airbnb_area_label(selected_area)}, with "
        f"{len(filtered_room_ids)} filtered room IDs and {len(all_room_ids)} all-entry room IDs",
    )


def test_all_entries(selected_area: str = None, start_date: date = None, end_date: date = None):
    candidates, room_ids = _search_all_tile_candidates(
        start_date=start_date,
        end_date=end_date,
        selected_area=selected_area,
        include_all_entries=True,
    )
    if not candidates:
        print("No Airbnb entries with coordinates were discovered for all_entries.")
        return

    _, simplified_count = _persist_search_outputs(
        candidates,
        room_ids,
        selected_area,
        output_path=_all_entries_search_results_path(),
        metadata_path=_all_entries_metadata_path(),
        write_all_ids=False,
        layer_name=AIRBNB_ALL_ENTRIES_LAYER_NAME,
    )
    print(
        f"Total {len(candidates)} raw places from {_airbnb_area_label(selected_area)}, "
        f"saved {simplified_count} entries to all_entries",
    )


def get_10_listings(selected_area: str = None, start_date: date = None, end_date: date = None):
    """Return up to 10 room IDs (as strings) from the selected Airbnb area."""
    cached_room_ids = _load_room_ids_from_search_results(selected_area=selected_area)
    if cached_room_ids:
        return cached_room_ids[:10]

    room_ids = get_all_listing_ids_from_tiles(
        write_all_ids=False,
        start_date=start_date,
        end_date=end_date,
        selected_area=selected_area,
    )
    return room_ids[:10]


def get_calendar_for_listing(
    max_listings: int = None,
    resume: bool = True,
    room_ids: list[str] = None,
    start_date: date = None,
    end_date: date = None,
    selected_area: str = None,
):
    """
    Fetch calendar data for every unique listing discovered in the configured
    tiles and save one JSON file per room in Cabins\\calendar.
    """
    start_date, end_date = _resolve_date_window(start_date, end_date)

    candidates = None
    if room_ids is None:
        search_result_sets = _search_and_persist_airbnb_layers(
            start_date=start_date,
            end_date=end_date,
            selected_area=selected_area,
        )
        candidates = search_result_sets["filtered_candidates"]
        room_ids = search_result_sets["filtered_room_ids"]
    else:
        room_ids = [str(room_id) for room_id in room_ids]

    if max_listings is not None:
        room_ids = room_ids[:max(0, int(max_listings))]

    if not room_ids:
        print("No room IDs discovered from the configured tiles.")
        return

    summary = _save_calendars_for_room_ids(
        room_ids,
        _calendar_dir(),
        resume=resume,
        start_date=start_date,
        end_date=end_date,
    )
    if candidates is not None:
        _persist_unavailable_check_in_homes_layer(
            candidates,
            summary.get("kept_room_ids", []),
            selected_area,
        )


def test_100_listing_calendar(start_date: date = None, end_date: date = None, selected_area: str = None):
    """
    Fetch and save calendar data for a selected 3-day window plus full listing details for
    the first 50 listing IDs, writing one JSON file per listing into
    Cabins\\test_listing_calendars.
    """
    start_date, end_date = _resolve_date_window(start_date, end_date)

    room_ids = []
    if selected_area:
        room_ids = _load_room_ids_from_search_results(selected_area=selected_area)
    else:
        room_ids = _load_cached_all_ids()
    if not room_ids:
        room_ids = get_all_listing_ids_from_tiles(
            write_all_ids=True,
            start_date=start_date,
            end_date=end_date,
            selected_area=selected_area,
        )

    room_ids = room_ids[:50]
    if not room_ids:
        print("No room IDs available for test_100_listing_calendar.")
        return

    _save_calendars_for_room_ids(
        room_ids,
        _test_listing_calendars_dir(),
        resume=False,
        start_date=start_date,
        end_date=end_date,
        include_listing_details=True,
        clear_output_dir=True,
    )


def get_details_for_listing(selected_area: str = None):
    # Use same currency/proxy for all detail calls
    currency = "NOK"
    proxy_url = ""

    # Get up to 10 room IDs from the search helper
    room_ids = get_10_listings(selected_area=selected_area)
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
            data = get_airbnb_details(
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
        except (AirbnbListingNotFoundError, AirbnbDetailsParseError) as e:
            print(f"Skipping room_id {room_id}: {e}")
        except Exception as e:
            print(f"Skipping room_id {room_id}: {type(e).__name__}: {e}")


    # Save all simplified details to a JSON file in a single write
    with open("details_data_all.json", "w", encoding="utf-8") as f:
        json.dump(all_simplified, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(all_simplified)} listing details to details_data_all.json")


def extract_all_ids():
    """Read search_results_all.json and write all room_ids to Cabins/all_ids.py.

    The output file defines a Python list named ALL_IDS containing all
    room IDs as strings.
    """

    room_ids = _load_room_ids_from_search_results()
    if not room_ids:
        return

    output_path = _write_all_ids_module(room_ids)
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
    failure_details = {}

    # Variations that ACTUALLY matter
    guest_variants = [1, 2, 4]
    language_variants = ["no", "en"]
    currency_variants = ["NOK", "EUR"]

    # A valid future date window (important)
    start_date, end_date = _resolve_date_window()
    check_in = start_date.isoformat()
    check_out = end_date.isoformat()

    for room_id in failed_ids:
        print(f"\nTrying room_id {room_id}")
        success = False
        hard_failure = False

        for adults in guest_variants:
            if success or hard_failure:
                break

            for language in language_variants:
                if success or hard_failure:
                    break

                for currency in currency_variants:
                    try:
                        details = get_airbnb_details(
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

                    except AirbnbListingNotFoundError as e:
                        print(f"  ✖ failed (adults={adults}, lang={language}, cur={currency}): {e}")
                        failure_details[room_id] = str(e)
                        hard_failure = True
                        break
                    except AirbnbDetailsParseError as e:
                        print(f"  ✖ failed (adults={adults}, lang={language}, cur={currency}): {e}")
                        failure_details[room_id] = str(e)
                        hard_failure = True
                        break
                    except TypeError as e:
                        print(
                            f"  ✖ failed (adults={adults}, lang={language}, cur={currency}): "
                            f"{type(e).__name__}: {e}"
                        )
                        failure_details[room_id] = f"{type(e).__name__}: {e}"
                        time.sleep(0.3)
                    except Exception as e:
                        print(
                            f"  ✖ failed (adults={adults}, lang={language}, cur={currency}): "
                            f"{type(e).__name__}: {e}"
                        )
                        failure_details[room_id] = f"{type(e).__name__}: {e}"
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

        diagnostics_path = os.path.join("details", "permanently_failed_diagnostics.json")
        with open(diagnostics_path, "w", encoding="utf-8") as f:
            json.dump(failure_details, f, ensure_ascii=False, indent=2)

    print(
        f"\nDone. Success: {len(collected)}, "
        f"permanently failed: {len(permanently_failed)}"
    )


def _prompt_for_airbnb_area_and_window() -> tuple[str, date, date] | None:
    selected_area = _prompt_for_airbnb_area()
    if selected_area is None:
        return None

    selected_window = _prompt_for_airbnb_date_window()
    if selected_window is None:
        return None

    start_date, end_date = selected_window
    return selected_area, start_date, end_date


def main():
    mode = sys.argv[1].strip().lower() if len(sys.argv) > 1 else "details"

    if mode == "details":
        selected_area = _prompt_for_airbnb_area()
        if selected_area is None:
            return
        get_details_for_listing(selected_area=selected_area)
        return
    if mode == "failed-details":
        get_failed_details()
        return
    if mode == "calendar":
        selection = _prompt_for_airbnb_area_and_window()
        if selection is None:
            return
        selected_area, start_date, end_date = selection
        get_calendar_for_listing(start_date=start_date, end_date=end_date, selected_area=selected_area)
        return
    if mode in ("test-100-calendar", "test_100_listing_calendar"):
        selection = _prompt_for_airbnb_area_and_window()
        if selection is None:
            return
        selected_area, start_date, end_date = selection
        test_100_listing_calendar(start_date=start_date, end_date=end_date, selected_area=selected_area)
        return
    if mode == "search":
        selected_area = _prompt_for_airbnb_area()
        if selected_area is None:
            return
        test(selected_area=selected_area)
        return
    if mode in ("test-all-entries", "test_all_entries"):
        selected_area = _prompt_for_airbnb_area()
        if selected_area is None:
            return
        test_all_entries(selected_area=selected_area)
        return
    if mode == "extract-ids":
        extract_all_ids()
        return

    raise SystemExit(
        "Unknown mode. Use one of: details, failed-details, calendar, test-100-calendar, search, test-all-entries, extract-ids"
    )
    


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