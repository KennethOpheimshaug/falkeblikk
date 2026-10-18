"""Regression tests for the Aircraft surveillance / snapshot pipeline.

Everything here is offline: the FlightRadar24 client and the psycopg2 cursor are
replaced with stubs, so the suite never touches the network or the database.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from Aircraft import script
from Utils import utils


class _Flight(SimpleNamespace):
    """Minimal stand-in for a FlightRadar24 flight entity."""


def _rate_limited_error() -> Exception:
    error = Exception("HTTP Error 429: ")
    error.response = SimpleNamespace(status_code=429)
    return error


class FlightDetailThrottleTests(unittest.TestCase):
    """`fetch_flight_details` must survive FR24's per-flight rate limit."""

    def setUp(self) -> None:
        script._detail_cache.clear()
        script._detail_last_call = 0.0
        script._detail_cooldown_until = 0.0
        patcher = mock.patch.object(script, "DETAIL_MIN_INTERVAL", 0.0)
        patcher.start()
        self.addCleanup(patcher.stop)
        sleep_patcher = mock.patch.object(script.time, "sleep")
        sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)

    def tearDown(self) -> None:
        script._detail_cache.clear()
        script._detail_cooldown_until = 0.0

    def test_returns_empty_payload_instead_of_raising_on_429(self) -> None:
        with mock.patch.object(script.fr_api, "get_flight_details", side_effect=_rate_limited_error()):
            details = script.fetch_flight_details(_Flight(id="abc123"))

        self.assertEqual(details, {})

    def test_repeated_429_starts_a_cooldown_that_skips_further_calls(self) -> None:
        stub = mock.Mock(side_effect=_rate_limited_error())
        with mock.patch.object(script.fr_api, "get_flight_details", stub):
            script.fetch_flight_details(_Flight(id="abc123"))
            calls_after_first_flight = stub.call_count
            script.fetch_flight_details(_Flight(id="def456"))

        self.assertEqual(calls_after_first_flight, script.DETAIL_MAX_TRIES)
        # The second flight must not cost another round of requests.
        self.assertEqual(stub.call_count, calls_after_first_flight)

    def test_details_are_cached_per_flight_id(self) -> None:
        payload = {"aircraft": {"model": {"text": "Sikorsky S-92A"}}}
        stub = mock.Mock(return_value=payload)
        with mock.patch.object(script.fr_api, "get_flight_details", stub):
            first = script.fetch_flight_details(_Flight(id="abc123"))
            second = script.fetch_flight_details(_Flight(id="abc123"))

        self.assertEqual(first, payload)
        self.assertEqual(second, payload)
        self.assertEqual(stub.call_count, 1)

    def test_non_rate_limit_errors_still_propagate(self) -> None:
        with mock.patch.object(script.fr_api, "get_flight_details", side_effect=ValueError("boom")):
            with self.assertRaises(ValueError):
                script.fetch_flight_details(_Flight(id="abc123"))

    def test_get_flight_details_falls_back_to_feed_data_when_throttled(self) -> None:
        flight = _Flight(
            id="abc123",
            aircraft_code="S92",
            latitude=59.1,
            longitude=4.9,
            heading=310,
            altitude=2025,
            ground_speed=129,
            registration="LN-OQV",
            time=1_789_019_835,
        )
        with mock.patch.object(script.fr_api, "get_flight_details", side_effect=_rate_limited_error()):
            info = script.get_flight_details(flight)

        self.assertEqual(info["flight_id"], "abc123")
        self.assertEqual(info["model"], "Unknown Model")
        self.assertEqual(info["path_last_10"], "N/A")
        self.assertEqual(info["coordinates"], "POINT(4.9 59.1)")


class TransientErrorRetryTests(unittest.TestCase):
    def test_curl_cffi_timeouts_are_treated_as_transient(self) -> None:
        try:
            from curl_cffi.requests.exceptions import Timeout as CurlTimeout
        except ImportError:  # pragma: no cover - SDK not installed
            self.skipTest("curl_cffi not available")

        self.assertIn(CurlTimeout, script.TRANSIENT_ERRORS)


class OutputFileTests(unittest.TestCase):
    """`generate_summary_and_write_files` used to crash on a missing logs/ folder."""

    def test_write_to_file_creates_missing_parent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "logs", "flights.txt")

            utils.write_to_file(target, ["one", "two"], "Flight Info (2)")

            with open(target, encoding="utf-8") as handle:
                self.assertIn("Flight Info (2)", handle.read())

    def test_write_to_summary_creates_missing_parent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "logs", "summary.txt")

            utils.write_to_summary(target, "Jets: 3\n")

            with open(target, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "Jets: 3\n")

    def test_write_to_file_handles_non_cp1252_characters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "logs", "ufos.txt")

            utils.write_to_file(target, ["Bodø ✈"], "UFO`s (1)")

            with open(target, encoding="utf-8") as handle:
                self.assertIn("Bodø ✈", handle.read())


class _FakeCursor:
    """Records executed SQL and fails on inserts into `broken_table`."""

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.aborted = False

    def execute(self, sql, params=None):
        self.statements.append(sql.strip().split("\n")[0].strip())
        if self.aborted and "ROLLBACK TO SAVEPOINT" not in sql:
            raise RuntimeError("current transaction is aborted")
        if "broken_table" in sql:
            self.aborted = True
            raise RuntimeError('relation "broken_table" does not exist')
        if "ROLLBACK TO SAVEPOINT" in sql:
            self.aborted = False


class SavepointTests(unittest.TestCase):
    """One bad row must not poison the rest of the transaction."""

    def test_failed_row_is_rolled_back_so_later_rows_still_insert(self) -> None:
        from database import insert as insert_module

        cursor = _FakeCursor()
        flight = {"flight_id": "abc123"}

        insert_module.process_flight(cursor, flight, "INSERT INTO broken_table VALUES (1)")
        insert_module.process_flight(cursor, flight, "INSERT INTO jets VALUES (1)")

        self.assertIn("ROLLBACK TO SAVEPOINT flight_row", cursor.statements)
        self.assertIn("INSERT INTO jets VALUES (1)", cursor.statements)
        self.assertIn("RELEASE SAVEPOINT flight_row", cursor.statements)


if __name__ == "__main__":
    unittest.main()
