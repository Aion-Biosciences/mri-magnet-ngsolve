"""Independent zero-state checks of each independently optimized 3D design."""
from pathlib import Path
import os,json,subprocess,shutil,time,datetime,sys
R=Path(__file__).resolve().parents[1]
depths=[int(v) for v in sys.argv[1:]] or [60]
assert depths==[60], 'Depth80 cancelled by user; no further expensive verification'
started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(p,v):
 t=p.with_suffix(f'.{os.getpid()}.tmp');t.write_text(json.dumps(v,indent=2));os.replace(t,p)
def state(stage,**kw):
 rec=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),started_utc=started_utc,stage=stage,**kw)
 for depth in depths:save(R/f'results/final_checks_status_depth{depth}.json',rec)
 statuses=[]
 for d in [60]:
  p=R/f'results/final_checks_status_depth{d}.json'
  if p.exists():statuses.append(json.loads(p.read_text()))
 if len(statuses)==1 and all(s['stage']=='complete' for s in statuses):
  assert (R/'depth80/results/user_stopped.json').exists()
  first=min(datetime.datetime.fromisoformat(s['started_utc']) for s in statuses);last=max(datetime.datetime.fromisoformat(s['utc']) for s in statuses)
  save(R/'results/final_checks_status.json',dict(stage='complete',utc=last.isoformat(),started_utc=first.isoformat(),elapsed_s=(last-first).total_seconds(),scope='Depth60 final verification only; depth80 user-stopped and deliberately not final-verified',per_depth=statuses,depth80='USER_STOPPED_OPTIONAL_DEPTH80'))
jobs={};started=time.monotonic()
def launch(V,name,args):
 rec=V/f'logs/job_{name}.json'
 if rec.exists():
  r=json.loads(rec.read_text());assert r['state']=='complete' and r['exit_code']==0;return None
 env=dict(os.environ);env.update(TMPDIR=str(V/'tmp'),XDG_CACHE_HOME=str(V/'cache'),NGS_RESOURCE_ROOT=str(R))
 with (V/f'logs/{name}_supervisor.log').open('x') as f:
  return subprocess.Popen([sys.executable,'-u','-B',str(V/'guard3d.py'),name,'1800','--tag',name,'--scale','1.3','--threads','16']+args,cwd=V,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
for depth in depths:
 D=R/f'depth{depth}';selected=json.loads((D/'results/selected_candidate.json').read_text());source=Path(selected['source_folder']);V=D/'final_checks'
 if not V.exists():
  V.mkdir()
  for n in ['config','logs','tmp','cache','runs','output']:(V/n).mkdir()
  shutil.copytree(R/'code',V/'code');shutil.copytree(R/'inputs_2d',V/'inputs_2d');shutil.copy2(R/'guard3d.py',V/'guard3d.py')
  shutil.copy2(source/'config/case3d.json',V/'config/case3d.json')
  text=(V/'code/export_saved.py').read_text().replace('no3D optimization.','independently optimized 3D design; no3D mean-field floor.')
  (V/'code/export_saved.py').write_text(text)
 jobs[depth]={'V':V,'base':launch(V,'base',['--order','3','--extent','480']),'outer':launch(V,'outer',['--order','3','--extent','960']),'p4_launched':False}
while True:
 complete=True
 for depth,j in jobs.items():
  V=j['V']
  for n in ['base','outer','p4']:
   p=j.get(n)
   if p is not None:
    if p.poll() is None:complete=False
    else:assert p.returncode==0,f'{depth}/{n} failed; read logs'
  if not j['p4_launched'] and (j['base'] is None or j['base'].poll()==0):
   j['p4']=launch(V,'p4',['--order','4','--mesh-from','base','--extent','480']);j['p4_launched']=True;complete=False
  if not j['p4_launched']:complete=False
 state('independent_checks',elapsed_s=time.monotonic()-started,depths={d:{n:(p.pid if isinstance(p,subprocess.Popen) and p.poll() is None else None) for n,p in j.items() if n in ['base','p4','outer']} for d,j in jobs.items()})
 if complete:break
 if time.monotonic()-started>3600:raise RuntimeError('Checks controller time guard; children separately guarded')
 time.sleep(2)
exports=[]
for depth,j in jobs.items():
 V=j['V'];env=dict(os.environ);env.update(TMPDIR=str(V/'tmp'),XDG_CACHE_HOME=str(V/'cache'))
 with (V/'logs/export.log').open('x') as f:p=subprocess.Popen([sys.executable,'-B',str(V/'code/export_saved.py')],cwd=V,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
 exports.append((p,V))
for p,V in exports:assert p.wait(timeout=180)==0,str(V)
scans=[]
for depth in depths:
 V=jobs[depth]['V'];env=dict(os.environ);env.update(TMPDIR=str(V/'tmp'),XDG_CACHE_HOME=str(V/'cache'))
 with (V/'logs/height_scan.log').open('x') as f:p=subprocess.Popen([sys.executable,'-B',str(R/'code/scan_final.py'),str(depth)],cwd=R,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
 scans.append((p,V))
for p,V in scans:assert p.wait(timeout=180)==0,str(V)
state('complete',elapsed_s=time.monotonic()-started)
