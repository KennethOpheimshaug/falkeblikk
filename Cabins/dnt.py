from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Utils import paths


DNT_BOOKING_BASE_URL = "https://hyttebestilling.dnt.no"
DNT_BOOKING_INDEX_URL = f"{DNT_BOOKING_BASE_URL}/"
DNT_AVAILABILITY_API_URL = f"{DNT_BOOKING_BASE_URL}/api/booking/available-price"
DNT_RESULTS_JSON = paths.repo_path("Cabins", "dnt_cabins.json")
DNT_RESULTS_METADATA_JSON = paths.repo_path("Cabins", "dnt_cabins.meta.json")
DNT_UNAVAILABLE_RESULTS_JSON = paths.repo_path("Cabins", "unavailable_dnt.json")
DNT_UNAVAILABLE_RESULTS_METADATA_JSON = paths.repo_path("Cabins", "unavailable_dnt.meta.json")
DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_RETRIES = 3
DEFAULT_PROGRESS_INTERVAL = 25
NORWAYISH_LONGITUDE_RANGE = (-10.0, 40.0)
NORWAYISH_LATITUDE_RANGE = (50.0, 85.0)
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36"
    )
}

BOOTSTRAP_CABIN_PATTERN = re.compile(
    r'\\"label\\":\\"(?P<title>(?:[^"\\]|\\.)*?)\\",\\"value\\":(?P<cabin_id>\d+),\\"type\\":\\"cabin\\"',
    re.S,
)


@dataclass(frozen=True)
class CabinCoordinate:
    longitude: float
    latitude: float
    elevation: float | None


def _decode_text(value: str) -> str:
    return json.loads(f'"{value}"')


def _normalize_name(value: str) -> str:
    return " ".join(value.split()).strip().casefold()


def _parse_geojson_coordinates(raw_coordinates: str) -> CabinCoordinate | None:
    parts = [part.strip() for part in raw_coordinates.split(",")]
    if len(parts) < 2:
        return None

    try:
        longitude = float(parts[0])
        latitude = float(parts[1])
    except ValueError:
        return None

    if not (
        NORWAYISH_LONGITUDE_RANGE[0] <= longitude <= NORWAYISH_LONGITUDE_RANGE[1]
        and NORWAYISH_LATITUDE_RANGE[0] <= latitude <= NORWAYISH_LATITUDE_RANGE[1]
    ):
        return None

    elevation: float | None = None
    if len(parts) >= 3:
        try:
            elevation = float(parts[2])
        except ValueError:
            elevation = None

    return CabinCoordinate(longitude=longitude, latitude=latitude, elevation=elevation)


def build_booking_url(cabin_id: int | str) -> str:
    return f"{DNT_BOOKING_BASE_URL}/hytte/{cabin_id}"


