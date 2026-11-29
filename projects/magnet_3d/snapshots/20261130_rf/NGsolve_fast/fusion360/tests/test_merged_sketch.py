"""Magnet-pocket grouping/lifecycle tests with a narrowly mocked Fusion API.

Geometry distances and offsets are tested separately in test_clearance. Here
the native sketch reports one closed rectangular profile per four drawn edges,
so tests exercise real adapter grouping and rollback without claiming native
Fusion CAD validation.
"""
from __future__ import annotations

import copy
import json
import types
import unittest
from unittest.mock import patch

import test_fusion_placement as placement


class ProfileCount:
    def __init__(self, sketch, forced=None):
        self.sketch, self.forced = sketch, forced

    @property
    def count(self):
        return self.forced if self.forced is not None else len(self.sketch.drawn_curves) // 4


class MergedSketch(placement.Sketch):
    def __init__(self, plane, forced_profiles=None):
        super().__init__(plane)
        self.drawn_curves = []
        self.profiles = ProfileCount(self, forced_profiles)


class Curve(placement.Entity):
    def __init__(self, edge):
        super().__init__()
        self.length = edge.length
        self.isFixed = False


def rectangle_body(index, role='magnet'):
    x, z = (index * 10.0, 2.0) if role == 'magnet' else (-3.0, -10.0)
    identifier = f'magnet_{index}' if role == 'magnet' else 'steel'
    return dict(id=identifier, name=identifier, role=role, primitives=[
        dict(kind='polygon', points=[[x, z], [x+5, z], [x+5, z+5], [x, z+5]])])


def section_plan(magnets=10, yoke=False, depth=0):
    bodies = [rectangle_body(i) for i in range(magnets)]
    if yoke:
        bodies.append(rectangle_body(0, role='yoke'))
    return dict(depth_mm=depth, clearance_mm=0.05, clearance_convention='per_side_outward',
                source=dict(result_id='gui_20261113_004512_c448fcb4',
                            path='readonly-result.json', file_sha256='a'*64), bodies=bodies)


