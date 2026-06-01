from __future__ import annotations

import json
import tempfile
import unittest
import requests
from unittest.mock import Mock, patch

from Utils import county_picker
from Weather import netatmo_precipitation


class NetatmoStateIsolatedTestCase(unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        self._state_dir = tempfile.TemporaryDirectory()
        self._candidate_cache_path = netatmo_precipitation.Path(self._state_dir.name) / "netatmo_candidates.json"
        self._state_path_patch = patch.object(
            netatmo_precipitation,
            "NETATMO_PUBLICDATA_STATE_PATH",
            netatmo_precipitation.Path(self._state_dir.name) / "netatmo_state.json",
        )
        self._candidate_cache_path_patch = patch.object(
            netatmo_precipitation,
            "NETATMO_PUBLIC_CANDIDATE_CACHE_PATH",
            self._candidate_cache_path,
        )
        self._state_path_patch.start()
        self._candidate_cache_path_patch.start()
        netatmo_precipitation._clear_publicdata_rate_limit_block()

    def tearDown(self) -> None:
        self._candidate_cache_path_patch.stop()
        self._state_path_patch.stop()
        self._state_dir.cleanup()
        super().tearDown()


class NetatmoAuthorizationTests(unittest.TestCase):
    def test_build_netatmo_authorize_url_includes_oauth_parameters(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "NETATMO_CLIENT_ID": "client-id",
                "NETATMO_REDIRECT_URI": "http://127.0.0.1:8765/netatmo/callback",
                "NETATMO_SCOPE": "read_station",
            },
            clear=False,
        ):
            url = netatmo_precipitation._build_netatmo_authorize_url()

        self.assertIn("response_type=code", url)
        self.assertIn("client_id=client-id", url)
        self.assertIn("redirect_uri=http%3A%2F%2F127.0.0.1%3A8765%2Fnetatmo%2Fcallback", url)
        self.assertIn("scope=read_station", url)
        self.assertIn(f"state={netatmo_precipitation.NETATMO_AUTH_STATE}", url)


