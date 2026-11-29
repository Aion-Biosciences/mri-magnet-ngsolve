"""Descriptive names use current physical data, never stale case labels."""
import copy
import math
import tempfile
import unittest
from pathlib import Path

from magnet_gui.condition_identity import describe_condition
from magnet_gui.solver_adapter import active_variables
from magnet_gui.storage import ProjectStore
from adjoint_test_projects import outer_circular_project
from solver_smoke_project import smoke_project


class ConditionIdentityTests(unittest.TestCase):
    def test_actual_count_and_rotated_section_ignore_name_source_and_recipe_labels(self):
        project = smoke_project()
        project['name'] = '98磁石・27角度 / ROI z=40 mm'
        project['metadata']['source_snapshot'] = {'physical_magnet_count': 98}
        before = copy.deepcopy(project)
        info = describe_condition(project)
        self.assertEqual(info['summary']['magnet_count'], 2)
        self.assertEqual(info['summary']['inner_magnet_count'], 2)
        self.assertEqual(info['summary']['active_angle_count'], len(active_variables(project)))
        self.assertIn('磁石2個', info['title'])
        self.assertNotIn('98磁石', info['title'])
        self.assertEqual(project, before)
        section = info['summary']['section_groups'][0]['section']
        body = next(b for b in project['bodies'] if b['role'] == 'magnet')
        points = body['geometry']['vertices_mm']
        angle = .61
        body['geometry']['vertices_mm'] = [[x*math.cos(angle)-z*math.sin(angle),
                                          x*math.sin(angle)+z*math.cos(angle)] for x, z in points]
        rotated = describe_condition(project)
        self.assertEqual(len(rotated['summary']['section_groups']), 1)
        for actual, expected in zip(rotated['summary']['section_groups'][0]['section']['side_lengths_mm'], section['side_lengths_mm']):
            self.assertAlmostEqual(actual, expected)

    def test_outer_angles_and_yoke_thickness_are_measured(self):
        project = outer_circular_project()
        info = describe_condition(project)
        self.assertEqual(info['summary']['magnet_count'], 4)
        self.assertEqual(info['summary']['outer_magnet_count'], 2)
        self.assertIn('外 3 × 8 mm角柱', info['title'])
        self.assertAlmostEqual(info['summary']['yoke']['thickness_mm'], 7.)
        for angle in info['summary']['outer_support_angles_deg']:
            self.assertAlmostEqual(angle, 15.)
        self.assertEqual(info['summary']['active_angle_count'], len(active_variables(project)))
        project['outer_yoke']['thickness_mm'] = 999.
        for body in project['bodies']:
            if body['id'].startswith('outer'):
                body['angle_rad'] = math.radians(77.)
        measured = describe_condition(project)
        self.assertAlmostEqual(measured['summary']['yoke']['thickness_mm'], 7.)
        self.assertAlmostEqual(measured['summary']['outer_support_angles_deg'][0], 15.)

    def test_fixed_variables_and_body_flags_match_solver_selection(self):
        project = outer_circular_project()
        project['outer_layout']['groups'][0]['angle']['mode'] = 'fixed'
        variable = next(v for v in project['design_variables'] if v['kind'] == 'supported_rotation')
        variable.update(fixed=True, optimization_enabled=False, min_deg=15., max_deg=15.)
        for body in project['bodies']:
            if body['id'].startswith('outer'):
                body['fixed'] = True
        self.assertEqual(describe_condition(project)['summary']['active_angle_count'], len(active_variables(project)))
        inner = next(v for v in project['design_variables'] if v['kind'] != 'supported_rotation')
        inner['fixed'] = True
        self.assertEqual(describe_condition(project)['summary']['active_angle_count'], 0)

    def test_mixed_depth_and_sections_are_not_presented_as_uniform(self):
        project = smoke_project()
        magnets = [b for b in project['bodies'] if b['role'] == 'magnet']
        magnets[1]['geometry'] = dict(kind='cylinder', center_xz_mm=[4., 4.], radius_mm=2.2,
                                     y_interval_mm=[-1., 1.])
        info = describe_condition(project)
        self.assertEqual(len(info['summary']['section_groups']), 2)
        self.assertEqual(len(info['summary']['segment_lengths_mm']), 2)
        self.assertIn('内断面2種', info['title'])
        self.assertIn('片長2種', info['title'])

    def test_filename_ascii_short_and_exact_physics_discriminator(self):
        project = outer_circular_project()
        first = describe_condition(project)
        self.assertLessEqual(len(first['filename_slug']), 100)
        self.assertRegex(first['filename_slug'], r'^[A-Za-z0-9_.-]+$')
        project['name'] = 'renamed / .. 🔧'
        project['source'] = {'run_id': 'unrelated_older_geometry'}
        self.assertEqual(first['filename_slug'], describe_condition(project)['filename_slug'])
        body = next(b for b in project['bodies'] if b['role'] == 'magnet')
        body['magnetization']['Br_T'][0] += .00001
        self.assertNotEqual(first['filename_slug'], describe_condition(project)['filename_slug'])
        project['roi']['center_mm'][0] = 1.
        self.assertIn('@(1,0,', describe_condition(project)['title'])

    def test_repeated_save_preserves_changed_user_label_and_original_label_separately(self):
        project = smoke_project()
        original_label = project['name']
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory))
            first = store.save(project, name='試作の条件 A')
            loaded = store.load(first['id'])
            second = store.save(loaded, name='試作の条件 B')
            reopened = store.load(second['id'])
            self.assertEqual(loaded['metadata']['user_label'], '試作の条件 A')
            self.assertEqual(reopened['metadata']['user_label'], '試作の条件 B')
            self.assertEqual(reopened['metadata']['original_label'], original_label)
            self.assertEqual(reopened['name'], describe_condition(project)['title'])
            self.assertEqual(first['name'], second['name'])
            self.assertNotIn('user_label', project['metadata'])


if __name__ == '__main__':
    unittest.main()
