"""Analytic and independent quadrature checks; no native FEM solve."""
import copy
import json
import math
import unittest

import numpy as np

from magnet_gui.nmr_physics import (
    MU0, KB, GAMMA_HZ_T, GAMMA_RAD_T_S, PROTON_DENSITY_M3, HBAR,
    circular_inductance_H, coil_field_T_per_A, coil_geometry,
    equilibrium_magnetization_A_m, evaluate_nmr, normalize_settings,
    signal_density_complex_V_m3)


def project():
    return dict(roi=dict(shape='ellipsoid', center_mm=[0., 0., 10.], full_dimensions_mm=[4., 4., 2.]),
                bodies=[dict(id='magnet', role='magnet', geometry=dict(kind='prism',
                    vertices_mm=[[-10., -5.], [10., -5.], [10., 0.], [-10., 0.]], y_interval_mm=[-10., 10.]))])


def uniform_field(points):
    values = np.zeros_like(points)
    values[:, 0] = .033
    return values


class NMRPhysicsTests(unittest.TestCase):
    def test_settings_clearance_and_measured_inductance_preserve_input(self):
        p = project()
        before = copy.deepcopy(p)
        settings = normalize_settings(p)
        geometry = coil_geometry(p, settings)
        self.assertEqual(settings['half_bandwidth_hz'], 10000.)
        self.assertEqual(settings['receive_bandwidth_hz'], 20000.)
        self.assertGreaterEqual(geometry['minimum_magnet_clearance_mm'], 1.)
        self.assertEqual(geometry['centerline_z_mm']-geometry['wire_diameter_mm']/2, geometry['plane_z_mm'])
        settings['coil']['inductance_uH'] = 1.234
        measured = coil_geometry(p, settings)
        self.assertAlmostEqual(measured['inductance_H'], 1.234e-6)
        self.assertEqual(measured['inductance_source'], 'user_measured')
        self.assertEqual(p, before)
        higher_yoke = copy.deepcopy(p['bodies'][0])
        higher_yoke.update(id='yoke', role='yoke')
        higher_yoke['geometry']['vertices_mm'] = [[-10., -5.], [10., -5.], [10., 2.], [-10., 2.]]
        p['bodies'].append(higher_yoke)
        protected = coil_geometry(p)
        self.assertEqual(protected['minimum_solid_clearance_mm'], 1.)
        self.assertEqual(protected['plane_z_mm'], 3.)

    def test_invalid_and_two_dimensional_conditions_are_rejected(self):
        p = project()
        for options in ({'coil': {'clearance_mm':.99}}, {'coil': {'turns':1.5}},
                        {'coil': {'wire_diameter_mm':3.}}, {'q_values':[True]},
                        {'receive_bandwidth_hz':float('nan')}, {'accuracy':'unlimited'}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                normalize_settings(p, options)
        p['roi']['shape'] = 'ellipse'
        p['roi']['full_dimensions_mm'][1] = 0.
        with self.assertRaisesRegex(ValueError, '3次元'):
            normalize_settings(p)

    def test_coil_axis_field_and_independent_biot_savart(self):
        geometry = dict(center_mm=[0.,0.,0.], radii_mm=[10.], wire_diameter_mm=.5)
        z = np.array([-20., -10., 0., 10., 20.])
        points = np.column_stack([np.zeros_like(z),np.zeros_like(z),z])
        field = coil_field_T_per_A(points, geometry)
        expected = MU0*.01**2/(2*(.01**2+(z*.001)**2)**1.5)
        np.testing.assert_allclose(field[:,2], expected, rtol=1e-14)
        np.testing.assert_equal(field[:,:2], 0.)
        # Independent midpoint integration of dl cross r/r^3.
        points_mm = np.array([[2.,3.,4.],[-7.,1.,-4.],[20.,9.,3.],[0.,5.,0.]])
        theta = (np.arange(32768)+.5)*2*math.pi/32768
        loop = np.column_stack([.01*np.cos(theta),.01*np.sin(theta),np.zeros_like(theta)])
        dl = .01*2*math.pi/32768*np.column_stack([-np.sin(theta),np.cos(theta),np.zeros_like(theta)])
        independent = []
        for point in points_mm*.001:
            vector = point-loop
            independent.append(MU0/(4*math.pi)*np.sum(np.cross(dl, vector)/np.linalg.norm(vector,axis=1)[:,None]**3,axis=0))
        np.testing.assert_allclose(coil_field_T_per_A(points_mm, geometry), independent, rtol=2e-11, atol=1e-15)
        with self.assertRaisesRegex(ValueError, '導体'):
            coil_field_T_per_A(np.array([[10.,0.,0.]]), geometry)

    def test_inductance_self_and_independent_neumann_mutual(self):
        a, b, wire = .01, .013, .00025
        expected_self = MU0*a*(math.log(8*a/wire)-2)
        self.assertAlmostEqual(circular_inductance_H([a], wire), expected_self, places=18)
        theta = (np.arange(65536)+.5)*2*math.pi/65536
        mutual = MU0/2*a*b*np.mean(np.cos(theta)/np.sqrt(a*a+b*b-2*a*b*np.cos(theta)))*2*math.pi
        independent = expected_self+MU0*b*(math.log(8*b/wire)-2)+2*mutual
        self.assertAlmostEqual(circular_inductance_H([a,b], wire), independent, places=18)
        self.assertAlmostEqual(circular_inductance_H([2*a,2*b], 2*wire), 2*independent, places=18)

    def test_reciprocity_phase_cancels_and_parallel_field_has_no_signal(self):
        field = np.array([[.033,0.,0.],[.033,0.,0.]])
        sensitivity = np.array([[0.,0.,1e-4],[0.,0.,-1e-4]])
        density = signal_density_complex_V_m3(field, sensitivity, np.array([0.,0.,1.]))
        self.assertEqual(abs(density.sum()), 0.)
        self.assertGreater(np.abs(density).sum(), 0.)
        parallel = signal_density_complex_V_m3(field, np.array([[1e-4,0.,0.],[1e-4,0.,0.]]), np.array([0.,0.,1.]))
        np.testing.assert_equal(parallel, 0.)
        expected_M = PROTON_DENSITY_M3*GAMMA_RAD_T_S**2*HBAR**2*.033/(4*KB*298.15)
        expected_peak = GAMMA_RAD_T_S*.033*expected_M*1e-4
        self.assertAlmostEqual(abs(density[0]), expected_peak, places=15)
        self.assertAlmostEqual(float(equilibrium_magnetization_A_m(.033)), expected_M, places=15)

    def test_uniform_field_is_exact_full_roi_q_sqrt_scaling_and_nf_noise(self):
        p = project()
        report = evaluate_nmr(p, uniform_field, {'accuracy':'preview'})
        self.assertEqual(report['excitation']['percent'], 100.)
        self.assertAlmostEqual(report['excitation']['volume_mm3'], 4*math.pi/3*2*2*1, places=12)
        self.assertAlmostEqual(report['center_frequency_hz'], GAMMA_HZ_T*.033)
        self.assertTrue(report['excitation']['convergence']['converged'])
        q10, q15, q20 = report['q_results']
        self.assertAlmostEqual(q20['snr']/q10['snr'], math.sqrt(2), places=12)
        self.assertAlmostEqual(q15['resistance_ohm']/q10['resistance_ohm'], 10/15, places=12)
        self.assertEqual(q10['signal_rms_V'], q20['signal_rms_V'])
        Te = 290*(10**.1-1)
        expected_noise = math.sqrt(4*KB*q10['resistance_ohm']*(298.15+Te)*20000)
        self.assertAlmostEqual(q10['noise_rms_V'], expected_noise, places=20)
        self.assertAlmostEqual(report['effective_amplifier_noise_temperature_K'], Te, places=12)
        self.assertLessEqual(len(report['preview_points_mm']), 1800)
        self.assertEqual(report['preview_outside_points_mm'], [])
        json.dumps(report, allow_nan=False)

    def test_linear_field_band_volume_matches_analytic_ellipsoid_slice(self):
        p = project()
        def field(points):
            values = np.zeros_like(points)
            values[:,0] = .033+.001*(points[:,2]-10.)
            return values
        report = evaluate_nmr(p, field)
        a = 10000/GAMMA_HZ_T/.001  # band half-height / ROI Z semiaxis.
        expected_fraction = (3*a-a**3)/2
        self.assertAlmostEqual(report['excitation']['percent']/100, expected_fraction, delta=.0008)
        # Reference is actual center, not the weighted mean of another result.
        self.assertAlmostEqual(report['center_magnitude_T'], .033)
        self.assertGreater(report['excitation']['volume_mm3'], 0.)
        self.assertLess(report['excitation']['volume_mm3'], report['excitation']['roi_volume_mm3'])
        for point in report['preview_points_mm']:
            self.assertLessEqual(abs(point[2]-10.), a+1e-12)

    def test_center_frequency_not_roi_mean_in_quadratic_field(self):
        def field(points):
            values = np.zeros_like(points)
            values[:,0] = .033+.001*(points[:,2]-10.)**2
            return values
        report = evaluate_nmr(project(), field)
        a = math.sqrt(10000/GAMMA_HZ_T/.001)
        self.assertAlmostEqual(report['center_magnitude_T'], .033)
        self.assertAlmostEqual(report['excitation']['percent']/100, (3*a-a**3)/2, delta=.0008)
        mean_frequency = GAMMA_HZ_T*(.033+.001/5)
        self.assertGreater(abs(report['center_frequency_hz']-mean_frequency), 8000.)

    def test_refinement_limit_is_explicit_and_has_finite_output(self):
        def field(points):
            values = np.zeros_like(points)
            values[:,0] = .033+.01*(points[:,2]-10.)
            return values
        report = evaluate_nmr(project(), field, {'accuracy':'preview', 'half_bandwidth_hz':1.})
        self.assertFalse(report['excitation']['convergence']['converged'])
        self.assertEqual(report['status'], 'refinement_limit')
        self.assertGreater(report['excitation']['convergence']['signal_relative_change'], .01)
        self.assertEqual(report['sampling_points'], 2**14)
        json.dumps(report, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
