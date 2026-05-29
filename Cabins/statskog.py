from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin
from urllib.request import Request, urlopen

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Utils.utils import prompt_for_date


STATSKOG_URL = "https://www.statskog.no/hytter-og-friluftsliv/hytter-koier-og-aremal#filter%C2%A4category;Hytteutleie"
STATSKOG_DETAIL_PATH = "/hytter-og-friluftsliv/hytter-koier-og-aremal/vis-{ref}"
DEFAULT_TIMEOUT_SECONDS = 60
STATSKOG_PICKER_FORMAT = "%d.%m.%Y"
STATSKOG_PICKER_DISPLAY = "DD.MM.YYYY"
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36"
    )
}
STATSKOG_MAP_PATTERN = re.compile(r'<cabins-component[^>]*\smap="([^"]+)"', re.S)
INATUR_DETAIL_JSON_PATTERN = re.compile(
    r"json\s*=\s*JSON\.parse\(JSON\.stringify\((\{.*?\})\)\);",
    re.S,
)
_TILBUD_ID_PATTERN = re.compile(r"/tilbud/([^/?#]+)")
_DRIFTSTATUS_PATTERN = re.compile(
    r'class="label">\s*Driftstatus\s*</div>\s*<div\s+class="value">\s*(.*?)\s*</div>',
    re.S,
)
_DIRECT_DETAILS_EXCLUDED_FROM_SPECS = {"Driftstatus", "Veibeskrivelse", "Buvettregler"}


class _StatskogDetailsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.details: dict[str, str] = {}
        self._recording: str | None = None
        self._pending_label: str | None = None
        self._parts: list[str] = []
        self._div_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._recording is None and tag == "div":
            class_name = dict(attrs).get("class") or ""
            class_names = set(class_name.split())
            if "label" in class_names:
                self._recording = "label"
                self._parts = []
                self._div_depth = 1
                return
            if "value" in class_names:
                self._recording = "value"
                self._parts = []
                self._div_depth = 1
                return

        if self._recording is not None:
            if tag == "div":
                self._div_depth += 1
            elif tag == "br":
                self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self._recording is None or tag != "div":
            return

        self._div_depth -= 1
        if self._div_depth != 0:
            return

        text = _normalize_statskog_text("".join(self._parts))
        if self._recording == "label":
            self._pending_label = text or None
        elif self._recording == "value" and self._pending_label and text:
            self.details[self._pending_label] = text
            self._pending_label = None

        self._recording = None
        self._parts = []

    def handle_data(self, data: str) -> None:
        if self._recording is not None:
            self._parts.append(data)


def _normalize_statskog_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def _merge_statskog_specs(existing_specs: str, details: dict[str, str]) -> str:
    spec_map: dict[str, str] = {}
    raw_parts: list[str] = []

    for part in (existing_specs or "").split("|"):
        cleaned = _normalize_statskog_text(part)
        if not cleaned:
            continue
        if ":" in cleaned:
            label, value = cleaned.split(":", 1)
            spec_map[_normalize_statskog_text(label)] = _normalize_statskog_text(value)
        else:
            raw_parts.append(cleaned)

    for label, value in details.items():
        if label in _DIRECT_DETAILS_EXCLUDED_FROM_SPECS:
            continue
        spec_map[_normalize_statskog_text(label)] = _normalize_statskog_text(value)

    merged_parts = raw_parts + [f"{label}: {value}" for label, value in spec_map.items() if value]
    return " | ".join(part for part in merged_parts if part)


def _append_statskog_body_section(existing_body: str, label: str, value: str) -> str:
    section = f"{label}: {value}"
    body = (existing_body or "").strip()
    if section in body:
        return body
    if not body:
        return section
    return f"{body}\n\n{section}"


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


def _extract_tilbud_id(details_url: str) -> str | None:
    match = _TILBUD_ID_PATTERN.search(details_url or "")
    return match.group(1) if match else None


def extract_kort_ids_from_html(page_html: str) -> list[str]:
    for match in INATUR_DETAIL_JSON_PATTERN.finditer(page_html or ""):
        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        kort_list = payload.get("kort")
        if not isinstance(kort_list, list) or not kort_list:
            continue
        ids = [
            str(k["id"])
            for k in kort_list
            if isinstance(k, dict) and k.get("id") is not None
        ]
        if ids:
            return ids
    return []


