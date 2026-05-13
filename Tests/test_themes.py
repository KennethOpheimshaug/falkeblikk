from __future__ import annotations

import unittest
from unittest.mock import patch

import main
from Themes import DEFAULT_THEME_ID, THEMES


class ThemeCatalogTests(unittest.TestCase):
    def test_theme_catalog_exposes_three_expected_themes(self) -> None:
        self.assertEqual(
            [theme.theme_id for theme in THEMES],
            ["main-theme", "light-theme", "horde-tema"],
        )
        self.assertEqual(DEFAULT_THEME_ID, "main-theme")


class ThemeApplicationTests(unittest.TestCase):
    def tearDown(self) -> None:
        main.apply_theme(DEFAULT_THEME_ID)

    def test_apply_theme_updates_palette_globals(self) -> None:
        main.apply_theme("light-theme")

        self.assertEqual(main.CURRENT_THEME_ID, "light-theme")
        self.assertEqual(main.THEME_TEXT, (29, 37, 49))
        self.assertEqual(main.THEME_PANEL, (255, 255, 255))

    def test_horde_theme_uses_requested_highlight_color(self) -> None:
        main.apply_theme("horde-tema")

        self.assertEqual(main.THEME_SELECTED, (142, 161, 255))

    def test_select_menu_item_can_switch_theme_with_tab(self) -> None:
        main.apply_theme(DEFAULT_THEME_ID)

        with (
            patch.object(main, "render_menu"),
            patch.object(main, "read_menu_input", side_effect=["tab", "down", "enter", "b"]),
        ):
            result = main.select_menu_item(main.WEATHER_MENU)

        self.assertIsNone(result)
        self.assertEqual(main.CURRENT_THEME_ID, "light-theme")
