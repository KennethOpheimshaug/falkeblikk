from __future__ import annotations

import html
import json
import re
import time
from datetime import date, datetime, time as datetime_time, timedelta
from urllib.parse import urljoin

import requests

from Utils.utils import prompt_for_date

INATUR_BASE_URL = "https://www.inatur.no"
INATUR_SEARCH_URL = "https://www.inatur.no/internal/search"
INATUR_MAP_SERVICE_URL = "https://inatur.geodataonline.no/arcgis/rest/services/inatur/Open-Inatur/MapServer"
INATUR_MAP_SOURCE_WKID = 25833
INATUR_PICKER_FORMAT = "%d.%m.%Y"
INATUR_MAP_LAYER_IDS = (0, 5, 1, 2, 3, 4)
INATUR_MAP_QUERY_BATCH_SIZE = 25
INATUR_DETAIL_JSON_PATTERN = re.compile(
    r"json\s*=\s*JSON\.parse\(JSON\.stringify\((\{.*?\})\)\);",
    re.S,
)
INATUR_COORDINATE_PATTERNS = (
    re.compile(
        r"\bNord\s*([0-9]+(?:[.,][0-9]+)?)\b.*?\b(?:Øst|Ost|East)\s*([0-9]+(?:[.,][0-9]+)?)\b",
        re.I | re.S,
    ),
    re.compile(
        r"\b(?:Øst|Ost|East)\s*([0-9]+(?:[.,][0-9]+)?)\b.*?\bNord\s*([0-9]+(?:[.,][0-9]+)?)\b",
        re.I | re.S,
    ),
)


def _build_search_filters() -> str:
    return (
        '[{"felt":"type","sokeord":"hyttetilbud"},'
        '{"felt":"antallSenger","fra":1,"til":"*"},'
        '{"felt":"amenities","amenities":{"electricity":true,"cellularCoverage":true}}]'
    )


def _inatur_timestamp(value: datetime) -> str:
    return str(int(value.timestamp() * 1000))


def _build_inatur_params(*, start_date: date, end_date: date, available: bool, page: int = 0) -> dict[str, str | int]:
    return {
        "f": _build_search_filters(),
        "ledig": "true" if available else "false",
        "p": page,
    }


def _normalize_coordinate_value(value: str) -> float:
    return float(value.replace(",", "."))