class MergedSketchTests(unittest.TestCase):
    def setUp(self):
        self.drawing = placement.load_fake_drawing()
        self.forced_profiles = None

        def add_sketch(collection, plane):
            sketch = MergedSketch(plane, self.forced_profiles)
            collection.items.append(sketch)
            return sketch

        self.enterContext(patch.object(placement.Sketches, 'add', add_sketch))
        edge = types.SimpleNamespace(length=0.5, faces=types.SimpleNamespace(count=1))
        pieces = [types.SimpleNamespace(edges=[edge]*4,
                                       faces=[types.SimpleNamespace(area=0.25)])]
        self.union = self.enterContext(patch.object(self.drawing, '_union_faces', return_value=pieces))

        def draw(sketch, edge):
            curve = Curve(edge)
            sketch.drawn_curves.append(curve)
            return curve

        self.draw = self.enterContext(patch.object(self.drawing, '_draw_edge', side_effect=draw))
        self.enterContext(patch.object(self.drawing, '_placement_error', return_value=0))

    def existing_part(self):
        design = placement.Design(placement.PART)
        root = design.rootComponent
        root.attributes.add('User', 'important', 'keep')
        root.attributes.add(self.drawing.ATTR_GROUP, 'source', 'prior-source')
        old = root.sketches.add(root.xZConstructionPlane)
        old.name = 'Existing user sketch'
        return design, old

    def test_ten_magnets_share_one_closed_sketch(self):
        report = self.drawing.build_section(placement.Design(), section_plan(), separate=False)
        self.assertEqual(report['magnet_count'], 10)
        self.assertEqual(report['magnet_sketch_count'], 1)
        self.assertEqual(report['sketch_count'], 1)
        self.assertEqual(report['curve_count'], 40)
        self.assertEqual(report['sketches'][0].profiles.count, 10)
        self.assertEqual(report['clearance_mm'], 0.05)
        summary = report['sketch_reports'][0]
        self.assertEqual(summary['role'], 'magnet')
        self.assertEqual(summary['body_ids'], [f'magnet_{i}' for i in range(10)])
        self.assertEqual(summary['curve_count'], 40)
        self.assertEqual(summary['profile_count'], 10)

    def test_yoke_remains_separate_from_magnet_pocket_sketch(self):
        report = self.drawing.build_section(placement.Design(), section_plan(yoke=True), separate=False)
        self.assertEqual(report['sketch_count'], 2)
        self.assertEqual(report['magnet_sketch_count'], 1)
        self.assertEqual(len(report['body_reports']), 11)
        by_role = {item['role']: item for item in report['sketch_reports']}
        self.assertEqual(by_role['magnet']['profile_count'], 10)
        self.assertEqual(by_role['yoke']['body_ids'], ['steel'])
        self.assertEqual(by_role['yoke']['profile_count'], 1)
        self.assertEqual(by_role['yoke']['curve_count'], 4)

    def test_only_yoke_does_not_create_empty_magnet_sketch(self):
        report = self.drawing.build_section(placement.Design(), section_plan(magnets=0, yoke=True), separate=False)
        self.assertEqual(report['magnet_count'], 0)
        self.assertEqual(report['magnet_sketch_count'], 0)
        self.assertEqual(report['sketch_count'], 1)
        self.assertEqual(report['sketch_reports'][0]['body_ids'], ['steel'])

    def test_curve_provenance_identifies_each_magnet_without_duplicate_contours(self):
        report = self.drawing.build_section(placement.Design(), section_plan(magnets=3), separate=False)
        sketch = report['sketches'][0]
        group = self.drawing.ATTR_GROUP
        self.assertEqual(json.loads(sketch.attributes.values[(group, 'body_ids')]),
                         ['magnet_0', 'magnet_1', 'magnet_2'])
        self.assertEqual(sketch.attributes.values[(group, 'role')], 'magnet')
        self.assertEqual(len(sketch.drawn_curves), 12)
        for identifier in ('magnet_0', 'magnet_1', 'magnet_2'):
            curves = [curve for curve in sketch.drawn_curves
                      if curve.attributes.values[(group, 'body_id')] == identifier]
            self.assertEqual(len(curves), 4)
            self.assertTrue(all(curve.attributes.values[(group, 'import_id')] == report['import_id'] for curve in curves))
            self.assertTrue(all(float(curve.attributes.values[(group, 'clearance_mm')]) == 0.05 for curve in curves))
            self.assertTrue(all(curve.isFixed for curve in curves))

    def test_part_import_and_cleanup_preserve_root_and_old_sketch(self):
        design, old = self.existing_part()
        root = design.rootComponent
        attrs, name = dict(root.attributes.values), root.name
        report = self.drawing.build_section(design, section_plan(depth=12.5), separate=False)
        self.assertEqual(root.occurrences.add_calls, 0)
        self.assertEqual(root.sketches.count, 2)
        self.assertEqual(root.attributes.values, attrs)
        self.assertEqual(root.name, name)
        self.assertTrue(old.isValid)
        self.drawing.cleanup_section(report)
        self.assertTrue(old.isValid)
        self.assertEqual(root.sketches.count, 1)
        self.assertEqual(root.constructionPlanes.count, 0)
        self.assertEqual(root.xZConstructionPlane.delete_calls, 0)

    def test_hybrid_import_groups_magnets_in_one_new_child(self):
        design = placement.Design(placement.HYBRID)
        existing = design.rootComponent.occurrences.addNewComponent(object())
        report = self.drawing.build_section(design, section_plan(), separate=False)
        self.assertIsNotNone(report['occurrence'])
        self.assertEqual(report['component'].sketches.count, 1)
        self.assertEqual(design.rootComponent.occurrences.count, 2)
        self.drawing.cleanup_section(report)
        self.assertTrue(existing.isValid)
        self.assertEqual(design.rootComponent.occurrences.count, 1)

    def test_wrong_number_of_closed_pockets_rolls_back_owned_geometry(self):
        design, old = self.existing_part()
        self.forced_profiles = 2  # Three rectangles must have three separate holes.
        with self.assertRaises(self.drawing.DrawingError):
            self.drawing.build_section(design, section_plan(magnets=3, depth=12.5), separate=False)
        self.assertTrue(old.isValid)
        self.assertEqual(design.rootComponent.sketches.count, 1)
        self.assertEqual(design.rootComponent.constructionPlanes.count, 0)
        self.assertEqual(design.rootComponent.occurrences.add_calls, 0)

    def test_partial_merged_draw_failure_keeps_existing_root_objects(self):
        design, old = self.existing_part()
        original_draw = self.draw.side_effect
        def fail_midway(sketch, edge):
            if len(sketch.drawn_curves) == 7:
                raise RuntimeError('Simulated seventh-edge failure')
            return original_draw(sketch, edge)
        self.draw.side_effect = fail_midway
        with self.assertRaisesRegex(RuntimeError, 'seventh-edge failure'):
            self.drawing.build_section(design, section_plan(magnets=3), separate=False)
        self.assertTrue(old.isValid)
        self.assertEqual(design.rootComponent.sketches.count, 1)
        self.assertEqual(design.rootComponent.xZConstructionPlane.delete_calls, 0)

    def test_plan_is_unchanged_and_repeated_imports_have_independent_ownership(self):
        design, old = self.existing_part()
        plan = section_plan(magnets=2)
        before = copy.deepcopy(plan)
        first = self.drawing.build_section(design, plan, separate=False)
        second = self.drawing.build_section(design, plan, separate=False)
        self.assertEqual(plan, before)
        self.assertNotEqual(first['import_id'], second['import_id'])
        self.drawing.cleanup_section(second)
        self.assertTrue(first['sketches'][0].isValid)
        self.assertTrue(old.isValid)
        self.assertEqual(design.rootComponent.sketches.count, 2)


if __name__ == '__main__':
    unittest.main()
