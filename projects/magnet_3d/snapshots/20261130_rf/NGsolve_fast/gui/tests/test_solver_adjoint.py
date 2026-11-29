"""Sampled-objective derivatives and validation helpers; no FEM solves."""
import copy
import unittest

import numpy as np

from magnet_gui.solver_adapter import analyze_roi, roi_points
from magnet_gui.solver_adjoint import directional_comparison, objective_values_derivatives, velocity_gradient


class SampledAdjointTests(unittest.TestCase):
    def test_native_constant_and_coordinate_velocity_gradients_are_matrices(self):
        # No field solve or GPU. A small native mesh supplies a mapped point to
        # exercise the matrix operations that previously failed for zero CF.
        import ngsolve as ng
        from netgen.csg import unit_cube
        ng.SetNumThreads(1)
        mesh = ng.Mesh(unit_cube.GenerateMesh(maxh=2.))
        point = mesh(.3, .4, .5)
        for velocity, expected in (
            (ng.CF((0., 0., 0.)), np.zeros((3, 3))),
            (ng.CF((1., -2., 4.)), np.zeros((3, 3))),
            (ng.CF((2*ng.x-ng.y, 3*ng.y+ng.z, -ng.x+4*ng.z)),
             np.array([[2., -1., 0.], [0., 3., 1.], [-1., 0., 4.]])),
        ):
            gradient = velocity_gradient(velocity)
            np.testing.assert_array_equal(np.asarray(gradient(point)).reshape(3, 3), expected)
            np.testing.assert_array_equal(np.asarray(gradient.trans(point)).reshape(3, 3), expected.T)
            self.assertEqual(float(ng.Trace(gradient)(point)), np.trace(expected))
        space = ng.VectorH1(mesh, order=1)
        velocity = ng.GridFunction(space)
        velocity.Set(ng.CF((ng.y, 2*ng.z, -ng.x)))
        np.testing.assert_allclose(np.asarray(velocity_gradient(velocity)(point)).reshape(3, 3),
                                   [[0., 1., 0.], [0., 0., 2.], [-1., 0., 0.]], atol=1e-12)

    def samples(self, shape):
        roi = dict(shape=shape, center_xyz_mm=[1.5, -2., 34.],
                   full_dimensions_xyz_mm=[18., 12., 10.], volume_quadrature=[4, 5, 12],
                   quadrature={'radial_squared_Gauss': 7, 'azimuth_uniform': 20})
        points, weights = roi_points({'ROI': roi})
        p = points * .001
        # Nonzero transverse components exercise the derivative of |B| as well
        # as the weighted affine projection and normalization by its mean.
        B = np.column_stack((.05 + .2*p[:, 0] + .1*p[:, 2] + 5*p[:, 0]**2,
                             .002 + .03*p[:, 0] - .01*p[:, 2],
                             .001 + .04*p[:, 2] + 2*p[:, 0]*p[:, 2]))
        return points, weights, B

    def test_area_and_volume_objectives_match_existing_metrics_and_field_finite_differences(self):
        rng = np.random.default_rng(891)
        definitions = [
            ('ellipse', dict(type='affine_residual_plus_weighted_slope', slope_weight=0.)),
            ('ellipse', dict(type='affine_residual_plus_weighted_slope', slope_weight=.4)),
            ('ellipse', dict(type='affine_residual_plus_weighted_slope', slope_weight=2.)),
            ('ellipsoid', dict(type='normalized_residual_plus_gradient_penalty', gradient_weight=0., gradient_reference_T_m=.02)),
            ('ellipsoid', dict(type='normalized_residual_plus_gradient_penalty', gradient_weight=.4, gradient_reference_T_m=.1)),
            ('ellipsoid', dict(type='normalized_residual_plus_gradient_penalty', gradient_weight=1.2, gradient_reference_T_m=.2)),
        ]
        for shape, objective in definitions:
            with self.subTest(shape=shape, objective=objective):
                points, weights, B = self.samples(shape)
                snapshots = [a.copy() for a in (points, weights, B)]
                metrics, dJdm, dmean = objective_values_derivatives(B, weights, points, objective)
                self.assertEqual(metrics, analyze_roi(B, weights, points, objective))
                np.testing.assert_allclose(dmean, weights / weights.sum(), rtol=0, atol=0)
                direction = rng.normal(size=B.shape) * .003
                dm = np.sum(B * direction, axis=1) / np.linalg.norm(B, axis=1)
                analytic = np.array([dJdm @ dm, dmean @ dm])
                h = 1e-4
                plus = analyze_roi(B + h*direction, weights, points, objective)
                minus = analyze_roi(B - h*direction, weights, points, objective)
                central = np.array([(plus['J'] - minus['J']) / (2*h),
                                    (plus['mean_mT'] - minus['mean_mT']) / (2000*h)])
                np.testing.assert_allclose(analytic, central, rtol=2e-7, atol=2e-10)
                for old, current in zip(snapshots, (points, weights, B)):
                    np.testing.assert_array_equal(old, current)

    def test_objective_derivative_uses_physical_metre_gradient_and_radian_input_is_external(self):
        points, weights, B = self.samples('ellipsoid')
        objective = dict(type='normalized_residual_plus_gradient_penalty', gradient_weight=.7, gradient_reference_T_m=.02)
        metrics, dJdm, w = objective_values_derivatives(B, weights, points, objective)
        # Under uniform B scaling the normalized residual does not change;
        # the dimensional gradient penalty scales quadratically.
        derivative_scale = float(dJdm @ np.linalg.norm(B, axis=1))
        self.assertAlmostEqual(derivative_scale, 2*metrics['gradient_penalty_weighted'], places=9)
        area_points, area_weights, area_B = self.samples('ellipse')
        _, area_derivative, _ = objective_values_derivatives(area_B, area_weights, area_points,
                                                           dict(type='affine_residual_plus_weighted_slope', slope_weight=.4))
        self.assertAlmostEqual(float(area_derivative @ np.linalg.norm(area_B, axis=1)), 0., places=13)

    def test_physical_translation_and_weight_scaling_leave_objective_derivative_unchanged(self):
        for shape in ('ellipse', 'ellipsoid'):
            objective = (dict(type='affine_residual_plus_weighted_slope', slope_weight=.4) if shape == 'ellipse' else
                         dict(type='normalized_residual_plus_gradient_penalty', gradient_weight=.3, gradient_reference_T_m=.1))
            points, weights, B = self.samples(shape)
            before = objective_values_derivatives(B, weights, points, objective)
            after = objective_values_derivatives(B, weights * 6.3, points + [20., 13., -31.], objective)
            np.testing.assert_allclose(before[0]['J'], after[0]['J'], rtol=1e-12, atol=1e-14)
            # Centering translated physical coordinates introduces roundoff in
            # the least-squares gradient, amplified by its dimensional penalty.
            np.testing.assert_allclose(before[1], after[1], rtol=5e-11, atol=5e-11)
            np.testing.assert_allclose(before[2], after[2], rtol=2e-14, atol=1e-16)

    def test_invalid_samples_and_unknown_objectives_are_rejected(self):
        points, weights, B = self.samples('ellipse')
        objective = dict(type='affine_residual_plus_weighted_slope', slope_weight=.4)
        for bad_B, bad_w, bad_p, bad_o in (
            (B[:, 0], weights, points, objective),
            (B, weights[:-1], points, objective),
            (B, weights, points[:-1], objective),
            (B, weights, points, {'type': 'invented'}),
            (B*0., weights, points, objective),
            (B, weights*0., points, objective),
            (B, weights, points*np.nan, objective),
        ):
            with self.subTest(Bshape=np.shape(bad_B), pshape=np.shape(bad_p), objective=bad_o):
                with self.assertRaises(ValueError):
                    objective_values_derivatives(bad_B, bad_w, bad_p, bad_o)

    def test_directional_comparison_checks_full_gradient_and_reports_absolute_error(self):
        gradients = {'J': [2., -3.], 'mean_T': [.01, .02]}
        record = directional_comparison(gradients, [.6, .8],
                                        {'J': 5.12, 'mean_T': .0478},
                                        {'J': 4.88, 'mean_T': .0522}, .1)
        self.assertAlmostEqual(record['J']['adjoint'], -1.2)
        self.assertLess(record['J']['relative_error'], 1e-14)
        self.assertAlmostEqual(record['mean_T']['adjoint'], .022)
        self.assertLess(record['mean_T']['absolute_error'], 1e-16)
        bad = copy.deepcopy(gradients)
        bad['J'][0] = None
        with self.assertRaisesRegex(ValueError, 'complete finite gradient'):
            directional_comparison(bad, [.6, .8], {'J': 0., 'mean_T': 0.}, {'J': 0., 'mean_T': 0.}, .1)
        with self.assertRaises(ValueError):
            directional_comparison(gradients, [.6, .8], {}, {}, 0.)


if __name__ == '__main__':
    unittest.main()
