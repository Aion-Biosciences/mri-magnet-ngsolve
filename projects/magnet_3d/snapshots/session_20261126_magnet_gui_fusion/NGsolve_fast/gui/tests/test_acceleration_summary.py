"""Reporting guards: no FEM imports or numerical execution."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import summarize_adjoint_acceleration as summary


def completed_pair():
    return dict(complete=True, reference_unchanged=True, initial_rad=[0., 0.], jobs=[
        dict(job=dict(gradient_method=method, status='completed'), all_saved_fields_converged=True,
             host_wall_s=elapsed, fields=[dict(nonlinear_relative_residual=1e-13)],
             optimization=dict(success=True, stop_reason='converged'))
        for method, elapsed in [('finite_difference', 20.), ('adjoint', 10.)]],
        comparison=dict(comparable_completed_pair=True, exact_input_identical=True,
                        numerical_and_stopping_settings_identical=True, runtime_code_identical=True,
                        both_optimizer_successful=True, host_wall_time_ratio_FD_over_adjoint=2.))


class AccelerationSummaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_cancelled_or_incomparable_pair_cannot_leak_speed_ratio(self):
        evidence = self.root / 'evidence.json'
        evidence.write_text('{}', encoding='utf-8')
        valid = completed_pair()
        result = summary.benchmark_summary(evidence, valid)
        self.assertTrue(result['included_in_speed_comparisons'])
        self.assertEqual(result['comparison']['host_wall_time_ratio_FD_over_adjoint'], 2.)
        for mutate in (lambda d: d['jobs'][0]['job'].update(status='cancelled'),
                       lambda d: d['comparison'].update(runtime_code_identical=False),
                       lambda d: d['jobs'][1].update(all_saved_fields_converged=False),
                       lambda d: d.update(reference_unchanged=False)):
            damaged = copy.deepcopy(valid)
            mutate(damaged)
            rejected = summary.benchmark_summary(evidence, damaged)
            self.assertFalse(rejected['included_in_speed_comparisons'])
            self.assertIsNone(rejected['comparison']['host_wall_time_ratio_FD_over_adjoint'])

    def test_field_and_remesh_failures_remain_distinct_in_text(self):
        run = self.root / 'run'
        folder = run / 'validation/adjoint_numerics'
        folder.mkdir(parents=True)
        (run / 'project_input.json').write_text(json.dumps(dict(name='98 magnets / 27 angles',
            bodies=[dict(role='magnet')] * 54)), encoding='utf-8')
        (run / 'validation/check_scope.json').write_text(json.dumps(dict(active_variables=15)), encoding='utf-8')
        report = dict(status='failed', complete=True, threads=1,
                      base_forward=dict(nonlinear_relative_residual=1e-13),
                      saved_field_comparison=dict(passed=True, phi_relative_l2=1e-15, ROI_vector_max_T=1e-16),
                      deformed_field_checks=[dict(column=0, comparisons=dict(J=dict(relative_error=1e-7, passed=True)))],
                      remesh_FD_checks=[dict(column=0, comparisons=dict(J=dict(relative_error=.8, passed=False)))])
        path = folder / 'report.json'
        path.write_text(json.dumps(report), encoding='utf-8')
        combined = summary.build_report([path], [], [])
        text = summary.render_text(combined)
        for expected in ('磁石54 / 有効変数15', '98 magnets / 27 angles', '保存磁場との一致: 判定=True',
                         '同一接続メッシュの場/Taylor: 1組、失敗0', '再メッシュFD: 1組、失敗1'):
            self.assertIn(expected, text)
        self.assertEqual(combined['numerical_checks'][0]['status'], 'failed')
        self.assertEqual(combined['new_FEM_solves'], 0)

    def test_output_pair_is_exclusive_and_confined_to_validation(self):
        with patch.object(summary, 'ROOT', self.root):
            folder = self.root / 'gui/validation'
            folder.mkdir(parents=True)
            report = summary.build_report([], [], [])
            paths = summary.write_new_report(report, folder / 'new_report')
            saved = [p.read_bytes() for p in paths]
            with self.assertRaises(FileExistsError):
                summary.write_new_report(report, folder / 'new_report')
            self.assertEqual([p.read_bytes() for p in paths], saved)
            with self.assertRaises(ValueError):
                summary.write_new_report(report, self.root / 'reference/new_report')


if __name__ == '__main__':
    unittest.main()
