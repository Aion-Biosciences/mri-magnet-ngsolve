"""Run authorized validation/postprocessing only after the existing optimizer exits."""
from pathlib import Path
import os, sys, json, time, hashlib, subprocess, datetime, zipfile, traceback
import psutil
R = Path(__file__).resolve().parents[1]
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def record(stage, **kw):
    row = dict(utc=now(), stage=stage, pid=os.getpid(), **kw)
    p = R/'pipeline_status.json'; t = p.with_suffix('.tmp')
    t.write_text(json.dumps(row, indent=2)); os.replace(t,p)
    print(json.dumps(row), flush=True)
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''): h.update(chunk)
    return h.hexdigest()
def run(name):
    record(name)
    with (R/'logs'/('pipeline_'+name+'.log')).open('x') as log:
        subprocess.run([sys.executable,'-u','-B',str(R/'code'/name)],cwd=R,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,check=True)
try:
    launch=json.loads((R/'start_case_launch.json').read_text()); pid=launch['pid']
    record('waiting_for_existing_optimizer', optimizer_pid=pid)
    while psutil.pid_exists(pid):
        p=psutil.Process(pid)
        if p.status()==psutil.STATUS_ZOMBIE: break
        assert str(R/'code/start_case.py') in p.cmdline(), 'PID reused: inspect, do not continue'
        time.sleep(10)
    assert (R/'results/optimization_result.json').exists(), 'Optimizer has no terminal result'
    terminal=json.loads((R/'results/optimization_result.json').read_text())['termination']['reason']
    assert 'Iteration limit' not in terminal, 'Iteration guard reached; assess continuation instead of claiming convergence'
    assert not (R/'results/failure.json').exists(), 'Optimizer failed; manual diagnosis required'
    for p in psutil.process_iter(['pid','cmdline','status']):
        if p.info['pid']==os.getpid() or p.info['status']==psutil.STATUS_ZOMBIE: continue
        cmd=p.info['cmdline'] or []
        assert not any(str(R/'evaluations') in a and 'evaluate_candidate.py' in a for a in cmd), 'Candidate worker still active'
    run('final_checks_adaptive.py')
    assert json.loads((R/'results/final_validation.json').read_text())['all_mean_constraints_passed']
    run('export_final.py')
    record('archiving_verified_results')
    excluded={'tmp','cache','__pycache__','.git'}
    names={'payload.zip','ec2_results_full.zip','archive_manifest.json','archive_record.json','pipeline_status.json','pipeline_start_case_launch.json','finish_pipeline.log'}
    files=[p for p in sorted(R.rglob('*')) if p.is_file() and not (set(p.relative_to(R).parts)&excluded) and p.name not in names and p.suffix not in {'.tmp','.zip'}]
    manifest={p.relative_to(R).as_posix():dict(bytes=p.stat().st_size,sha256=digest(p)) for p in files}
    (R/'archive_manifest.json').write_text(json.dumps(manifest,indent=2))
    z=R/'ec2_results_full.zip'
    with zipfile.ZipFile(z,'x',zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as arc:
        for n in manifest: arc.write(R/n,n)
        arc.writestr('archive_manifest.json',json.dumps(manifest,indent=2))
    with zipfile.ZipFile(z) as arc:
        assert arc.testzip() is None
        for n,v in manifest.items():
            h=hashlib.sha256()
            with arc.open(n) as f:
                for c in iter(lambda:f.read(8*1024*1024),b''):h.update(c)
            assert h.hexdigest()==v['sha256'],n
    rec=dict(utc=now(),files=len(manifest),uncompressed_bytes=sum(v['bytes'] for v in manifest.values()),zip_bytes=z.stat().st_size,zip_sha256=digest(z),all_archive_members_verified=True,remote_base=str(R))
    (R/'archive_record.json').write_text(json.dumps(rec,indent=2));record('complete',archive=rec)
except BaseException as e:
    record('failed',error=repr(e),traceback=traceback.format_exc());raise
