"""Validation lifecycle gates, with no numerical solve in these boundary tests."""
import sys
import subprocess
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from magnet_gui.jobs import read, write
from magnet_gui.rf_validation import FORMAT, load_report
from magnet_gui.rf_jobs import RfJobManager, reconcile_lease
from magnet_gui.rf_validation_worker import run_validation_job
import test_rf_jobs as fixtures


class RfValidationJobTests(unittest.TestCase):
    def setUp(self):
        fixtures.RfJobTests.setUp(self)

    def start(self):
        with patch.object(self.service.jobs, '_launch'):
            job = self.service.jobs.start_validation(self.run.name, 'smoke')
        return self.root/'runs'/job['id']

    def test_reference_job_has_independent_snapshot_and_accurate_progress(self):
        run = self.start()
        original = read(self.run/'output/project.json')
        def benchmark(output, *, suite, progress, cancel):
            self.assertEqual(suite, 'smoke')
            cancel()
            progress(dict(case_id='analytic', linear_residual=1e-12, power_balance=2e-10))
            state = self.service.jobs.get(run.name)
            self.assertEqual(state['numerical_progress']['linear_residual'], 1e-12)
            return dict(format=FORMAT, status='passed', cases=[dict(id='analytic',status='passed')], summary={})
        with patch.dict(sys.modules, {'magnet_gui.rf_benchmarks':SimpleNamespace(run_validation=benchmark)}):
            self.assertEqual(run_validation_job(run), 0)
        self.assertEqual(self.service.jobs.get(run.name)['status'], 'completed')
        report = self.service.validation_report(run.name)
        self.assertFalse(report['user_coil_result'])
        self.assertEqual(report['scope'], 'reference_models_only')
        self.assertEqual(read(self.run/'output/project.json'), original)
        self.assertFalse((run/'rf_design.json').exists())
        self.assertEqual(self.service.validation_catalog()['reports'][0]['job_id'], run.name)

    def test_numerical_failure_keeps_report_but_is_not_completed(self):
        run = self.start()
        benchmark=lambda *args,**kwargs:dict(format=FORMAT,status='failed',cases=[dict(id='power',status='failed')])
        with patch.dict(sys.modules, {'magnet_gui.rf_benchmarks':SimpleNamespace(run_validation=benchmark)}):
            self.assertEqual(run_validation_job(run), 1)
        self.assertEqual(self.service.jobs.get(run.name)['status'], 'failed')
        self.assertEqual(load_report(run)['status'], 'failed')
        record = read(run/'output/rf_validation.json')
        record['status'] = 'passed'
        write(run/'output/rf_validation.json', record)
        with self.assertRaisesRegex(ValueError, 'ハッシュ'):
            load_report(run)

    def test_cancel_and_tampered_input_never_invoke_solver(self):
        run = self.start()
        (run/'STOP').write_text('test')
        with patch.dict(sys.modules, {'magnet_gui.rf_benchmarks':SimpleNamespace(run_validation=lambda *a,**k:self.fail('solver called'))}):
            self.assertEqual(run_validation_job(run), 0)
        self.assertEqual(self.service.jobs.get(run.name)['status'], 'cancelled')
        self.assertIsNone(load_report(run))
        self.service.jobs._release(run.name)
        run = self.start()
        write(run/'config/rf_validation_request.json', {'action':'changed'})
        self.assertEqual(run_validation_job(run), 1)
        self.assertIsNone(load_report(run))

    def test_invalid_suite_or_active_dc_job_does_not_create_validation(self):
        with self.assertRaises(ValueError):
            self.service.jobs.start_validation(suite='arbitrary script')
        lease=self.root/'gui/solver.active'
        lease.write_text(self.run.name)
        write(self.run/'worker_status.json', {'status':'running'})
        with self.assertRaisesRegex(ValueError, '静磁場'):
            self.service.jobs.start_validation(suite='smoke')

    def sleeper(self):
        process = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(60)'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        def cleanup():
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
        self.addCleanup(cleanup)
        return process

    def test_host_watchdog_stops_native_wait_and_marks_limit_without_result(self):
        run = self.start()
        process = self.sleeper()
        code = self.service.jobs._wait_validation(process, run, max_seconds=.01)
        self.assertIsNotNone(code)
        self.assertIsNotNone(process.poll())
        state = read(run/'rf_status.json')
        self.assertEqual(state['status'], 'failed')
        self.assertEqual(state['stage'], 'time_limit')
        self.assertFalse(state['report_available'])
        self.assertIsNone(state['new_FEM_solves'])

    def test_host_watchdog_cancel_stops_after_grace(self):
        run = self.start()
        (run/'STOP').write_text('test')
        process = self.sleeper()
        self.service.jobs._wait_validation(process, run, cancel_grace_seconds=0.)
        self.assertIsNotNone(process.poll())
        self.assertEqual(read(run/'rf_status.json')['status'], 'cancelled')

    def test_watchdog_stops_external_tool_descendant_too(self):
        import psutil
        run = self.start()
        ready = run/'child_ready.txt'
        script = ('import pathlib,subprocess,sys,time; '
                  'p=subprocess.Popen([sys.executable,"-B","-c","import time;time.sleep(60)"]); '
                  'pathlib.Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(60)')
        process = subprocess.Popen([sys.executable, '-B', '-c', script, str(ready)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.addCleanup(lambda: RfJobManager._terminate_owned(process))
        deadline = time.monotonic()+5
        while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(ready.exists())
        child = psutil.Process(int(ready.read_text()))
        self.service.jobs._wait_validation(process, run, max_seconds=.01)
        self.assertIsNotNone(process.poll())
        self.assertFalse(child.is_running())

    def test_launch_failure_after_spawn_stops_owned_child_before_releasing_lease(self):
        run = self.start()
        process = self.sleeper()
        original_write = write
        failed = False
        def fail_host_once(path, data):
            nonlocal failed
            if path.name == 'rf_host.json' and 'child_pid' in data and not failed:
                failed = True
                raise OSError('simulated host record failure after spawn')
            return original_write(path, data)
        with patch('magnet_gui.rf_jobs.subprocess.Popen', return_value=process), \
             patch('magnet_gui.rf_jobs.write', side_effect=fail_host_once):
            self.service.jobs._launch(run)
        self.assertTrue(failed)
        self.assertIsNotNone(process.poll())
        self.assertFalse((self.root/'gui/solver.active').exists())
        self.assertEqual(read(run/'rf_status.json')['status'], 'failed')
        self.assertFalse(read(run/'rf_host.json')['cleanup_pending'])
        self.assertNotIn(run.name, self.service.jobs.processes)

    def test_unconfirmed_cleanup_keeps_lease_and_is_not_recovered_as_terminal(self):
        run = self.start()
        process = self.sleeper()
        with patch('magnet_gui.rf_jobs.subprocess.Popen', return_value=process), \
             patch.object(self.service.jobs, '_wait_validation', side_effect=OSError('host failed')), \
             patch.object(self.service.jobs, '_terminate_owned', side_effect=RuntimeError('exit not confirmed')):
            self.service.jobs._launch(run)
        self.assertIsNone(process.poll())
        self.assertTrue((self.root/'gui/solver.active').exists())
        self.assertEqual(read(run/'rf_status.json')['status'], 'stopping')
        self.assertTrue(read(run/'rf_host.json')['cleanup_pending'])
        self.assertFalse(reconcile_lease(self.root, run.name))
        with self.assertRaises(ValueError):
            self.service.jobs.start_validation(suite='smoke')

    def test_exit_between_poll_and_kill_is_not_reported_as_cleanup_failure(self):
        import psutil
        class ExitingProcess:
            pid = 99999999
            returncode = None
            def poll(self): return self.returncode
            def kill(self):
                self.returncode = 0
                raise ProcessLookupError('exited during kill')
            def wait(self, timeout=None): return self.returncode
        process = ExitingProcess()
        with patch('psutil.Process', side_effect=psutil.NoSuchProcess(process.pid)):
            RfJobManager._terminate_owned(process)
        self.assertEqual(process.returncode, 0)


if __name__ == '__main__':
    unittest.main()
