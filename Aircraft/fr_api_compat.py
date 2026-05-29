"""Compatibility loader for the FlightRadar24 client SDK."""

from __future__ import annotations

from dataclasses import dataclass

import requests


@dataclass
class _FallbackFlight:
    id: str
    latitude: float | None
    longitude: float | None
    heading: int | None
    altitude: int | None
    ground_speed: int | None
    aircraft_code: str | None
    registration: str | None
    time: int | None
    on_ground: int | None
    callsign: str | None = None
    icao_24bit: str | None = None
    squawk: str | None = None
    vertical_speed: int | None = None
    origin_airport_iata: str | None = None
    destination_airport_iata: str | None = None
    number: str | None = None
    airline_iata: str | None = None
    airline_icao: str | None = None

    def __repr__(self) -> str:
        return self.__str__()

    def __str__(self) -> str:
        return f"<({self.aircraft_code}) {self.registration} - Altitude: {self.altitude} - Ground Speed: {self.ground_speed} - Heading: {self.heading}>"


class _FallbackFlightRadar24API:
    _FEED_URL = "https://data-cloud.flightradar24.com/zones/fcgi/feed.js"

    def __init__(self, timeout: int = 30, **_: object) -> None:
        self.timeout = timeout

    @staticmethod
    def get_bounds(zone: dict[str, float]) -> str:
        return f"{zone['tl_y']},{zone['br_y']},{zone['tl_x']},{zone['br_x']}"

    def get_flights(
        self,
        airline: str | None = None,
        bounds: str | None = None,
        registration: str | None = None,
        aircraft_type: str | None = None,
        *,
        details: bool = False,
    ) -> list[_FallbackFlight]:
        params = {
            "faa": 1,
            "satellite": 1,
            "mlat": 1,
            "flarm": 1,
            "adsb": 1,
            "gnd": 1,
            "air": 1,
            "vehicles": 1,
            "estimated": 1,
            "maxage": 14400,
            "gliders": 1,
            "stats": 1,
        }
        if bounds:
            params["bounds"] = bounds
        if airline:
            params["airline"] = airline
        if registration:
            params["reg"] = registration
        if aircraft_type:
            params["type"] = aircraft_type

        response = requests.get(
            self._FEED_URL,
            params=params,
            headers={"user-agent": "Mozilla/5.0"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()

        flights: list[_FallbackFlight] = []
        for flight_id, info in payload.items():
            if not isinstance(info, list) or len(info) < 19:
                continue
            number = info[13] if len(info) > 13 else None
            flights.append(
                _FallbackFlight(
                    id=flight_id,
                    icao_24bit=info[0],
                    latitude=info[1],
                    longitude=info[2],
                    heading=info[3],
                    altitude=info[4],
                    ground_speed=info[5],
                    squawk=info[6],
                    aircraft_code=info[8],
                    registration=info[9],
                    time=info[10],
                    origin_airport_iata=info[11],
                    destination_airport_iata=info[12],
                    number=number,
                    airline_iata=number[:2] if number else None,
                    on_ground=info[14],
                    vertical_speed=info[15],
                    callsign=info[16],
                    airline_icao=info[18],
                )
            )

        return flights

    @staticmethod
    def get_flight_details(_flight: _FallbackFlight) -> dict[str, object]:
        return {}


def _load_flightradar24_api():
    try:
        from FlightRadar24 import FlightRadar24API as api_class

        return api_class
    except ImportError:
        pass

    try:
        from FlightRadarAPI import FlightRadar24API as api_class

        return api_class
    except ImportError:
        return _FallbackFlightRadar24API


FlightRadar24API = _load_flightradar24_api()
