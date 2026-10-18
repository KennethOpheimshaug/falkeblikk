from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import webbrowser
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from dotenv import load_dotenv, set_key

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from Utils import county_picker


ENV_PATH = REPO_ROOT / ".env"
OUTPUT_PATH = REPO_ROOT / "netatmo_results.json"
OUTPUT_META_PATH = REPO_ROOT / "netatmo_results.meta.json"
NETATMO_PUBLICDATA_STATE_PATH = REPO_ROOT / ".netatmo_publicdata_state.json"
NETATMO_PUBLIC_CANDIDATE_CACHE_PATH = REPO_ROOT / ".netatmo_public_candidates_cache.json"

NETATMO_PUBLICDATA_URL = "https://api.netatmo.com/api/getpublicdata"
NETATMO_STATIONSDATA_URL = "https://api.netatmo.com/api/getstationsdata"
NETATMO_MEASURE_URL = "https://api.netatmo.com/api/getmeasure"
NETATMO_AUTHORIZE_URL = "https://api.netatmo.com/oauth2/authorize"
NETATMO_OAUTH_TOKEN_URL = "https://api.netatmo.com/oauth2/token"

DEFAULT_NETATMO_REDIRECT_URI = "http://127.0.0.1:8765/netatmo/callback"
NETATMO_AUTH_STATE = "geosint-netatmo"
OWNED_STATION_SCOPE = "owned_or_favorite"
PUBLIC_STATION_SCOPE = "public"
NETATMO_PUBLIC_REQUEST_MAX_ATTEMPTS = max(
    1,
    int(os.getenv("NETATMO_PUBLIC_REQUEST_MAX_ATTEMPTS", os.getenv("NETATMO_PUBLIC_TILE_MAX_ATTEMPTS", "3"))),
)
NETATMO_PUBLIC_REQUEST_RETRY_BACKOFF_SECONDS = max(
    0.0,
    float(
        os.getenv(
            "NETATMO_PUBLIC_REQUEST_RETRY_BACKOFF_SECONDS",
            os.getenv("NETATMO_PUBLIC_TILE_RETRY_BACKOFF_SECONDS", "2.0"),
        )
    ),
)
NETATMO_PUBLIC_REQUEST_MAX_RETRY_DELAY_SECONDS = max(
    0.0,
    float(
        os.getenv(
            "NETATMO_PUBLIC_REQUEST_MAX_RETRY_DELAY_SECONDS",
            os.getenv("NETATMO_PUBLIC_TILE_MAX_RETRY_DELAY_SECONDS", "15.0"),
        )
    ),
)
NETATMO_PUBLIC_RATE_LIMIT_BLOCK_SECONDS = max(
    0,
    int(os.getenv("NETATMO_PUBLIC_RATE_LIMIT_BLOCK_SECONDS", "900")),
)
NETATMO_PUBLIC_CANDIDATE_CACHE_SECONDS = max(
    0,
    int(os.getenv("NETATMO_PUBLIC_CANDIDATE_CACHE_SECONDS", "86400")),
)


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _iso_utc_from_epoch(epoch: Any) -> str | None:
    try:
        return datetime.fromtimestamp(int(epoch), tz=UTC).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError, OSError):
        return None


