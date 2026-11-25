"""Job control and result publication boundaries, without running a field solve."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from magnet_gui.jobs import JobManager, storage_estimates, execution_options, write, SOLVER_SOURCE, PLUGIN_SOURCE
from magnet_gui.job_results import completed
from magnet_gui.repository import Repository

ROOT = Path(__file__).resolve().parents[2]


class JobTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = Repository(ROOT).load_case('opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1')

    def test_reject_commands_paths_and_unbounded_iterations(self):
        manager = JobManager(ROOT, lambda p: {'status':'passed'})
        for mode, options in [('shell', {}), ('single', {'command':'whoami'}), ('optimize', {'max_iterations':0}), ('optimize', {'max_iterations':101}), ('optimize', {'max_iterations':True})]:
            with self.subTest(mode=mode, options=options), self.assertRaises(ValueError):
                manager.start(self.project, mode, options)
        for key in ('../reference', 'd05_reference', 'gui_../../a'):
            with self.assertRaises(ValueError):
                manager.get(key)

    def test_execution_options_are_bounded_and_keep_single_without_gradient(self):
        self.assertEqual(execution_options('optimize'), {'max_iterations':25, 'gradient_method':'adjoint', 'threads':1})
        self.assertEqual(execution_options('optimize', {'gradient_method':'finite_difference', 'threads':4, 'max_iterations':3}),
                         {'max_iterations':3, 'gradient_method':'finite_difference', 'threads':4})
        self.assertEqual(execution_options('single')['gradient_method'], None)
        for options in ([], '', {'threads':True}, {'threads':2.0}, {'threads':3}, {'threads':8},
                        {'threads':'4'}, {'gradient_method':'shell'}, {'gradient_method':None}, {'reuse_unconverged':True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                execution_options('optimize', options)

    def test_prepared_snapshot_records_method_and_threads_without_changing_physics(self):
        from magnet_gui.solver_adapter import export_case
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path in ('tools', 'profiles', 'acceleration', 'gui/magnet_gui',
                         f'runs/{SOLVER_SOURCE}/code', f'runs/{PLUGIN_SOURCE}/code'):
                (root/path).mkdir(parents=True)
            # Preparation is isolated from the live workspace and numerical workers.
            (root/'tools/manage.py').write_text(
                "from pathlib import Path\n"
                "def prepare(name, profile):\n"
                "    assert profile == 'local'\n"
                "    run = Path(__file__).resolve().parents[1]/'runs'/name\n"
                "    for part in ('code','config','validation'): (run/part).mkdir(parents=True)\n"
                "    return {'run':str(run)}\n", encoding='utf-8')
            limits = json.loads((ROOT/'profiles/local.json').read_text())
            write(root/'profiles/local.json', limits)
            (root/'acceleration/linux_python.sh').write_text('# test wrapper\n')
            (root/'gui/magnet_gui/__init__.py').write_text('')
            exported = export_case(self.project)
            before = copy.deepcopy(self.project)
            manager = JobManager(root, lambda p: {'status':'passed'})
            run = manager._prepare('gui_20261112_010101_abcdef12', self.project, exported, 'optimize', 'gpu', 3,
                                   gradient_method='finite_difference', threads=4)
            settings = json.loads((run/'config/gui_solver.json').read_text(encoding='utf-8'))
            experiment = json.loads((run/'config/experiment.json').read_text(encoding='utf-8'))
            job = json.loads((run/'job.json').read_text(encoding='utf-8'))
            self.assertEqual(settings['gradient_method'], 'finite_difference')
            self.assertEqual(settings['threads'], 4)
            self.assertEqual(settings['BLAS_threads'], 1)
            self.assertEqual(settings['resource_limits'], {**limits, 'worker_threads':4})
            self.assertEqual(settings['ftol'], 1e-9)
            self.assertEqual(settings['fd_step_rad'], 1e-4)
            self.assertEqual(experiment['gradient_method'], 'finite_difference')
            self.assertEqual(experiment['worker_threads'], 4)
            self.assertEqual(job['gradient_method'], 'finite_difference')
            self.assertEqual(job['threads'], 4)
            self.assertEqual(json.loads((run/'project_input.json').read_text(encoding='utf-8')), before)
            self.assertEqual(self.project, before)

    def test_no_gpu_no_optimize_and_no_implicit_fallback(self):
        manager = JobManager(ROOT, lambda p: {'status':'passed'})
        with patch.object(manager, 'availability', return_value={'optimize': {'available':False,'reason':'no CUDA'}}):
            with self.assertRaisesRegex(ValueError, 'no CUDA'):
                manager.start(self.project, 'optimize')

    def test_completion_requires_converged_field_and_terminal_state(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder); (run/'output').mkdir()
            write(run/'worker_status.json', {'status':'exporting'})
            write(run/'output/gui_result.json', {'result':{'complete':True,'nonlinear_relative_residual':1e-14}})
            self.assertFalse(completed(run))
            write(run/'worker_status.json', {'status':'completed'})
            self.assertTrue(completed(run))
            for residual in (1e-12, 1e-5, -1., float('inf')):
                (run/'output/gui_result.json').write_text(json.dumps({'result':{'complete':True,'nonlinear_relative_residual':residual}}))
                self.assertFalse(completed(run))

    def test_cancel_is_scoped_and_never_certifies_result(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); run = root/'runs/gui_20261112_010101_abcdef12'; run.mkdir(parents=True)
            write(run/'job.json', {'id':run.name,'status':'solving','created_at':'2026-11-12T00:00:00+00:00','result_id':None})
            write(run/'worker_status.json', {'status':'solving','progress':{'iteration':2}})
            write(run/'heartbeat.json', {'utc':'2026-11-12T00:01:00+00:00'})
            manager = JobManager(root, lambda p: {'status':'passed'})
            job = manager.cancel(run.name)
            self.assertEqual(job['status'], 'cancelling')
            self.assertEqual(job['progress'], {'iteration':2})
            self.assertIsNone(job['result_id'])
            self.assertTrue((run/'STOP').is_file())
            write(run/'worker_status.json', {'status':'cancelled','finished_at':'2026-11-12T00:02:00+00:00'})
            write(run/'host_execution.json', {'finished_at':'2026-11-12T00:02:00+00:00'})
            self.assertEqual(manager.get(run.name)['elapsed_s'], 120.)

    def test_dense_capacity_is_three_components_not_one(self):
        row = storage_estimates()['dense_grids'][1]
        self.assertEqual(row['float64_bytes'], 201**3*24)
        self.assertEqual(row['float32_bytes'], 201**3*12)


if __name__ == '__main__':
    unittest.main()
