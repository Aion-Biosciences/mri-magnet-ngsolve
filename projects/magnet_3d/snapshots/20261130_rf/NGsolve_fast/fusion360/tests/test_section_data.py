"""Offline archive/section checks. No Fusion, FEM, meshing, or source writes.

Run from the repository root:
    python -B -m unittest discover -s fusion360/tests -v
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'fusion360' / 'MagnetSectionSketch'))
from section_data import SectionDataError, build_section, discover_results, load_result


LATEST_NAME = ('result_20261113_004513_JST_RMS_total_14489.918ppm_'
               'Bmean_31.685367mT__gui_20261113_004512_c448fcb4.json')
SEGMENTED_NAME = ('result_20261112_231602_JST_RMS_total_9983.236ppm_'
                  'Bmean_45.729896mT__gui_20261112_231601_6285a2bc.json')


def digest(project):
    raw = json.dumps(project, ensure_ascii=False, sort_keys=True,
                     separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode('utf8')).hexdigest()


def box_geometry(x=0.0, z=0.0, width=5.0, height=7.0, depth=(-30.0, 30.0)):
    return dict(kind='prism', vertices_mm=[[x, z], [x + width, z],
                                        [x + width, z + height], [x, z + height]],
                y_interval_mm=list(depth))


def body(identifier, geometry, role='magnet'):
    return dict(id=identifier, name=identifier, role=role, geometry=geometry)


def synthetic_archive():
    identifier = 'gui_20261118_123456_1234abcd'
    project = dict(schema_version='1.0', id='offline_fixture', name='断面テスト', revision=1,
                   units=dict(length='mm', angle='deg', field='T'),
                   source=dict(run_id=identifier, computed=True,
                               case_path='nonexistent-run/output/project.json'),
                   bodies=[body('magnet', box_geometry())])
    archive = dict(job_id=identifier, result_id=identifier,
                   started_at='2026-11-18T03:34:56+00:00',
                   started_at_jst='2026-11-18T12:34:56+09:00',
                   optimization_status='iteration_limit',
                   metrics=dict(total_RMS_ppm=123.456789, mean_mT=31.234567891),
                   field_directory='deliberately-missing/run/output')
    return dict(format='magnet-studio-project', version=1, id='offline_fixture',
                saved_at='2026-11-18T03:40:00+00:00', digest=digest(project),
                project=project, result_archive=archive)


class SectionDataTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def write_archive(self, record=None, filename='result_fixture.json', recompute=True):
        record = copy.deepcopy(synthetic_archive() if record is None else record)
        if recompute and 'project' in record:
            record['digest'] = digest(record['project'])
        path = self.directory / filename
        path.write_text(json.dumps(record, ensure_ascii=False), encoding='utf8')
        return path

    def test_standalone_snapshot_needs_no_run_or_solver(self):
        path = self.write_archive()
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        loaded = load_result(path)
        section = build_section(loaded, 12.3456789)
        self.assertEqual(section['depth_mm'], 12.3456789)
        self.assertEqual(section['body_count'], 1)
        self.assertEqual(section['bodies'][0]['primitives'],
                         [dict(kind='polygon', points=[[0.0, 0.0], [5.0, 0.0],
                                                       [5.0, 7.0], [0.0, 7.0]])])
        self.assertEqual(loaded['metrics']['mean_mT'], 31.234567891)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)
        self.assertEqual(list(self.directory.iterdir()), [path])

    def test_section_and_returned_points_do_not_mutate_loaded_archive(self):
        loaded = load_result(self.write_archive())
        before = copy.deepcopy(loaded)
        first = build_section(loaded, 0)
        first['bodies'][0]['primitives'][0]['points'][0][0] = 999
        self.assertEqual(loaded, before)
        self.assertEqual(build_section(loaded, 0)['bodies'][0]['primitives'][0]['points'][0], [0.0, 0.0])

    def test_depth_closed_endfaces_and_outside_rejection(self):
        loaded = load_result(self.write_archive())
        for depth in (-30, 0, 30):
            with self.subTest(depth=depth):
                self.assertEqual(build_section(loaded, depth)['body_count'], 1)
        for depth in (-30.001, 30.001, float('nan'), float('inf')):
            with self.subTest(depth=depth):
                with self.assertRaises(SectionDataError):
                    build_section(loaded, depth)

    def test_selection_filters_magnets_and_yoke(self):
        record = synthetic_archive()
        record['project']['bodies'].append(body('steel', box_geometry(z=-8), 'yoke'))
        loaded = load_result(self.write_archive(record))
        self.assertEqual(build_section(loaded, 0, include_yoke=False)['magnet_count'], 1)
        self.assertEqual(build_section(loaded, 0, include_magnets=False)['yoke_count'], 1)
        self.assertEqual(len(build_section(loaded, 0, include_yoke=False)['bodies']), 1)
        with self.assertRaises(SectionDataError):
            build_section(loaded, 0, include_yoke=False, include_magnets=False)

    def test_union_uses_each_leaf_depth_not_parent_envelope(self):
        record = synthetic_archive()
        record['project']['bodies'] = [body('steel', dict(kind='union', parts=[
            box_geometry(depth=(-10, -2)),
            dict(kind='union', parts=[box_geometry(x=10, depth=(2, 10))]),
        ], y_interval_mm=[-100, 100]), 'yoke')]
        loaded = load_result(self.write_archive(record))
        self.assertEqual(loaded['depth_bounds_mm'], [-10, 10])
        self.assertEqual(build_section(loaded, -6)['primitive_count'], 1)
        self.assertEqual(build_section(loaded, 6)['primitive_count'], 1)
        self.assertEqual(build_section(loaded, 6)['bodies'][0]['primitives'][0]['points'][0], [10, 0])
        with self.assertRaises(SectionDataError):
            build_section(loaded, 0)

    def test_circles_and_mirrored_arc_support_remain_analytic(self):
        record = synthetic_archive()
        record['project']['bodies'] = [body('round', dict(kind='cylinder', center_xz_mm=[-3.25, 8.75],
                                                        radius_mm=2.125, y_interval_mm=[-4, 4]))]
        for side in (-1, 1):
            record['project']['bodies'].append(body('steel_'+str(side), dict(
                kind='arc_support', radius_mm=20.0, thickness_mm=8.0, alpha_rad=0.1,
                pivot_x_mm=side*15.0, z_offset_mm=-2.5, side=side, y_interval_mm=[-8, 8]), 'yoke'))
        plan = build_section(load_result(self.write_archive(record)), 0)
        self.assertEqual(plan['bodies'][0]['primitives'],
                         [dict(kind='circle', center=[-3.25, 8.75], radius=2.125)])
        for entry, side in zip(plan['bodies'][1:], (-1, 1)):
            self.assertEqual(entry['primitives'], [dict(kind='arc_support', pivot=[15.0*side, -2.5],
                                                        radius=20.0, thickness=8.0,
                                                        alpha_rad=0.1, side=side)])

    def test_archive_digest_and_result_identity_are_required(self):
        original = synthetic_archive()
        cases = []
        changed = copy.deepcopy(original); changed['project']['bodies'][0]['geometry']['vertices_mm'][0][0] = 0.1
        cases.append(changed)
        changed = copy.deepcopy(original); changed['result_archive']['result_id'] = 'different-run'; cases.append(changed)
        changed = copy.deepcopy(original); changed['result_archive']['job_id'] = 'different-run'; cases.append(changed)
        for index, record in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(SectionDataError):
                load_result(self.write_archive(record, recompute=False))

    def test_inward_arc_supports_retain_signed_analytic_geometry(self):
        record = synthetic_archive()
        for side in (-1, 1):
            record['project']['bodies'].append(body('inward_'+str(side), dict(
                kind='arc_support', radius_mm=20., thickness_mm=8., alpha_rad=-math.pi/6,
                pivot_x_mm=15.*side, z_offset_mm=2.5, side=side, y_interval_mm=[-8., 8.]), 'yoke'))
        plan = build_section(load_result(self.write_archive(record)), 0)
        for entry in plan['bodies'][1:]:
            self.assertEqual(entry['primitives'][0]['alpha_rad'], -math.pi/6)
        for bad in (-math.pi/2, -math.pi):
            record['project']['bodies'][-1]['geometry']['alpha_rad'] = bad
            with self.subTest(bad=bad), self.assertRaises(SectionDataError):
                load_result(self.write_archive(record))

    def test_initial_conditions_and_manual_snapshots_are_rejected(self):
        for change in ('plain_initial_project', 'no_archive', 'not_computed'):
            record = synthetic_archive()
            if change == 'plain_initial_project':
                record = record['project']
                record['source']['computed'] = False
            elif change == 'no_archive':
                record.pop('result_archive')
            else:
                record['project']['source']['computed'] = False
            with self.subTest(change=change), self.assertRaises(SectionDataError):
                load_result(self.write_archive(record))

    def test_wrong_units_and_schema_are_not_silently_converted(self):
        for field, value in [('length', 'cm'), ('angle', 'rad'), ('field', 'mT')]:
            record = synthetic_archive(); record['project']['units'][field] = value
            with self.subTest(field=field), self.assertRaises(SectionDataError):
                load_result(self.write_archive(record))
        record = synthetic_archive(); record['project']['schema_version'] = '2.0'
        with self.assertRaises(SectionDataError):
            load_result(self.write_archive(record))

    def test_invalid_geometry_is_rejected_before_depth_filtering(self):
        geometries = [
            dict(kind='unknown', y_interval_mm=[100, 200]),
            dict(kind='cylinder', center_xz_mm=[0, 0], radius_mm=0, y_interval_mm=[100, 200]),
            dict(kind='prism', vertices_mm=[[0, 0], [1, 0], [2, 0]], y_interval_mm=[100, 200]),
            dict(kind='prism', vertices_mm=[[0, 0], [3, 3], [0, 3], [2, 0]], y_interval_mm=[100, 200]),
            dict(kind='prism', vertices_mm=[[0, 0], [3, 0], [3, 0], [0, 3]], y_interval_mm=[100, 200]),
            box_geometry(depth=(1, 1)),
            dict(kind='arc_support', radius_mm=10, thickness_mm=3, alpha_rad=math.pi,
                 pivot_x_mm=4, side=1, y_interval_mm=[100, 200]),
            dict(kind='union', parts=[]),
        ]
        for index, geometry in enumerate(geometries):
            record = synthetic_archive(); record['project']['bodies'][0]['geometry'] = geometry
            with self.subTest(index=index), self.assertRaises(SectionDataError):
                load_result(self.write_archive(record))

    def test_nonfinite_json_rejected_even_in_metadata(self):
        record = synthetic_archive()
        record['result_archive']['metrics']['mean_mT'] = float('nan')
        with self.assertRaises(SectionDataError):
            load_result(self.write_archive(record))
        path = self.directory / 'result_fixture.json'
        path.write_text('{"number": 1e999}', encoding='utf8')
        with self.assertRaises(SectionDataError):
            load_result(path)

    def test_discovery_orders_actual_time_not_save_time_filename_or_mtime(self):
        earlier = synthetic_archive()
        earlier['result_archive']['started_at'] = '2026-11-18T15:30:00+09:00'  # 06:30Z
        earlier['saved_at'] = '2099-01-01T00:00:00+00:00'
        later = synthetic_archive()
        later['result_archive']['started_at'] = '2026-11-18T07:00:00+00:00'
        late_path = self.write_archive(later, 'result_a_later.json')
        early_path = self.write_archive(earlier, 'result_z_earlier.json')
        os.utime(late_path, (1, 1))
        os.utime(early_path, (1000, 1000))
        (self.directory / 'result_bad.json').write_text('{', encoding='utf8')
        self.write_archive(later, 'project_manual.json')
        records = discover_results(self.directory)
        self.assertEqual([entry['filename'] for entry in records], [late_path.name, early_path.name])

    def test_timezone_required_for_calculation_start(self):
        record = synthetic_archive()
        record['result_archive']['started_at'] = '2026-11-18T12:34:56'
        with self.assertRaises(SectionDataError):
            load_result(self.write_archive(record))


@unittest.skipUnless((ROOT / 'gui/projects' / LATEST_NAME).is_file(), 'Real snapshot is not in this checkout')
class RealResultTests(unittest.TestCase):
    def test_latest_unsegmented_result_has_ten_exact_magnets_across_sixty_mm(self):
        path = ROOT / 'gui/projects' / LATEST_NAME
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        result = load_result(path)
        self.assertEqual(result['depth_bounds_mm'], [-30, 30])
        expected = {b['id']: b['geometry']['vertices_mm']
                    for b in result['project']['bodies'] if b['role'] == 'magnet'}
        self.assertEqual(len(expected), 10)
        for depth in (-30, -12.345, 0, 14.321, 30):
            plan = build_section(result, depth)
            self.assertEqual((plan['magnet_count'], plan['yoke_count'], plan['body_count']), (10, 1, 11))
            actual = {b['id']: b['primitives'][0]['points'] for b in plan['bodies'] if b['role'] == 'magnet'}
            self.assertEqual(actual, expected)
        for depth in (-30.01, 30.01):
            with self.assertRaises(SectionDataError):
                build_section(result, depth)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)

    @unittest.skipUnless((ROOT / 'gui/projects' / SEGMENTED_NAME).is_file(), 'Segmented snapshot unavailable')
    def test_previous_segmented_result_distinguishes_inner_bar_from_gap(self):
        path = ROOT / 'gui/projects' / SEGMENTED_NAME
        before = path.read_bytes()
        result = load_result(path)
        center = build_section(result, 0)
        gap = build_section(result, 6)
        other = build_section(result, 10)
        self.assertEqual(center['magnet_count'], 10)
        self.assertEqual(gap['magnet_count'], 2)
        self.assertEqual(other['magnet_count'], 10)
        self.assertEqual({b['id'] for b in gap['bodies'] if b['role'] == 'magnet'}, {'outer_L', 'outer_R'})
        self.assertTrue(all(b['id'].endswith('_s2') for b in center['bodies'] if b['id'].startswith('inner')))
        self.assertTrue(all(b['id'].endswith('_s3') for b in other['bodies'] if b['id'].startswith('inner')))
        self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
