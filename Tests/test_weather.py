from __future__ import annotations

from datetime import date
import unittest
from unittest.mock import patch

from Weather import weather


class WeatherDatePickerTests(unittest.TestCase):
    def test_format_weather_date_uses_fixed_2026_year(self) -> None:
        self.assertEqual(weather.format_weather_date(1, 1), "01.01.2026")

    def test_format_weather_date_rejects_invalid_2026_day(self) -> None:
        with self.assertRaises(ValueError):
            weather.format_weather_date(29, 2)

    def test_default_weather_picker_date_uses_todays_month_and_day(self) -> None:
        self.assertEqual(
            weather.get_default_weather_picker_date(date(2026, 5, 13)),
            date(2026, 5, 13),
        )

    def test_default_weather_picker_date_clamps_invalid_leap_day(self) -> None:
        self.assertEqual(
            weather.get_default_weather_picker_date(date(2024, 2, 29)),
            date(2026, 2, 28),
        )

    def test_prompt_for_weather_date_uses_shared_picker_configuration(self) -> None:
        with (
            patch.object(weather, "get_default_weather_picker_date", return_value=date(2026, 5, 13)),
            patch.object(weather.utils, "prompt_for_date", return_value="13.05.2026") as prompt_for_date,
        ):
            selected_date = weather.prompt_for_weather_date()

        self.assertEqual(selected_date, "13.05.2026")
        self.assertEqual(prompt_for_date.call_args.kwargs["title"], "Weather date picker")
        self.assertEqual(prompt_for_date.call_args.kwargs["result_label"], "Using weather date")
        self.assertEqual(prompt_for_date.call_args.kwargs["default_date"], date(2026, 5, 13))

    def test_prompt_for_weather_date_fallback_uses_shared_picker_configuration(self) -> None:
        with (
            patch.object(weather, "get_default_weather_picker_date", return_value=date(2026, 5, 13)),
            patch.object(weather.utils, "prompt_for_date_fallback", return_value="13.05.2026") as prompt_for_date,
        ):
            selected_date = weather.prompt_for_weather_date_fallback()

        self.assertEqual(selected_date, "13.05.2026")
        self.assertEqual(prompt_for_date.call_args.kwargs["title"], "Weather date picker")
        self.assertEqual(prompt_for_date.call_args.kwargs["result_label"], "Using weather date")
        self.assertEqual(prompt_for_date.call_args.kwargs["default_date"], date(2026, 5, 13))

    def test_weather_main_returns_early_when_picker_goes_back(self) -> None:
        with (
            patch.object(weather, "prompt_for_weather_date", return_value=None),
            patch.object(weather, "create_table_with_date") as create_table_with_date,
            patch.object(weather, "fetch_sunshine_duration_last_24h") as fetch_sunshine_duration_last_24h,
            patch.object(weather, "get_precipitation_last_day") as get_precipitation_last_day,
            patch("builtins.print") as print_mock,
        ):
            weather.main()

        create_table_with_date.assert_not_called()
        fetch_sunshine_duration_last_24h.assert_not_called()
        get_precipitation_last_day.assert_not_called()
        print_mock.assert_called_with("Weather workflow cancelled.")

    def test_precipitation_crs_matches_project_crs(self) -> None:
        self.assertEqual(weather.load_project_crs_authid(), "EPSG:25832")
        self.assertEqual(
            weather.ensure_precipitation_crs_matches_project(),
            weather.PRECIPITATION_TARGET_AUTHID,
        )

    def test_rain_table_uses_project_srid(self) -> None:
        table_sql = weather.build_rain_table_sql()
        self.assertIn("GEOMETRY(Point, 25832)", table_sql)

    def test_rain_insert_transforms_wgs84_into_project_srid(self) -> None:
        insert_sql = weather.build_rain_insert_sql()
        self.assertIn("ST_Transform(ST_SetSRID(ST_GeomFromText(%s), 4326), 25832)", insert_sql)
