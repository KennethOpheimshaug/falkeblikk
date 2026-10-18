from __future__ import annotations

import unittest

from Aircraft.fr_api_compat import FlightRadar24API


class FlightRadarImportTests(unittest.TestCase):
    def test_compat_loader_exposes_flight_radar_api_class(self) -> None:
        self.assertEqual(FlightRadar24API.__name__, "FlightRadar24API")

    def test_compat_loader_api_supports_bounds_conversion(self) -> None:
        api = FlightRadar24API(timeout=1)

        bounds = api.get_bounds({"tl_y": 63.5, "tl_x": 4.5, "br_y": 58.0, "br_x": 12.6})

        self.assertEqual(bounds, "63.5,58.0,4.5,12.6")
