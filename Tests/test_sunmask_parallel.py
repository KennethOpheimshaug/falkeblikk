from __future__ import annotations

from pathlib import Path
import importlib.util
import types
import sys
import unittest
import uuid
from unittest.mock import Mock, patch

from Tests import REPO_ROOT


MODULE_PATH = REPO_ROOT / "Qgis" / "sunmask_parallel.py"


def load_sunmask_parallel_module():
    sunmask_v2 = types.ModuleType("sunmaskV2")
    sunmask_v2.import_dem = Mock(return_value=[])
    sunmask_v2.grass_setUp = Mock(return_value={})
    sunmask_v2.import_dem_to_grass = Mock(return_value="dem_layer")
    sunmask_v2.sunmask = Mock(return_value={"output_file": "legacy.tif"})
    sunmask_v2.send_error_notification = Mock()
    sunmask_v2.cleanup_on_error = Mock()
    sunmask_v2.cleanup_grass_location = Mock()

    gis_tools = types.ModuleType("gis_tools")
    gis_tools.initialize_qgis_application = Mock(return_value=None)
    gis_tools.load_project = Mock(return_value=None)
    gis_tools.setup_layer_group = Mock(return_value=None)

    email_sender = types.ModuleType("email_sender")
    email_sender.send_email = Mock()

    paths = types.ModuleType("paths")
    paths.QGIS_PROJECT_FILE = str(REPO_ROOT / "geosint.qgz")
    paths.QGIS_SUNMASK_RESULTS_DIR = str(REPO_ROOT / "Qgis" / "sunmaskRes")

    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = Mock()

    module_name = f"test_sunmask_parallel_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(module_name, MODULE_PATH)
    module = importlib.util.module_from_spec(spec)

    with (
        patch.dict(
            sys.modules,
            {
                "sunmaskV2": sunmask_v2,
                "gis_tools": gis_tools,
                "email_sender": email_sender,
                "paths": paths,
                "dotenv": dotenv,
            },
            clear=False,
        ),
        patch("builtins.print"),
    ):
        assert spec.loader is not None
        spec.loader.exec_module(module)
    return module


class FakeLayer:
    def __init__(self, source: str) -> None:
        self._source = source

    def source(self) -> str:
        return self._source


class FakeLayerNode:
    def __init__(self, layer: FakeLayer | None = None, name: str | None = None) -> None:
        self._layer = layer
        self._name = name

    def layer(self):
        return self._layer

    def name(self) -> str | None:
        return self._name


class FakeGroup:
    def __init__(self, name: str) -> None:
        self._name = name
        self._children: list[object] = []

    def name(self) -> str:
        return self._name

    def children(self) -> list[object]:
        return list(self._children)

    def addGroup(self, name: str):
        group = FakeGroup(name)
        self._children.append(group)
        return group

    def addLayer(self, layer) -> None:
        self._children.append(FakeLayerNode(layer))

    def addLayerNode(self, layer_node: FakeLayerNode) -> None:
        self._children.append(layer_node)

    def findGroup(self, subgroup_name: str):
        for child in self._children:
            if isinstance(child, FakeGroup) and child.name() == subgroup_name:
                return child
            if isinstance(child, FakeGroup):
                nested = child.findGroup(subgroup_name)
                if nested:
                    return nested
        return None


class SunmaskParallelPickerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_sunmask_parallel_module()

    def test_build_default_sunmask_config_uses_2026_and_timezone_2(self) -> None:
        config = self.module.build_default_sunmask_config()

        self.assertEqual(config["year"], 2026)
        self.assertEqual(config["month"], 5)
        self.assertEqual(config["day"], 7)
        self.assertEqual(config["hour"], 5)
        self.assertEqual(config["minute"], 45)
        self.assertEqual(config["second"], 0)
        self.assertEqual(config["timezone"], 2)
        self.assertEqual(config["resolution"], 100)

    def test_prompt_for_sunmask_time_reprompts_invalid_values(self) -> None:
        answers = iter(["24", "6", "61", "30", "99", "15"])
        printed: list[str] = []

        selected_time = self.module.prompt_for_sunmask_time(
            input_func=lambda _prompt: next(answers),
            print_func=printed.append,
            default_config=self.module.build_default_sunmask_config(),
        )

        self.assertEqual(selected_time, (6, 30, 15))
        self.assertIn("Sunmask time picker (24-hour clock)", printed)
        self.assertEqual(printed.count("Please enter a number between 0 and 23."), 1)
        self.assertEqual(printed.count("Please enter a number between 0 and 59."), 2)

    def test_prompt_for_sunmask_parameters_combines_date_and_time_pickers(self) -> None:
        with (
            patch.object(self.module.utils, "prompt_for_date", return_value="09.05.2026") as prompt_for_date,
            patch.object(self.module, "prompt_for_sunmask_time", return_value=(6, 30, 15)) as prompt_for_sunmask_time,
        ):
            config = self.module.prompt_for_sunmask_parameters()

        self.assertEqual(config["year"], 2026)
        self.assertEqual(config["month"], 5)
        self.assertEqual(config["day"], 9)
        self.assertEqual(config["hour"], 6)
        self.assertEqual(config["minute"], 30)
        self.assertEqual(config["second"], 15)
        self.assertEqual(config["timezone"], 2)
        self.assertEqual(config["resolution"], 100)
        self.assertEqual(prompt_for_date.call_args.kwargs["title"], "Sunmask date picker")
        self.assertEqual(prompt_for_date.call_args.kwargs["result_label"], "Using sunmask date")
        self.assertEqual(prompt_for_date.call_args.kwargs["default_date"], self.module.DEFAULT_SUNMASK_DATE)
        prompt_for_sunmask_time.assert_called_once()

    def test_prompt_for_sunmask_parameters_returns_none_when_datepicker_goes_back(self) -> None:
        with patch.object(self.module.utils, "prompt_for_date", return_value=None):
            self.assertIsNone(self.module.prompt_for_sunmask_parameters())

    def test_format_county_group_name_title_cases_selected_area(self) -> None:
        self.assertEqual(self.module.format_county_group_name("rogaland"), "Rogaland")
        self.assertEqual(self.module.format_county_group_name("more_og_romsdal"), "More Og Romsdal")

    def test_build_sunmask_layer_name_uses_daymonth_hourminute(self) -> None:
        self.assertEqual(
            self.module.build_sunmask_layer_name(
                {"day": 6, "month": 5, "hour": 5, "minute": 30}
            ),
            "0605_0530",
        )

    def test_get_or_create_subgroup_reuses_existing_group(self) -> None:
        parent_group = FakeGroup("Sunmask Layers")
        existing_group = parent_group.addGroup("Rogaland")

        subgroup = self.module.get_or_create_subgroup(parent_group, "Rogaland")

        self.assertIs(subgroup, existing_group)

    def test_get_or_create_subgroup_creates_direct_child_when_only_nested_match_exists(self) -> None:
        parent_group = FakeGroup("Sunmask Layers")
        nested_parent = parent_group.addGroup("Existing")
        nested_match = nested_parent.addGroup("Rogaland")

        subgroup = self.module.get_or_create_subgroup(parent_group, "Rogaland")

        self.assertIsNot(subgroup, nested_match)
        self.assertEqual(subgroup.name(), "Rogaland")
        self.assertIn(subgroup, parent_group.children())
        self.assertNotIn(subgroup, nested_parent.children())

    def test_layer_group_contains_source_matches_existing_raster_path(self) -> None:
        county_group = FakeGroup("Rogaland")
        county_group.addLayerNode(
            FakeLayerNode(FakeLayer(r"C:\demo\existing.tif|layerid=0"))
        )

        self.assertTrue(
            self.module.layer_group_contains_source(county_group, r"C:\demo\existing.tif")
        )
        self.assertFalse(
            self.module.layer_group_contains_source(county_group, r"C:\demo\other.tif")
        )

    def test_process_single_dem_uses_configurable_sunmask(self) -> None:
        config = self.module.build_default_sunmask_config()
        expected_result = {"output_file": "C:\\temp\\sunmask.tif", "calculation_seconds": 1.5}

        with (
            patch.object(self.module, "grass_setUp", return_value={"fake": "session"}) as grass_setup,
            patch.object(self.module, "import_dem_to_grass", return_value="dem_layer") as import_dem_to_grass,
            patch.object(self.module, "run_configurable_sunmask", return_value=expected_result) as run_configurable_sunmask,
            patch.object(self.module.uuid, "uuid4", return_value=uuid.UUID("12345678-1234-5678-1234-567812345678")),
            patch("builtins.print"),
        ):
            result = self.module.process_single_dem(("C:\\demo\\tile_01.tif", 1, 3), config)

        self.assertEqual(result, expected_result)
        grass_setup.assert_called_once()
        import_dem_to_grass.assert_called_once()
        self.assertEqual(run_configurable_sunmask.call_args.args[2], config)
        self.assertEqual(run_configurable_sunmask.call_args.kwargs["output_name"], "sunmask_12345678")
        self.assertEqual(
            run_configurable_sunmask.call_args.kwargs["output_filename"],
            "tile_01_0507_054500.tif",
        )

    def test_main_returns_early_when_picker_is_cancelled(self) -> None:
        with (
            patch.object(self.module, "prompt_for_sunmask_parameters", return_value=None),
            patch.object(self.module, "import_dem_with_area") as import_dem_with_area,
            patch("builtins.print") as print_mock,
        ):
            self.module.main()

        import_dem_with_area.assert_not_called()
        print_mock.assert_called_with("❌ Sunmask workflow cancelled.")
