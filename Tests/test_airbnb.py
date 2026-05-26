from __future__ import annotations

import tempfile
import threading
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from Cabins import airbnb


class AirbnbParallelismTests(unittest.TestCase):
    def test_resolve_date_window_defaults_to_seven_days_ahead(self) -> None:
        start_date = date(2026, 5, 1)

        resolved_start, resolved_end = airbnb._resolve_date_window(start_date=start_date)

        self.assertEqual(resolved_start, start_date)
        self.assertEqual(resolved_end, date(2026, 5, 8))

    def test_search_all_tile_candidates_uses_parallel_subtile_requests(self) -> None:
        active_calls = 0
        max_active_calls = 0
        lock = threading.Lock()

        def fake_search_all(api_key, **kwargs):
            nonlocal active_calls, max_active_calls
            with lock:
                active_calls += 1
                max_active_calls = max(max_active_calls, active_calls)
            try:
                time.sleep(0.02)
                return [{"listing": {"room_id": f"{kwargs['sw_lat']}-{kwargs['sw_long']}"}}]
            finally:
                with lock:
                    active_calls -= 1

        with (
            patch.object(airbnb, "AIRBNB_TILES_16", airbnb.AIRBNB_TILES_16[:1]),
            patch.object(airbnb, "AIRBNB_SEARCH_REQUEST_CONCURRENCY", 4),
            patch.object(airbnb, "AIRBNB_SEARCH_MIN_REQUEST_INTERVAL_SECONDS", 0.0),
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_search_all_with_shared_api_key", side_effect=fake_search_all),
        ):
            candidates, room_ids = airbnb._search_all_tile_candidates(
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

        self.assertEqual(len(candidates), 4)
        self.assertEqual(len(room_ids), 4)
        self.assertGreater(max_active_calls, 1)

    def test_search_all_tile_candidates_limits_outbound_request_concurrency_to_avoid_429s(self) -> None:
        active_calls = 0
        lock = threading.Lock()

        def fake_search_all(api_key, **kwargs):
            nonlocal active_calls
            with lock:
                active_calls += 1
                too_many_active = active_calls > 1
            try:
                if too_many_active:
                    raise RuntimeError("HTTP Error 429:")
                time.sleep(0.02)
                return [{"listing": {"room_id": f"{kwargs['sw_lat']}-{kwargs['sw_long']}"}}]
            finally:
                with lock:
                    active_calls -= 1

        with (
            patch.object(airbnb, "AIRBNB_TILES_16", airbnb.AIRBNB_TILES_16[:1]),
            patch.object(airbnb, "AIRBNB_SUBTILE_SEARCH_WORKERS", 4),
            patch.object(airbnb, "AIRBNB_SEARCH_REQUEST_CONCURRENCY", 1),
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_search_all_with_shared_api_key", side_effect=fake_search_all),
        ):
            candidates, room_ids = airbnb._search_all_tile_candidates(
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

        self.assertEqual(len(candidates), 4)
        self.assertEqual(len(room_ids), 4)

    def test_search_all_tile_candidates_falls_back_to_cached_ids_when_search_is_blocked(self) -> None:
        with (
            patch.object(airbnb, "AIRBNB_TILES_16", airbnb.AIRBNB_TILES_16[:1]),
            patch.object(airbnb, "AIRBNB_SEARCH_REQUEST_CONCURRENCY", 4),
            patch.object(airbnb, "AIRBNB_SEARCH_MIN_REQUEST_INTERVAL_SECONDS", 0.0),
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(
                airbnb,
                "_search_all_with_shared_api_key",
                side_effect=RuntimeError("HTTP Error 429:"),
            ),
            patch.object(airbnb, "AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS", 0.01),
            patch.object(airbnb, "AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_CAP_SECONDS", 0.02),
            patch.object(airbnb, "_load_best_cached_room_ids", return_value=(["cached-1", "cached-2"], "cache")),
        ):
            candidates, room_ids = airbnb._search_all_tile_candidates(
                max_retries=1,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

        self.assertEqual(candidates, [])
        self.assertEqual(room_ids, ["cached-1", "cached-2"])

    def test_save_calendars_fetches_multiple_room_ids_in_parallel(self) -> None:
        active_calls = 0
        max_active_calls = 0
        lock = threading.Lock()

        def fake_fetch_calendar_for_room_id(room_id, start_date=None, end_date=None, proxy_url="", api_key=None):
            nonlocal active_calls, max_active_calls
            with lock:
                active_calls += 1
                max_active_calls = max(max_active_calls, active_calls)
            try:
                time.sleep(0.02)
                return [
                    {
                        "month": 5,
                        "year": 2026,
                        "days": [{"calendarDate": "2026-05-01"}],
                    }
                ]
            finally:
                with lock:
                    active_calls -= 1

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_fetch_calendar_for_room_id", side_effect=fake_fetch_calendar_for_room_id),
        ):
            output_dir = Path(temp_dir)
            airbnb._save_calendars_for_room_ids(
                [str(index) for index in range(8)],
                str(output_dir),
                resume=False,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

            saved_files = sorted(path.name for path in output_dir.glob("*.json"))

        self.assertGreater(max_active_calls, 1)
        self.assertIn("0.json", saved_files)
        self.assertIn("7.json", saved_files)

    def test_save_calendars_reuses_one_calendar_api_key_for_the_batch(self) -> None:
        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key") as mocked_get_api_key,
            patch.object(
                airbnb.pyairbnb_calendarinfo,
                "get",
                return_value=[
                    {
                        "month": 5,
                        "year": 2026,
                        "days": [{"calendarDate": "2026-05-01"}],
                    }
                ],
            ),
        ):
            airbnb._save_calendars_for_room_ids(
                ["100", "101", "102"],
                temp_dir,
                resume=False,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

        mocked_get_api_key.assert_called_once_with("")

    def test_save_calendars_keeps_workers_busy_while_a_slow_room_is_running(self) -> None:
        started_room_ids: list[str] = []
        started_lock = threading.Lock()
        slow_room_started = threading.Event()
        later_room_started = threading.Event()
        release_slow_room = threading.Event()

        def fake_fetch_calendar_for_room_id(room_id, start_date=None, end_date=None, proxy_url="", api_key=None):
            with started_lock:
                started_room_ids.append(room_id)

            if room_id == "slow":
                slow_room_started.set()
                release_slow_room.wait(timeout=1.0)
            else:
                if room_id == "2":
                    later_room_started.set()
                time.sleep(0.02)

            return [
                {
                    "month": 5,
                    "year": 2026,
                    "days": [{"calendarDate": "2026-05-01"}],
                }
            ]

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.object(airbnb, "AIRBNB_CALENDAR_WORKERS", 2),
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_fetch_calendar_for_room_id", side_effect=fake_fetch_calendar_for_room_id),
        ):
            worker = threading.Thread(
                target=airbnb._save_calendars_for_room_ids,
                args=(["slow", "1", "2", "3"], temp_dir),
                kwargs={
                    "resume": False,
                    "start_date": date(2026, 5, 1),
                    "end_date": date(2026, 5, 1),
                },
            )
            worker.start()

            self.assertTrue(slow_room_started.wait(timeout=0.2))
            self.assertTrue(later_room_started.wait(timeout=0.2))

            release_slow_room.set()
            worker.join(timeout=1.0)

        self.assertFalse(worker.is_alive())
        self.assertIn("2", started_room_ids)

    def test_save_calendars_limits_outbound_request_concurrency_to_avoid_429s(self) -> None:
        active_calls = 0
        lock = threading.Lock()

        def fake_fetch_calendar_for_room_id(room_id, start_date=None, end_date=None, proxy_url="", api_key=None):
            nonlocal active_calls
            with lock:
                active_calls += 1
                too_many_active = active_calls > 2
            try:
                if too_many_active:
                    raise RuntimeError("HTTP Error 429:")
                time.sleep(0.02)
                return [
                    {
                        "month": 5,
                        "year": 2026,
                        "days": [{"calendarDate": "2026-05-01"}],
                    }
                ]
            finally:
                with lock:
                    active_calls -= 1

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.object(airbnb, "AIRBNB_CALENDAR_WORKERS", 6),
            patch.object(airbnb, "AIRBNB_CALENDAR_REQUEST_CONCURRENCY", 2),
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_fetch_calendar_for_room_id", side_effect=fake_fetch_calendar_for_room_id),
        ):
            airbnb._save_calendars_for_room_ids(
                [str(index) for index in range(6)],
                temp_dir,
                resume=False,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

            saved_files = sorted(path.name for path in Path(temp_dir).glob("*.json"))

        self.assertIn("0.json", saved_files)
        self.assertIn("5.json", saved_files)
        self.assertNotIn("failed_ids.json", saved_files)

    def test_save_calendars_prints_skipped_and_saved_lines_in_room_index_order(self) -> None:
        def fake_has_saved_calendar(path: str) -> bool:
            return Path(path).stem in {"3", "4"}

        def fake_fetch_calendar_for_room_id(room_id, start_date=None, end_date=None, proxy_url="", api_key=None):
            time.sleep(0.01)
            return [
                {
                    "month": 5,
                    "year": 2026,
                    "days": [{"calendarDate": "2026-05-01"}],
                }
            ]

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.object(airbnb, "AIRBNB_CALENDAR_WORKERS", 2),
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_has_saved_calendar", side_effect=fake_has_saved_calendar),
            patch.object(airbnb, "_fetch_calendar_for_room_id", side_effect=fake_fetch_calendar_for_room_id),
            patch("builtins.print") as mocked_print,
        ):
            airbnb._save_calendars_for_room_ids(
                ["1", "2", "3", "4"],
                temp_dir,
                resume=True,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

        progress_lines = [
            call.args[0]
            for call in mocked_print.call_args_list
            if call.args and isinstance(call.args[0], str) and call.args[0].startswith("  [")
        ]
        self.assertEqual(len(progress_lines), 4)
        self.assertIn("[1/4] room_id 1:", progress_lines[0])
        self.assertIn("[2/4] room_id 2:", progress_lines[1])
        self.assertIn("[3/4] room_id 3: skipped existing calendar", progress_lines[2])
        self.assertIn("[4/4] room_id 4: skipped existing calendar", progress_lines[3])
