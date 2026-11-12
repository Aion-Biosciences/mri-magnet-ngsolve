"""Read-only process recovery; no worker launch, termination, or field solve."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import psutil

from magnet_gui import job_recovery as recovery


class JobRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.run = self.root/"runs/gui_20261112_120000_1234abcd"
        self.run.mkdir(parents=True)
        self.job = dict(id=self.run.name, status="solving", owner_pid=101, owner_created_time=1000.)
        self.host = dict(child_pid=102, child_created_time=1001.)

    def tearDown(self):
        self.temp.cleanup()

    def reconcile(self, job=None, host=None):
        return recovery.reconcile(self.run, self.job if job is None else job,
                                  self.host if host is None else host, self.root, "Ubuntu-24.04")

    def worker(self, **values):
        (self.run/"worker_identity.json").write_text(json.dumps(values), encoding="utf-8")

    def test_confirmed_dead_owner_and_child_returns_failed_without_writing(self):
        before = list(self.run.iterdir())
        with patch.object(recovery, "probe_process_identity", return_value="dead"):
            result = self.reconcile()
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["result_id"])
        self.assertFalse(result["recovery"]["processes_terminated"])
        self.assertEqual(list(self.run.iterdir()), before)

    def test_live_or_unknown_owner_or_child_prevents_recovery(self):
        for states in (("live",), ("unknown",), ("dead", "live"), ("dead", "unknown")):
            with self.subTest(states=states), patch.object(recovery, "probe_process_identity", side_effect=states):
                self.assertIsNone(self.reconcile())

    def test_live_or_unreachable_WSL_worker_prevents_recovery_after_launcher_death(self):
        self.worker(backend="gpu", pid=103, created_time=1002.)
        for state in ("live", "unknown", "dead"):
            with self.subTest(state=state), patch.object(recovery, "probe_process_identity", return_value="dead"), patch.object(recovery, "probe_wsl_worker", return_value=state) as probe:
                result = self.reconcile()
                probe.assert_called_once()
                self.assertEqual(result is not None, state == "dead")

    def test_cpu_worker_identity_is_also_checked(self):
        self.worker(backend="cpu", pid=103, created_time=1002.)
        with patch.object(recovery, "probe_process_identity", side_effect=["dead", "dead", "live"]):
            self.assertIsNone(self.reconcile())
        with patch.object(recovery, "probe_process_identity", return_value="dead"):
            self.assertTrue(self.reconcile()["recovery"]["worker_identity_checked"])

    def test_missing_old_owner_identity_is_never_inferred_from_heartbeat_age(self):
        old = dict(self.job); old.pop("owner_created_time")
        old["heartbeat_at"] = "2000-01-01T00:00:00+00:00"
        self.assertIsNone(self.reconcile(job=old))

    def test_missing_child_identity_recovers_only_prelaunch_not_ambiguous_launch(self):
        with patch.object(recovery, "probe_process_identity", return_value="dead"):
            queued = {**self.job, "status": "queued"}
            self.assertIsNotNone(self.reconcile(job=queued, host={}))
            self.assertIsNone(self.reconcile(host={}))
            self.assertIsNone(self.reconcile(job=queued, host={"launch_pending": True}))
            self.assertIsNone(self.reconcile(job=queued, host={"launch_intent": "2026-11-12T00:00:00Z"}))
            self.assertIsNone(self.reconcile(host={"child_pid": 102}))

    def test_malformed_worker_or_unrecognized_backend_is_conservative(self):
        for contents in ("broken", "[]", "null", '{"backend":"else","pid":103}'):
            with self.subTest(contents=contents), patch.object(recovery, "probe_process_identity", return_value="dead"):
                (self.run/"worker_identity.json").write_text(contents, encoding="utf-8")
                self.assertIsNone(self.reconcile())

    def test_terminal_or_wrong_path_never_recovered(self):
        with patch.object(recovery, "probe_process_identity", side_effect=AssertionError("must not probe")):
            for status in ("completed", "failed", "cancelled"):
                self.assertIsNone(self.reconcile(job={**self.job,"status":status}))
            self.assertIsNone(recovery.reconcile(self.run, self.job, self.host, self.root/"other", "Ubuntu-24.04"))
            self.assertIsNone(self.reconcile(job={**self.job, "id":"different"}))

    def test_local_probe_handles_live_reused_missing_and_denied_pids(self):
        process = Mock()
        process.create_time.return_value = 1000.
        process.status.return_value = psutil.STATUS_RUNNING
        with patch.object(psutil, "Process", return_value=process):
            self.assertEqual(recovery.probe_process_identity(101,1000.), "live")
            self.assertEqual(recovery.probe_process_identity(101,900.), "dead")
        for exc, expected in ((psutil.NoSuchProcess(101),"dead"),(psutil.AccessDenied(101),"unknown")):
            with self.subTest(exc=exc), patch.object(psutil,"Process",side_effect=exc):
                self.assertEqual(recovery.probe_process_identity(101,1000.),expected)
        with patch.object(psutil,"Process",side_effect=AssertionError("invalid PID must not probe")):
            for pid,created in ((True,1000.),(0,1000.),(101,None),(101,float("nan"))):
                self.assertEqual(recovery.probe_process_identity(pid,created),"unknown")

    def test_WSL_probe_uses_argument_vector_and_treats_errors_as_unknown(self):
        identity = dict(backend="gpu",pid=103)
        result = Mock(returncode=0,stdout='{"state":"live"}')
        with patch.object(subprocess,"run",return_value=result) as run:
            self.assertEqual(recovery.probe_wsl_worker(self.run,"Ubuntu-24.04",identity),"live")
            args, options = run.call_args
            command = args[0]
            self.assertEqual(command[:5],["wsl.exe","-d","Ubuntu-24.04","--","python3"])
            self.assertEqual(command[-3:-1],["103",self.run.name])
            self.assertNotIn("shell",options)
            self.assertNotIn("kill",command)
        for result in (Mock(returncode=1,stdout=''),Mock(returncode=0,stdout='broken'),Mock(returncode=0,stdout='{"state":"weird"}')):
            with patch.object(subprocess,"run",return_value=result):
                self.assertEqual(recovery.probe_wsl_worker(self.run,"Ubuntu-24.04",identity),"unknown")
        with patch.object(subprocess,"run",side_effect=subprocess.TimeoutExpired("probe",8)):
            self.assertEqual(recovery.probe_wsl_worker(self.run,"Ubuntu-24.04",identity),"unknown")

    def test_proc_probe_matches_complete_run_argument_not_substrings(self):
        name = self.run.name
        expected = "/mnt/c/dev/NGsolve_fast/runs/"+name
        for arguments, state in ((["python", expected], "live"), (["python", name], "live"),
                                 (["python", expected+"_other"], "dead"),
                                 (["python", "/other/"+name], "dead")):
            with self.subTest(arguments=arguments):
                stream = io.StringIO()
                raw = b"\0".join(a.encode() for a in arguments)+b"\0"
                with patch.object(sys,"argv",["probe","103",name,expected]), patch.object(Path,"read_bytes",return_value=raw), contextlib.redirect_stdout(stream):
                    exec(recovery._PROC_PROBE, {})
                self.assertEqual(json.loads(stream.getvalue())["state"],state)


if __name__ == "__main__":
    unittest.main()
