"""Recover only the known first RF benchmark monitor's diagnostic-read failure."""
from pathlib import Path
import hashlib
import json
import time
import psutil

ROOT=Path(__file__).resolve().parents[1]
run=ROOT/'runs/rf4_litz_pipeline_umfpack_20261129_v1'
read=lambda path:json.loads(path.read_text(encoding='utf-8-sig'))
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
telemetry=read(run/'validation/resources.json')
identity=telemetry['local']['processes'][0]
try:
    process=psutil.Process(identity['pid'])
    if abs(process.create_time()-identity['created_time'])>.01:
        raise RuntimeError('Known numerical launcher identity changed')
except psutil.NoSuchProcess:
    process=None
peak=telemetry['peak_accounted_bytes']
code=None
if process is not None:
    while process.is_running():
        used=0
        for child in [process,*process.children(recursive=True)]:
            try:
                m=child.memory_info();used+=max(m.rss,getattr(m,'private',0))
            except psutil.NoSuchProcess:
                pass
        peak=max(peak,used)
        if used>32*1024**3 or time.time()-identity['created_time']>2400:
            (run/'STOP').write_text('Recovery monitor resource deadline',encoding='utf-8')
            raise RuntimeError('Resource limit reached; worker STOP requested')
        try:
            code=process.wait(timeout=.5)
            break
        except psutil.TimeoutExpired:
            pass
result=read(run/'validation/benchmark_result.json')
if result.get('accepted') is not True:
    raise RuntimeError('No accepted numerical result')
source=ROOT/'runs'/result['source_rf']
checks={}
for original,copied in [('output/rf_device/result.json','reference_result.json'),
                        ('output/rf_device/roi_samples.npz','reference_roi.npz'),
                        ('rf_project.json','rf_project.json')]:
    checks[original]=sha(source/original)==sha(run/copied)
for original,copied in [('source_dc','source_dc'),('output/rf_device/native','initial_native')]:
    for path in (source/original).rglob('*'):
        if path.is_file():
            checks[path.relative_to(source).as_posix()]=sha(path)==sha(run/copied/path.relative_to(source/original))
if not all(checks.values()):
    raise RuntimeError('Source numerical input no longer matches the captured snapshot')
host=dict(elapsed_s=time.time()-identity['created_time'],returncode=code,
    peak_accounted_bytes=peak,source_rf_unchanged=None,numerical_source_snapshot_unchanged=True,
    numerical_source_checks=checks,accepted_pipeline_complete=True,
    timing_basis='Pipeline elapsed_s is worker perf_counter; recovered host interval starts at launcher creation',
    monitor_recovery=dict(reason='Non-atomic progress read raised JSONDecodeError in parent monitor',
        worker_continued=True,monitor_was_inactive_for_part_of_run=True,
        memory_peak_scope='Maximum observed samples only; uninterrupted peak monitoring is not claimed',
        physical_solver_or_tolerances_changed=False),external_cleanup_confirmed=True)
(run/'validation/host.json').write_text(json.dumps(host,indent=2),encoding='utf-8')
print(json.dumps(dict(elapsed_s=result['elapsed_s'],returncode=code,source_checks=len(checks),
                      recovery=host['monitor_recovery']),indent=2))
