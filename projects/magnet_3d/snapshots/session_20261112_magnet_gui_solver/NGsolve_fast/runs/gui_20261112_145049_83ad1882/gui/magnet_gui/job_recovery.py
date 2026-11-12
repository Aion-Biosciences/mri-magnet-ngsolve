"""Conservative, read-only recovery of abandoned GUI solver status.

PID reuse is checked with creation time on Windows. A dead WSL launcher does
not prove its Linux worker has stopped: a second, read-only /proc check is
required whenever a GPU worker identity has been saved. Unknown evidence never
authorizes failure recovery. The caller owns status writes and the lease lock.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
import re
import subprocess

LIVE, DEAD, UNKNOWN = "live", "dead", "unknown"
TERMINAL = {"completed", "failed", "cancelled"}
JOB_PATTERN = r"gui_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}"


def _identity(pid, created_time):
    return (isinstance(pid, int) and not isinstance(pid, bool) and pid > 0
            and isinstance(created_time, (int, float)) and not isinstance(created_time, bool)
            and math.isfinite(created_time) and created_time > 0)


def probe_process_identity(pid, created_time):
    """Return live/dead/unknown for an exact local process identity; never kill."""
    if not _identity(pid, created_time):
        return UNKNOWN
    import psutil
    try:
        process = psutil.Process(pid)
        actual = process.create_time()
        if not math.isclose(actual, created_time, rel_tol=0, abs_tol=.001):
            return DEAD  # The original PID has exited and the OS reused it.
        if process.status() == psutil.STATUS_ZOMBIE:
            return DEAD
        return LIVE
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return DEAD
    except (psutil.AccessDenied, OSError, ValueError):
        return UNKNOWN


_PROC_PROBE = """import json, pathlib, sys
pid, run_name, expected_path = sys.argv[1:]
state = 'unknown'
try:
    raw = pathlib.Path('/proc', pid, 'cmdline').read_bytes()
    args = [part.decode('utf-8', 'surrogateescape') for part in raw.split(b'\\0') if part]
    # Match a complete argument, never a substring (a neighbouring run name
    # could otherwise keep an abandoned job alive or hide an active worker).
    state = 'live' if any(arg == expected_path or arg == run_name for arg in args) else 'dead'
except FileNotFoundError:
    state = 'dead'
except (PermissionError, OSError, ValueError):
    pass
print(json.dumps({'state': state}))
"""


def probe_wsl_worker(run, distro, identity):
    """Read /proc/pid/cmdline in the configured distro; no shells or signals."""
    run = Path(run).resolve()
    pid = identity.get("pid") if isinstance(identity, dict) else None
    if (not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0
            or not re.fullmatch(JOB_PATTERN, run.name)
            or not isinstance(distro, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", distro)):
        return UNKNOWN
    value = str(run).replace("\\", "/")
    if not re.fullmatch(r"[A-Za-z]:/[^\r\n]*", value):
        return UNKNOWN
    linux_run = "/mnt/"+value[0].lower()+value[2:]
    command = ["wsl.exe", "-d", distro, "--", "python3", "-c", _PROC_PROBE, str(pid), run.name, linux_run]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=8,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            return UNKNOWN
        state = json.loads(result.stdout).get("state")
        return state if state in (LIVE, DEAD, UNKNOWN) else UNKNOWN
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError):
        return UNKNOWN


def reconcile(run, job, host, root, distro):
    """Return a proposed failed status only for a definitely abandoned run.

``job`` needs owner_pid + owner_created_time. ``host`` records child_pid +
child_created_time after Popen; launch_pending/launch_intent without a child
identity is ambiguous and intentionally not recovered. Older records without
owner identity remain untouched. The caller must serialize lease cleanup and
re-read final status before publishing this proposal.
"""
    run, root = Path(run).resolve(), Path(root).resolve()
    if (not isinstance(job, dict) or not isinstance(host, dict)
            or not re.fullmatch(JOB_PATTERN, run.name) or run.parent != (root/"runs").resolve()
            or job.get("id") != run.name or job.get("status") in TERMINAL):
        return None
    owner_pid, owner_created = job.get("owner_pid"), job.get("owner_created_time")
    if probe_process_identity(owner_pid, owner_created) != DEAD:
        return None
    child_fields = ("child_pid" in host, "child_created_time" in host)
    if any(child_fields):
        if not all(child_fields) or probe_process_identity(host.get("child_pid"), host.get("child_created_time")) != DEAD:
            return None
    elif host.get("launch_pending") or host.get("launch_intent"):
        return None
    elif job.get("status") not in ("queued", "validating"):
        # Without a child identity, a formerly running job cannot be proved
        # abandoned solely from its GUI process disappearing.
        return None
    worker_path = run/"worker_identity.json"
    try:
        worker = json.loads(worker_path.read_text(encoding="utf-8"))
        if not isinstance(worker, dict):
            return None
    except FileNotFoundError:
        worker = None
    except (OSError, ValueError, TypeError):
        return None
    worker_checked = False
    if worker is not None:
        if not isinstance(worker, dict):
            return None
        if worker.get("backend") == "gpu":
            if probe_wsl_worker(run, distro, worker) != DEAD:
                return None
            worker_checked = True
        elif worker.get("backend") == "cpu":
            if probe_process_identity(worker.get("pid"), worker.get("created_time")) != DEAD:
                return None
            worker_checked = True
        else:
            return None
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    return dict(status="failed", stage="failed", result_id=None, updated_at=now, finished_at=now,
                error="計算を管理するプロセスと保存された実行プロセスの終了を確認しました。完了を確認できない計算は結果に登録しません。",
                message="終了した計算プロセスの状態を復旧しました。ログを確認してください。",
                recovery=dict(reason="verified_dead_process_identities", owner_pid=owner_pid,
                              child_identity_checked=all(child_fields), worker_identity_checked=worker_checked,
                              host_clock=True, processes_terminated=False))
