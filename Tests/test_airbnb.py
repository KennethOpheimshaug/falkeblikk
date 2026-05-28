from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from Cabins import airbnb


class AirbnbParallelismTests(unittest.TestCase):
    def test_resolve_date_window_defaults_to_three_days_ahead(self) -> None:
        start_date = date(2026, 5, 1)

        resolved_start, resolved_end = airbnb._resolve_date_window(start_date=start_date)

        self.assertEqual(resolved_start, start_date)
        self.assertEqual(resolved_end, date(2026, 5, 4))

    def test_build_airbnb_search_config_uses_default_zoom_without_selected_area(self) -> None:
        config = airbnb._build_airbnb_search_config(start_date=date(2026, 5, 1))

        self.assertEqual(config["zoom_value"], 5)

    def test_build_airbnb_search_config_uses_zoom_5_for_selected_area(self) -> None:
        config = airbnb._build_airbnb_search_config(
            start_date=date(2026, 5, 1),
            selected_area="rogaland",
        )

        self.assertEqual(config["zoom_value"], 5)

    def test_build_airbnb_search_config_clears_amenities_for_all_entries(self) -> None:
        config = airbnb._build_airbnb_search_config(
            start_date=date(2026, 5, 1),
            selected_area="rogaland",
            include_all_entries=True,
        )

        self.assertEqual(config["amenities"], [])

    def test_search_and_persist_airbnb_layers_writes_both_layers(self) -> None:
        filtered_candidates = [
            {"listing": {"room_id": "100", "coordinates": {"latitude": 59.0, "longitude": 10.0}}}
        ]
        all_candidates = filtered_candidates + [
            {"listing": {"room_id": "101", "coordinates": {"latitude": 60.0, "longitude": 11.0}}}
        ]

        with (
            patch.object(
                airbnb,
                "_search_all_tile_candidates",
                side_effect=[(filtered_candidates, ["100"]), (all_candidates, ["100", "101"])],
            ) as mocked_search_all_tile_candidates,
            patch.object(airbnb, "_persist_search_outputs", return_value=(1, 1)) as mocked_persist,
        ):
            airbnb._search_and_persist_airbnb_layers(selected_area="telemark")

        self.assertEqual(mocked_search_all_tile_candidates.call_count, 2)
        mocked_search_all_tile_candidates.assert_any_call(
            start_date=None,
            end_date=None,
            selected_area="telemark",
        )
        mocked_search_all_tile_candidates.assert_any_call(
            start_date=None,
            end_date=None,
            selected_area="telemark",
            include_all_entries=True,
        )
        self.assertEqual(mocked_persist.call_count, 2)
        mocked_persist.assert_any_call(
            filtered_candidates,
            ["100"],
            "telemark",
            layer_name=airbnb.AIRBNB_CHECK_IN_HOMES_LAYER_NAME,
        )
        mocked_persist.assert_any_call(
            all_candidates,
            ["100", "101"],
            "telemark",
            output_path=airbnb._all_entries_search_results_path(),
            metadata_path=airbnb._all_entries_metadata_path(),
            write_all_ids=False,
            layer_name=airbnb.AIRBNB_ALL_ENTRIES_LAYER_NAME,
        )

    def test_persist_unavailable_check_in_homes_layer_writes_separate_outputs(self) -> None:
        candidates = [
            {"listing": {"room_id": "100", "coordinates": {"latitude": 59.0, "longitude": 10.0}}},
            {"listing": {"room_id": "101", "coordinates": {"latitude": 60.0, "longitude": 11.0}}},
        ]

        with patch.object(airbnb, "_persist_search_outputs", return_value=(1, 1)) as mocked_persist:
            airbnb._persist_unavailable_check_in_homes_layer(
                candidates,
                ["101"],
                "telemark",
            )

        mocked_persist.assert_called_once_with(
            [candidates[1]],
            ["101"],
            "telemark",
            output_path=airbnb._unavailable_check_in_homes_search_results_path(),
            metadata_path=airbnb._unavailable_check_in_homes_metadata_path(),
            write_all_ids=False,
            layer_name=airbnb.AIRBNB_UNAVAILABLE_CHECK_IN_HOMES_LAYER_NAME,
        )

    def test_test_all_entries_persists_separate_all_entries_layer_outputs(self) -> None:
        candidates = [
            {"listing": {"room_id": "100", "coordinates": {"latitude": 59.0, "longitude": 10.0}}},
            {"listing": {"room_id": "101", "coordinates": {"latitude": 60.0, "longitude": 11.0}}},
        ]

        with (
            patch.object(
                airbnb,
                "_search_all_tile_candidates",
                return_value=(candidates, ["100", "101"]),
            ) as mocked_search_all_tile_candidates,
            patch.object(airbnb, "_persist_search_outputs", return_value=(2, 2)) as mocked_persist,
        ):
            airbnb.test_all_entries(selected_area="telemark")

        mocked_search_all_tile_candidates.assert_called_once_with(
            start_date=None,
            end_date=None,
            selected_area="telemark",
            include_all_entries=True,
        )
        mocked_persist.assert_called_once_with(
            candidates,
            ["100", "101"],
            "telemark",
            output_path=airbnb._all_entries_search_results_path(),
            metadata_path=airbnb._all_entries_metadata_path(),
            write_all_ids=False,
            layer_name=airbnb.AIRBNB_ALL_ENTRIES_LAYER_NAME,
        )

    def test_resolve_airbnb_area_counties_matches_sunmask_area_groups(self) -> None:
        self.assertEqual(airbnb._resolve_airbnb_area_counties("vestland"), ("Vestland",))
        self.assertEqual(
            airbnb._resolve_airbnb_area_counties("osloAkershusVestfoldOstfold"),
            ("Oslo", "Akershus", "Vestfold", "Østfold"),
        )
        self.assertEqual(
            airbnb._resolve_airbnb_area_counties("moreOgRomsdal"),
            ("Møre og Romsdal",),
        )

    def test_filter_candidates_to_selected_area_keeps_only_matching_coordinates(self) -> None:
        square_context = {
            "bbox": {"min_lat": 59.0, "max_lat": 60.0, "min_lon": 10.0, "max_lon": 11.0},
            "county_geometries": (
                {
                    "bbox": {"min_lat": 59.0, "max_lat": 60.0, "min_lon": 10.0, "max_lon": 11.0},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[10.0, 59.0], [11.0, 59.0], [11.0, 60.0], [10.0, 60.0], [10.0, 59.0]]],
                    },
                },
            ),
        }
        candidates = [
            {"listing": {"room_id": "inside", "coordinates": {"latitude": 59.5, "longitude": 10.5}}},
            {"listing": {"room_id": "outside", "coordinates": {"latitude": 61.5, "longitude": 10.5}}},
            {"room_id": "also-inside", "coordinates": {"latitude": 59.25, "longitud": 10.25}},
        ]

        with patch.object(airbnb, "_build_selected_area_context", return_value=square_context):
            filtered = airbnb._filter_candidates_to_selected_area(candidates, "vestland")

        self.assertEqual(
            [airbnb._extract_listing_room_id(item) for item in filtered],
            ["inside", "also-inside"],
        )

    def test_get_10_listings_uses_selected_area_search(self) -> None:
        with (
            patch.object(airbnb, "_load_room_ids_from_search_results", return_value=[]),
            patch.object(
                airbnb,
                "get_all_listing_ids_from_tiles",
                return_value=["100", "101", "102"],
            ) as mocked_get_all_listing_ids,
        ):
            room_ids = airbnb.get_10_listings(selected_area="rogaland")

        self.assertEqual(room_ids, ["100", "101", "102"])
        mocked_get_all_listing_ids.assert_called_once_with(
            write_all_ids=False,
            start_date=None,
            end_date=None,
            selected_area="rogaland",
        )

    def test_prompt_for_airbnb_area_with_arrows_uses_up_down_navigation(self) -> None:
        key_presses = iter([b"\xe0", b"P", b"\r"])
        printed: list[str] = []

        fake_msvcrt = type("FakeMsvcrt", (), {"getch": staticmethod(lambda: next(key_presses))})

        with (
            patch.object(airbnb, "msvcrt", fake_msvcrt),
            patch.object(airbnb, "_clear_airbnb_menu_screen"),
        ):
            selected_area = airbnb._prompt_for_airbnb_area_with_arrows(print_func=printed.append)

        self.assertEqual(selected_area, "rogaland")
        self.assertIn("Using Airbnb area: Rogaland", printed)

    def test_subdivide_tile_grid_creates_sixteen_smaller_tiles(self) -> None:
        tile = {"ne_lat": 64.0, "ne_long": 12.0, "sw_lat": 60.0, "sw_long": 4.0}

        refined_tiles = airbnb.subdivide_tile_grid(tile, steps_per_axis=4)

        self.assertEqual(len(refined_tiles), 16)
        self.assertEqual(refined_tiles[0], {"ne_lat": 64.0, "ne_long": 6.0, "sw_lat": 63.0, "sw_long": 4.0})
        self.assertEqual(refined_tiles[-1], {"ne_lat": 61.0, "ne_long": 12.0, "sw_lat": 60.0, "sw_long": 10.0})

    def test_selected_base_tiles_refines_selected_area_tiles_before_processing(self) -> None:
        bbox = {"min_lat": 60.0, "max_lat": 64.0, "min_lon": 4.0, "max_lon": 12.0}

        with (
            patch.object(airbnb, "AIRBNB_TILES_16", [{"ne_lat": 64.0, "ne_long": 12.0, "sw_lat": 60.0, "sw_long": 4.0}]),
            patch.object(airbnb, "_build_selected_area_context", return_value={"bbox": bbox}),
        ):
            refined_tiles = airbnb._selected_base_tiles("rogaland")

        self.assertEqual(len(refined_tiles), 16)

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
                        "days": [{"calendarDate": "2026-05-01", "available": False}],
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
                        "days": [{"calendarDate": "2026-05-01", "available": False}],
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
                    "days": [{"calendarDate": "2026-05-01", "available": False}],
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
                        "days": [{"calendarDate": "2026-05-01", "available": False}],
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
                    "days": [{"calendarDate": "2026-05-01", "available": False}],
                }
            ]

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.object(airbnb, "AIRBNB_CALENDAR_WORKERS", 2),
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_has_saved_calendar", side_effect=fake_has_saved_calendar),
            patch.object(airbnb, "_saved_calendar_matches_unavailable_filter", return_value=True),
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

    def test_calendar_has_unavailable_day_in_range_detects_false_day(self) -> None:
        calendar_data = [
            {
                "month": 5,
                "year": 2026,
                "days": [
                    {"calendarDate": "2026-05-01", "available": True},
                    {"calendarDate": "2026-05-02", "available": False},
                ],
            }
        ]

        self.assertTrue(
            airbnb._calendar_has_unavailable_day_in_range(
                calendar_data,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 3),
            )
        )

    def test_save_calendars_only_keeps_unavailable_listings(self) -> None:
        def fake_fetch_calendar_for_room_id(room_id, start_date=None, end_date=None, proxy_url="", api_key=None):
            return [
                {
                    "month": 5,
                    "year": 2026,
                    "days": [
                        {"calendarDate": "2026-05-01", "available": room_id != "blocked"}
                    ],
                }
            ]

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.object(airbnb.pyairbnb_api, "get", return_value="fake-api-key"),
            patch.object(airbnb, "_fetch_calendar_for_room_id", side_effect=fake_fetch_calendar_for_room_id),
        ):
            summary = airbnb._save_calendars_for_room_ids(
                ["blocked", "open"],
                temp_dir,
                resume=False,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
            )

            saved_files = sorted(path.name for path in Path(temp_dir).glob("*.json"))
            with open(Path(temp_dir) / "summary.json", "r", encoding="utf-8") as handle:
                saved_summary = json.load(handle)

        self.assertEqual(summary["kept_room_ids"], ["blocked"])
        self.assertIn("blocked.json", saved_files)
        self.assertNotIn("open.json", saved_files)
        self.assertEqual(saved_summary["filtered_available"], 1)

    def test_get_calendar_for_listing_builds_both_search_layers_and_unavailable_layer(self) -> None:
        search_result_sets = {
            "filtered_candidates": [
                {"listing": {"room_id": "blocked", "coordinates": {"latitude": 59.0, "longitude": 10.0}}}
            ],
            "filtered_room_ids": ["blocked", "open"],
            "filtered_used_cached_ids": False,
            "all_candidates": [
                {"listing": {"room_id": "blocked", "coordinates": {"latitude": 59.0, "longitude": 10.0}}},
                {"listing": {"room_id": "all-only", "coordinates": {"latitude": 60.0, "longitude": 11.0}}},
            ],
            "all_room_ids": ["blocked", "all-only"],
            "all_entries_used_cached_ids": False,
        }
        with (
            patch.object(
                airbnb,
                "_search_and_persist_airbnb_layers",
                return_value=search_result_sets,
            ) as mocked_search_and_persist,
            patch.object(airbnb, "_save_calendars_for_room_ids", return_value={"kept_room_ids": ["blocked"]}) as mocked_save,
            patch.object(airbnb, "_persist_unavailable_check_in_homes_layer", return_value=(1, 1)) as mocked_persist_unavailable,
        ):
            airbnb.get_calendar_for_listing(
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 1),
                selected_area="telemark",
            )

        mocked_search_and_persist.assert_called_once_with(
            start_date=date(2026, 5, 1),
            end_date=date(2026, 5, 1),
            selected_area="telemark",
        )
        mocked_save.assert_called_once()
        self.assertEqual(mocked_save.call_args.args[0], ["blocked", "open"])
        self.assertEqual(mocked_save.call_args.args[1], airbnb._calendar_dir())
        mocked_persist_unavailable.assert_called_once_with(
            search_result_sets["filtered_candidates"],
            ["blocked"],
            "telemark",
        )
