from __future__ import annotations

from datetime import datetime, timedelta, UTC
from pathlib import Path
import urllib.request
from urllib.error import URLError, HTTPError
import xml.etree.ElementTree as ET
import time

import requests

# download_all_images.py - vegvesen: laster ned 381 bilder.
# Dette laster ned 512 bilder.

BASE_DIR = Path(__file__).resolve().parent
SOURCE_FILE = BASE_DIR / "GetCCTVSiteTable.xml"
WEATHER_FILE = BASE_DIR / "GetMeasuredWeatherData.xml"
LATITUDE_THRESHOLD = 64.0
DATEX_BASE_URL = "https://datex-server-get-v3-1.atlas.vegvesen.no/datexapi"


# Minimal namespaces needed for XPath lookups while parsing the document.
PARSING_NAMESPACES = {
    "ns7": "http://datex2.eu/schema/3/cctvExtension",
    "ns8": "http://datex2.eu/schema/3/locationReferencing",
    "cmn": "http://datex2.eu/schema/3/common",
    "ns10": "http://datex2.eu/schema/3/roadTrafficData",
}


def load_root_from_source(source_path: Path) -> ET.Element:
    """Load the XML root element for the CCTV site table."""

    text = source_path.read_text(encoding="utf-8")
    xml_start = text.find("<")
    if xml_start == -1:
        raise ValueError(f"No XML content found in {source_path}")
    xml_content = text[xml_start:]
    return ET.fromstring(xml_content)


def collect_allowed_camera_metadata(root: ET.Element, max_latitude: float) -> list[dict[str, str]]:
    """Return camera metadata for entries with latitude at or below the threshold."""

    kept_records: list[dict[str, str]] = []

    for camera_list in root.findall(".//ns7:cctvCameraList", PARSING_NAMESPACES):
        records = list(camera_list.findall("ns7:cctvCameraMetadataRecord", PARSING_NAMESPACES))

        for record in records:
            latitude_element = record.find(
                ".//ns8:pointCoordinates/ns8:latitude",
                PARSING_NAMESPACES,
            )

            longitude_element = record.find(
                ".//ns8:pointCoordinates/ns8:longitude",
                PARSING_NAMESPACES,
            )

            if (
                latitude_element is None
                or latitude_element.text is None
                or longitude_element is None
                or longitude_element.text is None
            ):
                continue

            try:
                latitude = float(latitude_element.text)
            except ValueError:
                continue

            if latitude > max_latitude:
                continue

            url_element = record.find(
                "ns7:cctvStillImageService/ns7:stillImageUrl/cmn:urlLinkAddress",
                PARSING_NAMESPACES,
            )
            if url_element is not None and url_element.text:
                kept_records.append(
                    {
                        "url": url_element.text.strip(),
                        "lat": latitude_element.text.strip(),
                        "lon": longitude_element.text.strip(),
                    }
                )

    return kept_records


def build_camera_metadata(root: ET.Element) -> dict[str, dict[str, str]]:
    """Collect camera metadata keyed by site id."""

    metadata: dict[str, dict[str, str]] = {}

    for record in root.findall(".//ns7:cctvCameraMetadataRecord", PARSING_NAMESPACES):
        site_id_element = record.find("ns7:cctvCameraSiteId", PARSING_NAMESPACES)
        url_element = record.find(
            "ns7:cctvStillImageService/ns7:stillImageUrl/cmn:urlLinkAddress",
            PARSING_NAMESPACES,
        )

        lat_element = record.find(
            ".//ns8:pointCoordinates/ns8:latitude",
            PARSING_NAMESPACES,
        )
        lon_element = record.find(
            ".//ns8:pointCoordinates/ns8:longitude",
            PARSING_NAMESPACES,
        )

        if (
            site_id_element is None
            or not site_id_element.text
            or url_element is None
            or not url_element.text
            or lat_element is None
            or lon_element is None
            or not lat_element.text
            or not lon_element.text
        ):
            continue

        metadata[site_id_element.text.strip()] = {
            "url": url_element.text.strip(),
            "lat": lat_element.text.strip(),
            "lon": lon_element.text.strip(),
        }

    return metadata


def parse_iso_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def find_site_measurement_time(site_element: ET.Element) -> datetime | None:
    """Fallback measurement time defined for the whole site element."""

    time_element = site_element.find(
        "ns10:measurementTimeDefault/ns10:timeValue",
        PARSING_NAMESPACES,
    )

    return parse_iso_datetime(time_element.text if time_element is not None else None)


