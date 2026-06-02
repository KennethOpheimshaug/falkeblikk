from __future__ import annotations

import unittest

from Utils import gis_tools


class _FakeGroup:
    def __init__(self, name: str) -> None:
        self._name = name
        self._children: list[_FakeGroup] = []

    def __bool__(self) -> bool:
        return False

    def name(self) -> str:
        return self._name

    def children(self) -> list["_FakeGroup"]:
        return list(self._children)

    def addGroup(self, name: str) -> "_FakeGroup":
        group = _FakeGroup(name)
        self._children.append(group)
        return group

    def findGroup(self, subgroup_name: str):
        for child in self._children:
            if child.name() == subgroup_name:
                return child
            nested = child.findGroup(subgroup_name)
            if nested is not None:
                return nested
        return None


class _FakeProject:
    def __init__(self) -> None:
        self._root = _FakeGroup("root")

    def layerTreeRoot(self) -> _FakeGroup:
        return self._root


class SetupLayerGroupTests(unittest.TestCase):
    def test_setup_layer_group_preserves_single_group_lookup(self) -> None:
        project = _FakeProject()
        existing_group = project.layerTreeRoot().addGroup("Diff")

        resolved_group = gis_tools.setup_layer_group(project, "Diff")

        self.assertIs(resolved_group, existing_group)

    def test_setup_layer_group_creates_nested_path(self) -> None:
        project = _FakeProject()

        resolved_group = gis_tools.setup_layer_group(project, "Prod/Weather/Radar/Radar-last-3-hours")

        self.assertEqual(resolved_group.name(), "Radar-last-3-hours")
        prod_group = project.layerTreeRoot().findGroup("Prod")
        self.assertIsNotNone(prod_group)
        weather_group = prod_group.findGroup("Weather")
        radar_group = weather_group.findGroup("Radar")
        target_group = radar_group.findGroup("Radar-last-3-hours")
        self.assertIs(target_group, resolved_group)

    def test_setup_layer_group_reuses_existing_nested_path(self) -> None:
        project = _FakeProject()
        prod_group = project.layerTreeRoot().addGroup("Prod")
        weather_group = prod_group.addGroup("Weather")
        radar_group = weather_group.addGroup("Radar")
        existing_target = radar_group.addGroup("Radar-last-3-hours")

        resolved_group = gis_tools.setup_layer_group(project, "Prod/Weather/Radar/Radar-last-3-hours")

        self.assertIs(resolved_group, existing_target)
        self.assertEqual(len(project.layerTreeRoot().children()), 1)
        self.assertEqual(len(prod_group.children()), 1)
        self.assertEqual(len(weather_group.children()), 1)
        self.assertEqual(len(radar_group.children()), 1)
