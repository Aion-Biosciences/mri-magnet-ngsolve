"""Three bounded cold solves of one fixed design; no optimizer."""
from pathlib import Path
import os,sys,subprocess,json,time,datetime
R=Path(__file__).resolve().parents[1];start=time.monotonic()
def status(stage,**kw):
    p=R/'results/status.json';t=p.with_suffix('.tmp')
    t.write_text(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage=stage,elapsed_s=time.monotonic()-start,**kw),indent=2));os.replace(t,p)
def launch(name,args):
    env=dict(os.environ);env['NGS_RESOURCE_ROOT']=str(R)
    with (R/f'logs/{name}_supervisor.log').open('x') as f:
        return subprocess.Popen([sys.executable,'-u','-B',str(R/'guard3d.py'),name,'900','--tag',name,'--scale','1.3','--threads','16']+args,cwd=R,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
try:
    jobs={'base':launch('base',['--order','3','--extent','480']),'outer':launch('outer',['--order','3','--extent','960'])}
    while True:
        for name,p in jobs.items():
            if p.poll() is not None:assert p.returncode==0,f'{name} solve failed; read bounded solve logs'
        if 'p4' not in jobs and jobs['base'].poll()==0:
            jobs['p4']=launch('p4',['--order','4','--extent','480','--mesh-from','base'])
        status('cold_independent_solves',active={k:p.pid for k,p in jobs.items() if p.poll() is None})
        if len(jobs)==3 and all(p.poll()==0 for p in jobs.values()):break
        time.sleep(3)
    status('saved_field_postprocessing')
    for name,args in [('export_saved',[]),('scan_final',['60'])]:
        with (R/f'logs/{name}.log').open('x') as f:
            subprocess.run([sys.executable,'-u','-B',str(R/f'code/{name}.py')]+args,cwd=R,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=240)
    status('complete')
except BaseException as e:
    status('failed',error=repr(e));raise