def fetch_kort_ids(details_url: str, timeout: int = DEFAULT_TIMEOUT_SECONDS) -> list[str]:
    page_html = fetch_statskog_page_html(url=details_url, timeout=timeout)
    return extract_kort_ids_from_html(page_html)


def fetch_cabin_availability_for_date(
    tilbud_id: str,
    kort_id: str,
    check_date: date,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> bool | None:
    """Return True if available, False if unavailable, None on error."""
    end_date = check_date + timedelta(days=1)
    from_str = f"{check_date.day}-{check_date.month}-{check_date.year}"
    to_str = f"{end_date.day}-{end_date.month}-{end_date.year}"
    url = (
        f"https://www.inatur.no/tilbud/{tilbud_id}/kort/{kort_id}"
        f"/tilgjengelighet/{from_str}/{to_str}"
    )
    try:
        request = Request(url, headers={**REQUEST_HEADERS, "Accept": "application/json"})
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read())
    except Exception:
        return None

    if not isinstance(data, list):
        return None

    target_dato_streng = f"{check_date.day}/{check_date.month}/{check_date.year}"
    for item in data:
        if isinstance(item, dict) and item.get("datoStreng") == target_dato_streng:
            antall = item.get("antall")
            if isinstance(antall, int):
                return antall >= 1

    if data and isinstance(data[0], dict):
        antall = data[0].get("antall")
        if isinstance(antall, int):
            return antall >= 1

    return None


def _progress_prefix(index: int | None, total: int | None) -> str:
    if index is None or total is None:
        return ""
    return f"[{index}/{total}] "


def extract_direct_statskog_details_from_html(page_html: str) -> dict[str, str]:
    parser = _StatskogDetailsParser()
    parser.feed(page_html or "")
    parser.close()
    return parser.details


def extract_driftstatus_from_html(page_html: str) -> str | None:
    """Return the Driftstatus value from a statskog.no cabin page, or None if absent."""
    details = extract_direct_statskog_details_from_html(page_html)
    driftstatus = details.get("Driftstatus")
    return _normalize_statskog_text(driftstatus or "") or None


def enrich_direct_statskog_row(row: dict[str, Any], page_html: str) -> dict[str, Any]:
    details = extract_direct_statskog_details_from_html(page_html)
    enriched = dict(row)

    driftstatus = details.get("Driftstatus")
    if driftstatus:
        enriched["driftstatus"] = driftstatus

    enriched["specs"] = _merge_statskog_specs(_as_text(row.get("specs")), details)

    for label in ("Veibeskrivelse", "Buvettregler"):
        value = details.get(label)
        if value:
            enriched["body"] = _append_statskog_body_section(_as_text(enriched.get("body")), label, value)

    return enriched


def _check_inatur_statskog_row(
    row: dict[str, Any],
    check_date: date,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    sleep_between: float = 0.3,
    print_func=print,
    progress_index: int | None = None,
    progress_total: int | None = None,
) -> dict[str, Any] | None:
    prefix = _progress_prefix(progress_index, progress_total)
    details_url = row["details_url"]
    tilbud_id = _extract_tilbud_id(details_url)
    if not tilbud_id:
        print_func(f"{prefix}⚠️ Could not extract tilbud_id from {details_url}")
        return None

    try:
        kort_ids = fetch_kort_ids(details_url, timeout=timeout)
    except Exception as exc:
        print_func(f"{prefix}⚠️ {row.get('name')}: failed to fetch kort IDs: {exc}")
        if sleep_between:
            time.sleep(sleep_between)
        return None

    if not kort_ids:
        print_func(f"{prefix}⚠️ {row.get('name')}: no kort IDs found")
        if sleep_between:
            time.sleep(sleep_between)
        return None

    if sleep_between:
        time.sleep(sleep_between)

    any_available = False
    checked_kort_ids: list[str] = []
    for kort_id in kort_ids:
        available = fetch_cabin_availability_for_date(tilbud_id, kort_id, check_date, timeout=timeout)
        if available is None:
            continue
        checked_kort_ids.append(kort_id)
        if available:
            any_available = True
            break
        if sleep_between and len(kort_ids) > 1:
            time.sleep(sleep_between)

    if sleep_between:
        time.sleep(sleep_between)

    if not checked_kort_ids:
        print_func(f"{prefix}⚠️ {row.get('name')}: could not check availability")
        return None

    if not any_available:
        unavailable_row = {
            **row,
            "check_date": check_date.strftime(STATSKOG_PICKER_FORMAT),
            "kort_id": checked_kort_ids[0],
        }
        print_func(f"{prefix}❌ {row.get('name')} — unavailable on {check_date}")
        return unavailable_row

    print_func(f"{prefix}✅ {row.get('name')} — available")
    return None