def find_physical_quantity_time(physical_element: ET.Element) -> datetime | None:
    """Measurement time defined for a specific physical quantity element."""

    time_element = physical_element.find(
        ".//ns10:measurementOrCalculationTime/ns10:timeValue",
        PARSING_NAMESPACES,
    )

    return parse_iso_datetime(time_element.text if time_element is not None else None)


def format_coordinate(value: str) -> str:
    try:
        return f"{float(value):.4f}"
    except ValueError:
        return value.strip()


def format_seconds(duration: float) -> int:
    return max(0, int(duration + 0.5))


def _load_datex_credentials() -> tuple[str | None, str | None]:
    """Return DATEX credentials parsed from the adjacent .env file."""

    dotenv_path = BASE_DIR.parent / ".env"
    if not dotenv_path.exists():
        return None, None

    user: str | None = None
    password: str | None = None

    for line in dotenv_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key == "DATEX_USER" and user is None:
            user = value
        elif key == "DATEX_PASS" and password is None:
            password = value

        if user is not None and password is not None:
            break

    return user, password


def download_datex_images() -> int:
    """Download CCTV stills and report timing; returns number of files saved."""

    start_time = time.perf_counter()
    root = load_root_from_source(SOURCE_FILE)
    camera_records = collect_allowed_camera_metadata(root, LATITUDE_THRESHOLD)

    project_root = BASE_DIR.parent
    destination_dir = project_root / "kamerakartet" / "vegvesen_images"
    destination_dir.mkdir(parents=True, exist_ok=True)

    downloaded: set[str] = set()
    saved_count = 0

    for record in camera_records:
        url = record.get("url")
        latitude = record.get("lat")
        longitude = record.get("lon")

        if not url or not latitude or not longitude:
            continue

        latitude_formatted = format_coordinate(latitude)
        longitude_formatted = format_coordinate(longitude)
        future_time = datetime.now(UTC) + timedelta(hours=1)
        formatted_time = future_time.strftime("%H%M")

        file_name = f"{latitude_formatted}_{longitude_formatted} - {formatted_time}.jpg"
        if file_name in downloaded:
            continue
        downloaded.add(file_name)

        output_path = destination_dir / file_name

        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                if response.status != 200:
                    print(f"Skipping {url} (status {response.status})")
                    continue
                data = response.read()
        except (HTTPError, URLError, TimeoutError) as exc:
            print(f"Failed to download {url}: {exc}")
            continue

        output_path.write_bytes(data)
        saved_count += 1

    duration = time.perf_counter() - start_time
    elapsed_seconds = format_seconds(duration)
    print(f"All images south of Trondheim: {saved_count} images took {elapsed_seconds} seconds")

    return saved_count


