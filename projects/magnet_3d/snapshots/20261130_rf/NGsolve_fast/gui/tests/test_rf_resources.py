"""RF resource limits and ownership. No FEM, GPU work, or large allocations."""
import copy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from magnet_gui.jobs import read, write
from magnet_gui.rf_jobs import RfJobManager, reconcile_lease
from magnet_gui.rf_resources import (ProcessTreeMemory, external_memory, resource_settings,
                                      worker_environment, worker_python)
from magnet_gui.rf_runtime_worker import runtime_record, run as runtime_run
import test_rf_validation_jobs as fixtures
import test_rf_device_storage as device_fixtures


class RFResourceSettingsTests(unittest.TestCase):
    def test_local_serial_and_workstation_explicit_budget(self):
        self.assertEqual(resource_settings()['ngsolve_threads'], 1)
        design = dict(numerics=dict(profile='workstation', worker_threads=12,
                                   blas_threads=1, max_memory_gib=32))
        before = copy.deepcopy(design)
        limits = resource_settings(design)
        original = dict(OMP_NUM_THREADS='64', MKL_NUM_THREADS='64', OPENBLAS_NUM_THREADS='64')
        env = worker_environment(original, Path.cwd(), limits)
        self.assertEqual(env['OMP_NUM_THREADS'], '12')
        self.assertEqual(env['MKL_NUM_THREADS'], '12')
        self.assertEqual(env['OPENBLAS_NUM_THREADS'], '1')
        self.assertEqual(env['NUMEXPR_NUM_THREADS'], '1')
        self.assertEqual(env['MKL_DYNAMIC'], 'FALSE')
        self.assertEqual(limits['max_memory_bytes'], 32*1024**3)
        self.assertEqual(original['OMP_NUM_THREADS'], '64')
        self.assertEqual(design, before)
        for numerics in (dict(worker_threads=2), dict(worker_threads=True),
                         dict(profile='ec2'), dict(blas_threads=2),
                         dict(profile='workstation', worker_threads=33),
                         dict(max_memory_gib=float('inf')), dict(max_memory_gib=True)):
            with self.subTest(numerics=numerics), self.assertRaises(ValueError):
                resource_settings(dict(numerics=numerics))

    def test_only_device_uses_isolated_runtime_or_override(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            python = root/'.venv-rf/Scripts/python.exe'
            python.parent.mkdir(parents=True)
            python.write_bytes(b'fixture; never executed')
            self.assertEqual(worker_python(root, 'solve_device', {}), str(python.resolve()))
            self.assertEqual(worker_python(root, 'validate_reference', {}), sys.executable)
            self.assertEqual(worker_python(root, 'prepare_only', {'RF_WORKER_PYTHON':str(python)}), sys.executable)
            self.assertEqual(worker_python(root, 'solve_device', {'RF_WORKER_PYTHON':sys.executable}), str(Path(sys.executable).resolve()))
            with self.assertRaises(ValueError):
                worker_python(root, 'solve_device', {'RF_WORKER_PYTHON':'relative.exe'})

    def test_bootstrap_records_actual_runtime_before_solver_import(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            (run/'config').mkdir()
            (run/'validation').mkdir()
            write(run/'config/rf_request.json', {'action':'solve_device'})
            write(run/'rf_design.json', {'design':{'numerics':{'backend':'cpu','linear_backend':'pardiso'}}})
            argv = sys.argv[:]
            self.addCleanup(lambda: setattr(sys, 'argv', argv))
            def invoke(name, run_name):
                self.assertEqual(name, 'magnet_gui.rf_device_worker')
                self.assertEqual(run_name, '__main__')
                record = read(run/'validation/rf_worker_runtime.json')
                self.assertEqual(record['python_executable'], str(Path(sys.executable).resolve()))
                self.assertEqual(record['requested_linear_backend'], 'pardiso')
                self.assertIn('ngsolve', record['packages'])
                self.assertIn('actual factorization', record['backend_note'])
            with patch('magnet_gui.rf_runtime_worker.runpy.run_module', side_effect=invoke) as call:
                runtime_run(run)
                self.assertEqual(call.call_count, 1)
            write(run/'config/rf_request.json', {'action':'validate_reference'})
            with self.assertRaises(ValueError):
                runtime_run(run)

    def test_gpu_runtime_provenance_records_metadata_probe_without_gpu_allocation(self):
        design=dict(numerics=dict(backend='gpu',linear_backend='cudss'))
        fingerprint={'cudss_sha256':'a'*64,'environment':'/verified/env'}
        fake=SimpleNamespace(runtime_fingerprint=lambda *a,**k:fingerprint)
        with patch.dict(sys.modules,{'magnet_gui.rf_gpu_backend':fake}):
            value=runtime_record(design)
        self.assertEqual(value['requested_gpu_runtime'],dict(available=True,fingerprint=fingerprint))
        fake.runtime_fingerprint=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('metadata unavailable'))
        with patch.dict(sys.modules,{'magnet_gui.rf_gpu_backend':fake}):
            value=runtime_record(design)
        self.assertFalse(value['requested_gpu_runtime']['available'])
        self.assertIn('metadata unavailable',value['requested_gpu_runtime']['error'])


class RFMemoryAccountingTests(unittest.TestCase):
    def test_local_counts_private_commit_and_retains_orphan_identity(self):
        class Process:
            def __init__(self, pid, rss, private, created):
                self.pid, self.rss, self.private, self.created = pid, rss, private, created
                self.running = True
            def create_time(self): return self.created
            def is_running(self): return self.running
            def children(self, recursive): return [child]
            def memory_info(self): return SimpleNamespace(rss=self.rss, private=self.private)
        parent = Process(123, 100, 200, 1.)
        child = Process(124, 300, 150, 2.)
        with patch('psutil.Process', return_value=parent):
            monitor = ProcessTreeMemory(SimpleNamespace(pid=123))
        first = monitor.sample()
        self.assertEqual(first['accounted_bytes'], 500)
        self.assertEqual(first['rss_bytes'], 400)
        parent.running = False
        second = monitor.sample()
        self.assertEqual(second['accounted_bytes'], 300)
        self.assertEqual(second['peak_accounted_bytes'], 500)
        self.assertEqual(monitor.descendants, (child,))
        child.running = False  # psutil.is_running also rejects PID reuse.
        self.assertEqual(monitor.sample()['accounted_bytes'], 0)

    def test_unknown_memory_is_not_counted_as_zero(self):
        import psutil
        parent = SimpleNamespace(pid=123, create_time=lambda:1., is_running=lambda:True,
                                 children=lambda **k:[], memory_info=lambda:None)
        with patch('psutil.Process', return_value=parent):
            monitor = ProcessTreeMemory(parent)
        parent.memory_info = lambda: (_ for _ in ()).throw(psutil.AccessDenied(123))
        with self.assertRaises(psutil.AccessDenied):
            monitor.sample()

    def test_linux_rss_requires_fresh_identity_and_exit_proof(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            bridge = run/'rf_gpu'/('a'*32)
            bridge.mkdir(parents=True)
            (bridge.parent/('.preparing_'+'c'*32)).mkdir()
            request = dict(format='rf_gpu_bridge_request/1.0',nonce=bridge.name,
                           worker_sha256='b'*64,worker_linux_path='/worker.py')
            status = dict(format='rf_gpu_bridge_status/1.0',nonce=bridge.name,
                          worker_sha256=request['worker_sha256'],worker_linux_path='/worker.py',
                          updated_at_epoch_s=100.,rss_bytes=1024,pid=123,start_ticks=1234,
                          device_free_memory_bytes=10**9,device_total_memory_bytes=2*10**9)
            write(bridge/'request.json', request)
            write(bridge/'status.json', status)
            sample = external_memory(run, now=101.)
            self.assertEqual(sample['rss_bytes'], 1024)
            self.assertEqual(sample['processes'][0]['gpu_memory_scope'], 'device-wide; not per-job allocation')
            with self.assertRaisesRegex(RuntimeError, 'stale'):
                external_memory(run, now=106.)
            status['nonce'] = 'c'*32
            write(bridge/'status.json', status)
            with self.assertRaisesRegex(RuntimeError, 'identity'):
                external_memory(run, now=101.)
            write(bridge/'exit_verified.json', dict(stopped=True,nonce=bridge.name,worker_sha256='b'*64))
            self.assertEqual(external_memory(run, now=200.)['rss_bytes'], 0)


class RFResourceWatchdogTests(unittest.TestCase):
    setUp = fixtures.RfValidationJobTests.setUp
    start = fixtures.RfValidationJobTests.start
    sleeper = fixtures.RfValidationJobTests.sleeper

    def test_memory_limit_stops_worker_without_numerical_success(self):
        run, process = self.start(), self.sleeper()
        # Exercise the real OS stop path with a synthetic measured excess,
        # rather than consuming tens of GiB merely to test a limit.
        sample = dict(accounted_bytes=25*1024**3, processes=[], rss_bytes=25*1024**3)
        with patch('magnet_gui.rf_jobs.ProcessTreeMemory.sample', return_value=sample):
            self.service.jobs._wait_validation(process, run)
        self.assertIsNotNone(process.poll())
        state = read(run/'rf_status.json')
        self.assertEqual(state['stage'], 'memory_limit')
        self.assertEqual(state['status'], 'failed')
        self.assertIsNone(state['result_id'])
        self.assertFalse(state['report_available'])
        self.assertNotIn('linear_residual', read(run/'rf_resources.json'))
        self.assertTrue(read(run/'rf_host.json')['owned_processes_stopped'])

    def test_monitor_failure_stops_native_worker(self):
        run, process = self.start(), self.sleeper()
        with patch('magnet_gui.rf_jobs.external_memory', side_effect=RuntimeError('stale Linux identity')):
            self.service.jobs._wait_validation(process, run)
        self.assertIsNotNone(process.poll())
        self.assertEqual(read(run/'rf_status.json')['stage'], 'resource_monitor_error')

    def test_unconfirmed_external_exit_retains_lease_even_if_local_worker_exited(self):
        run, process = self.start(), self.sleeper()
        (run/'rf_gpu').mkdir()
        fake_gpu = SimpleNamespace(terminate_gpu_bridges=lambda *a,**k:False)
        with patch.dict(sys.modules, {'magnet_gui.rf_gpu_backend':fake_gpu}), \
             patch('magnet_gui.rf_jobs.subprocess.Popen', return_value=process), \
             patch.object(self.service.jobs, '_wait_validation', side_effect=RuntimeError('trigger cleanup')):
            self.service.jobs._launch(run)
        self.assertIsNotNone(process.poll())
        self.assertTrue((self.root/'gui/solver.active').exists())
        self.assertFalse(read(run/'rf_host.json')['external_cleanup_confirmed'])
        self.assertEqual(read(run/'rf_status.json')['status'], 'stopping')
        self.assertFalse(reconcile_lease(self.root, run.name))

    def test_terminal_status_cannot_free_a_live_worker_or_unknown_wsl(self):
        run = self.start()
        write(run/'rf_status.json', {'status':'completed'})
        import psutil
        write(run/'rf_host.json', dict(launch_intent=True, child_pid=os.getpid(),
                                     child_created_time=psutil.Process().create_time()))
        self.assertFalse(reconcile_lease(self.root, run.name))
        write(run/'rf_host.json', {'owned_processes_stopped':True})
        (run/'rf_gpu').mkdir()
        self.assertFalse(reconcile_lease(self.root, run.name))
        write(run/'rf_host.json', {'owned_processes_stopped':True,'external_cleanup_confirmed':True})
        self.assertTrue(reconcile_lease(self.root, run.name))

    def test_restart_rechecks_remote_exit_only_after_local_owner_and_worker_are_dead(self):
        run = self.start()
        (run/'rf_gpu').mkdir()
        job = read(run/'rf_job.json')
        job.update(owner_pid=99999999, owner_created_time=1.)
        write(run/'rf_job.json', job)
        write(run/'rf_host.json', dict(launch_intent=True, child_pid=99999998,
                                     child_created_time=2.))
        fake_gpu = SimpleNamespace(terminate_gpu_bridges=lambda *a,**k:True)
        with patch.dict(sys.modules, {'magnet_gui.rf_gpu_backend':fake_gpu}):
            self.assertTrue(reconcile_lease(self.root, run.name))
        self.assertEqual(read(run/'rf_status.json')['status'], 'interrupted')
        self.assertTrue(read(run/'rf_host.json')['external_cleanup_confirmed'])

    def test_captured_descendant_is_stopped_after_parent_exit(self):
        import psutil
        run = self.start()
        ready, leave = run/'child_ready', run/'parent_leave'
        script = ('import pathlib,subprocess,sys,time; '
                  'p=subprocess.Popen([sys.executable,"-B","-c","import time;time.sleep(60)"]); '
                  'pathlib.Path(sys.argv[1]).write_text(str(p.pid)); '
                  '\nwhile not pathlib.Path(sys.argv[2]).exists(): time.sleep(.01)')
        process = subprocess.Popen([sys.executable, '-B', '-c', script, str(ready), str(leave)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.addCleanup(lambda: RfJobManager._terminate_owned(process))
        deadline = time.monotonic()+5
        while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(ready.exists())
        child = psutil.Process(int(ready.read_text()))
        self.addCleanup(lambda: child.kill() if child.is_running() else None)
        monitor = ProcessTreeMemory(process)
        monitor.sample()
        leave.write_text('exit')
        process.wait(timeout=5)
        self.assertTrue(child.is_running())
        RfJobManager._terminate_owned(process, known_descendants=monitor.descendants)
        self.assertFalse(child.is_running())


class RFDeviceRuntimeSelectionTests(unittest.TestCase):
    setUp = device_fixtures.RFDeviceStorageTests.setUp
    snapshot = device_fixtures.RFDeviceStorageTests.snapshot

    def test_host_launches_workstation_device_in_isolated_runtime(self):
        self.design['numerics'].update(profile='workstation', worker_threads=8,
                                       blas_threads=1, max_memory_gib=32.)
        run = self.snapshot()
        python = self.root/'.venv-rf/Scripts/python.exe'
        python.parent.mkdir(parents=True)
        python.write_bytes(b'fixture runtime; never executed')
        process = SimpleNamespace(pid=os.getpid(), poll=lambda:0)
        write(run/'rf_status.json', {'status':'failed'})
        environment = {key:value for key,value in os.environ.items() if key != 'RF_WORKER_PYTHON'}
        with patch.dict(os.environ, environment, clear=True), \
             patch('magnet_gui.rf_jobs.subprocess.Popen', return_value=process) as launch, \
             patch.object(self.service.jobs, '_wait_validation', return_value=1):
            self.service.jobs._launch(run)
        command = launch.call_args.args[0]
        env = launch.call_args.kwargs['env']
        self.assertEqual(Path(command[0]), python.resolve())
        self.assertEqual(Path(command[3]).name, 'rf_runtime_worker.py')
        self.assertEqual(env['OMP_NUM_THREADS'], '8')
        self.assertEqual(env['MKL_NUM_THREADS'], '8')
        self.assertEqual(env['OPENBLAS_NUM_THREADS'], '1')
        self.assertEqual(read(run/'rf_host.json')['resource_limits']['max_memory_bytes'], 32*1024**3)


if __name__ == '__main__':
    unittest.main()