def _check_direct_statskog_row(
    row: dict[str, Any],
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    sleep_between: float = 0.3,
    print_func=print,
    progress_index: int | None = None,
    progress_total: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    prefix = _progress_prefix(progress_index, progress_total)
    details_url = row.get("details_url", "")
    name = row.get("name", details_url)

    try:
        page_html = fetch_statskog_page_html(url=details_url, timeout=timeout)
    except Exception as exc:
        print_func(f"{prefix}⚠️ {name}: failed to fetch page: {exc}")
        if sleep_between:
            time.sleep(sleep_between)
        return row, None

    enriched_row = enrich_direct_statskog_row(row, page_html)
    driftstatus = enriched_row.get("driftstatus")

    if sleep_between:
        time.sleep(sleep_between)

    if not driftstatus:
        print_func(f"{prefix}✅ {name} — open (no Driftstatus)")
        return enriched_row, None

    if driftstatus == "Tilgjengelig":
        print_func(f"{prefix}✅ {name} — {driftstatus}")
        return enriched_row, None

    print_func(f"{prefix}❌ {name} — {driftstatus}")
    return enriched_row, enriched_row


def fetch_unavailable_statskog_cabins(
    rows: list[dict[str, Any]],
    check_date: date,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    sleep_between: float = 0.3,
    print_func=print,
) -> list[dict[str, Any]]:
    """Check inatur-linked cabins for availability; return rows that are fully unavailable."""
    inatur_rows = [
        r for r in rows
        if r.get("source") == "inatur" and "inatur.no" in str(r.get("details_url", ""))
    ]
    unavailable: list[dict[str, Any]] = []
    total = len(inatur_rows)

    for idx, row in enumerate(inatur_rows, 1):
        unavailable_row = _check_inatur_statskog_row(
            row,
            check_date,
            timeout=timeout,
            sleep_between=sleep_between,
            print_func=print_func,
            progress_index=idx,
            progress_total=total,
        )
        if unavailable_row is not None:
            unavailable.append(unavailable_row)

    return unavailable


def fetch_unavailable_statskog_direct_cabins(
    rows: list[dict[str, Any]],
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    sleep_between: float = 0.3,
    print_func=print,
) -> list[dict[str, Any]]:
    """Check statskog.no-hosted (esri source) cabins via Driftstatus scraping."""
    esri_rows = [r for r in rows if r.get("source") == "esri"]
    unavailable: list[dict[str, Any]] = []
    total = len(esri_rows)

    for idx, row in enumerate(esri_rows, 1):
        enriched_row, unavailable_row = _check_direct_statskog_row(
            row,
            timeout=timeout,
            sleep_between=sleep_between,
            print_func=print_func,
            progress_index=idx,
            progress_total=total,
        )
        row.update(enriched_row)
        if unavailable_row is not None:
            unavailable.append(unavailable_row)

    return unavailable


def fetch_unavailable_statskog_rows(
    rows: list[dict[str, Any]],
    check_date: date,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    sleep_between: float = 0.3,
    print_func=print,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Check all extracted Statskog rows in one pass and return unavailable rows plus summary counts."""
    unavailable_rows: list[dict[str, Any]] = []
    preview_counts = {
        "inatur_rows": sum(
            1 for row in rows
            if row.get("source") == "inatur" and "inatur.no" in str(row.get("details_url", ""))
        ),
        "esri_rows": sum(1 for row in rows if row.get("source") == "esri"),
        "aremal_rows": sum(1 for row in rows if row.get("source") == "aremal"),
    }
    preview_counts["other_rows"] = len(rows) - sum(preview_counts.values())

    print_func(
        "Checking Statskog cabins: "
        f"{preview_counts['inatur_rows']} inatur, "
        f"{preview_counts['esri_rows']} direct statskog.no, "
        f"{preview_counts['aremal_rows']} åremål, "
        f"{preview_counts['other_rows']} other."
    )

    counts = {
        "inatur_rows": 0,
        "esri_rows": 0,
        "aremal_rows": 0,
        "other_rows": 0,
    }
    total = len(rows)

    for idx, row in enumerate(rows, 1):
        source = row.get("source")
        details_url = str(row.get("details_url", ""))
        prefix = _progress_prefix(idx, total)

        if source == "inatur" and "inatur.no" in details_url:
            counts["inatur_rows"] += 1
            unavailable_row = _check_inatur_statskog_row(
                row,
                check_date,
                timeout=timeout,
                sleep_between=sleep_between,
                print_func=print_func,
                progress_index=idx,
                progress_total=total,
            )
            if unavailable_row is not None:
                unavailable_rows.append(unavailable_row)
            continue

        if source == "esri":
            counts["esri_rows"] += 1
            enriched_row, unavailable_row = _check_direct_statskog_row(
                row,
                timeout=timeout,
                sleep_between=sleep_between,
                print_func=print_func,
                progress_index=idx,
                progress_total=total,
            )
            row.update(enriched_row)
            if unavailable_row is not None:
                unavailable_rows.append(unavailable_row)
            continue

        if source == "aremal":
            counts["aremal_rows"] += 1
            print_func(f"{prefix}ℹ️ {row.get('name')} — åremål entry, skipped (no day-by-day availability endpoint)")
            continue

        counts["other_rows"] += 1
        print_func(f"{prefix}ℹ️ {row.get('name') or details_url or row.get('cabin_id')} — unsupported source")

    print_func(
        "Processed Statskog entries: "
        f"{total} total, "
        f"{counts['inatur_rows'] + counts['esri_rows']} checked, "
        f"{counts['aremal_rows']} skipped åremål, "
        f"{counts['other_rows']} skipped other."
    )

    stats = {
        "total_rows": total,
        "inatur_rows": counts["inatur_rows"],
        "esri_rows": counts["esri_rows"],
        "aremal_rows": counts["aremal_rows"],
        "other_rows": counts["other_rows"],
        "checked_rows": counts["inatur_rows"] + counts["esri_rows"],
        "unavailable_rows": len(unavailable_rows),
    }
    return unavailable_rows, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract Statskog cabin map features from the public Statskog page.")
    parser.add_argument("--url", default=STATSKOG_URL)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--output")
    parser.add_argument("--date", help=f"Check availability for this date ({STATSKOG_PICKER_DISPLAY})")
    args = parser.parse_args(argv)

    rows, stats = fetch_statskog_feature_rows(url=args.url, timeout=args.timeout)
    print(
        "Loaded Statskog cabins: "
        f"{stats['input_count']} entries, "
        f"{stats['feature_count']} unique coordinate rows, "
        f"{stats['duplicate_cabin_ids']} duplicates skipped, "
        f"{stats['skipped_count']} invalid rows skipped."
    )

    check_date: date | None = None
    if args.date:
        try:
            check_date = datetime.strptime(args.date, STATSKOG_PICKER_FORMAT).date()
        except ValueError:
            print(f"❌ Invalid date format: {args.date!r}. Expected {STATSKOG_PICKER_FORMAT}")
            return 1
    else:
        selected = prompt_for_date(title="Statskog date picker", result_label="Checking availability for")
        if selected:
            check_date = datetime.strptime(selected, STATSKOG_PICKER_FORMAT).date()

    if check_date is not None:
        print(f"Checking Statskog cabin availability for {check_date}...")
        unavailable, availability_stats = fetch_unavailable_statskog_rows(rows, check_date, timeout=args.timeout)
        print(
            f"Found {availability_stats['unavailable_rows']} unavailable cabin(s) "
            f"after processing {availability_stats['total_rows']} Statskog entries."
        )

    if args.output:
        write_statskog_feature_rows(rows, args.output)
        print(f"✅ Wrote Statskog cabin rows to {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
