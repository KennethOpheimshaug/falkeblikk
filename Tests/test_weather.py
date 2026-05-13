from __future__ import annotations

from datetime import date
import unittest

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

    def test_move_weather_date_crosses_month_boundary(self) -> None:
        self.assertEqual(
            weather.move_weather_date(date(2026, 1, 31), "right"),
            date(2026, 2, 1),
        )

    def test_move_weather_date_clamps_to_2026_bounds(self) -> None:
        self.assertEqual(
            weather.move_weather_date(date(2026, 1, 1), "left"),
            date(2026, 1, 1),
        )
        self.assertEqual(
            weather.move_weather_date(date(2026, 12, 31), "right"),
            date(2026, 12, 31),
        )

    def test_prompt_for_weather_date_supports_arrow_navigation(self) -> None:
        keys = iter(["right", "right", "down", "enter"])
        printed: list[str] = []

        with unittest.mock.patch.object(weather, "get_default_weather_picker_date", return_value=date(2026, 5, 13)):
            selected_date = weather.prompt_for_weather_date(
                key_reader=lambda: next(keys),
                print_func=printed.append,
                clear_func=lambda: None,
            )

        self.assertEqual(selected_date, "22.05.2026")
        self.assertTrue(any("Use arrow keys" in line for line in printed))
        self.assertIn("Using weather date: 22.05.2026", printed)

    def test_prompt_for_weather_date_fallback_defaults_to_todays_date(self) -> None:
        answers = iter(["", ""])
        printed: list[str] = []

        with unittest.mock.patch.object(weather, "get_default_weather_picker_date", return_value=date(2026, 5, 13)):
            selected_date = weather.prompt_for_weather_date_fallback(
                input_func=lambda _prompt: next(answers),
                print_func=printed.append,
            )

        self.assertEqual(selected_date, "13.05.2026")
        self.assertIn("Using weather date: 13.05.2026", printed)

    def test_prompt_for_weather_date_fallback_reprompts_invalid_day_for_month(self) -> None:
        answers = iter(["2", "29", "28"])
        printed: list[str] = []

        selected_date = weather.prompt_for_weather_date_fallback(
            input_func=lambda _prompt: next(answers),
            print_func=printed.append,
        )

        self.assertEqual(selected_date, "28.02.2026")
        self.assertIn("Please enter a number between 1 and 28.", printed)
