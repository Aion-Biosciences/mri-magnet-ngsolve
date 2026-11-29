"""RF Chapter 1 contract/routing tests; no native FEM and no field solve."""
import copy
import json
import math
import unittest

from magnet_gui.rf_schema import default_design, normalize_design, design_digest, condition_name, PARAMETERS, CATALOG_PARAMETERS
from magnet_gui.rf_materials import catalogs
from magnet_gui.rf_geometry import build_geometry


def project():
    return dict(roi=dict(shape='ellipsoid', center_mm=[0., 0., 21.], full_dimensions_mm=[10., 10., 3.]),
                bodies=[dict(id='magnet', role='magnet', geometry=dict(kind='prism',
                             vertices_mm=[[-10., -5.], [10., -5.], [10., 10.], [-10., 10.]],
                             y_interval_mm=[-10., 10.])),
                        dict(id='yoke', role='yoke', geometry=dict(kind='prism',
                             vertices_mm=[[-20., -8.], [20., -8.], [20., -5.], [-20., -5.]],
                             y_interval_mm=[-15., 15.]))])


def source():
    return dict(result_id='gui_test', field_signature='a'*64, project_sha256='b'*64,
                field_manifest_sha256='c'*64, dc_model_version='test/1')


class RfDomainTests(unittest.TestCase):
    def test_defaults_si_roundtrip_and_unconfirmed_materials(self):
        p = project()
        original = copy.deepcopy(p)
        d = default_design(p, source())
        self.assertEqual(d['coil']['inner_diameter_m'], .01)
        self.assertEqual(d['pcb']['copper_thickness_m'], 35e-6)
        self.assertEqual(d['litz']['bare_diameter_m'], 40e-6)
        self.assertEqual(d['materials']['SS400']['status'], 'unknown')
        self.assertIsNone(d['materials']['SS400']['mu_r_loss'])
        self.assertEqual(normalize_design(json.loads(json.dumps(d))), d)
        self.assertEqual(p, original)
        self.assertIn('PCB_1層_1oz_3巻', condition_name(d))
        self.assertTrue(all(x['status'] == 'unconfirmed' for x in catalogs()['litz']))

    def test_hash_invalidates_material_frequency_circuit_and_precision(self):
        d = default_design(project(), source())
        baseline = design_digest(d)
        changes = [('materials', 'Cu', 'conductivity_S_m', 57e6),
                   ('numerics', 'frequency_hz', 2.244e6),
                   ('numerics', 'order', 3), ('circuit', 'tuning_capacitance_F', 30e-9)]
        for path in changes:
            changed = copy.deepcopy(d)
            cursor = changed
            for key in path[:-2]:
                cursor = cursor[key]
            cursor[path[-2]] = path[-1]
            self.assertNotEqual(design_digest(changed), baseline)

    def test_source_binding_and_alias(self):
        d = default_design(project(), source())
        alias = dict(source(), result_id='bundle_test')
        self.assertEqual(normalize_design(d, alias)['source_dc']['result_id'], 'bundle_test')
        with self.assertRaisesRegex(ValueError, '参照静磁場'):
            normalize_design(d, dict(source(), field_signature='d'*64))
        with self.assertRaisesRegex(ValueError, 'SHA256'):
            normalize_design(d, dict(source(), field_signature='bad'))

    def test_rejects_wrong_units_nan_booleans_and_invalid_topology(self):
        d = default_design(project(), source())
        edits = [('coil', 'inner_diameter_mm', 10), ('coil', 'turns', True),
                 ('coil', 'inner_diameter_m', float('nan')), ('pcb', 'layers', 5),
                 ('pcb', 'connection', 'shorted'), ('coil', 'clearance_m', .0009),
                 ('litz', 'bare_diameter_m', .0004), ('litz', 'bundle_diameter_m', .0001),
                 ('numerics', 'worker_threads', 96), ('materials', 'untrusted', {})]
        for group, key, value in edits:
            c = copy.deepcopy(d); c[group][key] = value
            with self.subTest(group=group, key=key), self.assertRaises(ValueError):
                normalize_design(c)
        d['pcb']['layer_copper_thickness_m'] = [35e-6, 70e-6]
        with self.assertRaisesRegex(ValueError, '層数'):
            normalize_design(d)

    def test_spiral_is_connected_not_isolated_circles(self):
        d = default_design(project(), source())
        g = build_geometry(project(), d)
        self.assertEqual(g['validation']['status'], 'passed')
        self.assertFalse(g['summary']['rf_solved'])
        self.assertTrue(g['topology']['connected'])
        self.assertEqual(len(g['terminals']), 2)
        spiral = next(x for x in g['conductors'] if x['kind'] == 'spiral')
        self.assertNotEqual(spiral['path_m'][0], spiral['path_m'][-1])
        self.assertEqual(len([x for x in g['conductors'] if x['kind'] == 'spiral']), 1)
        self.assertTrue(any(x['kind'] == 'bridge' for x in g['conductors']))
        self.assertGreater(g['summary']['total_conductor_length_m'], .1)
        nodes = {x['id']: x['position_m'] for x in g['topology']['nodes']}
        for conductor in g['conductors']:
            self.assertEqual(nodes[conductor['start_node']], conductor['path_m'][0])
            self.assertEqual(nodes[conductor['end_node']], conductor['path_m'][-1])

    def test_multilayer_series_and_parallel_are_distinct_connected_graphs(self):
        d = default_design(project(), source())
        d['pcb'].update(layers=4, layer_copper_thickness_m=[35e-6, 70e-6, 105e-6, 140e-6])
        gs = build_geometry(project(), d)
        self.assertTrue(gs['topology']['connected'])
        self.assertEqual(len([x for x in gs['conductors'] if x['kind'] == 'spiral']), 4)
        self.assertEqual(gs['summary']['copper_thicknesses_m'][-1], 140e-6)
        self.assertEqual(gs['validation']['status'], 'passed')
        d['pcb']['connection'] = 'parallel'
        gp = build_geometry(project(), d)
        self.assertTrue(gp['topology']['connected'])
        self.assertNotEqual(gs['topology']['edges'], gp['topology']['edges'])
        self.assertEqual(len([x for x in gp['conductors'] if x['id'].startswith('parallel_')]), 6)
        self.assertEqual(gp['validation']['status'], 'passed')

    def test_added_copper_moves_support_plane_and_preserves_clearance(self):
        p, d = project(), default_design(project(), source())
        first = build_geometry(p, d)
        d['coatings']['additional_cu'].update(target='magnets', thickness_m=.0002, coverage='all')
        coated = build_geometry(p, d)
        self.assertAlmostEqual(coated['support_plane_z_m']-first['support_plane_z_m'], .0002)
        self.assertAlmostEqual(coated['summary']['minimum_finished_clearance_m'], .001)
        self.assertEqual(coated['validation']['status'], 'passed')
        d['coatings']['magnet_layers'][0].update(thickness_m=.0001, status='documented')
        self.assertAlmostEqual(build_geometry(p, d)['support_plane_z_m'], coated['support_plane_z_m'])
        # Existing coatings are already represented by the saved finished body.

    def test_roi_collision_checks_bridge_substrate_and_whole_segments(self):
        p, d = project(), default_design(project(), source())
        g = build_geometry(p, d)
        bridge = next(x for x in g['conductors'] if x['id'] == 'return_lower')
        a, b = bridge['path_m']
        p['roi'].update(center_mm=[(a[k]+b[k])*500 for k in range(3)], full_dimensions_mm=[.1, .1, .1])
        bad = build_geometry(p, d)
        self.assertEqual(bad['validation']['status'], 'failed')
        self.assertIn('return_lower', bad['validation']['roi_collision_ids'])
        p = project()
        substrate = g['substrates'][0]
        p['roi'].update(center_mm=[v*1000 for v in substrate['center_m']], full_dimensions_mm=[.1, .1, .1])
        bad = build_geometry(p, d)
        self.assertIn('base_FR4', bad['validation']['roi_collision_ids'])

    def test_litz_bounds_and_contact_gap(self):
        d = default_design(project(), source()); d['coil']['kind'] = 'litz'
        g = build_geometry(project(), d)
        self.assertEqual(g['validation']['status'], 'passed')
        self.assertEqual(g['summary']['strands'], 60)
        self.assertTrue(all(x['section']['kind'] == 'circle' for x in g['conductors']))
        d['coil']['gap_m'] = 0.
        self.assertEqual(build_geometry(project(), d)['validation']['status'], 'failed')

    def test_unknown_materials_never_become_verified_properties(self):
        d = default_design(project(), source())
        d['materials']['SS400']['mu_r_loss'] = -1.
        with self.assertRaises(ValueError):
            normalize_design(d)
        d = default_design(project(), source())
        d['coatings']['yoke_layers'][0]['status'] = 'measured'
        with self.assertRaisesRegex(ValueError, '数値'):
            normalize_design(d)

    def test_optimizer_rejects_unknown_material_variable_and_invalid_bounds(self):
        d = default_design(project(), source())
        d['optimization']['parameters'][0]['path'] = 'materials.SS400.mu_r_loss'
        with self.assertRaises(ValueError):
            normalize_design(d)
        d = default_design(project(), source())
        d['optimization']['parameters'][0].update(lower=.03, upper=.005)
        with self.assertRaisesRegex(ValueError, '下限'):
            normalize_design(d)

    def test_every_supported_variable_has_a_disabled_descriptor(self):
        d = default_design(project(), source())
        params = d['optimization']['parameters']
        self.assertEqual({x['path'] for x in params}, set(PARAMETERS) | set(CATALOG_PARAMETERS))
        self.assertTrue(all(not x['enabled'] for x in params))
        selected = next(x for x in params if x['path'] == 'pcb.connection')
        self.assertEqual(selected, dict(path='pcb.connection', enabled=False, kind='catalog', choices=['series', 'parallel']))
        selected.update(enabled=True, choices=['parallel'])
        self.assertEqual(normalize_design(d)['optimization']['parameters'], params)
        selected['choices'] = ['invalid_connection']
        with self.assertRaisesRegex(ValueError, 'カタログ'):
            normalize_design(d)

    def test_material_uncertainty_and_frequency_bias_samples_roundtrip(self):
        d = default_design(project(), source())
        steel = d['materials']['SS400']
        steel['uncertainty']['mu_r_real'] = [1., 500.]
        steel['samples'] = [dict(frequency_hz=3e6, bias_A_m=1000., temperature_K=298.15,
                                  mu_r_real=12., mu_r_loss=3.),
                            dict(frequency_hz=2e6, bias_A_m=1000., temperature_K=298.15,
                                 mu_r_real=20., mu_r_loss=4.)]
        steel.update(interpolation='log_frequency', extrapolation='reject')
        n = normalize_design(d)
        samples = n['materials']['SS400']['samples']
        self.assertEqual([x['frequency_hz'] for x in samples], [2e6, 3e6])
        self.assertIsNone(samples[0]['conductivity_S_m'])
        self.assertEqual(n['materials']['SS400']['status'], 'unknown')
        self.assertEqual(normalize_design(json.loads(json.dumps(n))), n)
        baseline = design_digest(n)
        n['materials']['SS400']['samples'][0]['mu_r_loss'] = 5.
        self.assertNotEqual(design_digest(n), baseline)
        n['materials']['SS400']['samples'].append(copy.deepcopy(n['materials']['SS400']['samples'][0]))
        with self.assertRaisesRegex(ValueError, '重複'):
            normalize_design(n)
        d = default_design(project(), source())
        d['materials']['Cu']['uncertainty']['conductivity_S_m'] = [1e6, 2e6]
        with self.assertRaisesRegex(ValueError, '範囲外'):
            normalize_design(d)


if __name__ == '__main__':
    unittest.main()