class NetatmoDiscoveryTests(NetatmoStateIsolatedTestCase):
    def test_discover_public_station_candidates_extracts_public_rain_module(self) -> None:
        station = {
            "_id": "station-1",
            "place": {
                "location": [10.5, 60.1],
                "country": "NO",
            },
            "measures": {
                "module-1": {
                    "rain_60min": 2.4,
                    "rain_timeutc": 1716973200,
                }
            },
        }

        candidates = netatmo_precipitation.discover_public_station_candidates(station)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["station_scope"], netatmo_precipitation.PUBLIC_STATION_SCOPE)
        self.assertEqual(candidates[0]["discovery_endpoint"], "getpublicdata")
        self.assertEqual(candidates[0]["fallback_measurement_endpoint"], "getpublicdata")
        self.assertEqual(candidates[0]["coordinates"], {"lat": 60.1, "lon": 10.5})
        self.assertEqual(candidates[0]["fallback_measurement"]["precipitation_mm"], 2.4)
        self.assertEqual(candidates[0]["fallback_measurement"]["rain_1h"], 2.4)
        self.assertIsNone(candidates[0]["fallback_measurement"]["rain_today"])

    def test_discover_public_station_candidates_does_not_drop_higher_latitudes(self) -> None:
        station = {
            "_id": "station-high",
            "place": {
                "location": [11.0, 64.5],
                "country": "NO",
            },
            "measures": {
                "module-high": {
                    "rain_60min": 1.0,
                    "rain_timeutc": 1716973200,
                }
            },
        }

        candidates = netatmo_precipitation.discover_public_station_candidates(station)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["coordinates"], {"lat": 64.5, "lon": 11.0})

    def test_discover_owned_station_candidates_extracts_rain_modules(self) -> None:
        device = {
            "_id": "device-1",
            "station_name": "Home station",
            "place": {
                "location": [10.5, 60.1],
                "country": "NO",
            },
            "modules": [
                {
                    "_id": "rain-1",
                    "type": "NAModule3",
                    "module_name": "Rain gauge",
                    "dashboard_data": {
                        "Rain": 1.3,
                        "time_utc": 1716973200,
                    },
                },
                {
                    "_id": "temp-1",
                    "type": "NAModule1",
                },
            ],
        }

        candidates = netatmo_precipitation.discover_owned_station_candidates(device)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["station_scope"], netatmo_precipitation.OWNED_STATION_SCOPE)
        self.assertEqual(candidates[0]["discovery_endpoint"], "getstationsdata")
        self.assertEqual(candidates[0]["module_name"], "Rain gauge")
        self.assertEqual(candidates[0]["fallback_measurement_endpoint"], "getstationsdata")
        self.assertEqual(candidates[0]["fallback_measurement"]["precipitation_mm"], 1.3)
        self.assertEqual(candidates[0]["fallback_measurement"]["rain_1h"], 1.3)
        self.assertIsNone(candidates[0]["fallback_measurement"]["rain_today"])

    def test_merge_station_candidates_prefers_owned_station_for_same_module(self) -> None:
        public_candidate = {
            "station_id": "device-1",
            "module_id": "module-1",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "fallback_measurement": None,
        }
        owned_candidate = {
            "station_id": "device-1",
            "module_id": "module-1",
            "station_scope": netatmo_precipitation.OWNED_STATION_SCOPE,
            "fallback_measurement": {"precipitation_mm": 1.0, "timestamp": "2025-05-29T12:00:00Z"},
        }

        merged = netatmo_precipitation.merge_station_candidates([public_candidate], [owned_candidate])

        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["station_scope"], netatmo_precipitation.OWNED_STATION_SCOPE)

    def test_fetch_public_station_candidates_filters_to_selected_area_and_dedupes(self) -> None:
        area_context = county_picker.build_selected_area_context("trondelag")
        inside_candidate = {
            "station_id": "station-1",
            "module_id": "module-1",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "fallback_measurement": {"precipitation_mm": 1.0, "timestamp": "2025-05-29T12:00:00Z"},
            "coordinates": {"lat": 63.5, "lon": 10.6},
        }
        outside_candidate = {
            "station_id": "station-2",
            "module_id": "module-2",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "fallback_measurement": {"precipitation_mm": 1.0, "timestamp": "2025-05-29T12:00:00Z"},
            "coordinates": {"lat": 58.2, "lon": 8.1},
        }

        with (
            patch.object(
                netatmo_precipitation,
                "_fetch_public_station_candidates_for_bounds",
                return_value=[inside_candidate, outside_candidate, inside_candidate],
            ),
        ):
            candidates = netatmo_precipitation.fetch_public_station_candidates("token", area_context=area_context)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["station_id"], "station-1")

    def test_fetch_public_station_candidates_persists_rate_limit_block(self) -> None:
        response = Mock()
        response.status_code = 429
        response.headers = {}
        rate_limit_error = requests.HTTPError("429", response=response)

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = netatmo_precipitation.Path(temp_dir) / "netatmo_state.json"
            with (
                patch.object(netatmo_precipitation, "NETATMO_PUBLICDATA_STATE_PATH", state_path),
                patch.object(
                    netatmo_precipitation,
                    "_fetch_public_station_candidates_for_bounds",
                    side_effect=rate_limit_error,
                ),
            ):
                candidates = netatmo_precipitation.fetch_public_station_candidates("token")

            self.assertEqual(candidates, [])
            self.assertTrue(state_path.exists())
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["publicdata_blocked_reason"], "rate_limit")
            self.assertIn("publicdata_blocked_until", state)

    def test_fetch_public_station_candidates_skips_when_rate_limit_block_is_active(self) -> None:
        future_block = "2099-01-01T00:00:00Z"

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = netatmo_precipitation.Path(temp_dir) / "netatmo_state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "publicdata_blocked_until": future_block,
                        "publicdata_blocked_reason": "rate_limit",
                    }
                ),
                encoding="utf-8",
            )
            with (
                patch.object(netatmo_precipitation, "NETATMO_PUBLICDATA_STATE_PATH", state_path),
                patch.object(
                    netatmo_precipitation,
                    "_fetch_public_station_candidates_for_bounds",
                    side_effect=AssertionError("live discovery should be skipped while blocked"),
                ),
            ):
                candidates = netatmo_precipitation.fetch_public_station_candidates("token")

        self.assertEqual(candidates, [])

    def test_fetch_public_station_candidates_uses_fresh_cache_without_querying_tiles(self) -> None:
        cached_candidate = {
            "station_id": "station-1",
            "module_id": "module-1",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "discovery_endpoint": "getpublicdata",
            "fallback_measurement": None,
            "fallback_measurement_endpoint": "",
            "coordinates": {"lat": 63.5, "lon": 10.6},
        }
        netatmo_precipitation._save_cached_public_candidates(
            county_picker.build_selected_area_context("trondelag"),
            [cached_candidate],
        )

        with patch.object(
            netatmo_precipitation,
            "_fetch_public_station_candidates_for_bounds",
            side_effect=AssertionError("live discovery should be skipped when cache is fresh"),
        ):
            candidates = netatmo_precipitation.fetch_public_station_candidates(
                "token",
                area_context=county_picker.build_selected_area_context("trondelag"),
            )

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["station_id"], "station-1")

    def test_fetch_public_station_candidates_uses_cached_inventory_when_blocked(self) -> None:
        area_context = county_picker.build_selected_area_context("trondelag")
        cached_candidate = {
            "station_id": "station-1",
            "module_id": "module-1",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "discovery_endpoint": "getpublicdata",
            "fallback_measurement": None,
            "fallback_measurement_endpoint": "",
            "coordinates": {"lat": 63.5, "lon": 10.6},
        }
        netatmo_precipitation._save_cached_public_candidates(area_context, [cached_candidate])
        netatmo_precipitation._set_publicdata_rate_limit_block()

        with patch.object(
            netatmo_precipitation,
            "_fetch_public_station_candidates_for_bounds",
            side_effect=AssertionError("live discovery should be skipped while blocked"),
        ):
            candidates = netatmo_precipitation.fetch_public_station_candidates("token", area_context=area_context)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["station_id"], "station-1")

    def test_save_cached_public_candidates_strips_inline_measurement_fallbacks(self) -> None:
        area_context = county_picker.build_selected_area_context("trondelag")
        candidate = {
            "station_id": "station-1",
            "module_id": "module-1",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "discovery_endpoint": "getpublicdata",
            "fallback_measurement": {"precipitation_mm": 1.0, "timestamp": "2025-05-29T12:00:00Z"},
            "fallback_measurement_endpoint": "getpublicdata",
            "coordinates": {"lat": 63.5, "lon": 10.6},
        }

        netatmo_precipitation._save_cached_public_candidates(area_context, [candidate])
        cached_candidates, _cached_at, _is_fresh = netatmo_precipitation._get_cached_public_candidates(area_context)

        self.assertEqual(cached_candidates[0]["fallback_measurement"], None)
        self.assertEqual(cached_candidates[0]["fallback_measurement_endpoint"], "")

    def test_fetch_public_station_candidates_raises_when_live_request_fails(self) -> None:
        with (
            patch.object(
                netatmo_precipitation,
                "_fetch_public_station_candidates_for_bounds",
                side_effect=requests.RequestException("timeout"),
            ),
        ):
            with self.assertRaises(requests.RequestException):
                netatmo_precipitation.fetch_public_station_candidates("token")

    def test_fetch_public_station_candidates_for_bounds_retries_rate_limits(self) -> None:
        rate_limited_response = Mock()
        rate_limited_response.status_code = 429
        rate_limited_response.headers = {"Retry-After": "0"}
        rate_limited_response.raise_for_status.side_effect = requests.HTTPError("429", response=rate_limited_response)

        success_response = Mock()
        success_response.raise_for_status.return_value = None
        success_response.json.return_value = {
            "body": [
                {
                    "_id": "station-1",
                    "place": {"location": [10.5, 63.4], "country": "NO"},
                    "module_name": "Station 1",
                    "measures": {
                        "module-1": {
                            "rain_60min": 1.2,
                            "rain_timeutc": 1716976800,
                        }
                    },
                }
            ]
        }

        with (
            patch("Weather.netatmo_precipitation.requests.get", side_effect=[rate_limited_response, success_response]) as get_mock,
            patch("Weather.netatmo_precipitation.time.sleep") as sleep_mock,
        ):
            candidates = netatmo_precipitation._fetch_public_station_candidates_for_bounds(
                "token",
                {"sw_lat": 63.0, "sw_long": 10.0, "ne_lat": 64.0, "ne_long": 11.0},
            )

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["station_id"], "station-1")
        self.assertEqual(get_mock.call_count, 2)
        sleep_mock.assert_not_called()

    def test_public_request_retry_delay_skips_very_large_retry_after(self) -> None:
        rate_limited_response = Mock()
        rate_limited_response.headers = {
            "Retry-After": str(netatmo_precipitation.NETATMO_PUBLIC_REQUEST_MAX_RETRY_DELAY_SECONDS + 1),
        }
        exc = requests.HTTPError("429", response=rate_limited_response)

        delay_seconds = netatmo_precipitation._public_request_retry_delay(exc, attempt_number=1)

        self.assertIsNone(delay_seconds)


