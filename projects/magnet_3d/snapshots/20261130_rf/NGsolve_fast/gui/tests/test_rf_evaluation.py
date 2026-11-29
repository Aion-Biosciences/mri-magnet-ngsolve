"""RF cache boundaries must not reuse a field for a different physical problem."""
import copy
import unittest

from magnet_gui.rf_evaluation import evaluate_rf_design, evaluation_keys
from magnet_gui.rf_schema import default_design
from test_rf_domain import project, source


class RfEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.design = default_design(project(), source())
        self.code = 'e'*64

    def keys(self, design):
        return evaluation_keys(design, implementation_digest=self.code)

    def test_external_circuit_only_reuses_em_problem(self):
        first = self.keys(self.design)
        changed = copy.deepcopy(self.design)
        changed['circuit']['tuning_capacitance_F'] = 32e-9
        second = self.keys(changed)
        self.assertEqual(first['em'], second['em'])
        for key in ('circuit', 'nmr', 'comparison'):
            self.assertNotEqual(first[key], second[key])

    def test_noise_factor_is_not_an_em_or_circuit_change(self):
        first = self.keys(self.design)
        changed = copy.deepcopy(self.design)
        changed['receiver']['nf_db'] = 2.
        second = self.keys(changed)
        self.assertEqual(first['em'], second['em'])
        self.assertEqual(first['circuit'], second['circuit'])
        self.assertNotEqual(first['nmr'], second['nmr'])

    def test_physics_precision_and_implementation_invalidate_em(self):
        first = self.keys(self.design)['em']
        for path, value in [(('materials', 'Cu', 'conductivity_S_m'), 57e6),
                            (('numerics', 'order'), 3),
                            (('numerics', 'frequency_hz'), 2.2e6),
                            (('pcb', 'connection'), 'parallel'),
                            (('receiver', 'temperature_K'), 299.15)]:
            changed = copy.deepcopy(self.design)
            cursor = changed
            for name in path[:-1]:
                cursor = cursor[name]
            cursor[path[-1]] = value
            self.assertNotEqual(self.keys(changed)['em'], first)
        self.assertNotEqual(evaluation_keys(self.design, implementation_digest='f'*64)['em'], first)

    def test_alias_and_label_do_not_change_physical_problem(self):
        first = self.keys(self.design)
        changed = copy.deepcopy(self.design)
        changed['label'] = '同じ設計を別の保存名で表示'
        changed['source_dc']['result_id'] = 'bundle_imported'
        self.assertEqual(self.keys(changed), first)

    def test_all_job_modes_share_the_evaluator_and_never_claim_a_field(self):
        results = [evaluate_rf_design(project(), self.design, mode=mode, implementation_digest=self.code)
                   for mode in ('rf_single', 'rf_sweep', 'rf_optimize')]
        for result in results:
            self.assertEqual(result['status'], 'prepared')
            self.assertEqual(result['cache_keys'], results[0]['cache_keys'])
            self.assertEqual(result['new_FEM_solves'], 0)
            self.assertTrue(all(value is None for value in result['results'].values()))
            self.assertEqual(result['verification']['numerical'], 'not_run')
        with self.assertRaisesRegex(ValueError, '求解しません'):
            evaluate_rf_design(project(), self.design, execute=True)


if __name__ == '__main__':
    unittest.main()
