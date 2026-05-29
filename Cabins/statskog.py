from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from typing import Any
from urllib.parse import urljoin
from urllib.request import Request, urlopen

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


STATSKOG_URL = "https://www.statskog.no/hytter-og-friluftsliv/hytter-koier-og-aremal"
STATSKOG_DETAIL_PATH = "/hytter-og-friluftsliv/hytter-koier-og-aremal/vis-{ref}"
DEFAULT_TIMEOUT_SECONDS = 60
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36"
    )
}
STATSKOG_MAP_PATTERN = re.compile(r'<cabins-component[^>]*\smap="([^"]+)"', re.S)


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _decode_map_json_text(raw_value: str) -> str:
    decoded = html.unescape(raw_value or "").strip()
    while decoded.startswith("{{") and decoded.endswith("}}"):
        decoded = decoded[1:-1]
    return decoded


def _normalize_specs(specs: Any) -> str:
    if not isinstance(specs, list):
        return ""

    parts: list[str] = []
    for spec in specs:
        if not isinstance(spec, dict):
            continue
        label = _as_text(spec.get("label")).strip()
        value = _as_text(spec.get("value")).strip()
        if label and value:
            parts.append(f"{label}: {value}")
        elif label:
            parts.append(label)
        elif value:
            parts.append(value)
    return " | ".join(parts)


def _select_image_url(attributes: dict[str, Any]) -> str:
    for key in ("imageLarge", "image", "imageSmall"):
        value = _as_text(attributes.get(key)).strip()
        if value:
            return value
    return ""


def _build_details_url(attributes: dict[str, Any]) -> str:
    absolute_url = _as_text(attributes.get("url")).strip()
    if absolute_url:
        return urljoin(STATSKOG_URL, absolute_url)

    ref = _as_text(attributes.get("ref")).strip()
    if ref:
        return urljoin(STATSKOG_URL, STATSKOG_DETAIL_PATH.format(ref=ref))
    return ""


def fetch_statskog_page_html(url: str = STATSKOG_URL, timeout: int = DEFAULT_TIMEOUT_SECONDS) -> str:
    request = Request(url, headers=REQUEST_HEADERS)
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def extract_statskog_map_payload(page_html: str) -> dict[str, Any]:
    match = STATSKOG_MAP_PATTERN.search(page_html or "")
    if not match:
        raise ValueError("Could not find the Statskog cabins-component map payload.")

    decoded_json = _decode_map_json_text(match.group(1))
    payload = json.loads(decoded_json)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected Statskog map payload to decode to an object, got {type(payload).__name__}")
    return payload


def extract_statskog_feature_rows(payload: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not isinstance(payload, dict):
        raise ValueError(f"Expected Statskog map payload to be a dict, got {type(payload).__name__}")

    layers = payload.get("layers")
    if not isinstance(layers, list):
        raise ValueError(f"Expected Statskog map payload to contain a layers list, got {type(layers).__name__}")

    rows: list[dict[str, Any]] = []
    seen_cabin_ids: set[str] = set()
    input_count = 0
    skipped_count = 0
    duplicate_cabin_ids = 0

    for layer in layers:
        if not isinstance(layer, dict):
            continue

        layer_id = _as_text(layer.get("id")).strip()
        for entry in layer.get("source") or []:
            input_count += 1
            if not isinstance(entry, dict):
                skipped_count += 1
                continue

            attributes = entry.get("attributes")
            geometry = entry.get("geometry")
            if not isinstance(attributes, dict) or not isinstance(geometry, dict):
                skipped_count += 1
                continue

            cabin_id_value = attributes.get("id")
            x = _to_float(geometry.get("x"))
            y = _to_float(geometry.get("y"))
            if cabin_id_value is None or x is None or y is None:
                skipped_count += 1
                continue

            cabin_id = str(cabin_id_value)
            if cabin_id in seen_cabin_ids:
                duplicate_cabin_ids += 1
                continue
            seen_cabin_ids.add(cabin_id)

            price = attributes.get("price") if isinstance(attributes.get("price"), dict) else {}
            rows.append(
                {
                    "cabin_id": cabin_id,
                    "ref": _as_text(attributes.get("ref")).strip(),
                    "name": _as_text(attributes.get("name")).strip(),
                    "category": _as_text(attributes.get("category")).strip(),
                    "county": _as_text(attributes.get("county")).strip(),
                    "municipality": _as_text(attributes.get("municipality")).strip(),
                    "source": _as_text(attributes.get("source")).strip(),
                    "details_url": _build_details_url(attributes),
                    "image_url": _select_image_url(attributes),
                    "price_label": _as_text(price.get("label")).strip(),
                    "price_value": _to_float(price.get("value")),
                    "specs": _normalize_specs(attributes.get("specs")),
                    "ingress": _as_text(attributes.get("ingress")).strip(),
                    "body": _as_text(attributes.get("body")).strip(),
                    "layer_id": layer_id,
                    "easting": x,
                    "northing": y,
                }
            )

    return rows, {
        "input_count": input_count,
        "feature_count": len(rows),
        "skipped_count": skipped_count,
        "duplicate_cabin_ids": duplicate_cabin_ids,
    }


def fetch_statskog_feature_rows(
    url: str = STATSKOG_URL,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    page_html = fetch_statskog_page_html(url=url, timeout=timeout)
    return extract_statskog_feature_rows(extract_statskog_map_payload(page_html))


def write_statskog_feature_rows(rows: list[dict[str, Any]], output_path: str) -> None:
    directory = os.path.dirname(output_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract Statskog cabin map features from the public Statskog page.")
    parser.add_argument("--url", default=STATSKOG_URL)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--output")
    args = parser.parse_args(argv)

    rows, stats = fetch_statskog_feature_rows(url=args.url, timeout=args.timeout)
    print(
        "Loaded Statskog cabins: "
        f"{stats['input_count']} entries, "
        f"{stats['feature_count']} unique coordinate rows, "
        f"{stats['duplicate_cabin_ids']} duplicates skipped, "
        f"{stats['skipped_count']} invalid rows skipped."
    )

    if args.output:
        write_statskog_feature_rows(rows, args.output)
        print(f"✅ Wrote Statskog cabin rows to {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
