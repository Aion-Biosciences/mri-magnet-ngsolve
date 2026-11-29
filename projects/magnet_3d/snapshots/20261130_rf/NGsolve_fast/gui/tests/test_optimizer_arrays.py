"""SLSQP regression using the real GUI callback-array boundary, without FEM."""
import unittest

import numpy as np
from scipy.optimize import minimize

from magnet_gui.solver_worker import optimizer_array


class OptimizerArrayTests(unittest.TestCase):
    def test_strided_rows_become_independent_contiguous_callback_arrays(self):
        original = np.array([[3.12949, -1861.814, 0.], [7.11595, -4738.992, 0.]]).T
        self.assertFalse(original[0].flags.c_contiguous)
        gradient = optimizer_array(original[0])
        constraints = optimizer_array(original[1:])
        self.assertTrue(gradient.flags.c_contiguous)
        self.assertTrue(constraints.flags.c_contiguous)
        self.assertFalse(np.shares_memory(gradient, original))
        self.assertFalse(np.shares_memory(constraints, original))
        gradient[0] = 999.
        self.assertEqual(original[0, 0], 3.12949)

    def test_fd_and_adjoint_callbacks_both_descend_and_converge_for_recorded_scales(self):
        # These are the actual two-angle fixture's initial slopes/constraint
        # scales. Its local quadratic is sufficient to expose the array-layout
        # defect: the old strided row took [-10,+10] degrees (an ascent step).
        g = np.array([3.1294896317374254, 7.115952181625529])
        c = np.array([-1861.8143041612711, -4738.992186946689])
        c0 = 2081.5806992396996
        limit = np.deg2rad(10.)
        results, paths = {}, {}
        def values(q):
            return np.array([1.+g@q+.5*q@q, c0+c@q, 1.])
        for method in ('finite_difference', 'adjoint'):
            with self.subTest(method=method):
                path = []
                def objective(q):
                    path.append(q.copy())
                    return values(q)[0]
                def jacobian(q):
                    if method == 'finite_difference':
                        columns = []
                        for i in range(2):
                            step = np.zeros(2); step[i] = 1e-4
                            columns.append((values(q+step)-values(q-step))/(2e-4))
                        matrix = np.array(columns).T
                    else:
                        matrix = np.array([g+q, c, np.zeros(2)]).T.copy().T
                    return optimizer_array(matrix)
                result = minimize(objective, np.zeros(2), method='SLSQP', bounds=[(-limit, limit)]*2,
                                  jac=lambda q: optimizer_array(jacobian(q)[0]),
                                  constraints=[dict(type='ineq', fun=lambda q: values(q)[1:],
                                                    jac=lambda q: optimizer_array(jacobian(q)[1:]))],
                                  options=dict(maxiter=25, ftol=1e-9))
                self.assertTrue(result.success, result.message)
                self.assertLess(float(g@path[1]), 0.)
                self.assertLess(result.fun, values(np.zeros(2))[0])
                self.assertGreater(values(result.x)[1], 0.)
                np.testing.assert_allclose(result.x, [-limit, -limit], atol=1e-12, rtol=0)
                self.assertLessEqual(result.nfev, 3)
                results[method] = result
                paths[method] = np.asarray(path)
        np.testing.assert_allclose(paths['finite_difference'], paths['adjoint'], atol=1e-12, rtol=0)


if __name__ == '__main__':
    unittest.main()