def _strip_html_text(fragment: str | None) -> str:
    text = html.unescape(fragment or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _iter_inatur_detail_payloads(page_html: str):
    for match in INATUR_DETAIL_JSON_PATTERN.finditer(page_html):
        try:
            yield json.loads(match.group(1))
        except json.JSONDecodeError:
            continue


def _looks_like_inatur_detail_payload(payload: dict) -> bool:
    if not isinstance(payload, dict):
        return False
    if payload.get("class") == "hyttetilbud":
        return True
    return any(
        key in payload
        for key in ("kartId", "kartTilbudstype", "hyttedetaljer", "beliggenhet", "canonicalUrl", "url")
    )


def _extract_inatur_detail_payload(page_html: str) -> dict | None:
    for payload in _iter_inatur_detail_payloads(page_html):
        if _looks_like_inatur_detail_payload(payload):
            return payload
    return None


def _extract_inatur_offer_id(detail_payload: dict | None, detail_url: str | None = None) -> str | None:
    if isinstance(detail_payload, dict):
        for key in ("kartId", "id"):
            value = detail_payload.get(key)
            if value:
                return str(value)
    if not detail_url:
        return None
    match = re.search(r"/hytte/([0-9a-f]{24})(?:/|$)", detail_url, re.I)
    if match:
        return match.group(1)
    return None


def _iter_geometry_positions(coordinates):
    if not isinstance(coordinates, list) or not coordinates:
        return
    first_item = coordinates[0]
    if isinstance(first_item, (int, float)) and len(coordinates) >= 2:
        yield float(coordinates[0]), float(coordinates[1])
        return
    for part in coordinates:
        yield from _iter_geometry_positions(part)


def _geometry_to_inatur_coordinates(geometry: dict | None) -> dict[str, float] | None:
    if not isinstance(geometry, dict):
        return None
    x = geometry.get("x")
    y = geometry.get("y")
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return {
            "northing": round(float(y), 6),
            "easting": round(float(x), 6),
        }

    positions: list[tuple[float, float]] = []
    for key in ("points", "paths", "rings"):
        positions.extend(_iter_geometry_positions(geometry.get(key)))
    if not positions:
        return None

    eastings = [position[0] for position in positions]
    northings = [position[1] for position in positions]
    return {
        "northing": round((min(northings) + max(northings)) / 2, 6),
        "easting": round((min(eastings) + max(eastings)) / 2, 6),
    }


def _chunked(values: list[str], size: int):
    for index in range(0, len(values), size):
        yield values[index : index + size]


def _build_offer_id_where_clause(offer_ids: list[str]) -> str:
    escaped_ids = [offer_id.replace("'", "''") for offer_id in offer_ids if offer_id]
    if not escaped_ids:
        return "1=0"
    if len(escaped_ids) == 1:
        return f"tilbudsid='{escaped_ids[0]}'"
    joined_ids = ", ".join(f"'{offer_id}'" for offer_id in escaped_ids)
    return f"tilbudsid IN ({joined_ids})"


def fetch_inatur_map_coordinates_by_offer_ids(
    offer_ids: list[str],
    session: requests.Session | None = None,
) -> dict[str, dict[str, float]]:
    client = session or requests.Session()
    remaining_offer_ids = list(dict.fromkeys(str(offer_id) for offer_id in offer_ids if offer_id))
    resolved_coordinates: dict[str, dict[str, float]] = {}

    for layer_id in INATUR_MAP_LAYER_IDS:
        if not remaining_offer_ids:
            break

        unmatched_offer_ids: list[str] = []
        for offer_id_chunk in _chunked(remaining_offer_ids, INATUR_MAP_QUERY_BATCH_SIZE):
            response = client.get(
                f"{INATUR_MAP_SERVICE_URL}/{layer_id}/query",
                params={
                    "where": _build_offer_id_where_clause(offer_id_chunk),
                    "outFields": "tilbudsid,type,stedsnavn",
                    "returnGeometry": "true",
                    "f": "json",
                },
                timeout=30,
            )
            response.raise_for_status()

            features = response.json().get("features", [])
            matched_offer_ids: set[str] = set()
            for feature in features:
                attributes = feature.get("attributes") or {}
                offer_id = str(attributes.get("tilbudsid") or "").strip()
                coordinates = _geometry_to_inatur_coordinates(feature.get("geometry"))
                if not offer_id or coordinates is None:
                    continue
                resolved_coordinates[offer_id] = coordinates
                matched_offer_ids.add(offer_id)

            unmatched_offer_ids.extend(
                offer_id for offer_id in offer_id_chunk if offer_id not in matched_offer_ids
            )

        remaining_offer_ids = unmatched_offer_ids

    return resolved_coordinates


def _query_inatur_map_service_coordinates(
    offer_id: str,
    session: requests.Session | None = None,
) -> dict[str, float] | None:
    coordinates_by_id = fetch_inatur_map_coordinates_by_offer_ids([offer_id], session=session)
    return coordinates_by_id.get(offer_id)


def _extract_inatur_coordinates_from_text(text: str) -> dict[str, float] | None:
    for index, pattern in enumerate(INATUR_COORDINATE_PATTERNS):
        match = pattern.search(text)
        if not match:
            continue
        if index == 0:
            northing, easting = match.groups()
        else:
            easting, northing = match.groups()
        return {
            "northing": _normalize_coordinate_value(northing),
            "easting": _normalize_coordinate_value(easting),
        }
    return None


def extract_inatur_coordinates_from_html(
    page_html: str,
    *,
    detail_url: str | None = None,
    session: requests.Session | None = None,
) -> dict[str, float] | None:
    detail_payload = _extract_inatur_detail_payload(page_html)
    candidate_texts = []
    if detail_payload is not None:
        for field_name in ("veibeskrivelse", "nøkkelhenting", "nokkelhenting", "kortBeskrivelse", "detaljertBeskrivelse"):
            field_value = detail_payload.get(field_name)
            if isinstance(field_value, dict):
                candidate_texts.append(_strip_html_text(field_value.get("tekst")))
            elif isinstance(field_value, str):
                candidate_texts.append(_strip_html_text(field_value))
        hyttedetaljer = detail_payload.get("hyttedetaljer") or {}
        address = hyttedetaljer.get("address") if isinstance(hyttedetaljer, dict) else None
        if isinstance(address, dict):
            candidate_texts.append(
                _strip_html_text(
                    " ".join(str(address.get(part) or "") for part in ("adresselinje1", "postnummer", "poststed"))
                )
            )
    candidate_texts.append(_strip_html_text(page_html))

    for text in candidate_texts:
        coordinates = _extract_inatur_coordinates_from_text(text)
        if coordinates is not None:
            return coordinates

    offer_id = _extract_inatur_offer_id(detail_payload, detail_url)
    if offer_id:
        return _query_inatur_map_service_coordinates(offer_id, session=session)
    return None


def fetch_inatur_coordinates(detail_url: str, session: requests.Session | None = None) -> dict[str, float] | None:
    client = session or requests
    resolved_url = urljoin(INATUR_BASE_URL, detail_url)
    response = client.get(resolved_url, timeout=30)
    response.raise_for_status()
    return extract_inatur_coordinates_from_html(
        response.text,
        detail_url=detail_url,
        session=session,
    )


def _extract_inatur_listing(
    result: dict,
    *,
    include_coordinates: bool = False,
    session: requests.Session | None = None,
) -> dict:
    listing = {
        "id": result.get("id"),
        "type": result.get("type"),
        "tittel": result.get("tittel"),
        "url": result.get("url"),
        "fylker": result.get("fylker"),
        "antallSenger": result.get("antallSenger"),
        "winterDistanceFromRoadInKilometers": result.get("winterDistanceFromRoadInKilometers"),
        "summerDistanceFromRoadInKilometers": result.get("summerDistanceFromRoadInKilometers"),
        "thumbnailImageSrc": result.get("thumbnailImageSrc"),
    }
    if include_coordinates and listing.get("url"):
        listing["coordinates"] = fetch_inatur_coordinates(str(listing["url"]), session=session)
    return listing


def fetch_inatur_cabins(
    *,
    start_date: date,
    end_date: date,
    available: bool,
    include_coordinates: bool = False,
) -> list[dict]:
    extracted: list[dict] = []
    session = requests.Session() if include_coordinates else None
    page = 0
    while True:
        params = _build_inatur_params(
            start_date=start_date,
            end_date=end_date,
            available=available,
            page=page,
        )
        client = session or requests
        response = client.get(INATUR_SEARCH_URL, params=params)
        response.raise_for_status()
        results = response.json().get("resultat", [])
        if not results:
            break
        extracted.extend(
            _extract_inatur_listing(
                result,
                include_coordinates=include_coordinates,
                session=session,
            )
            for result in results
        )
        page += 1
    return extracted


def fetch_inatur_all_cabins(*, start_date: date, end_date: date, include_coordinates: bool = False) -> list[dict]:
    return fetch_inatur_cabins(
        start_date=start_date,
        end_date=end_date,
        available=False,
        include_coordinates=include_coordinates,
    )


def fetch_inatur_cabins_vacant(*, start_date: date, end_date: date, include_coordinates: bool = False) -> list[dict]:
    return fetch_inatur_cabins(
        start_date=start_date,
        end_date=end_date,
        available=True,
        include_coordinates=include_coordinates,
    )


def _subtract_cabins_by_id(all_cabins: list[dict], vacant_cabins: list[dict]) -> list[dict]:
    vacant_ids = {cabin.get("id") for cabin in vacant_cabins if cabin.get("id") is not None}
    return [cabin for cabin in all_cabins if cabin.get("id") not in vacant_ids]


def fetch_inatur_cabins_difference(*, start_date: date, end_date: date, include_coordinates: bool = False) -> list[dict]:
    all_cabins = fetch_inatur_all_cabins(start_date=start_date, end_date=end_date)
    vacant_cabins = fetch_inatur_cabins_vacant(start_date=start_date, end_date=end_date)
    difference = _subtract_cabins_by_id(all_cabins, vacant_cabins)
    if include_coordinates:
        difference = _attach_inatur_coordinates(difference)
    return difference


def _attach_inatur_coordinates(cabins: list[dict]) -> list[dict]:
    session = requests.Session()
    coordinates_by_offer_id = fetch_inatur_map_coordinates_by_offer_ids(
        [str(cabin.get("id") or "") for cabin in cabins],
        session=session,
    )
    enriched: list[dict] = []
    for cabin in cabins:
        updated_cabin = dict(cabin)
        offer_id = str(updated_cabin.get("id") or "")
        coordinates = coordinates_by_offer_id.get(offer_id)
        if coordinates is None:
            detail_url = updated_cabin.get("url")
            if detail_url:
                coordinates = fetch_inatur_coordinates(str(detail_url), session=session)
        updated_cabin["coordinates"] = coordinates
        enriched.append(updated_cabin)
    return enriched


def fetch_inatur_cabins_booked(*, start_date: date, end_date: date, include_coordinates: bool = False) -> list[dict]:
    start = time.perf_counter()
    all_cabins = fetch_inatur_all_cabins(start_date=start_date, end_date=end_date)
    vacant_cabins = fetch_inatur_cabins_vacant(start_date=start_date, end_date=end_date)
    booked = _subtract_cabins_by_id(all_cabins, vacant_cabins)
    if include_coordinates:
        booked = _attach_inatur_coordinates(booked)

    elapsed = time.perf_counter() - start
    print(len(all_cabins), len(vacant_cabins), len(booked))
    print(
        "fetch_inatur_cabins_booked() "
        f"for {start_date.isoformat()} -> {end_date.isoformat()} "
        f"took {elapsed:.2f} seconds"
    )
    print(json.dumps(booked, ensure_ascii=False, indent=2))
    return booked


def _prompt_inatur_start_date() -> date | None:
    selected_start = prompt_for_date(
        title="Inatur date picker",
        result_label="Using Inatur start date",
    )
    if not selected_start:
        return None
    return datetime.strptime(selected_start, INATUR_PICKER_FORMAT).date()


def main() -> None:
    start_date = _prompt_inatur_start_date()
    if start_date is None:
        return
    end_date = start_date + timedelta(days=1)
    print(f"Using Inatur window: {start_date.isoformat()} -> {end_date.isoformat()}")
    fetch_inatur_cabins_booked(
        start_date=start_date,
        end_date=end_date,
        include_coordinates=True,
    )


if __name__ == "__main__":
    main()