def _format_utc_datetime(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parse_utc_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def _load_publicdata_state() -> dict[str, Any]:
    if not NETATMO_PUBLICDATA_STATE_PATH.exists():
        return {}
    try:
        with NETATMO_PUBLICDATA_STATE_PATH.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_publicdata_state(payload: dict[str, Any]) -> None:
    NETATMO_PUBLICDATA_STATE_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _clear_publicdata_rate_limit_block() -> None:
    state = _load_publicdata_state()
    if not state or "publicdata_blocked_until" not in state:
        return
    state.pop("publicdata_blocked_until", None)
    state.pop("publicdata_blocked_reason", None)
    if state:
        _save_publicdata_state(state)
        return
    try:
        NETATMO_PUBLICDATA_STATE_PATH.unlink()
    except FileNotFoundError:
        pass


def _set_publicdata_rate_limit_block(now: datetime | None = None) -> datetime:
    current_time = (now or datetime.now(UTC)).astimezone(UTC)
    blocked_until = current_time + timedelta(seconds=NETATMO_PUBLIC_RATE_LIMIT_BLOCK_SECONDS)
    state = _load_publicdata_state()
    existing_blocked_until = _parse_utc_datetime(state.get("publicdata_blocked_until"))
    if existing_blocked_until and existing_blocked_until > blocked_until:
        blocked_until = existing_blocked_until
    state["publicdata_blocked_until"] = _format_utc_datetime(blocked_until)
    state["publicdata_blocked_reason"] = "rate_limit"
    _save_publicdata_state(state)
    return blocked_until


def _get_publicdata_rate_limit_block(now: datetime | None = None) -> datetime | None:
    current_time = (now or datetime.now(UTC)).astimezone(UTC)
    blocked_until = _parse_utc_datetime(_load_publicdata_state().get("publicdata_blocked_until"))
    if blocked_until is None:
        return None
    if blocked_until <= current_time:
        _clear_publicdata_rate_limit_block()
        return None
    return blocked_until


def _load_public_candidate_cache() -> dict[str, Any]:
    if not NETATMO_PUBLIC_CANDIDATE_CACHE_PATH.exists():
        return {}
    try:
        with NETATMO_PUBLIC_CANDIDATE_CACHE_PATH.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_public_candidate_cache(payload: dict[str, Any]) -> None:
    NETATMO_PUBLIC_CANDIDATE_CACHE_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _public_candidate_cache_key(area_context: dict | None) -> str:
    return "all-supported-areas" if area_context is None else area_context["selected_area"]


def _cacheable_public_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cacheable: list[dict[str, Any]] = []
    for candidate in candidates:
        cached_candidate = dict(candidate)
        cached_candidate["fallback_measurement"] = None
        cached_candidate["fallback_measurement_endpoint"] = ""
        cacheable.append(cached_candidate)
    return cacheable


def _save_cached_public_candidates(
    area_context: dict | None,
    candidates: list[dict[str, Any]],
    *,
    now: datetime | None = None,
) -> None:
    cache = _load_public_candidate_cache()
    cache_key = _public_candidate_cache_key(area_context)
    cache.setdefault("areas", {})
    cache["areas"][cache_key] = {
        "selected_area": None if area_context is None else area_context["selected_area"],
        "label": None if area_context is None else area_context["label"],
        "cached_at": _format_utc_datetime((now or datetime.now(UTC)).astimezone(UTC)),
        "candidates": _cacheable_public_candidates(candidates),
    }
    _save_public_candidate_cache(cache)


def _get_cached_public_candidates(
    area_context: dict | None,
    *,
    now: datetime | None = None,
) -> tuple[list[dict[str, Any]] | None, datetime | None, bool]:
    cache = _load_public_candidate_cache()
    areas = cache.get("areas")
    if not isinstance(areas, dict):
        return None, None, False
    entry = areas.get(_public_candidate_cache_key(area_context))
    if not isinstance(entry, dict):
        return None, None, False
    cached_at = _parse_utc_datetime(entry.get("cached_at"))
    candidates = entry.get("candidates")
    if not isinstance(candidates, list):
        return None, cached_at, False
    is_fresh = False
    if cached_at is not None:
        age_seconds = ((now or datetime.now(UTC)).astimezone(UTC) - cached_at).total_seconds()
        is_fresh = age_seconds <= NETATMO_PUBLIC_CANDIDATE_CACHE_SECONDS
    return [dict(candidate) for candidate in candidates if isinstance(candidate, dict)], cached_at, is_fresh


def _describe_cached_at(cached_at: datetime | None) -> str:
    return "an unknown time" if cached_at is None else _format_utc_datetime(cached_at)


def _parse_rain_value(value: Any) -> float | None:
    if isinstance(value, list) and value:
        value = value[0]
    return _to_float(value)


def _extract_coordinates_from_place(place: Any) -> tuple[float | None, float | None, str | None]:
    if not isinstance(place, dict):
        return None, None, None

    location = place.get("location")
    if not (isinstance(location, list) and len(location) == 2):
        return None, None, None

    longitude = _to_float(location[0])
    latitude = _to_float(location[1])
    if latitude is None or longitude is None:
        return None, None, None

    country = _as_text(place.get("country")) or None
    if country and country != "NO":
        return None, None, None
    return latitude, longitude, country


def _extract_public_measurement_fallback(payload: dict[str, Any]) -> dict[str, Any] | None:
    rain_1h = _parse_rain_value(payload.get("rain_60min"))
    if rain_1h is None:
        rain_1h = _parse_rain_value(payload.get("rain_live"))
    rain_today = _parse_rain_value(payload.get("rain_24h"))
    if rain_1h is None and rain_today is None:
        return None

    timestamp = _iso_utc_from_epoch(payload.get("rain_timeutc"))
    if timestamp is None:
        return None

    return {
        "precipitation_mm": rain_1h,
        "rain_1h": rain_1h,
        "rain_today": rain_today,
        "timestamp": timestamp,
    }


def _extract_dashboard_measurement_fallback(payload: dict[str, Any]) -> dict[str, Any] | None:
    dashboard = payload.get("dashboard_data")
    if not isinstance(dashboard, dict):
        return None

    rain_1h = _parse_rain_value(dashboard.get("Rain"))
    if rain_1h is None:
        rain_1h = _parse_rain_value(dashboard.get("sum_rain_1"))
    rain_today = _parse_rain_value(dashboard.get("sum_rain_24"))
    if rain_today is None:
        rain_today = _parse_rain_value(dashboard.get("rain_24h"))
    timestamp = _iso_utc_from_epoch(dashboard.get("time_utc"))
    if (rain_1h is None and rain_today is None) or timestamp is None:
        return None

    return {
        "precipitation_mm": rain_1h,
        "rain_1h": rain_1h,
        "rain_today": rain_today,
        "timestamp": timestamp,
    }


def _build_candidate(
    *,
    station_id: Any,
    module_id: Any,
    latitude: float,
    longitude: float,
    station_scope: str,
    discovery_endpoint: str,
    station_name: str = "",
    module_name: str = "",
    fallback_measurement: dict[str, Any] | None = None,
    fallback_measurement_endpoint: str = "",
) -> dict[str, Any]:
    return {
        "station_id": _as_text(station_id),
        "module_id": _as_text(module_id),
        "station_name": station_name,
        "module_name": module_name,
        "station_scope": station_scope,
        "discovery_endpoint": discovery_endpoint,
        "fallback_measurement": fallback_measurement,
        "fallback_measurement_endpoint": fallback_measurement_endpoint,
        "coordinates": {"lat": latitude, "lon": longitude},
    }


def _candidate_key(candidate: dict[str, Any]) -> tuple[str, str]:
    return candidate["station_id"], candidate["module_id"]


def _candidate_priority(candidate: dict[str, Any]) -> tuple[int, int]:
    scope_priority = 1 if candidate.get("station_scope") == OWNED_STATION_SCOPE else 0
    fallback_priority = 1 if candidate.get("fallback_measurement") else 0
    return scope_priority, fallback_priority


def _netatmo_candidate_coords(candidate: object) -> tuple[float | None, float | None]:
    if not isinstance(candidate, dict):
        return None, None
    coordinates = candidate.get("coordinates")
    if not isinstance(coordinates, dict):
        return None, None
    return _to_float(coordinates.get("lat")), _to_float(coordinates.get("lon"))


def _filter_candidates_to_selected_area(candidates: list[dict[str, Any]], area_context: dict | None) -> list[dict[str, Any]]:
    if area_context is None:
        return list(candidates)
    return [
        candidate
        for candidate in candidates
        if county_picker.candidate_matches_selected_area(candidate, area_context, _netatmo_candidate_coords)
    ]


def _is_rain_module(module: dict[str, Any]) -> bool:
    module_type = _as_text(module.get("type")).upper()
    if module_type == "NAMODULE3":
        return True

    data_type = module.get("data_type")
    if isinstance(data_type, list):
        normalized = {_as_text(item).lower() for item in data_type}
        if "rain" in normalized or "sum_rain" in normalized:
            return True

    fallback = _extract_dashboard_measurement_fallback(module)
    return fallback is not None


def discover_public_station_candidates(station: dict[str, Any]) -> list[dict[str, Any]]:
    latitude, longitude, _country = _extract_coordinates_from_place(station.get("place"))
    if latitude is None or longitude is None:
        return []

    station_id = station.get("_id")
    station_name = _as_text(station.get("module_name") or station.get("station_name") or station.get("home_name"))
    measures = station.get("measures")
    if not isinstance(measures, dict):
        return []

    candidates: list[dict[str, Any]] = []
    for module_id, payload in measures.items():
        if not isinstance(payload, dict):
            continue
        if "rain_60min" not in payload and "rain_live" not in payload and "rain_24h" not in payload:
            continue

        candidates.append(
            _build_candidate(
                station_id=station_id,
                module_id=module_id,
                latitude=latitude,
                longitude=longitude,
                station_scope=PUBLIC_STATION_SCOPE,
                discovery_endpoint="getpublicdata",
                station_name=station_name,
                fallback_measurement=_extract_public_measurement_fallback(payload),
                fallback_measurement_endpoint="getpublicdata",
            )
        )
    return candidates


def discover_owned_station_candidates(device: dict[str, Any]) -> list[dict[str, Any]]:
    latitude, longitude, _country = _extract_coordinates_from_place(device.get("place"))
    if latitude is None or longitude is None:
        return []

    station_id = device.get("_id")
    station_name = _as_text(device.get("station_name") or device.get("module_name") or device.get("home_name"))
    modules = device.get("modules")
    if not isinstance(modules, list):
        return []

    candidates: list[dict[str, Any]] = []
    for module in modules:
        if not isinstance(module, dict) or not _is_rain_module(module):
            continue

        module_id = module.get("_id")
        if not module_id:
            continue

        module_place = module.get("place")
        if isinstance(module_place, dict):
            module_latitude, module_longitude, _country = _extract_coordinates_from_place(module_place)
            if module_latitude is not None and module_longitude is not None:
                latitude = module_latitude
                longitude = module_longitude

        candidates.append(
            _build_candidate(
                station_id=station_id,
                module_id=module_id,
                latitude=latitude,
                longitude=longitude,
                station_scope=OWNED_STATION_SCOPE,
                discovery_endpoint="getstationsdata",
                station_name=station_name,
                module_name=_as_text(module.get("module_name")),
                fallback_measurement=_extract_dashboard_measurement_fallback(module),
                fallback_measurement_endpoint="getstationsdata",
            )
        )
    return candidates


def _publicdata_bbox(area_context: dict | None) -> dict[str, float]:
    if area_context is not None:
        return dict(area_context["bbox"])

    combined_bbox = None
    for selected_area, _label, _counties in county_picker.COUNTY_AREA_CHOICES:
        area_bbox = county_picker.build_selected_area_context(selected_area)["bbox"]
        if combined_bbox is None:
            combined_bbox = dict(area_bbox)
            continue
        combined_bbox["min_lon"] = min(combined_bbox["min_lon"], area_bbox["min_lon"])
        combined_bbox["max_lon"] = max(combined_bbox["max_lon"], area_bbox["max_lon"])
        combined_bbox["min_lat"] = min(combined_bbox["min_lat"], area_bbox["min_lat"])
        combined_bbox["max_lat"] = max(combined_bbox["max_lat"], area_bbox["max_lat"])
    return combined_bbox or {}


def _publicdata_bounds(area_context: dict | None) -> dict[str, float]:
    bbox = _publicdata_bbox(area_context)
    return {
        "sw_lat": bbox["min_lat"],
        "sw_long": bbox["min_lon"],
        "ne_lat": bbox["max_lat"],
        "ne_long": bbox["max_lon"],
    }


def _is_retryable_public_request_error(exc: requests.RequestException) -> bool:
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True

    response = getattr(exc, "response", None)
    if response is None:
        return False

    return response.status_code in {429, 500, 502, 503, 504}


def _response_status_code(exc: requests.RequestException) -> int | None:
    response = getattr(exc, "response", None)
    if response is None:
        return None
    return getattr(response, "status_code", None)


def _is_rate_limit_error(exc: requests.RequestException) -> bool:
    return _response_status_code(exc) == 429


def _public_request_retry_delay(exc: requests.RequestException, attempt_number: int) -> float | None:
    response = getattr(exc, "response", None)
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                retry_after_seconds = max(0.0, float(retry_after))
                if retry_after_seconds > NETATMO_PUBLIC_REQUEST_MAX_RETRY_DELAY_SECONDS:
                    return None
                return retry_after_seconds
            except ValueError:
                pass
    return min(
        NETATMO_PUBLIC_REQUEST_MAX_RETRY_DELAY_SECONDS,
        NETATMO_PUBLIC_REQUEST_RETRY_BACKOFF_SECONDS * attempt_number,
    )


def _fetch_public_station_candidates_for_bounds(
    access_token: str,
    bounds: dict[str, float],
) -> list[dict[str, Any]]:
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {
        "lat_sw": bounds["sw_lat"],
        "lon_sw": bounds["sw_long"],
        "lat_ne": bounds["ne_lat"],
        "lon_ne": bounds["ne_long"],
        "required_data": "rain",
        "filter": "false",
    }
    for attempt_number in range(1, NETATMO_PUBLIC_REQUEST_MAX_ATTEMPTS + 1):
        try:
            response = requests.get(
                NETATMO_PUBLICDATA_URL,
                headers=headers,
                params=params,
                timeout=60,
            )
            response.raise_for_status()
            payload = response.json()
            body = payload.get("body")
            if not isinstance(body, list):
                return []

            candidates: list[dict[str, Any]] = []
            for station in body:
                if isinstance(station, dict):
                    candidates.extend(discover_public_station_candidates(station))
            return candidates
        except requests.RequestException as exc:
            should_retry = (
                not _is_auth_error(exc)
                and _is_retryable_public_request_error(exc)
                and attempt_number < NETATMO_PUBLIC_REQUEST_MAX_ATTEMPTS
            )
            if should_retry:
                delay_seconds = _public_request_retry_delay(exc, attempt_number)
                if delay_seconds is None:
                    should_retry = False
                else:
                    print(
                        f"Netatmo getpublicdata request failed on attempt "
                        f"{attempt_number}/{NETATMO_PUBLIC_REQUEST_MAX_ATTEMPTS}: {exc}. "
                        f"Retrying in {delay_seconds:.1f}s."
                    )
                    if delay_seconds > 0:
                        time.sleep(delay_seconds)
                    continue

            if _is_auth_error(exc) or not _is_retryable_public_request_error(exc):
                raise
            raise
    return []


def fetch_public_station_candidates(access_token: str, area_context: dict | None = None) -> list[dict[str, Any]]:
    cached_candidates, cached_at, cache_is_fresh = _get_cached_public_candidates(area_context)
    if cache_is_fresh and cached_candidates is not None:
        print(
            "Using cached Netatmo public station inventory from "
            f"{_describe_cached_at(cached_at)}."
        )
        return merge_station_candidates(cached_candidates)

    blocked_until = _get_publicdata_rate_limit_block()
    if blocked_until is not None:
        if cached_candidates is not None:
            print(
                "Using cached Netatmo public station inventory from "
                f"{_describe_cached_at(cached_at)} because live discovery is blocked until "
                f"{_format_utc_datetime(blocked_until)}."
            )
            return merge_station_candidates(cached_candidates)
        print(
            "Skipping Netatmo getpublicdata because live discovery is blocked until "
            f"{_format_utc_datetime(blocked_until)} and no cached station inventory exists."
        )
        return []

    bounds = _publicdata_bounds(area_context)
    print(
        "Querying Netatmo getpublicdata for "
        + (area_context["label"] if area_context else "all supported areas")
        + "."
    )

    try:
        candidates = _fetch_public_station_candidates_for_bounds(access_token, bounds)
    except requests.RequestException as exc:
        if _is_auth_error(exc):
            raise
        if _is_rate_limit_error(exc):
            blocked_until = _set_publicdata_rate_limit_block()
            if cached_candidates is not None:
                print(
                    "Netatmo public discovery hit rate limits. Using cached station inventory from "
                    f"{_describe_cached_at(cached_at)} until {_format_utc_datetime(blocked_until)}."
                )
                return merge_station_candidates(cached_candidates)
            print(
                "Netatmo public discovery hit rate limits and no cached station inventory exists. "
                f"Skipping public discovery until {_format_utc_datetime(blocked_until)}."
            )
            return []
        raise

    _clear_publicdata_rate_limit_block()

    candidates = _filter_candidates_to_selected_area(candidates, area_context)
    candidates = merge_station_candidates(candidates)
    _save_cached_public_candidates(area_context, candidates)
    return candidates


def fetch_owned_station_candidates(access_token: str, area_context: dict | None = None) -> list[dict[str, Any]]:
    headers = {"Authorization": f"Bearer {access_token}"}
    response = requests.get(
        NETATMO_STATIONSDATA_URL,
        headers=headers,
        params={"get_favorites": "true"},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    body = payload.get("body")
    if not isinstance(body, dict):
        return []

    devices = body.get("devices")
    if not isinstance(devices, list):
        return []

    candidates: list[dict[str, Any]] = []
    for device in devices:
        if isinstance(device, dict):
            candidates.extend(discover_owned_station_candidates(device))
    candidates = _filter_candidates_to_selected_area(candidates, area_context)
    return merge_station_candidates(candidates)


def merge_station_candidates(*candidate_groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for group in candidate_groups:
        for candidate in group:
            station_id = candidate.get("station_id")
            module_id = candidate.get("module_id")
            if not station_id or not module_id:
                continue
            key = _candidate_key(candidate)
            existing = merged.get(key)
            if existing is None or _candidate_priority(candidate) > _candidate_priority(existing):
                merged[key] = candidate
    return list(merged.values())


def _extract_latest_measurement(payload: dict[str, Any]) -> dict[str, Any] | None:
    body = payload.get("body")
    if not isinstance(body, dict) or not body:
        return None

    latest_timestamp = max(body, key=lambda item: int(item))
    precipitation = _parse_rain_value(body.get(latest_timestamp))
    timestamp = _iso_utc_from_epoch(latest_timestamp)
    if precipitation is None or timestamp is None:
        return None

    return {
        "precipitation_mm": precipitation,
        "rain_1h": precipitation,
        "timestamp": timestamp,
    }


def fetch_latest_measurement(access_token: str, station_id: str, module_id: str) -> dict[str, Any] | None:
    return _fetch_measurement(access_token, station_id, module_id, scale="1hour", data_type="rain")


def fetch_daily_measurement(access_token: str, station_id: str, module_id: str) -> dict[str, Any] | None:
    return _fetch_measurement(access_token, station_id, module_id, scale="1day", data_type="rain")


def _fetch_measurement(
    access_token: str,
    station_id: str,
    module_id: str,
    *,
    scale: str,
    data_type: str,
) -> dict[str, Any] | None:
    headers = {"Authorization": f"Bearer {access_token}"}
    response = requests.get(
        NETATMO_MEASURE_URL,
        headers=headers,
        params={
            "device_id": station_id,
            "module_id": module_id,
            "scale": scale,
            "type": data_type,
            "date_end": "last",
            "limit": "1",
            "optimize": "false",
            "real_time": "true",
        },
        timeout=60,
    )
    response.raise_for_status()
    return _extract_latest_measurement(response.json())


def fetch_netatmo_records(access_token: str, area_context: dict | None = None) -> list[dict[str, Any]]:
    public_candidates = fetch_public_station_candidates(access_token, area_context=area_context)
    blocked_until = _get_publicdata_rate_limit_block()

    owned_candidates: list[dict[str, Any]] = []
    if blocked_until is not None:
        print(
            "Skipping Netatmo getstationsdata until "
            f"{_format_utc_datetime(blocked_until)} because a rate-limit block is active."
        )
    else:
        try:
            owned_candidates = fetch_owned_station_candidates(access_token, area_context=area_context)
        except requests.RequestException as exc:
            if _is_auth_error(exc):
                raise
            if _is_rate_limit_error(exc):
                _set_publicdata_rate_limit_block()
            print(f"Netatmo getstationsdata request failed: {exc}. Continuing with public stations only.")

    candidates = merge_station_candidates(public_candidates, owned_candidates)
    records: list[dict[str, Any]] = []
    measure_hits = 0
    daily_hits = 0
    fallback_hits = 0

    for candidate in candidates:
        station_id = candidate["station_id"]
        module_id = candidate["module_id"]
        measurement = None
        daily_measurement = None
        measurement_endpoint = ""

        try:
            measurement = fetch_latest_measurement(access_token, station_id, module_id)
            if measurement is not None:
                measurement_endpoint = "getmeasure"
                measure_hits += 1
                try:
                    daily_measurement = fetch_daily_measurement(access_token, station_id, module_id)
                    if daily_measurement is not None:
                        daily_hits += 1
                except requests.RequestException as exc:
                    if _is_auth_error(exc):
                        raise
                    if _is_rate_limit_error(exc):
                        _set_publicdata_rate_limit_block()
        except requests.RequestException as exc:
            if _is_auth_error(exc):
                raise
            if _is_rate_limit_error(exc):
                _set_publicdata_rate_limit_block()

        if measurement is None:
            fallback = candidate.get("fallback_measurement")
            if not isinstance(fallback, dict):
                continue
            measurement = fallback
            measurement_endpoint = _as_text(candidate.get("fallback_measurement_endpoint"))
            fallback_hits += 1

        rain_1h = _to_float(measurement.get("rain_1h"))
        if rain_1h is None:
            rain_1h = _to_float(measurement.get("precipitation_mm"))

        rain_today = _to_float(measurement.get("rain_today"))
        if daily_measurement is not None:
            rain_today = _to_float(daily_measurement.get("precipitation_mm"))
        if rain_today is None:
            fallback = candidate.get("fallback_measurement")
            if isinstance(fallback, dict):
                rain_today = _to_float(fallback.get("rain_today"))

        records.append(
            {
                "source": "netatmo",
                "station_scope": candidate["station_scope"],
                "discovery_endpoint": candidate["discovery_endpoint"],
                "measurement_endpoint": measurement_endpoint,
                "station_id": station_id,
                "module_id": module_id,
                "station_name": candidate.get("station_name", ""),
                "module_name": candidate.get("module_name", ""),
                "precipitation_mm": measurement["precipitation_mm"],
                "rain_1h": rain_1h,
                "rain_today": rain_today,
                "timestamp": measurement["timestamp"],
                "coordinates": candidate["coordinates"],
            }
        )

    records.sort(key=lambda item: (item["station_scope"], item["station_id"], item["module_id"]))
    print(
        f"Netatmo workflow discovered {len(public_candidates)} public candidates and "
        f"{len(owned_candidates)} owned/favorite candidates; "
        f"{len(records)} records kept ({measure_hits} via getmeasure, {daily_hits} daily totals, {fallback_hits} via endpoint fallback)."
    )
    return records


def _persist_env_value(key: str, value: str) -> None:
    if not ENV_PATH.exists():
        return
    set_key(str(ENV_PATH), key, value)


def _persist_netatmo_tokens(access_token: str, refresh_token: str) -> None:
    if access_token:
        _persist_env_value("NETATMO_ACCESS_TOKEN", access_token)
    if refresh_token:
        _persist_env_value("NETATMO_REFRESH_TOKEN", refresh_token)


def _request_netatmo_token(grant_data: dict[str, str]) -> tuple[str, str]:
    client_id = os.getenv("NETATMO_CLIENT_ID", "").strip()
    client_secret = os.getenv("NETATMO_CLIENT_SECRET", "").strip()
    scope = os.getenv("NETATMO_SCOPE", "read_station").strip() or "read_station"
    if not client_id or not client_secret:
        return "", ""

    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": scope,
        **grant_data,
    }
    response = requests.post(NETATMO_OAUTH_TOKEN_URL, data=payload, timeout=60)
    response.raise_for_status()
    data = response.json()
    access_token = _as_text(data.get("access_token"))
    refresh_token = _as_text(data.get("refresh_token"))
    if access_token:
        _persist_netatmo_tokens(access_token, refresh_token)
    return access_token, refresh_token


def _request_netatmo_token_from_oauth() -> tuple[str, str]:
    refresh_token = os.getenv("NETATMO_REFRESH_TOKEN", "").strip()
    if refresh_token:
        return _request_netatmo_token(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            }
        )

    authorization_code = os.getenv("NETATMO_AUTHORIZATION_CODE", "").strip()
    redirect_uri = os.getenv("NETATMO_REDIRECT_URI", "").strip() or DEFAULT_NETATMO_REDIRECT_URI
    if authorization_code and redirect_uri:
        access_token, refreshed_token = _request_netatmo_token(
            {
                "grant_type": "authorization_code",
                "code": authorization_code,
                "redirect_uri": redirect_uri,
            }
        )
        if access_token:
            _persist_env_value("NETATMO_AUTHORIZATION_CODE", "")
        return access_token, refreshed_token
    return "", ""


def _resolve_netatmo_access_token() -> str:
    token = os.getenv("NETATMO_ACCESS_TOKEN", "").strip()
    if token:
        return token
    token, _refresh_token = _request_netatmo_token_from_oauth()
    return token


def _parse_netatmo_error(exc: requests.RequestException) -> tuple[int | None, str]:
    response = exc.response
    if response is None:
        return None, str(exc)
    try:
        payload = response.json()
    except ValueError:
        return None, response.text.strip() or str(exc)

    error = payload.get("error")
    if isinstance(error, dict):
        code = error.get("code")
        message = _as_text(error.get("message")) or _as_text(payload.get("error_description"))
        return int(code) if isinstance(code, int) else None, message or str(exc)
    return None, _as_text(payload.get("error_description")) or str(exc)


def _is_auth_error(exc: requests.RequestException) -> bool:
    response = exc.response
    if response is None:
        return False
    if response.status_code in {401, 403}:
        return True
    error_code, _message = _parse_netatmo_error(exc)
    return error_code in {2, 3}


def _missing_authorize_url_inputs() -> list[str]:
    missing: list[str] = []
    if not os.getenv("NETATMO_CLIENT_ID", "").strip():
        missing.append("NETATMO_CLIENT_ID")
    if not (os.getenv("NETATMO_REDIRECT_URI", "").strip() or DEFAULT_NETATMO_REDIRECT_URI):
        missing.append("NETATMO_REDIRECT_URI")
    return missing


def _build_netatmo_authorize_url() -> str:
    client_id = os.getenv("NETATMO_CLIENT_ID", "").strip()
    redirect_uri = os.getenv("NETATMO_REDIRECT_URI", "").strip() or DEFAULT_NETATMO_REDIRECT_URI
    scope = os.getenv("NETATMO_SCOPE", "read_station").strip() or "read_station"
    if not client_id or not redirect_uri:
        return ""

    return (
        NETATMO_AUTHORIZE_URL
        + "?"
        + urlencode(
            {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "scope": scope,
                "state": NETATMO_AUTH_STATE,
            }
        )
    )


def _has_oauth_grant_inputs() -> bool:
    if os.getenv("NETATMO_REFRESH_TOKEN", "").strip():
        return True
    authorization_code = os.getenv("NETATMO_AUTHORIZATION_CODE", "").strip()
    redirect_uri = os.getenv("NETATMO_REDIRECT_URI", "").strip() or DEFAULT_NETATMO_REDIRECT_URI
    return bool(authorization_code and redirect_uri)


def _capture_authorization_code_via_loopback(timeout_seconds: int = 240) -> str:
    redirect_uri = os.getenv("NETATMO_REDIRECT_URI", "").strip() or DEFAULT_NETATMO_REDIRECT_URI
    parsed = urlparse(redirect_uri)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port
    path = parsed.path or "/"
    authorize_url = _build_netatmo_authorize_url()
    if not authorize_url:
        missing = _missing_authorize_url_inputs()
        if missing:
            print("Missing " + " and ".join(missing) + " for Netatmo authorization.")
        return ""
    if port is None:
        print(f"Netatmo redirect URI must include an explicit port: {redirect_uri}")
        return ""

    result = {"code": "", "state": "", "error": ""}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            parsed_request = urlparse(self.path)
            if parsed_request.path != path:
                self.send_response(404)
                self.end_headers()
                return

            query = parse_qs(parsed_request.query)
            result["code"] = query.get("code", [""])[0]
            result["state"] = query.get("state", [""])[0]
            result["error"] = query.get("error", [""])[0]

            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            if result["code"]:
                self.wfile.write(b"Netatmo authorization received. You can close this window.")
            else:
                self.wfile.write(b"Netatmo authorization did not return a code. You can close this window.")

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    try:
        server = HTTPServer((host, port), CallbackHandler)
    except OSError as exc:
        print(f"Could not start Netatmo callback listener on {redirect_uri}: {exc}")
        return ""

    server.timeout = timeout_seconds
    print(f"Netatmo redirect URI: {redirect_uri}")
    print("If this redirect URI is not registered in your Netatmo app settings, add it first.")
    print(f"Authorize URL: {authorize_url}")
    if webbrowser.open(authorize_url):
        print("Opened Netatmo authorization page in your browser.")
    else:
        print("Could not open the browser automatically. Open the Authorize URL manually.")

    server_thread = threading.Thread(target=server.handle_request, daemon=True)
    server_thread.start()
    server_thread.join(timeout_seconds + 2)
    server.server_close()

    if result["error"]:
        print(f"Netatmo authorization failed: {result['error']}")
        return ""
    if result["state"] and result["state"] != NETATMO_AUTH_STATE:
        print("Netatmo authorization state did not match the expected value.")
        return ""

    code = result["code"].strip()
    if code:
        _persist_env_value("NETATMO_AUTHORIZATION_CODE", code)
    else:
        print("Timed out waiting for the Netatmo authorization callback.")
    return code


def _resolve_selected_area(selected_area_argument: str | None) -> str | None:
    if selected_area_argument:
        selected_area = county_picker.resolve_area_key(selected_area_argument)
        if selected_area is None:
            valid_choices = ", ".join(area_key for area_key, _label, _counties in county_picker.COUNTY_AREA_CHOICES)
            raise ValueError(f"Unknown Netatmo area '{selected_area_argument}'. Valid choices: {valid_choices}")
        print(f"Using Netatmo area: {county_picker.area_label(selected_area)}")
        return selected_area

    if not sys.stdin.isatty():
        raise ValueError("Netatmo area selection requires --area when stdin is not interactive.")

    return county_picker.prompt_for_county_area(title="Netatmo county picker", result_label="Using Netatmo area")

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export Netatmo precipitation data for a selected county area.")
    parser.add_argument("--authorize", action="store_true", help="Run the Netatmo OAuth browser flow.")
    parser.add_argument("--area", dest="selected_area", help="County area key or label to export.")
    args = parser.parse_args(argv)

    load_dotenv(ENV_PATH)
    if args.authorize:
        code = _capture_authorization_code_via_loopback()
        if not code:
            return 1
        access_token, _refresh_token = _request_netatmo_token_from_oauth()
        if access_token:
            print("Netatmo authorization completed and tokens were saved to .env.")
            return 0
        print("Netatmo authorization code was captured, but token exchange failed.")
        return 1

    try:
        selected_area = _resolve_selected_area(args.selected_area)
    except ValueError as exc:
        print(exc)
        return 1
    if not selected_area:
        return 1

    area_context = county_picker.build_selected_area_context(selected_area)

    access_token = _resolve_netatmo_access_token()
    records: list[dict[str, Any]] = []
    status = 0

    if access_token:
        try:
            records = fetch_netatmo_records(access_token, area_context=area_context)
        except requests.RequestException as exc:
            if _is_auth_error(exc):
                error_code, error_message = _parse_netatmo_error(exc)
                fresh_token, _refresh_token = _request_netatmo_token_from_oauth()
                if fresh_token and fresh_token != access_token:
                    try:
                        records = fetch_netatmo_records(fresh_token, area_context=area_context)
                    except requests.RequestException as retry_exc:
                        print(f"Netatmo request failed after OAuth retry: {retry_exc}.")
                        status = 1
                else:
                    if error_code == 2:
                        if _has_oauth_grant_inputs():
                            print("Netatmo access token is invalid and OAuth refresh/exchange did not return a new token.")
                        else:
                            print(
                                "Netatmo access token is invalid and no OAuth grant inputs are configured. "
                                "Run `python .\\Weather\\netatmo_precipitation.py --authorize` "
                                "or set NETATMO_REFRESH_TOKEN manually."
                            )
                            auth_url = _build_netatmo_authorize_url()
                            if auth_url:
                                print(f"Authorize URL: {auth_url}")
                            else:
                                missing = _missing_authorize_url_inputs()
                                if missing:
                                    print("Set " + " and ".join(missing) + " to generate an authorize URL.")
                    else:
                        print(f"Netatmo request failed: {error_message}.")
                    status = 1
            else:
                print(f"Netatmo request failed: {exc}.")
                status = 1
    else:
        status = 1
        print("Missing Netatmo access token and OAuth token request failed.")

    if not records:
        print("No Netatmo data was collected.")
        status = 1

    OUTPUT_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUTPUT_META_PATH.write_text(
        json.dumps(
            {
                "selected_area": selected_area,
                "selected_area_label": county_picker.area_label(selected_area),
                "exported_at": _format_utc_datetime(datetime.now(UTC)),
                "results_path": str(OUTPUT_PATH),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Saved {len(records)} records to {OUTPUT_PATH}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
