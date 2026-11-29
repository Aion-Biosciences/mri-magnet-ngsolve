"""Analytic passive RLC checks; no FEM or GUI process required."""
import json
import math
import unittest

import numpy as np
from scipy.optimize import brentq, minimize_scalar

from magnet_gui.rf_circuit import evaluate_circuit


class RFCircuitTests(unittest.TestCase):
    def design(self, **circuit):
        return dict(circuit=dict(capacitor_esr_ohm=0., capacitor_esl_H=0.,
                                 external_coupling='critical', matching='ideal', **circuit),
                    receiver=dict(coil_temperature_K=298.15))

    def evaluate(self, resistance=.2, inductance=2e-6, frequency=2e6, design=None, **kwargs):
        frequencies = np.array([.4, 1., 1.8])*frequency
        z = resistance+2j*math.pi*frequencies*inductance
        return evaluate_circuit(frequencies, z, design or self.design(),
                                target_frequency_hz=frequency, **kwargs)

    def test_series_rlc_exact_bandwidth_and_critical_coupling(self):
        result = self.evaluate()
        expected_q = 2*math.pi*2e6*2e-6/.2
        self.assertAlmostEqual(result['tuning_capacitance_F'], 1/((2*math.pi*2e6)**2*2e-6), places=16)
        self.assertAlmostEqual(result['Qcoil']/expected_q, 1., places=10)
        self.assertAlmostEqual(result['Qinternal']/expected_q, 1., places=7)
        self.assertAlmostEqual(result['Qloaded']/(expected_q/2), 1., places=7)
        self.assertAlmostEqual(result['internal']['bandwidth_hz'], .2/(2*math.pi*2e-6), places=4)
        self.assertAlmostEqual(result['target']['internal_impedance_ohm'][1], 0., places=10)
        self.assertGreater(result['Qinternal'], 100)  # not ImZ/ReZ at resonance
        json.dumps(result, allow_nan=False)

    def test_narrow_resonance_is_resolved_between_two_source_samples(self):
        f0, inductance, quality = 1e6, 1e-6, 1e6
        resistance = 2*math.pi*f0*inductance/quality
        frequencies = np.array([.5, 1.5])*f0
        result = evaluate_circuit(frequencies, resistance+2j*math.pi*frequencies*inductance,
                                  self.design(), target_frequency_hz=f0)
        self.assertAlmostEqual(result['Qinternal']/quality, 1., places=5)
        self.assertAlmostEqual(result['internal']['bandwidth_hz'], 1., places=5)
        self.assertFalse(result['interpolation']['verified'])
        self.assertGreater(len(result['response']['frequencies_hz']), 250)

    def test_capacitor_esr_esl_and_lead_loss_affect_internal_not_winding_q(self):
        design = self.design(lead_resistance_ohm=.05, lead_inductance_H=20e-9)
        design['circuit'].update(capacitor_esr_ohm=.1, capacitor_esl_H=30e-9)
        result = self.evaluate(design=design)
        expected = 2*math.pi*2e6*2.05e-6/.35
        self.assertAlmostEqual(result['Qinternal']/expected, 1., places=7)
        self.assertAlmostEqual(result['target']['internal_resistance_ohm'], .35, places=12)
        self.assertEqual(len(result['target']['additional_loss_terms_per_A2']), 2)
        self.assertLess(result['target']['loss_balance_relative'], 1e-14)

    def test_parasitic_capacitor_temperature_and_current_normalization(self):
        result = self.evaluate(parasitic_capacitance_F=100e-12,
                               dielectric_loss_tangent=.02, dielectric_temperature_K=320.)
        target = result['target']
        transfer = complex(*target['coil_current_per_terminal_current'])
        self.assertAlmostEqual(target['loss_resistance_scale'], abs(transfer)**2, places=14)
        self.assertNotEqual(transfer.imag, 0.)
        dielectric = target['additional_loss_terms_per_A2'][0]
        self.assertEqual(dielectric['id'], 'parasitic_dielectric')
        self.assertEqual(dielectric['temperature_K'], 320.)
        self.assertGreater(dielectric['resistance_ohm'], 0)
        self.assertLess(target['loss_balance_relative'], 1e-12)

    def test_unspecified_or_qualitative_weak_coupling_does_not_invent_loaded_q(self):
        for mode in ('unspecified', 'weak'):
            design = self.design(); design['circuit']['external_coupling'] = mode
            result = self.evaluate(design=design)
            self.assertIsNone(result['Qloaded'])
            self.assertEqual(result['loaded']['status'], 'coupling_unspecified')
        design['circuit']['external_coupling_beta'] = .1
        result = self.evaluate(design=design)
        self.assertAlmostEqual(result['Qloaded']*1.1/result['Qinternal'], 1., places=7)

    def test_actual_callback_validates_resistance_separately_from_large_reactance(self):
        f0 = 2e6
        frequencies = np.array([.5, 1.5])*f0
        solve = lambda f: .02*(1+20*((f-f0)/f0)**2)+2j*math.pi*f*2e-6
        result = evaluate_circuit(frequencies, [solve(f) for f in frequencies], self.design(),
                                  target_frequency_hz=f0, evaluate_impedance=solve,
                                  max_refinement_evaluations=12)
        self.assertGreater(result['interpolation']['refinement_evaluations'], 0)
        self.assertGreater(result['interpolation']['maximum_observed_relative_error'], 1.)
        self.assertAlmostEqual(result['target']['winding_resistance_ohm'], .02, places=12)

    def test_resonance_outside_available_half_power_sweep_is_explicit(self):
        frequencies = np.array([.99999, 1., 1.00001])*2e6
        result = evaluate_circuit(frequencies, .2+2j*math.pi*frequencies*2e-6,
                                  self.design(), target_frequency_hz=2e6)
        self.assertIsNone(result['Qinternal'])
        self.assertEqual(result['internal']['status'], 'half_power_outside_sweep')

    def test_partial_refinement_budget_does_not_certify_unchecked_half_power_points(self):
        f0 = 2e6
        frequencies = np.array([.75, 1., 1.25])*f0
        solve = lambda f: .2+2j*math.pi*f*2e-6
        result = evaluate_circuit(frequencies, [solve(f) for f in frequencies], self.design(),
                                  target_frequency_hz=f0, evaluate_impedance=solve,
                                  max_refinement_evaluations=1)
        self.assertEqual(result['interpolation']['refinement_evaluations'], 1)
        self.assertEqual(result['interpolation']['final_refinement_relative_error'], 0.)
        self.assertFalse(result['interpolation']['verified'])
        self.assertFalse(result['interpolation']['winding_verified'])
        self.assertIsNotNone(result['Qinternal'])  # Available but explicitly unverified.

    def test_frequency_dependent_capacitance_matches_independent_complex_network(self):
        f0, inductance, resistance, c0 = 2e6, 2e-6, .2, 100e-12
        frequencies = f0*np.array([.75, 1., 1.25])
        solve_z = lambda f: resistance+2j*math.pi*f*inductance
        solve_c = lambda f: c0*(f/f0)**2
        result = evaluate_circuit(frequencies, [solve_z(f) for f in frequencies], self.design(),
            target_frequency_hz=f0, capacitances_F=[solve_c(f) for f in frequencies],
            evaluate_impedance=solve_z, evaluate_capacitance=solve_c,
            interpolation_relative_tolerance=1e-4, max_refinement_evaluations=20)
        parallel = lambda f: solve_z(f)/(1+2j*math.pi*f*solve_c(f)*solve_z(f))
        tuning = 1/(2*math.pi*f0*parallel(f0).imag)
        net = lambda f: parallel(f)-1j/(2*math.pi*f*tuning)
        peak = minimize_scalar(lambda f: abs(net(f))**2,bounds=(f0*.98,f0*1.02),method='bounded').x
        half = lambda f: abs(net(f))**2-2*abs(net(peak))**2
        lo, hi = brentq(half,f0*.9,peak),brentq(half,peak,f0*1.1)
        exact = peak/(hi-lo)
        self.assertAlmostEqual(result['Qinternal']/exact, 1., places=4)
        self.assertTrue(result['interpolation']['capacitance_verified'])
        self.assertTrue(result['interpolation']['verified'])
        self.assertEqual(len(result['samples']['parasitic_capacitances_F']),len(result['samples']['frequencies_hz']))
        frozen = evaluate_circuit(frequencies,[solve_z(f) for f in frequencies],self.design(),
                                  target_frequency_hz=f0,parasitic_capacitance_F=c0)
        self.assertGreater(abs(frozen['Qinternal']/exact-1),.01)

    def test_capacitance_refinement_error_cannot_hide_behind_exact_winding_impedance(self):
        f0=2e6;frequencies=np.array([.75,1.,1.25])*f0
        solve_z=lambda f:.2+2j*math.pi*f*2e-6
        # Initial Cp values are erroneous except at target; the same-frequency
        # callback reveals the extraction error even though R/L are exact.
        solve_c=lambda f:100e-12
        result=evaluate_circuit(frequencies,[solve_z(f) for f in frequencies],self.design(),
            target_frequency_hz=f0,capacitances_F=[200e-12,100e-12,200e-12],
            evaluate_impedance=solve_z,evaluate_capacitance=solve_c,max_refinement_evaluations=2,
            interpolation_relative_tolerance=1e-8)
        self.assertGreater(result['interpolation']['maximum_capacitance_relative_error'],1e-6)
        self.assertFalse(result['interpolation']['verified'])
        self.assertLess(result['interpolation']['maximum_impedance_relative_error'],1e-12)
        with self.assertRaises(ValueError):
            evaluate_circuit(frequencies,[solve_z(f) for f in frequencies],self.design(),capacitances_F=[1e-12,-1e-12,1e-12])

    def test_rejects_active_nonfinite_extrapolated_and_undefined_matching(self):
        for kwargs in ({'parasitic_capacitance_F': -1}, {'dielectric_loss_tangent': -1},
                       {'parasitic_capacitance_F': 0, 'dielectric_loss_tangent': .1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.evaluate(**kwargs)
        for freq, z, target in [([1, 2], [1+1j, -1+2j], 1.5),
                                ([1, 1], [1+1j, 1+2j], 1.),
                                ([1, 2], [1+1j, complex('nan')], 1.5),
                                ([1, 2], [1+1j, 1+2j], 3.)]:
            with self.subTest(freq=freq), self.assertRaises(ValueError):
                evaluate_circuit(freq, z, self.design(), target_frequency_hz=target)
        design = self.design(); design['circuit']['matching'] = 'specified'
        with self.assertRaisesRegex(ValueError, 'actual circuit'):
            self.evaluate(design=design)


if __name__ == '__main__':
    unittest.main()
