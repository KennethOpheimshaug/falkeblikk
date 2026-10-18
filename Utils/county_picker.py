from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from typing import Callable

from Utils import paths
from Utils.utils import clear_cli_screen, prompt_for_numeric_choice

try:
    import msvcrt  # type: ignore

    MSVCRT_AVAILABLE = True
except ImportError:
    msvcrt = None  # type: ignore
    MSVCRT_AVAILABLE = False


COUNTY_AREA_CHOICES = (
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
COUNTY_AREA_BY_KEY = {key: {"label": label, "counties": counties} for key, label, counties in COUNTY_AREA_CHOICES}


def normalize_area_name(value: str) -> str:
    return " ".join(str(value or "").replace("_", " ").split()).casefold()


def resolve_area_counties(selected_area: str) -> tuple[str, ...]:
    area_definition = COUNTY_AREA_BY_KEY.get(selected_area)
    if area_definition is None:
        raise ValueError(f"Unknown area: {selected_area}")
    return tuple(area_definition["counties"])


def area_label(selected_area: str | None) -> str:
    if not selected_area:
        return "All areas"
    return COUNTY_AREA_BY_KEY.get(selected_area, {}).get("label", selected_area)


def resolve_area_key(value: str | None) -> str | None:
    if not value:
        return None
    raw_value = str(value).strip()
    if raw_value in COUNTY_AREA_BY_KEY:
        return raw_value

    normalized = normalize_area_name(raw_value)
    for area_key, definition in COUNTY_AREA_BY_KEY.items():
        if normalize_area_name(area_key) == normalized or normalize_area_name(definition["label"]) == normalized:
            return area_key
    return None


def _display_county_area_menu(options: list[str], selected_index: int, *, title: str, print_func=print) -> None:
    clear_cli_screen()
    print_func(title)
    print_func("=" * 50)
    print_func("Choose an area of interest:")
    print_func("")

    for index, option in enumerate(options):
        if index == selected_index:
            print_func(f"  ► {option} ◄")
        else:
            print_func(f"    {option}")

    print_func("")
    print_func("Use ↑/↓ arrow keys to navigate, Enter to confirm, Esc to go back.")


def _prompt_for_county_area_with_arrows(*, title: str, result_label: str, print_func=print) -> str | None:
    options = [label for _area_key, label, _counties in COUNTY_AREA_CHOICES]
    selected_index = 0

    while True:
        _display_county_area_menu(options, selected_index, title=title, print_func=print_func)
        key = msvcrt.getch()
        if key in (b"\x00", b"\xe0"):
            key = msvcrt.getch()
            if key == b"H":
                selected_index = (selected_index - 1) % len(options)
            elif key == b"P":
                selected_index = (selected_index + 1) % len(options)
            continue

        if key in (b"\r", b"\n"):
            selected_area, label, _counties = COUNTY_AREA_CHOICES[selected_index]
            clear_cli_screen()
            print_func(f"{result_label}: {label}")
            return selected_area

        if key == b"\x1b":
            print_func("Going back.")
            return None


def prompt_for_county_area(*, title: str = "County picker", result_label: str = "Using area", input_func=input, print_func=print) -> str | None:
    if (
        input_func is input
        and print_func is print
        and os.name == "nt"
        and MSVCRT_AVAILABLE
        and sys.stdin.isatty()
    ):
        return _prompt_for_county_area_with_arrows(title=title, result_label=result_label, print_func=print_func)

    print_func(title)
    for index, (_area_key, label, _counties) in enumerate(COUNTY_AREA_CHOICES, start=1):
        print_func(f"  {index}. {label}")

    selected_index = prompt_for_numeric_choice(
        "Area",
        minimum=1,
        maximum=len(COUNTY_AREA_CHOICES),
        default=1,
        allow_back=True,
        input_func=input_func,
        print_func=print_func,
    )
    if selected_index is None:
        print_func("Going back.")
        return None

    selected_area, label, _counties = COUNTY_AREA_CHOICES[selected_index - 1]
    print_func(f"{result_label}: {label}")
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
def load_county_geometries() -> dict[str, dict]:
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

        county_geometries[normalize_area_name(county_name)] = {
            "name": str(county_name),
            "geometry": geometry,
            "bbox": _geometry_bbox(geometry),
        }
    return county_geometries


@lru_cache(maxsize=None)
def build_selected_area_context(selected_area: str) -> dict:
    selected_counties = resolve_area_counties(selected_area)
    county_geometries = load_county_geometries()

    selected_geometries = []
    bbox = None
    for county_name in selected_counties:
        county_entry = county_geometries.get(normalize_area_name(county_name))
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
        "label": area_label(selected_area),
        "counties": selected_counties,
        "county_geometries": tuple(selected_geometries),
        "bbox": bbox,
    }


