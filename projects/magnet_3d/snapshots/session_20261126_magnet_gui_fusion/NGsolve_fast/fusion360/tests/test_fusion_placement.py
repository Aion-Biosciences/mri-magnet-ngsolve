"""Document-placement/rollback regressions using an isolated fake Fusion API.

These checks deliberately do not claim to validate the native CAD kernel. They
exercise the real build_section control flow around narrow mocked geometry ops.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]
PART, ASSEMBLY, HYBRID = 10, 20, 30


class Attributes:
    def __init__(self):
        self.values = {}

    def add(self, group, name, value):
        self.values[(group, name)] = value
        return types.SimpleNamespace(value=value)


class Entity:
    def __init__(self):
        self.isValid = True
        self.delete_calls = 0
        self.name = ''
        self.attributes = Attributes()

    def deleteMe(self):
        self.delete_calls += 1
        self.isValid = False
        return True


class Collection:
    def __init__(self):
        self.items = []

    @property
    def count(self):
        return len([item for item in self.items if getattr(item, 'isValid', True)])

    def __iter__(self):
        return iter([item for item in self.items if getattr(item, 'isValid', True)])

    def item(self, index):
        return list(self)[index]


class Plane(Entity):
    def __init__(self, y=0, normal_y=-1):
        super().__init__()
        self.geometry = types.SimpleNamespace(origin=types.SimpleNamespace(y=y),
                                              normal=types.SimpleNamespace(y=normal_y))
        self.isLightBulbOn = True


class PlaneInput:
    def setByOffset(self, base, distance):
        self.base, self.distance = base, distance
        return True


class Planes(Collection):
    def __init__(self):
        super().__init__()
        self.wrong_depth = False

    def createInput(self):
        return PlaneInput()

    def add(self, input):
        plane = Plane(input.base.geometry.origin.y + input.base.geometry.normal.y * input.distance)
        if self.wrong_depth:
            plane.geometry.origin.y += 0.01
        self.items.append(plane)
        return plane


class Sketch(Entity):
    def __init__(self, plane=None):
        super().__init__()
        self.plane = plane
        self.isComputeDeferred = False
        self.profiles = types.SimpleNamespace(count=1)


class Sketches(Collection):
    def add(self, plane):
        sketch = Sketch(plane)
        self.items.append(sketch)
        return sketch


class Occurrence(Entity):
    def __init__(self):
        super().__init__()
        self.component = Component()

    def deleteMe(self):
        for sketch in self.component.sketches:
            sketch.isValid = False
        for plane in self.component.constructionPlanes:
            plane.isValid = False
        return super().deleteMe()


class Occurrences(Collection):
    def __init__(self, forbidden=False):
        super().__init__()
        self.forbidden = forbidden
        self.add_calls = 0

    def addNewComponent(self, matrix):
        self.add_calls += 1
        if self.forbidden:
            raise RuntimeError('3 : Failed to create component: パーツ デザイン ドキュメントには 1 つのコンポーネントのみを含めることができます。')
        occurrence = Occurrence()
        self.items.append(occurrence)
        return occurrence


class Component(Entity):
    def __init__(self, forbid_children=False):
        super().__init__()
        self.name = 'Existing user component'
        self.sketches = Sketches()
        self.constructionPlanes = Planes()
        self.xZConstructionPlane = Plane()
        self.occurrences = Occurrences(forbid_children)


class Design:
    def __init__(self, intent=PART):
        self.rootComponent = Component(forbid_children=intent == PART)
        if intent is not None:
            self.designIntent = intent


def load_fake_drawing():
    adsk = types.ModuleType('adsk')
    core = types.ModuleType('adsk.core')
    fusion = types.ModuleType('adsk.fusion')
    adsk.core, adsk.fusion = core, fusion
    core.ValueInput = types.SimpleNamespace(createByReal=lambda value: value)
    core.Matrix3D = types.SimpleNamespace(create=lambda: object())
    fusion.DesignIntentTypes = types.SimpleNamespace(PartDesignIntentType=PART,
        AssemblyDesignIntentType=ASSEMBLY, HybridDesignIntentType=HYBRID)
    fusion.TemporaryBRepManager = types.SimpleNamespace(get=Mock(return_value=object()))
    path = ROOT/'fusion360/MagnetSectionSketch/fusion_drawing.py'
    spec = importlib.util.spec_from_file_location('fusion_drawing_placement_test', path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'adsk': adsk, 'adsk.core': core, 'adsk.fusion': fusion}):
        spec.loader.exec_module(module)
    return module


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.drawing = load_fake_drawing()
        edge = types.SimpleNamespace(length=1, faces=types.SimpleNamespace(count=1))
        pieces = [types.SimpleNamespace(edges=[edge]*4, faces=[types.SimpleNamespace(area=1)])]
        self.union = self.enterContext(patch.object(self.drawing, '_union_faces', return_value=pieces))
        self.draw = self.enterContext(patch.object(self.drawing, '_draw_edge',
            side_effect=lambda sketch, edge: types.SimpleNamespace(length=edge.length, isFixed=False)))
        self.enterContext(patch.object(self.drawing, '_placement_error', return_value=0))
        self.plan = dict(depth_mm=0, source=dict(result_id='gui_20261113_004512_c448fcb4',
            path='readonly-result.json', file_sha256='a'*64), bodies=[
                dict(id='magnet', name='Magnet', role='magnet', primitives=[]),
                dict(id='steel', name='Yoke', role='yoke', primitives=[])])

    def existing_part(self):
        design = Design(PART)
        root = design.rootComponent
        root.attributes.add('User', 'important', 'keep')
        root.attributes.add(self.drawing.ATTR_GROUP, 'depth_mm', '999')
        root.attributes.add(self.drawing.ATTR_GROUP, 'source', 'old-import-provenance')
        old = root.sketches.add(root.xZConstructionPlane)
        old.name = 'Existing user sketch'
        old.attributes.add('User', 'important', 'keep')
        return design, old

    def test_part_uses_root_without_adding_or_renaming_component(self):
        design, old = self.existing_part()
        root = design.rootComponent
        attrs = dict(root.attributes.values)
        report = self.drawing.build_section(design, self.plan)
        self.assertIs(report['component'], root)
        self.assertIsNone(report['occurrence'])
        self.assertEqual(report['placement'], 'part_root')
        self.assertIsNone(report['created_plane'])
        self.assertEqual(root.occurrences.add_calls, 0)
        self.assertEqual(root.name, 'Existing user component')
        self.assertEqual(root.attributes.values, attrs)
        self.assertTrue(old.isValid)
        self.assertEqual(old.name, 'Existing user sketch')
        self.assertEqual(root.sketches.count, 3)
        self.assertEqual(report['sketch_count'], 2)
        self.assertTrue(all(sketch.attributes.values[(self.drawing.ATTR_GROUP, 'import_id')] == report['import_id']
                            for sketch in report['sketches']))

    def test_part_offset_cleanup_preserves_existing_objects(self):
        design, old = self.existing_part()
        root = design.rootComponent
        old_plane = root.constructionPlanes.add(types.SimpleNamespace(base=root.xZConstructionPlane, distance=-2))
        self.plan['depth_mm'] = 12.5
        report = self.drawing.build_section(design, self.plan)
        self.assertIsNotNone(report['created_plane'])
        self.assertAlmostEqual(report['created_plane'].geometry.origin.y, 1.25)
        self.drawing.cleanup_section(report)
        self.assertTrue(old.isValid)
        self.assertTrue(old_plane.isValid)
        self.assertTrue(root.xZConstructionPlane.isValid)
        self.assertEqual(root.xZConstructionPlane.delete_calls, 0)
        self.assertFalse(report['created_plane'].isValid)
        self.assertTrue(all(not sketch.isValid for sketch in report['sketches']))
        self.assertEqual(root.sketches.count, 1)
        self.assertEqual(root.constructionPlanes.count, 1)

    def test_failure_rolls_back_partial_part_import_only(self):
        design, old = self.existing_part()
        root = design.rootComponent
        attrs = dict(root.attributes.values)
        self.plan['depth_mm'] = -12.5
        def fail_second(sketch, edge):
            if sketch.attributes.values[(self.drawing.ATTR_GROUP, 'body_id')] == 'steel':
                raise RuntimeError('Simulated native drawing failure')
            return types.SimpleNamespace(length=edge.length, isFixed=False)
        self.draw.side_effect = fail_second
        with self.assertRaisesRegex(RuntimeError, 'Simulated native drawing failure'):
            self.drawing.build_section(design, self.plan)
        self.assertTrue(old.isValid)
        self.assertEqual(root.attributes.values, attrs)
        self.assertEqual(root.sketches.count, 1)
        self.assertEqual(root.constructionPlanes.count, 0)
        self.assertEqual(root.xZConstructionPlane.delete_calls, 0)
        self.assertEqual(root.occurrences.add_calls, 0)

    def test_failure_at_zero_depth_never_deletes_origin_plane(self):
        design, old = self.existing_part()
        self.draw.side_effect = RuntimeError('draw failed')
        with self.assertRaisesRegex(RuntimeError, 'draw failed'):
            self.drawing.build_section(design, self.plan)
        self.assertTrue(design.rootComponent.xZConstructionPlane.isValid)
        self.assertEqual(design.rootComponent.xZConstructionPlane.delete_calls, 0)
        self.assertEqual(design.rootComponent.sketches.count, 1)
        self.assertTrue(old.isValid)

    def test_invalid_created_offset_plane_is_rolled_back(self):
        design, old = self.existing_part()
        root = design.rootComponent
        root.constructionPlanes.wrong_depth = True
        self.plan['depth_mm'] = 12.5
        with self.assertRaises(self.drawing.DrawingError):
            self.drawing.build_section(design, self.plan)
        self.assertEqual(len(root.constructionPlanes.items), 1)
        self.assertEqual(root.constructionPlanes.count, 0)
        self.assertTrue(old.isValid)
        self.assertEqual(root.xZConstructionPlane.delete_calls, 0)

    def test_repeated_root_imports_have_separate_provenance_and_cleanup(self):
        design, old = self.existing_part()
        first = self.drawing.build_section(design, self.plan)
        second = self.drawing.build_section(design, self.plan)
        self.assertNotEqual(first['import_id'], second['import_id'])
        self.drawing.cleanup_section(second)
        self.assertTrue(all(sketch.isValid for sketch in first['sketches']))
        self.assertTrue(all(not sketch.isValid for sketch in second['sketches']))
        self.assertTrue(old.isValid)
        self.assertEqual(design.rootComponent.sketches.count, 3)
        self.assertEqual(design.rootComponent.attributes.values[(self.drawing.ATTR_GROUP, 'source')],
                         'old-import-provenance')

    def test_hybrid_import_and_cleanup_use_only_new_occurrence(self):
        design = Design(HYBRID)
        root = design.rootComponent
        old = root.occurrences.addNewComponent(object())
        report = self.drawing.build_section(design, self.plan)
        self.assertEqual(report['placement'], 'new_component')
        self.assertIsNotNone(report['occurrence'])
        self.assertIsNot(report['component'], root)
        self.drawing.cleanup_section(report)
        self.assertTrue(old.isValid)
        self.assertFalse(report['occurrence'].isValid)
        self.assertEqual(root.occurrences.count, 1)
        self.assertEqual(root.name, 'Existing user component')

    def test_hybrid_drawing_failure_rolls_back_new_occurrence(self):
        design = Design(HYBRID)
        old = design.rootComponent.occurrences.addNewComponent(object())
        self.draw.side_effect = RuntimeError('draw failed')
        with self.assertRaisesRegex(RuntimeError, 'draw failed'):
            self.drawing.build_section(design, self.plan)
        self.assertTrue(old.isValid)
        self.assertEqual(design.rootComponent.occurrences.count, 1)
        self.assertFalse(design.rootComponent.occurrences.items[-1].isValid)

    def test_legacy_api_without_design_intent_creates_component(self):
        design = Design(None)
        report = self.drawing.build_section(design, self.plan)
        self.assertEqual(report['placement'], 'new_component')
        self.assertIsNotNone(report['occurrence'])
        self.assertEqual(design.rootComponent.occurrences.count, 1)

    def test_assembly_rejected_before_native_geometry_or_document_changes(self):
        design = Design(ASSEMBLY)
        with self.assertRaises(self.drawing.DrawingError):
            self.drawing.build_section(design, self.plan)
        self.union.assert_not_called()
        self.drawing.adsk.fusion.TemporaryBRepManager.get.assert_not_called()
        self.assertEqual(design.rootComponent.occurrences.add_calls, 0)
        self.assertEqual(design.rootComponent.sketches.count, 0)
        self.assertEqual(design.rootComponent.constructionPlanes.count, 0)
        self.assertEqual(design.designIntent, ASSEMBLY)


if __name__ == '__main__':
    unittest.main()
