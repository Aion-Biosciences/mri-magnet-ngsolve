"""Cheap prerequisites fail before meshing; valid assumptions stay explicit."""
import copy
import json
import os
import subprocess
import sys
import unittest

from magnet_gui.rf_preflight import preflight_device
from magnet_gui.rf_schema import _base_design


class RFPreflightTests(unittest.TestCase):
    def setUp(self):
        self.project = dict(bodies=[dict(id='magnet', role='magnet'), dict(id='yoke', role='yoke')])
        self.design = _base_design()
        self.design['numerics']['allow_assumed_materials'] = True
        self.design['coatings'].update(contact='conductive', contact_resistance_ohm=0.)
        for name in ('magnet_layers', 'yoke_layers'):
            for row in self.design['coatings'][name]:
                row.update(thickness_m=5e-6, status='assumed')
        for key, material in self.design['materials'].items():
            material.update(status='assumed', source='explicit test scenario', conductivity_S_m=1e6,
                            mu_r_real=1., mu_r_loss=0., magnetic_loss_model='intrinsic',
                            dielectric_loss_model='polarization_only')
        self.design['materials']['Cu']['conductivity_S_m'] = 58e6
        self.design['materials']['FR4'].update(conductivity_S_m=0., epsilon_r=4.3, loss_tangent=.02)
        self.design['materials']['water'].update(conductivity_S_m=.01, epsilon_r=78.3, loss_tangent=0.)

    def check(self, **kwargs):
        return preflight_device(self.project, self.design, **kwargs)

    def codes(self, value):
        return {row['code'] for row in value['issues']}

    def test_complete_assumed_input_is_ready_but_does_not_claim_physical_acceptance(self):
        before = copy.deepcopy(self.design)
        report = self.check(frequency_hz=2e6)
        self.assertTrue(report['ready'], report['issues'])
        self.assertIn('assumed_material', {row['code'] for row in report['warnings']})
        self.assertIn('saved_DC_local_bias_material_applicability', report['deferred_checks'])
        self.assertEqual(report['scope'], 'input_prerequisites_only')
        self.assertEqual(self.design, before)
        json.dumps(report, allow_nan=False)

    def test_schema_errors_are_reported_and_do_not_throw_or_attempt_mesh(self):
        self.design['numerics']['order'] = float('nan')
        self.assertIn('invalid_design', self.codes(self.check()))
        self.assertFalse(preflight_device({}, None)['ready'])

    def test_cpu_order_true_residual_and_supported_matching_gates(self):
        self.design['numerics'].update(backend='gpu', order=4, relative_tolerance=1e-7)
        self.design['circuit']['matching'] = 'specified'
        self.assertTrue({'backend_mismatch', 'unsupported_order', 'residual_tolerance', 'unsupported_matching'} <= self.codes(self.check()))

    def test_no_unknown_material_or_loss_property_is_silently_zero(self):
        self.design['materials']['SS400']['status'] = 'unknown'
        self.design['materials']['water']['loss_tangent'] = None
        self.design['materials']['Ni']['mu_r_loss'] = None
        report = self.check()
        self.assertIn('unknown_material', self.codes(report))
        paths = {row['path'] for row in report['issues'] if row['code'] == 'unknown_material_property'}
        self.assertIn('materials.water.loss_tangent', paths)
        self.assertIn('materials.Ni.mu_r_loss', paths)

    def test_all_assumptions_require_explicit_acceptance(self):
        self.design['numerics']['allow_assumed_materials'] = False
        self.assertIn('assumptions_not_enabled', self.codes(self.check()))
        self.design['materials']['Cu']['source'] = ''
        self.assertIn('material_source_required', self.codes(self.check()))

    def test_known_zero_loss_does_not_require_a_spurious_loss_definition(self):
        for material in self.design['materials'].values():
            material.update(mu_r_loss=0., magnetic_loss_model='unspecified')
        self.design['materials']['water'].update(loss_tangent=0., dielectric_loss_model='unspecified')
        self.assertTrue(self.check(frequency_hz=2e6)['ready'])
        self.design['materials']['Ni'].update(mu_r_loss=3., magnetic_loss_model='effective')
        self.assertIn('magnetic_loss_definition', self.codes(self.check()))
        self.design['materials']['water'].update(loss_tangent=.1, dielectric_loss_model='effective')
        self.assertIn('dielectric_loss_definition', self.codes(self.check()))

    def test_volume_permeability_is_checked_instead_of_silently_ignored(self):
        for name in ('Cu','water','FR4'):
            with self.subTest(material=name):
                material=self.design['materials'][name]
                for key,value in (('mu_r_real',1.01),('mu_r_loss',.001)):
                    material[key]=value
                    self.assertIn('unsupported_volume_permeability',self.codes(self.check()))
                    self.assertIn('unsupported_volume_permeability',self.codes(self.check(frequency_hz=2e6)))
                    material[key]=1. if key=='mu_r_real' else 0.
        self.assertTrue(self.check(frequency_hz=2e6)['ready'])

    def test_frequency_dependent_volume_mu_is_checked_at_operating_points(self):
        material=self.design['materials']['FR4']
        material.update(mu_r_real=None,interpolation='linear',samples=[
            dict(frequency_hz=f,bias_A_m=0.,temperature_K=298.15,mu_r_real=mu)
            for f,mu in ((1.5e6,1.),(2e6,1.01),(2.5e6,1.))])
        self.assertIn('unsupported_volume_permeability',self.codes(self.check(frequency_hz=2e6)))

    def test_contact_zero_and_existing_thickness_are_explicit_not_inferred(self):
        self.design['coatings'].update(contact='unknown', contact_resistance_ohm=None)
        self.design['coatings']['magnet_layers'][0]['thickness_m'] = None
        self.assertTrue({'unsupported_contact', 'contact_resistance_required', 'unknown_plating_thickness'} <= self.codes(self.check()))
        self.design['coatings'].update(contact='conductive', contact_resistance_ohm=1e-4)
        self.assertIn('contact_resistance_required', self.codes(self.check()))

    def test_unused_materials_and_unused_coating_options_do_not_block_air_coil(self):
        self.project['bodies'] = []
        for key in ('Ni', 'SS400', 'NdFeB'):
            self.design['materials'][key].update(status='unknown', conductivity_S_m=None, mu_r_loss=None)
        self.design['coatings'].update(contact='unknown', contact_resistance_ohm=None)
        self.design['coatings']['additional_cu'].update(target='magnets', thickness_m=20e-6, coverage='top')
        self.assertTrue(self.check(frequency_hz=2e6)['ready'])
        self.assertNotIn('Ni', self.check()['checked_materials'])

    def test_top_only_copper_reaches_facewise_geometry_acceptance_without_blanket_rejection(self):
        self.design['coatings']['additional_cu'].update(target='both', thickness_m=20e-6, coverage='top')
        report = self.check()
        self.assertTrue(report['ready'], report['issues'])
        self.assertIn('Cu', report['checked_materials'])
        self.assertIn('skin_depth_and_surface_impedance_applicability', report['deferred_checks'])
        self.design['coatings']['additional_cu']['thickness_m'] = 0.
        self.assertTrue(self.check()['ready'])

    def test_litz_termination_packing_and_unknown_twist_have_distinct_statuses(self):
        self.design['coil']['kind'] = 'litz'
        self.design['materials']['FR4']['status'] = 'unknown'
        report = self.check(frequency_hz=2e6)
        self.assertTrue(report['ready'], report['issues'])
        self.assertNotIn('FR4', report['checked_materials'])
        self.assertIn('litz_twist_unverified', {row['code'] for row in report['warnings']})
        self.design['litz']['termination'] = 'unconfirmed'
        self.assertIn('litz_termination', self.codes(self.check()))
        # Area fits schema but exceeds this solver's circular packing limit.
        wire = self.design['litz']; wire['bundle_diameter_m'] = (wire['strands']/.95)**.5*wire['insulated_diameter_m']
        self.assertIn('litz_bundle_packing', self.codes(self.check()))

    def test_material_samples_are_valid_data_and_missing_frequency_coverage_blocks_early(self):
        material = self.design['materials']['Cu']
        material.update(conductivity_S_m=None, interpolation='linear', samples=[
            dict(frequency_hz=f, bias_A_m=0., temperature_K=298.15, conductivity_S_m=58e6)
            for f in (1.5e6, 2e6, 2.5e6)])
        self.assertTrue(self.check(frequency_hz=2e6)['ready'])
        material['samples'].pop()
        self.assertIn('material_operating_point', self.codes(self.check(frequency_hz=2e6)))

    def test_body_bias_samples_are_not_falsely_evaluated_at_zero_bias(self):
        material = self.design['materials']['Ni']
        material.update(conductivity_S_m=None, interpolation='linear', samples=[
            dict(frequency_hz=f, bias_A_m=125., temperature_K=298.15, conductivity_S_m=14e6)
            for f in (1.5e6, 2e6, 2.5e6)])
        report = self.check(frequency_hz=2e6)
        self.assertTrue(report['ready'], report['issues'])
        self.assertIn('body_bias_pending', {row['code'] for row in report['warnings']})

    def test_frequency_limits_include_requested_full_field_saves_and_actual_f0(self):
        self.design['storage']['full_field_frequencies_hz'] = [3e6]
        self.assertTrue(self.check(frequency_hz=2e6)['ready'])
        self.design['storage']['full_field_frequencies_hz'] = [1e6+i*10000 for i in range(18)]
        self.assertIn('unsupported_sweep', self.codes(self.check(frequency_hz=2e6)))
        self.design['storage']['full_field_frequencies_hz'] = []
        self.design['numerics']['frequency_hz'] = 1e6
        self.assertIn('center_frequency_mismatch', self.codes(self.check(frequency_hz=2e6)))

    def test_output_receiver_does_not_block_terminal_evaluation_or_fake_completeness(self):
        self.design['receiver']['observation'] = 'receiver_output'
        report = self.check()
        self.assertTrue(report['ready'])
        self.assertIn('receiver_output_unavailable', {row['code'] for row in report['warnings']})
        self.assertIn('frequency_pending', {row['code'] for row in report['warnings']})

    def test_import_and_validation_do_not_load_ngsolve_or_netgen(self):
        script = ('import sys; from magnet_gui.rf_preflight import preflight_device; '
                  'from magnet_gui.rf_schema import _base_design; '
                  'preflight_device({"bodies":[]}, _base_design()); '
                  'assert not any(k == "ngsolve" or k.startswith("ngsolve.") or '
                  'k == "netgen" or k.startswith("netgen.") for k in sys.modules)')
        complete = subprocess.run([sys.executable, '-B', '-c', script], env=os.environ.copy(),
                                  capture_output=True, text=True, timeout=20)
        self.assertEqual(complete.returncode, 0, complete.stderr)


if __name__ == '__main__':
    unittest.main()