def bbox_contains_point(bbox: dict | None, latitude: float, longitude: float) -> bool:
    if not bbox:
        return True
    return bbox["min_lat"] <= latitude <= bbox["max_lat"] and bbox["min_lon"] <= longitude <= bbox["max_lon"]


def area_contains_point(area_context: dict | None, latitude: float, longitude: float) -> bool:
    if area_context is None:
        return True
    if not bbox_contains_point(area_context["bbox"], latitude, longitude):
        return False

    for county_geometry in area_context["county_geometries"]:
        if not bbox_contains_point(county_geometry["bbox"], latitude, longitude):
            continue
        if _geometry_contains_point(county_geometry["geometry"], longitude, latitude):
            return True
    return False


def tile_overlaps_bbox(tile: dict, bbox: dict | None) -> bool:
    if not bbox:
        return True
    return not (
        tile["ne_long"] < bbox["min_lon"]
        or tile["sw_long"] > bbox["max_lon"]
        or tile["ne_lat"] < bbox["min_lat"]
        or tile["sw_lat"] > bbox["max_lat"]
    )


def candidate_matches_selected_area(
    item: object,
    area_context: dict | None,
    coord_getter: Callable[[object], tuple[float | None, float | None]],
) -> bool:
    if area_context is None:
        return True

    latitude, longitude = coord_getter(item)
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return False
    return area_contains_point(area_context, latitude, longitude)


def subdivide_tile(tile: dict) -> list[dict]:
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
    if steps_per_axis <= 1:
        return [dict(tile)]

    lat_step = (tile["ne_lat"] - tile["sw_lat"]) / steps_per_axis
    long_step = (tile["ne_long"] - tile["sw_long"]) / steps_per_axis

    subtiles = []
    for lat_index in range(steps_per_axis):
        for long_index in range(steps_per_axis):
            sw_lat = tile["sw_lat"] + lat_index * lat_step
            ne_lat = tile["sw_lat"] + (lat_index + 1) * lat_step
            sw_long = tile["sw_long"] + long_index * long_step
            ne_long = tile["sw_long"] + (long_index + 1) * long_step
            subtiles.append(
                {
                    "sw_lat": sw_lat,
                    "sw_long": sw_long,
                    "ne_lat": ne_lat,
                    "ne_long": ne_long,
                }
            )
    return subtiles


@lru_cache(maxsize=None)
def build_supported_area_base_tiles(*, tile_rows: int = 4, tile_cols: int = 4) -> tuple[dict, ...]:
    area_bbox = None
    for area_key, _label, counties in COUNTY_AREA_CHOICES:
        area_context = build_selected_area_context(area_key)
        bbox = area_context["bbox"]
        if area_bbox is None:
            area_bbox = dict(bbox)
        else:
            area_bbox["min_lon"] = min(area_bbox["min_lon"], bbox["min_lon"])
            area_bbox["max_lon"] = max(area_bbox["max_lon"], bbox["max_lon"])
            area_bbox["min_lat"] = min(area_bbox["min_lat"], bbox["min_lat"])
            area_bbox["max_lat"] = max(area_bbox["max_lat"], bbox["max_lat"])

    lat_step = (area_bbox["max_lat"] - area_bbox["min_lat"]) / tile_rows
    lon_step = (area_bbox["max_lon"] - area_bbox["min_lon"]) / tile_cols

    tiles: list[dict] = []
    for lat_index in range(tile_rows):
        for lon_index in range(tile_cols):
            sw_lat = area_bbox["min_lat"] + lat_index * lat_step
            ne_lat = area_bbox["min_lat"] + (lat_index + 1) * lat_step
            sw_long = area_bbox["min_lon"] + lon_index * lon_step
            ne_long = area_bbox["min_lon"] + (lon_index + 1) * lon_step
            tiles.append(
                {
                    "sw_lat": sw_lat,
                    "sw_long": sw_long,
                    "ne_lat": ne_lat,
                    "ne_long": ne_long,
                }
            )
    return tuple(tiles)


@lru_cache(maxsize=None)
def selected_area_tiles(selected_area: str, *, tile_rows: int = 4, tile_cols: int = 4, subtile_steps: int = 4) -> tuple[dict, ...]:
    area_context = build_selected_area_context(selected_area)
    refined_tiles: list[dict] = []
    for tile in build_supported_area_base_tiles(tile_rows=tile_rows, tile_cols=tile_cols):
        if not tile_overlaps_bbox(tile, area_context["bbox"]):
            continue
        refined_tiles.extend(
            subtile
            for subtile in subdivide_tile_grid(tile, steps_per_axis=subtile_steps)
            if tile_overlaps_bbox(subtile, area_context["bbox"])
        )
    return tuple(refined_tiles)
