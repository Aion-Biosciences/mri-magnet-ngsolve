"""Chapter-one RF job snapshots, cancellation and crash recovery. No FEM."""
import copy
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from magnet_gui.jobs import read, write, control_lock
from magnet_gui.repository import Repository
from magnet_gui.rf_jobs import TERMINAL, reconcile_lease, process_identity, process_alive
from magnet_gui.rf_service import RfService
from magnet_gui.rf_worker import prepare_run
from test_result_bundle import make_run, hashes

SOURCE = Path(__file__).resolve().parents[1]/'magnet_gui'


class RfJobTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='rf-jobs-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run, _, _ = make_run(self.root)
        (self.root/'tools').mkdir()
        (self.root/'tools/manage.py').write_text(
            "from pathlib import Path\n"
            "def prepare(name, profile):\n"
            "    assert profile == 'local'\n"
            "    run = Path(__file__).resolve().parents[1]/'runs'/name\n"
            "    assert not run.exists()\n"
            "    for part in ('code','config','validation','logs','output'): (run/part).mkdir(parents=True)\n"
            "    return {'run':str(run)}\n", encoding='utf-8')
        shutil.copytree(SOURCE, self.root/'gui/magnet_gui', ignore=shutil.ignore_patterns('__pycache__'))
        self.service = RfService(self.root, Repository(self.root))
        self.design = self.service.context(self.run.name)['design']

    def snapshot(self, suffix='1234abcd'):
        saved = self.service.save(self.run.name, self.design)
        return self.service.jobs._prepare('rf_20261129_120000_'+suffix, saved, 'rf_single')

    def test_snapshot_and_worker_end_prepared_without_field_or_numerical_progress(self):
        before = hashes(self.run)
        run = self.snapshot()
        self.assertEqual(prepare_run(run), 0)
        state = self.service.jobs.get(run.name)
        self.assertEqual(state['status'], 'prepared')
        self.assertEqual(state['new_FEM_solves'], 0)
        self.assertIsNone(state['result_id'])
        self.assertIsNone(state['numerical_progress']['linear_residual'])
        report = read(run/'output/rf_preparation.json')
        self.assertTrue(all(value is None for value in report['results'].values()))
        self.assertEqual(report['stages']['rf_solve'], 'not_run')
        self.assertFalse((run/'output/field_state').exists())
        self.assertEqual(hashes(self.run), before)
        self.assertEqual(read(run/'rf_design.json')['design'], self.design)
        self.assertEqual(state['threads'], 1)
        self.assertEqual(state['BLAS_threads'], 1)

    def test_cancel_before_worker_never_publishes_preparation(self):
        run = self.snapshot()
        self.service.jobs.cancel(run.name)
        self.assertEqual(prepare_run(run), 0)
        self.assertEqual(self.service.jobs.get(run.name)['status'], 'cancelled')
        self.assertFalse((run/'output/rf_preparation.json').exists())

    def test_dead_owner_is_recovered_and_cross_kind_lease_released(self):
        run = self.snapshot()
        job = read(run/'rf_job.json')
        job.update(owner_pid=99999999, owner_created_time=1.)
        write(run/'rf_job.json', job)
        (self.root/'gui/solver.active').write_text(run.name, encoding='utf-8')
        state = self.service.jobs.get(run.name)
        self.assertEqual(state['status'], 'interrupted')
        self.assertFalse((self.root/'gui/solver.active').exists())
        self.assertTrue(reconcile_lease(self.root, run.name))

    def test_live_owner_keeps_shared_lease(self):
        run = self.snapshot()
        self.assertFalse(reconcile_lease(self.root, run.name))
        identity = process_identity()
        self.assertTrue(process_alive(identity['pid'], identity['created_time']))
        self.assertFalse(process_alive(identity['pid'], identity['created_time']-1000))

    def test_unknown_process_identity_never_releases_shared_lease(self):
        import psutil
        run = self.snapshot()
        lease = self.root/'gui/solver.active'
        lease.write_text(run.name, encoding='utf-8')
        with patch('psutil.Process', side_effect=psutil.AccessDenied()):
            self.assertFalse(reconcile_lease(self.root, run.name))
            self.assertEqual(self.service.jobs.get(run.name)['status'], 'queued')
        self.assertTrue(lease.exists())
        job = read(run/'rf_job.json')
        for value in (None, True, float('nan')):
            job['owner_created_time'] = value
            # NaN must not be stored by the JSON writer; exercise probe directly.
            if value != value:
                self.assertFalse(process_alive(job['owner_pid'], value))
                continue
            write(run/'rf_job.json', job)
            self.assertFalse(reconcile_lease(self.root, run.name))
        self.assertTrue(lease.exists())

    def test_launch_intent_without_child_identity_is_not_recovered(self):
        run = self.snapshot()
        job = read(run/'rf_job.json')
        job.update(owner_pid=99999999, owner_created_time=1.)
        write(run/'rf_job.json', job)
        write(run/'rf_host.json', dict(launch_intent=True))
        self.assertFalse(reconcile_lease(self.root, run.name))

    def test_changed_snapshot_fails_without_solving(self):
        run = self.snapshot()
        with (run/'gui/magnet_gui/rf_worker.py').open('a') as stream:
            stream.write('\n# changed\n')
        self.assertEqual(prepare_run(run), 1)
        self.assertEqual(self.service.jobs.get(run.name)['status'], 'failed')
        self.assertFalse((run/'output/rf_preparation.json').exists())

    def test_invalid_mode_and_path_are_rejected(self):
        for mode in ('single', 'execute', 'shell'):
            with self.assertRaises(ValueError):
                self.service.jobs.prepare(self.run.name, self.design, mode)
        with self.assertRaises(ValueError):
            self.service.jobs.get('../../reference')

    def test_real_async_prepare_process_persists_and_releases_lease(self):
        job = self.service.jobs.prepare(self.run.name, self.design, 'rf_sweep')
        deadline = time.monotonic()+15
        while time.monotonic() < deadline:
            state = self.service.jobs.get(job['id'])
            if state['status'] in TERMINAL and not (self.root/'gui/solver.active').exists():
                break
            time.sleep(.05)
        self.assertEqual(state['status'], 'prepared', state.get('error'))
        self.assertFalse((self.root/'gui/solver.active').exists())
        self.assertTrue(self.service.jobs.list(self.run.name)['jobs'])
        self.assertEqual(self.service.jobs.cancel(job['id'])['status'], 'prepared')


if __name__ == '__main__':
    unittest.main()