def build_availability_url(cabin_id: int | str, start_date: date, end_date: date) -> str:
    return (
        f"{DNT_AVAILABILITY_API_URL}?cabinId={cabin_id}"
        f"&fromDate={start_date.isoformat()}&toDate={end_date.isoformat()}"
    )


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _load_json_records(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _extract_products_and_prices(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []

    data = payload.get("data")
    if isinstance(data, list):
        return [entry for entry in data if isinstance(entry, dict)]
    if isinstance(data, dict):
        products = data.get("productsAndPrices")
        if isinstance(products, list):
            return [entry for entry in products if isinstance(entry, dict)]
    return []


def _extract_faultstring(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""

    error = payload.get("error")
    if isinstance(error, dict):
        faultstring = error.get("faultstring")
        if faultstring:
            return str(faultstring).strip()

    message = payload.get("message")
    return str(message).strip() if message else ""


def _extract_data_dict(payload: Any) -> dict[str, Any]:
    data = payload.get("data") if isinstance(payload, dict) else None
    return data if isinstance(data, dict) else {}


def _classify_availability_payload(
    *,
    cabin: dict[str, Any],
    status_code: int,
    payload: Any,
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    products = _extract_products_and_prices(payload)
    data = _extract_data_dict(payload)
    faultstring = _extract_faultstring(payload)
    max_total_units = _to_int(data.get("maxTotalUnitsThatCanBeAvailable"))

    normalized_units: list[dict[str, Any]] = []
    for product in products:
        available = _to_int(product.get("available"))
        web_booking = product.get("webBooking")
        web_booking_name = web_booking.get("name") if isinstance(web_booking, dict) else ""
        normalized_units.append(
            {
                "available": available,
                "unit_name": str(product.get("unit_name") or product.get("product_name") or web_booking_name or "").strip(),
                "reason": str(product.get("reason") or "").strip(),
            }
        )

    available_units = [unit for unit in normalized_units if unit["available"] is not None and unit["available"] > 0]
    unavailable_units = [unit for unit in normalized_units if unit["available"] == 0]
    unknown_units = [unit for unit in normalized_units if unit["available"] is None]

    if normalized_units:
        if available_units and not unavailable_units and not unknown_units:
            return {
                "status": "available",
                "source": "productsAndPrices",
                "response_status_code": status_code,
            }
        if unavailable_units and not available_units and not unknown_units:
            first_unit = unavailable_units[0]
            return {
                "status": "unavailable",
                "source": "productsAndPrices",
                "response_status_code": status_code,
                "record": {
                    "cabin_id": str(cabin["cabin_id"]),
                    "name": str(cabin.get("name") or "").strip(),
                    "service_level": str(cabin.get("service_level") or "").strip(),
                    "booking_url": str(cabin.get("booking_url") or "").strip(),
                    "ut_url": str(cabin.get("ut_url") or "").strip(),
                    "coordinates": cabin.get("coordinates"),
                    "unit_name": first_unit["unit_name"],
                    "reason": first_unit["reason"] or faultstring,
                    "availability_source": "productsAndPrices",
                    "response_status_code": status_code,
                    "total_unit_count": len(normalized_units),
                    "available_unit_count": len(available_units),
                    "unavailable_unit_count": len(unavailable_units),
                    "from_date": start_date.isoformat(),
                    "to_date": end_date.isoformat(),
                },
            }
        if available_units:
            return {
                "status": "mixed",
                "source": "productsAndPrices",
                "response_status_code": status_code,
                "available_unit_count": len(available_units),
                "unavailable_unit_count": len(unavailable_units),
            }

    if not normalized_units and max_total_units == 0:
        return {
            "status": "unavailable",
            "source": "maxTotalUnitsThatCanBeAvailable",
            "response_status_code": status_code,
            "record": {
                "cabin_id": str(cabin["cabin_id"]),
                "name": str(cabin.get("name") or "").strip(),
                "service_level": str(cabin.get("service_level") or "").strip(),
                "booking_url": str(cabin.get("booking_url") or "").strip(),
                "ut_url": str(cabin.get("ut_url") or "").strip(),
                "coordinates": cabin.get("coordinates"),
                "unit_name": "",
                "reason": faultstring or "No reservable units were returned for the selected period.",
                "availability_source": "maxTotalUnitsThatCanBeAvailable",
                "response_status_code": status_code,
                "total_unit_count": 0,
                "available_unit_count": 0,
                "unavailable_unit_count": 0,
                "from_date": start_date.isoformat(),
                "to_date": end_date.isoformat(),
            },
        }

    if faultstring:
        return {
            "status": "unavailable",
            "source": "faultstring",
            "response_status_code": status_code,
            "record": {
                "cabin_id": str(cabin["cabin_id"]),
                "name": str(cabin.get("name") or "").strip(),
                "service_level": str(cabin.get("service_level") or "").strip(),
                "booking_url": str(cabin.get("booking_url") or "").strip(),
                "ut_url": str(cabin.get("ut_url") or "").strip(),
                "coordinates": cabin.get("coordinates"),
                "unit_name": "",
                "reason": faultstring,
                "availability_source": "faultstring",
                "response_status_code": status_code,
                "total_unit_count": len(normalized_units),
                "available_unit_count": len(available_units),
                "unavailable_unit_count": len(unavailable_units),
                "from_date": start_date.isoformat(),
                "to_date": end_date.isoformat(),
            },
        }

    return {
        "status": "unresolved",
        "source": "empty-response",
        "response_status_code": status_code,
        "reason": (
            f"Unable to classify availability payload for cabin {cabin['cabin_id']} "
            f"(status {status_code})."
        ),
    }


def extract_bootstrap_cabins_from_html(html: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    cabins_by_id: dict[str, dict[str, Any]] = {}
    duplicate_count = 0
    conflicting_duplicates = 0

    for match in BOOTSTRAP_CABIN_PATTERN.finditer(html):
        cabin_id = match.group("cabin_id")
        title = _decode_text(match.group("title")).strip()
        existing = cabins_by_id.get(cabin_id)
        if existing is None:
            cabins_by_id[cabin_id] = {
                "cabin_id": cabin_id,
                "title": title,
                "booking_url": build_booking_url(cabin_id),
                "ut_url": f"https://ut.no/hytte/{cabin_id}",
            }
            continue

        duplicate_count += 1
        if existing["title"] != title:
            conflicting_duplicates += 1

    cabins = sorted(cabins_by_id.values(), key=lambda record: int(record["cabin_id"]))
    return cabins, {
        "raw_matches": duplicate_count + len(cabins),
        "unique_cabins": len(cabins),
        "duplicate_count": duplicate_count,
        "conflicting_duplicates": conflicting_duplicates,
    }


def _current_cabin_pattern(cabin_id: int | str) -> re.Pattern[str]:
    return re.compile(
        rf'\\"ut_id\\":{re.escape(str(cabin_id))},\\"title\\":\\"(?P<title>(?:[^"\\]|\\.)*?)\\"'
        rf'.*?\\"geojson\\":\{{\\"type\\":\\"Point\\",\\"coordinates\\":\[(?P<coords>[^\]]+)\]\}}'
        rf'.*?\\"service_level\\":\\"(?P<service_level>(?:[^"\\]|\\.)*?)\\"',
        re.S,
    )


def extract_current_cabin_from_page_html(html: str, cabin_id: int | str) -> dict[str, Any] | None:
    match = _current_cabin_pattern(cabin_id).search(html)
    if match is None:
        return None

    coordinate = _parse_geojson_coordinates(match.group("coords"))
    if coordinate is None:
        return None

    return {
        "cabin_id": str(cabin_id),
        "title": _decode_text(match.group("title")).strip(),
        "service_level": _decode_text(match.group("service_level")).strip(),
        "coordinates": {
            "longitude": coordinate.longitude,
            "latitude": coordinate.latitude,
            "elevation": coordinate.elevation,
        },
    }


def _fetch_html(
    session: requests.Session,
    url: str,
    *,
    timeout_seconds: int,
    retries: int,
) -> str:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=timeout_seconds)
            response.raise_for_status()
            return response.text
        except requests.RequestException as error:
            last_error = error
            if attempt < retries:
                time.sleep(attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error


def _fetch_response(
    session: requests.Session,
    url: str,
    *,
    timeout_seconds: int,
    retries: int,
) -> requests.Response:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return session.get(url, timeout=timeout_seconds)
        except requests.RequestException as error:
            last_error = error
            if attempt < retries:
                time.sleep(attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error


def _write_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def fetch_verified_dnt_cabins(
    *,
    output_path: str = DNT_RESULTS_JSON,
    metadata_path: str = DNT_RESULTS_METADATA_JSON,
    limit: int | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
    progress_interval: int = DEFAULT_PROGRESS_INTERVAL,
) -> int:
    started_at = time.perf_counter()
    fetched_at = datetime.now(timezone.utc).isoformat()
    failures: list[dict[str, str]] = []

    with requests.Session() as session:
        session.headers.update(REQUEST_HEADERS)

        index_html = _fetch_html(
            session,
            DNT_BOOKING_INDEX_URL,
            timeout_seconds=timeout_seconds,
            retries=retries,
        )
        bootstrap_cabins, bootstrap_stats = extract_bootstrap_cabins_from_html(index_html)

        if bootstrap_stats["conflicting_duplicates"]:
            print(
                "❌ The booking index returned duplicate cabin ids with conflicting titles. "
                "Stopping before writing coordinates."
            )
            return 1

        if limit is not None:
            bootstrap_cabins = bootstrap_cabins[:limit]

        verified_cabins: list[dict[str, Any]] = []
        total_cabins = len(bootstrap_cabins)
        print(
            "Bootstrapped DNT cabins from booking index: "
            f"{bootstrap_stats['unique_cabins']} unique cabins "
            f"({bootstrap_stats['duplicate_count']} duplicate entries collapsed)."
        )
        if limit is not None:
            print(f"⚠️ Limiting verification to the first {total_cabins} cabin(s).")

        for index, bootstrap_cabin in enumerate(bootstrap_cabins, start=1):
            cabin_id = bootstrap_cabin["cabin_id"]
            booking_url = bootstrap_cabin["booking_url"]
            try:
                page_html = _fetch_html(
                    session,
                    booking_url,
                    timeout_seconds=timeout_seconds,
                    retries=retries,
                )
            except RuntimeError as error:
                failures.append({"cabin_id": cabin_id, "title": bootstrap_cabin["title"], "reason": str(error)})
                continue

            current_cabin = extract_current_cabin_from_page_html(page_html, cabin_id)
            if current_cabin is None:
                failures.append(
                    {
                        "cabin_id": cabin_id,
                        "title": bootstrap_cabin["title"],
                        "reason": "Current cabin block or valid map coordinates were not found in the cabin page.",
                    }
                )
                continue

            if _normalize_name(current_cabin["title"]) != _normalize_name(bootstrap_cabin["title"]):
                failures.append(
                    {
                        "cabin_id": cabin_id,
                        "title": bootstrap_cabin["title"],
                        "reason": (
                            "Booking index title and page title disagree "
                            f"('{bootstrap_cabin['title']}' != '{current_cabin['title']}')."
                        ),
                    }
                )
                continue

            verified_cabins.append(
                {
                    "cabin_id": cabin_id,
                    "name": current_cabin["title"],
                    "service_level": current_cabin["service_level"],
                    "booking_url": booking_url,
                    "ut_url": bootstrap_cabin["ut_url"],
                    "coordinates": current_cabin["coordinates"],
                }
            )

            if progress_interval and (index % progress_interval == 0 or index == total_cabins):
                print(f"Verified {index}/{total_cabins} DNT cabin page(s)...")

    duration_seconds = round(time.perf_counter() - started_at, 2)
    metadata = {
        "source_url": DNT_BOOKING_INDEX_URL,
        "fetched_at_utc": fetched_at,
        "input_count": total_cabins,
        "verified_count": len(verified_cabins),
        "failed_count": len(failures),
        "duration_seconds": duration_seconds,
        "output_path": output_path,
        "failures": failures,
    }
    _write_json(metadata_path, metadata)

    if failures:
        print(
            "❌ DNT verification stopped before writing the output JSON because "
            f"{len(failures)} cabin page(s) could not be verified."
        )
        print(f"   Failure details written to: {metadata_path}")
        return 1

    _write_json(output_path, verified_cabins)
    print(f"✅ Verified {len(verified_cabins)} DNT cabin coordinate(s) from cabin pages.")
    print(f"   Data file: {output_path}")
    print(f"   Metadata: {metadata_path}")
    return 0


def fetch_unavailable_dnt_cabins(
    *,
    source_path: str = DNT_RESULTS_JSON,
    output_path: str = DNT_UNAVAILABLE_RESULTS_JSON,
    metadata_path: str = DNT_UNAVAILABLE_RESULTS_METADATA_JSON,
    start_date: date | None = None,
    end_date: date | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
    progress_interval: int = DEFAULT_PROGRESS_INTERVAL,
) -> int:
    if not os.path.isfile(source_path):
        print(f"❌ Verified DNT source file not found: {source_path}")
        return 1

    records = _load_json_records(source_path)
    if not isinstance(records, list):
        print(f"❌ Expected a list of verified DNT cabins in {source_path}.")
        return 1

    resolved_start_date = start_date or date.today()
    resolved_end_date = end_date or (resolved_start_date + timedelta(days=1))
    started_at = time.perf_counter()
    fetched_at = datetime.now(timezone.utc).isoformat()

    unavailable_rows: list[dict[str, Any]] = []
    unresolved_rows: list[dict[str, Any]] = []
    available_count = 0
    mixed_count = 0
    fault_unavailable_count = 0

    with requests.Session() as session:
        session.headers.update(REQUEST_HEADERS)
        total_cabins = len(records)
        print(
            "Checking DNT availability for "
            f"{total_cabins} verified cabin(s) from {resolved_start_date.isoformat()} to {resolved_end_date.isoformat()}."
        )

        for index, cabin in enumerate(records, start=1):
            attempt = 0
            summary: dict[str, Any] | None = None
            last_reason = ""
            while attempt < 2:
                attempt += 1
                url = build_availability_url(cabin["cabin_id"], resolved_start_date, resolved_end_date)
                try:
                    response = _fetch_response(
                        session,
                        url,
                        timeout_seconds=timeout_seconds,
                        retries=retries,
                    )
                except RuntimeError as error:
                    last_reason = str(error)
                    summary = {
                        "status": "unresolved",
                        "source": "request-error",
                        "response_status_code": None,
                        "reason": last_reason,
                    }
                    if attempt < 2:
                        time.sleep(attempt)
                    continue

                try:
                    payload = response.json()
                except ValueError:
                    payload = {}

                summary = _classify_availability_payload(
                    cabin=cabin,
                    status_code=response.status_code,
                    payload=payload,
                    start_date=resolved_start_date,
                    end_date=resolved_end_date,
                )
                last_reason = str(summary.get("reason") or "")
                if summary["status"] != "unresolved":
                    break
                if attempt < 2:
                    time.sleep(attempt)

            if summary is None:
                summary = {
                    "status": "unresolved",
                    "source": "internal-error",
                    "response_status_code": None,
                    "reason": "No availability summary was produced.",
                }

            if summary["status"] == "available":
                available_count += 1
            elif summary["status"] == "mixed":
                mixed_count += 1
            elif summary["status"] == "unavailable":
                record = summary["record"]
                unavailable_rows.append(record)
                if record["availability_source"] == "faultstring":
                    fault_unavailable_count += 1
            else:
                unresolved_rows.append(
                    {
                        "cabin_id": str(cabin.get("cabin_id") or ""),
                        "name": str(cabin.get("name") or "").strip(),
                        "reason": last_reason or str(summary.get("reason") or "Unknown availability error."),
                        "response_status_code": summary.get("response_status_code"),
                        "availability_source": summary.get("source"),
                        "from_date": resolved_start_date.isoformat(),
                        "to_date": resolved_end_date.isoformat(),
                    }
                )

            if progress_interval and (index % progress_interval == 0 or index == total_cabins):
                print(f"Checked {index}/{total_cabins} DNT availability response(s)...")

    duration_seconds = round(time.perf_counter() - started_at, 2)
    metadata = {
        "source_path": source_path,
        "source_url": DNT_AVAILABILITY_API_URL,
        "fetched_at_utc": fetched_at,
        "from_date": resolved_start_date.isoformat(),
        "to_date": resolved_end_date.isoformat(),
        "input_count": len(records),
        "unavailable_count": len(unavailable_rows),
        "available_count": available_count,
        "mixed_count": mixed_count,
        "fault_unavailable_count": fault_unavailable_count,
        "unresolved_count": len(unresolved_rows),
        "duration_seconds": duration_seconds,
        "output_path": output_path,
        "unresolved": unresolved_rows,
    }

    _write_json(output_path, unavailable_rows)
    _write_json(metadata_path, metadata)

    print(
        "✅ DNT availability run completed: "
        f"{len(unavailable_rows)} unavailable, "
        f"{available_count} fully available, "
        f"{mixed_count} mixed, "
        f"{len(unresolved_rows)} unresolved."
    )
    print(f"   Data file: {output_path}")
    print(f"   Metadata: {metadata_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch DNT cabin coordinates from hyttebestilling pages and save verified results to JSON."
    )
    parser.add_argument("--output", dest="output_path", default=DNT_RESULTS_JSON)
    parser.add_argument("--metadata", dest="metadata_path", default=DNT_RESULTS_METADATA_JSON)
    parser.add_argument("--fetch-unavailable", dest="fetch_unavailable", action="store_true")
    parser.add_argument("--limit", dest="limit", type=int)
    parser.add_argument("--timeout", dest="timeout_seconds", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--retries", dest="retries", type=int, default=DEFAULT_RETRIES)
    parser.add_argument("--progress-interval", dest="progress_interval", type=int, default=DEFAULT_PROGRESS_INTERVAL)
    args = parser.parse_args(argv)

    if args.fetch_unavailable:
        output_path = args.output_path if args.output_path != DNT_RESULTS_JSON else DNT_UNAVAILABLE_RESULTS_JSON
        metadata_path = (
            args.metadata_path if args.metadata_path != DNT_RESULTS_METADATA_JSON else DNT_UNAVAILABLE_RESULTS_METADATA_JSON
        )
        return fetch_unavailable_dnt_cabins(
            source_path=DNT_RESULTS_JSON,
            output_path=output_path,
            metadata_path=metadata_path,
            timeout_seconds=args.timeout_seconds,
            retries=args.retries,
            progress_interval=args.progress_interval,
        )

    return fetch_verified_dnt_cabins(
        output_path=args.output_path,
        metadata_path=args.metadata_path,
        limit=args.limit,
        timeout_seconds=args.timeout_seconds,
        retries=args.retries,
        progress_interval=args.progress_interval,
    )


if __name__ == "__main__":
    raise SystemExit(main())
