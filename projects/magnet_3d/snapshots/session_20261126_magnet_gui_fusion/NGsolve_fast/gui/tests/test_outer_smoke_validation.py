"""Read-only checker guards; no geometry, native modules or solver execution."""
import math
import unittest

from run_outer_adjoint_smoke import check_newton_linear


class NewtonLinearEvidenceTests(unittest.TestCase):
    def test_adaptive_early_step_and_actual_guard_boundary(self):
        self.assertTrue(check_newton_linear(dict(tolerance=1e-4, actual_relative_residual=8.689492268912717e-5))['passed'])
        self.assertTrue(check_newton_linear(dict(tolerance=1e-12, actual_relative_residual=1e-8))['passed'])
        self.assertFalse(check_newton_linear(dict(tolerance=1e-12, actual_relative_residual=1.001e-8))['passed'])

    def test_zero_rhs_requires_complete_fast_path_signature(self):
        self.assertTrue(check_newton_linear(dict(iterations=0, actual_relative_residual=0., cg_s=0.))['passed'])
        self.assertFalse(check_newton_linear(dict(iterations=1, actual_relative_residual=0., cg_s=0.))['passed'])
        self.assertFalse(check_newton_linear(dict(iterations=0, actual_relative_residual=0., cg_s=1.))['passed'])
        self.assertFalse(check_newton_linear(dict(iterations=0, actual_relative_residual=0., cg_s=0., attempts=[{}]))['passed'])

    def test_missing_nonfinite_and_invalid_evidence_is_rejected(self):
        for tolerance in (None, 0., -1., math.nan, math.inf, True):
            self.assertFalse(check_newton_linear(dict(tolerance=tolerance, actual_relative_residual=0.))['passed'])
        for residual in (None, -1., math.nan, math.inf, True):
            self.assertFalse(check_newton_linear(dict(tolerance=1e-4, actual_relative_residual=residual))['passed'])


if __name__ == '__main__':
    unittest.main()