def percipitation() -> None:
    """Print precipitation measurements that report rain intensity."""

    start_time = time.perf_counter()

    if not WEATHER_FILE.exists():
        print(f"Weather data file not found: {WEATHER_FILE}")
        duration = time.perf_counter() - start_time
        elapsed_seconds = format_seconds(duration)
        print(f"Percipitation images: 0 images took {elapsed_seconds} seconds.")
        return

    root = load_root_from_source(WEATHER_FILE)

    results: list[tuple[str, float, datetime | None]] = []

    for site in root.findall(".//ns10:siteMeasurements", PARSING_NAMESPACES):
        site_ref = site.find("ns10:measurementSiteReference", PARSING_NAMESPACES)
        site_id = site_ref.get("id") if site_ref is not None else "UNKNOWN"

        site_default_time = find_site_measurement_time(site)

        for physical in site.findall("ns10:physicalQuantity", PARSING_NAMESPACES):
            intensity = physical.find(
                ".//cmn:precipitationIntensity/cmn:millimetresPerHourIntensity",
                PARSING_NAMESPACES,
            )

            if intensity is None or intensity.text is None:
                continue

            try:
                value = float(intensity.text)
            except ValueError:
                continue

            if value < 0.1:
                continue

            timestamp = find_physical_quantity_time(physical) or site_default_time
            results.append((site_id, value, timestamp))

    if not SOURCE_FILE.exists():
        print(f"CCTV data file not found: {SOURCE_FILE}")
        duration = time.perf_counter() - start_time
        elapsed_seconds = format_seconds(duration)
        print(f"Percipitation images: 0 images took {elapsed_seconds} seconds.")
        return

    camera_root = load_root_from_source(SOURCE_FILE)
    camera_metadata = build_camera_metadata(camera_root)

    filtered_results: list[tuple[str, float, datetime, dict[str, str]]] = []

    for site_id, value, timestamp in results:
        if timestamp is None:
            continue

        metadata = camera_metadata.get(site_id)
        if not metadata:
            continue

        latitude_text = metadata.get("lat")
        longitude_text = metadata.get("lon")
        if not latitude_text or not longitude_text:
            continue

        try:
            latitude_value = float(latitude_text)
        except ValueError:
            continue

        if latitude_value > LATITUDE_THRESHOLD:
            continue

        filtered_results.append((site_id, value, timestamp, metadata))

    print(f"Entries with perciputation: {len(filtered_results)}")

    downloaded_count = 0

    if filtered_results:
        project_root = BASE_DIR.parent
        destination_dir = project_root / "kamerakartet" / "nedbørsbilder_datex"
        destination_dir.mkdir(parents=True, exist_ok=True)
        downloaded: set[tuple[str, str]] = set()

        for site_id, _, timestamp, metadata in filtered_results:
            image_url = metadata.get("url")
            if not image_url:
                continue

            latitude = metadata.get("lat")
            longitude = metadata.get("lon")
            if not latitude or not longitude:
                continue

            formatted_time = timestamp.strftime("%H%M")
            dedupe_key = (site_id, formatted_time)
            if dedupe_key in downloaded:
                continue

            latitude_formatted = format_coordinate(latitude)
            longitude_formatted = format_coordinate(longitude)
            file_name = f"{latitude_formatted}_{longitude_formatted} - {formatted_time}.jpg"
            output_path = destination_dir / file_name

            try:
                with urllib.request.urlopen(image_url, timeout=30) as response:
                    if response.status != 200:
                        print(f"Skipping {image_url} (status {response.status})")
                        continue
                    image_data = response.read()
            except (HTTPError, URLError, TimeoutError) as exc:
                print(f"Failed to download {image_url}: {exc}")
                continue

            output_path.write_bytes(image_data)
            downloaded.add(dedupe_key)
            downloaded_count += 1

    duration = time.perf_counter() - start_time
    elapsed_seconds = format_seconds(duration)
    print(f"Percipitation images: {downloaded_count} images took {elapsed_seconds} seconds.")

def main() -> None:
    if not SOURCE_FILE.exists():
        raise FileNotFoundError(f"Source file not found: {SOURCE_FILE}")

    # root = load_root_from_source(SOURCE_FILE)
    # kept_records = collect_allowed_camera_metadata(root, LATITUDE_THRESHOLD)

    # if not kept_records:
    #     print("No CCTV still image URLs found below the latitude threshold.")
    #     return

    download_datex_images()


def update_data() -> None:
    """Refresh the weather measurements file from the DATEX API."""

    start_time = time.perf_counter()
    user, password = _load_datex_credentials()

    if not user or not password:
        print("DATEX credentials not found. Ensure DATEX_USER and DATEX_PASS are set.")
        duration = time.perf_counter() - start_time
        elapsed_seconds = format_seconds(duration)
        print(f"Update data: {elapsed_seconds} seconds")
        return

    auth = (user, password)

    def download_snapshot(endpoint: str, destination: Path, label: str) -> None:
        url = f"{DATEX_BASE_URL}/{endpoint.lstrip('/')}"

        try:
            response = requests.get(url, auth=auth, timeout=2)
        except requests.RequestException as exc:
            print(f"Failed to download {label}: {exc}")
            return

        if response.status_code != 200:
            print(f"Failed to download {label} (status {response.status_code}).")
            return

        destination.write_bytes(response.content)
        print(f"Updated {label} in {destination}.")

    download_snapshot("GetMeasuredWeatherData/pullsnapshotdata", WEATHER_FILE, "weather data")
    download_snapshot("GetCCTVSiteTable/pullsnapshotdata", SOURCE_FILE, "CCTV site table")

    duration = time.perf_counter() - start_time
    elapsed_seconds = format_seconds(duration)
    print(f"Update data: {elapsed_seconds} seconds")

if __name__ == "__main__":
    update_data()
    percipitation()
    main()