class NetatmoMeasureTests(NetatmoStateIsolatedTestCase):
    def test_extract_latest_measurement_uses_latest_epoch_and_value(self) -> None:
        measurement = netatmo_precipitation._extract_latest_measurement(
            {
                "body": {
                    "1716971400": [0.1],
                    "1716973200": [0.7],
                }
            }
        )

        self.assertEqual(
            measurement,
            {
                "precipitation_mm": 0.7,
                "rain_1h": 0.7,
                "timestamp": "2024-05-29T09:00:00Z",
            },
        )

    def test_fetch_netatmo_records_prefers_getmeasure_and_falls_back_per_candidate(self) -> None:
        public_candidate = {
            "station_id": "station-1",
            "module_id": "module-1",
            "station_name": "Public station",
            "module_name": "",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "discovery_endpoint": "getpublicdata",
            "fallback_measurement": {
                "precipitation_mm": 0.2,
                "rain_1h": 0.2,
                "rain_today": 2.7,
                "timestamp": "2025-05-29T12:00:00Z",
            },
            "fallback_measurement_endpoint": "getpublicdata",
            "coordinates": {"lat": 60.1, "lon": 10.5},
        }
        owned_candidate = {
            "station_id": "station-2",
            "module_id": "module-2",
            "station_name": "Owned station",
            "module_name": "Rain",
            "station_scope": netatmo_precipitation.OWNED_STATION_SCOPE,
            "discovery_endpoint": "getstationsdata",
            "fallback_measurement": {
                "precipitation_mm": 1.4,
                "rain_1h": 1.4,
                "rain_today": 6.3,
                "timestamp": "2025-05-29T12:30:00Z",
            },
            "fallback_measurement_endpoint": "getstationsdata",
            "coordinates": {"lat": 60.2, "lon": 10.6},
        }

        with (
            patch.object(netatmo_precipitation, "fetch_public_station_candidates", return_value=[public_candidate]),
            patch.object(netatmo_precipitation, "fetch_owned_station_candidates", return_value=[owned_candidate]),
            patch.object(
                netatmo_precipitation,
                "fetch_latest_measurement",
                side_effect=[
                    {"precipitation_mm": 0.9, "rain_1h": 0.9, "timestamp": "2025-05-29T12:56:54Z"},
                    None,
                ],
            ),
            patch.object(
                netatmo_precipitation,
                "fetch_daily_measurement",
                return_value={"precipitation_mm": 4.2, "timestamp": "2025-05-29T12:00:00Z"},
            ),
        ):
            records = netatmo_precipitation.fetch_netatmo_records("token")

        self.assertEqual(len(records), 2)
        records_by_station = {record["station_id"]: record for record in records}
        self.assertEqual(records_by_station["station-1"]["measurement_endpoint"], "getmeasure")
        self.assertEqual(records_by_station["station-1"]["precipitation_mm"], 0.9)
        self.assertEqual(records_by_station["station-1"]["rain_1h"], 0.9)
        self.assertEqual(records_by_station["station-1"]["rain_today"], 4.2)
        self.assertEqual(records_by_station["station-1"]["station_scope"], netatmo_precipitation.PUBLIC_STATION_SCOPE)
        self.assertEqual(records_by_station["station-2"]["measurement_endpoint"], "getstationsdata")
        self.assertEqual(records_by_station["station-2"]["precipitation_mm"], 1.4)
        self.assertEqual(records_by_station["station-2"]["rain_1h"], 1.4)
        self.assertEqual(records_by_station["station-2"]["rain_today"], 6.3)

    def test_fetch_netatmo_records_skips_owned_station_discovery_when_block_is_active(self) -> None:
        netatmo_precipitation.NETATMO_PUBLICDATA_STATE_PATH.write_text(
            json.dumps(
                {
                    "publicdata_blocked_until": "2099-01-01T00:00:00Z",
                    "publicdata_blocked_reason": "rate_limit",
                }
            ),
            encoding="utf-8",
        )

        with (
            patch.object(
                netatmo_precipitation,
                "fetch_public_station_candidates",
                return_value=[],
            ),
            patch.object(
                netatmo_precipitation,
                "fetch_owned_station_candidates",
                side_effect=AssertionError("owned discovery should be skipped"),
            ) as owned_mock,
        ):
            records = netatmo_precipitation.fetch_netatmo_records("token")

        self.assertEqual(records, [])
        owned_mock.assert_not_called()

    def test_fetch_netatmo_records_uses_cached_public_candidates_while_blocked(self) -> None:
        netatmo_precipitation.NETATMO_PUBLICDATA_STATE_PATH.write_text(
            json.dumps(
                {
                    "publicdata_blocked_until": "2099-01-01T00:00:00Z",
                    "publicdata_blocked_reason": "rate_limit",
                }
            ),
            encoding="utf-8",
        )
        public_candidate = {
            "station_id": "station-1",
            "module_id": "module-1",
            "station_name": "Public station",
            "module_name": "",
            "station_scope": netatmo_precipitation.PUBLIC_STATION_SCOPE,
            "discovery_endpoint": "getpublicdata",
            "fallback_measurement": None,
            "fallback_measurement_endpoint": "",
            "coordinates": {"lat": 60.1, "lon": 10.5},
        }

        with (
            patch.object(netatmo_precipitation, "fetch_public_station_candidates", return_value=[public_candidate]),
            patch.object(
                netatmo_precipitation,
                "fetch_owned_station_candidates",
                side_effect=AssertionError("owned discovery should be skipped"),
            ) as owned_mock,
            patch.object(
                netatmo_precipitation,
                "fetch_latest_measurement",
                return_value={"precipitation_mm": 0.9, "rain_1h": 0.9, "timestamp": "2025-05-29T12:56:54Z"},
            ),
            patch.object(
                netatmo_precipitation,
                "fetch_daily_measurement",
                return_value={"precipitation_mm": 3.1, "timestamp": "2025-05-29T12:00:00Z"},
            ),
        ):
            records = netatmo_precipitation.fetch_netatmo_records("token")

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["measurement_endpoint"], "getmeasure")
        self.assertEqual(records[0]["rain_today"], 3.1)
        owned_mock.assert_not_called()

    def test_fetch_netatmo_records_rechecks_block_after_public_discovery(self) -> None:
        def block_public_discovery(_access_token: str, area_context: dict | None = None) -> list[dict[str, object]]:
            netatmo_precipitation._set_publicdata_rate_limit_block()
            return []

        with (
            patch.object(
                netatmo_precipitation,
                "fetch_public_station_candidates",
                side_effect=block_public_discovery,
            ),
            patch.object(
                netatmo_precipitation,
                "fetch_owned_station_candidates",
                side_effect=AssertionError("owned discovery should be skipped once public discovery blocks"),
            ) as owned_mock,
        ):
            records = netatmo_precipitation.fetch_netatmo_records("token")

        self.assertEqual(records, [])
        owned_mock.assert_not_called()

    def test_fetch_netatmo_records_persists_block_after_getstationsdata_rate_limit(self) -> None:
        response = Mock()
        response.status_code = 429
        response.headers = {}
        rate_limit_error = requests.HTTPError("429", response=response)

        with (
            patch.object(netatmo_precipitation, "fetch_public_station_candidates", return_value=[]),
            patch.object(netatmo_precipitation, "fetch_owned_station_candidates", side_effect=rate_limit_error),
        ):
            records = netatmo_precipitation.fetch_netatmo_records("token")

        self.assertEqual(records, [])
        state = json.loads(netatmo_precipitation.NETATMO_PUBLICDATA_STATE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(state["publicdata_blocked_reason"], "rate_limit")
        self.assertIn("publicdata_blocked_until", state)


class NetatmoAreaSelectionTests(unittest.TestCase):
    def test_resolve_selected_area_accepts_county_label(self) -> None:
        selected_area = netatmo_precipitation._resolve_selected_area("Trøndelag")

        self.assertEqual(selected_area, "trondelag")


if __name__ == "__main__":
    unittest.main()
