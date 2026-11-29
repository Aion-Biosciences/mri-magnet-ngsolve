"""Phase, local-B0 orientation, SI units, and fluctuation-dissipation checks."""
import json
import math
import unittest

import numpy as np

from magnet_gui.nmr_physics import GAMMA_HZ_T, GAMMA_RAD_T_S, KB, equilibrium_magnetization_A_m
from magnet_gui.rf_circuit import evaluate_circuit
from magnet_gui.rf_nmr import evaluate_rf_nmr, refer_winding_fields_and_losses, evaluate_rf_roi_quadrature


class RFNMRTests(unittest.TestCase):
    def setUp(self):
        self.b0 = np.array([[.05, 0, 0], [.05, 0, 0]])
        self.b1 = np.array([[0, 0, 1e-4], [0, 0, 1e-4]], dtype=complex)
        self.weights = np.array([5e-9, 5e-9])
        self.design = dict(receiver=dict(temperature_K=298.15, half_bandwidth_hz=10000.,
                                        receive_bandwidth_hz=20000., nf_db=1.))
        self.losses = [dict(id='Cu', resistance_ohm=.2, temperature_K=298.15)]

    def evaluate(self, **kwargs):
        arguments = dict(B0_T=self.b0, B1_per_A_T=self.b1, weights_m3=self.weights,
                         center_B0_T=self.b0[0], design=self.design, losses_per_A2=self.losses)
        arguments.update(kwargs)
        return evaluate_rf_nmr(**arguments)

    def test_uniform_water_absolute_voltage_and_thermal_noise(self):
        result = self.evaluate(expected_resistance_ohm=.2)
        voltage = GAMMA_RAD_T_S*.05*equilibrium_magnetization_A_m(.05)*1e-4*1e-8/math.sqrt(2)
        amplifier_t = 290*(10**.1-1)
        noise = math.sqrt(4*KB*.2*(298.15+amplifier_t)*20000)
        self.assertAlmostEqual(result['signal']['terminal_rms_V']/voltage, 1., places=14)
        self.assertAlmostEqual(result['noise']['terminal_rms_V']/noise, 1., places=14)
        self.assertAlmostEqual(result['snr_terminal_ideal_t0'], voltage/noise, places=12)
        self.assertEqual(result['excitation']['roi_percent'], 100.)
        self.assertEqual(result['excitation']['volume_mm3'], 10.)
        self.assertIsNone(result['receiver_output']['snr'])
        json.dumps(result, allow_nan=False)

    def test_complex_phase_is_preserved_before_integrating_and_global_phase_is_invariant(self):
        b1 = self.b1.copy(); b1[1] *= -1
        result = self.evaluate(B1_per_A_T=b1)
        self.assertLess(result['signal']['terminal_rms_V'], 1e-25)
        self.assertGreater(result['signal']['incoherent_upper_bound_rms_V'], 0.)
        baseline = self.evaluate()
        shifted = self.evaluate(B1_per_A_T=self.b1*np.exp(.71j))
        p0 = complex(*baseline['signal']['integrated_peak_complex_V'])
        p1 = complex(*shifted['signal']['integrated_peak_complex_V'])
        self.assertAlmostEqual(abs(p1/p0-np.exp(.71j)), 0., places=14)
        self.assertAlmostEqual(shifted['snr_terminal_ideal_t0']/baseline['snr_terminal_ideal_t0'], 1., places=14)

    def test_receive_quadrature_uses_bilinear_not_conjugated_sensitivity(self):
        # B0 along x: common tx=z -> e1=y and e2=z. Correct precession
        # quadrature is by + i*bz. These opposite circular fields differ.
        dark = np.tile(np.array([0, 1e-4, 1j*1e-4]), (2, 1))
        bright = dark.conjugate()
        self.assertLess(self.evaluate(B1_per_A_T=dark)['signal']['terminal_rms_V'], 1e-25)
        self.assertAlmostEqual(self.evaluate(B1_per_A_T=bright)['signal']['terminal_rms_V']/
                               self.evaluate()['signal']['terminal_rms_V'], 2., places=14)

    def test_local_b0_projection_and_rotational_covariance(self):
        # Change B0 direction locally while retaining the same magnitude.
        b0 = np.array([[.05, 0, 0], [0, .05, 0]])
        b1 = np.array([[1e-4, 0, 0], [0, 1e-4, 0]], dtype=complex)
        self.assertLess(self.evaluate(B0_T=b0, B1_per_A_T=b1)['signal']['terminal_rms_V'], 1e-25)
        theta = .8
        rotation = np.array([[math.cos(theta), 0, math.sin(theta)], [0, 1, 0],
                             [-math.sin(theta), 0, math.cos(theta)]])
        baseline = self.evaluate(transmit_axis=[0, 0, 1])
        rotated = self.evaluate(B0_T=self.b0@rotation.T, B1_per_A_T=self.b1@rotation.T,
                                center_B0_T=self.b0[0]@rotation.T, transmit_axis=rotation@np.array([0, 0, 1]))
        self.assertAlmostEqual(rotated['snr_terminal_ideal_t0']/baseline['snr_terminal_ideal_t0'], 1., places=13)

    def test_roi_only_band_fraction_uses_physical_weights_and_center_frequency(self):
        b0 = self.b0.copy(); b0[1, 0] += 11000/GAMMA_HZ_T
        result = self.evaluate(B0_T=b0, weights_m3=[2e-9, 8e-9])
        self.assertAlmostEqual(result['center_frequency_hz'], GAMMA_HZ_T*.05, places=7)
        self.assertAlmostEqual(result['excitation']['roi_percent'], 20., places=12)
        self.assertAlmostEqual(result['excitation']['volume_mm3'], 2., places=12)
        self.assertEqual(result['excitation']['scope'], 'ROI_only')

    def test_material_temperature_weights_loss_and_amplifier_uses_fixed_290K(self):
        losses = [dict(id='coil', resistance_ohm=.1, temperature_K=300.),
                  dict(id='steel', resistance_ohm=.3, temperature_K=400.)]
        result = self.evaluate(losses_per_A2=losses)
        self.assertEqual(result['noise']['effective_loss_temperature_K'], 375.)
        expected = 4*KB*(.1*300+.3*400)*20000
        self.assertAlmostEqual(result['noise']['thermal_variance_V2']/expected, 1., places=14)
        self.assertAlmostEqual(sum(row['noise_variance_V2'] for row in result['noise']['loss_terms'])/expected,
                               1., places=14)
        self.assertEqual(result['noise']['receive_enbw_hz'], 20000.)

    def test_receiver_output_request_never_relabels_terminal_snr(self):
        self.design['receiver'].update(observation='receiver_output')
        result = self.evaluate()
        self.assertEqual(result['receiver_output']['status'], 'missing_observation_definition')
        self.assertIsNone(result['receiver_output']['snr'])
        self.design['receiver'].update(observation_time_s=0., window_s=.001, filter_reference='myfilter')
        result = self.evaluate()
        self.assertEqual(result['receiver_output']['status'], 'transfer_and_transient_not_implemented')
        self.assertIsNone(result['receiver_output']['snr'])
        self.assertGreater(result['snr_terminal_ideal_t0'], 0)

    def test_circuit_referral_preserves_phase_and_power_and_esr_noise(self):
        f0 = GAMMA_HZ_T*.05
        frequencies = np.array([.5, 1., 1.5])*f0
        circuit = evaluate_circuit(frequencies, .2+2j*math.pi*frequencies*2e-6,
                                   dict(circuit=dict(capacitor_esr_ohm=.1), receiver=self.design['receiver']),
                                   target_frequency_hz=f0, parasitic_capacitance_F=100e-12,
                                   dielectric_loss_tangent=.02)
        b1, losses = refer_winding_fields_and_losses(self.b1, self.losses, circuit)
        result = self.evaluate(B1_per_A_T=b1, losses_per_A2=losses,
                               expected_resistance_ohm=circuit['target']['internal_resistance_ohm'])
        self.assertLess(result['noise']['loss_resistance_balance_relative'], 1e-12)
        self.assertNotEqual(b1[0, 2].imag, 0.)
        self.assertEqual(len(result['noise']['loss_terms']), 3)

    def test_invalid_fields_temperature_losses_or_normalization_are_rejected(self):
        for kwargs in (dict(reciprocal=False), dict(frequency_hz=1e6),
                       dict(weights_m3=[-1, 2]), dict(B1_per_A_T=[[0, 1, float('nan')]]*2),
                       dict(losses_per_A2=[dict(resistance_ohm=.2)]),
                       dict(losses_per_A2=[dict(resistance_ohm=-.1, temperature_K=300)]),
                       dict(expected_resistance_ohm=.3), dict(center_B0_T=[0, 0, 0]),
                       dict(B0_T=self.b0.astype(complex))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.evaluate(**kwargs)


class RFROIQuadratureTests(unittest.TestCase):
    def evaluate(self, active_fractions=None):
        project=dict(roi=dict(shape='ellipsoid',center_mm=[0.,0.,20.],full_dimensions_mm=[10.,10.,3.]))
        design=dict(receiver=dict(temperature_K=298.15,half_bandwidth_hz=10000.,receive_bandwidth_hz=20000.,nf_db=1.))
        circuit=dict(target=dict(coil_current_per_terminal_current=[1.,0.],loss_resistance_scale=1.,
                                 additional_loss_terms_per_A2=[],internal_resistance_ohm=.2))
        losses=[dict(id='Cu',resistance_ohm=.2,temperature_K=298.15)]
        sampled_dc=[];sampled_rf=[]
        def dc(points_mm):
            level=len(sampled_dc);sampled_dc.append(points_mm.copy())
            fraction=1. if active_fractions is None else active_fractions[level]
            result=np.tile([.1,0.,0.],(len(points_mm),1))
            result[:round(fraction*len(points_mm)),0]=.05
            return result
        def rf(points_m):
            sampled_rf.append(points_m.copy())
            return np.tile([0j,0j,1e-4+0j],(len(points_m),1))
        result=evaluate_rf_roi_quadrature(project,design,dc,rf,[.05,0,0],circuit,losses)
        for points_mm,points_m in zip(sampled_dc,sampled_rf):
            np.testing.assert_array_equal(points_m,points_mm*.001)
        self.assertEqual(sum(map(len,sampled_dc)),len(result['points_m']))
        self.assertAlmostEqual(float(result['weights_m3'].sum()),4*math.pi/3*5*5*1.5*1e-9)
        return result

    def test_constant_field_needs_minimum_16384_and_two_passing_refinements(self):
        result=self.evaluate();q=result['nmr']['excitation']['quadrature_convergence']
        self.assertTrue(q['converged']);self.assertEqual(q['minimum_points'],16384)
        self.assertEqual(q['required_consecutive_passes'],2)
        self.assertEqual([row['points'] for row in q['levels']],[1024,4096,16384])
        self.assertEqual([row['consecutive_passing_refinements'] for row in q['levels']],[0,1,2])
        self.assertAlmostEqual(result['nmr']['excitation']['roi_percent'],100.)

    def test_false_4096_plateau_restarts_the_stability_requirement(self):
        result=self.evaluate([.75,.75,.5,.5625,.5625]);q=result['nmr']['excitation']['quadrature_convergence']
        self.assertTrue(q['converged'])
        self.assertEqual([row['points'] for row in q['levels']],[1024,4096,16384,65536,262144])
        self.assertEqual([row['consecutive_passing_refinements'] for row in q['levels']],[0,1,0,1,2])
        self.assertAlmostEqual(result['nmr']['excitation']['roi_percent'],56.25)

    def test_refinement_limit_never_certifies_a_single_early_plateau(self):
        result=self.evaluate([.75,.75,.5,.5,.9]);q=result['nmr']['excitation']['quadrature_convergence']
        self.assertFalse(q['converged']);self.assertEqual(q['stop_reason'],'refinement_limit')
        self.assertEqual(q['levels'][-1]['points'],262144)
        self.assertEqual(result['nmr']['status'],'quadrature_refinement_limit')


if __name__ == '__main__':
    unittest.main()
