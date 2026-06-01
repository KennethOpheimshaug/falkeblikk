from __future__ import annotations

import unittest

from Utils import county_picker


class CountyPickerTests(unittest.TestCase):
    def test_resolve_area_key_accepts_key_and_label(self) -> None:
        self.assertEqual(county_picker.resolve_area_key("vestland"), "vestland")
        self.assertEqual(county_picker.resolve_area_key("Trøndelag"), "trondelag")
        self.assertIsNone(county_picker.resolve_area_key("unknown"))

    def test_build_selected_area_context_contains_expected_counties(self) -> None:
        context = county_picker.build_selected_area_context("osloAkershusVestfoldOstfold")

        self.assertEqual(context["selected_area"], "osloAkershusVestfoldOstfold")
        self.assertEqual(context["counties"], ("Oslo", "Akershus", "Vestfold", "Østfold"))
        self.assertIn("bbox", context)

    def test_area_contains_known_point_in_selected_area(self) -> None:
        context = county_picker.build_selected_area_context("vestland")

        self.assertTrue(county_picker.area_contains_point(context, 60.39299, 5.32415))


if __name__ == "__main__":
    unittest.main()
