"""Portable D05 CPU reference tools. Default: read-only dry-run, never a solver."""
from pathlib import Path
import os,sys,json,argparse,shutil,re,datetime,subprocess,ast,hashlib,importlib,importlib.metadata
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def write(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(json.dumps(v,indent=2,ensure_ascii=False).encode('utf8'))
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def code_path():sys.path.insert(0,str(ROOT/'template/code'))
def profile(name):return read(ROOT/'profiles'/f'{name}.json')
def checked_run(name):
 assert re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}',name),'Use a simple new run name'
 p=(ROOT/'runs'/name).resolve();assert p.parent==(ROOT/'runs').resolve();return p
def environment():
 import platform,psutil
 out=dict(Python=sys.version,platform=platform.platform(),logical_CPUs=psutil.cpu_count(),physical_cores=psutil.cpu_count(logical=False),RAM_bytes=psutil.virtual_memory().total,available_RAM_bytes=psutil.virtual_memory().available)
 out['packages']={}
 for n in ['ngsolve','netgen-mesher','numpy','scipy','matplotlib','psutil']:
  try:out['packages'][n]=importlib.metadata.version(n)
  except importlib.metadata.PackageNotFoundError:out['packages'][n]=None
 return out
def dry_run():
 code_path();import numpy as np
 from design3d import build,valid,stencil
 spec=read(ROOT/'template/config/experiment.json');t=read(ROOT/'template/config/geometry_template.json')
 initial=np.array(spec['initial_x_rad']);final=np.array(read(ROOT/'reference/final/adopted_angles.json')['angles10_rad'])
 info={}
 for label,x in [('initial_z40_design_evaluated_at_z35',initial),('adopted_D05',final)]:
  assert valid(t,x);c=build(t,x,spec['mean_floor_T']);assert len(c['magnets'])==20
  assert c['ROI']['center_mm']==[0.,35.] and c['depth_mm']==60
  info[label]=dict(outer_deg=c['outer_angle_deg'],minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],guard=c['geometry_guard'],angles10_rad=x.tolist())
 steps=[float(np.rad2deg(stencil(t,final,j,np.deg2rad(.25))[1])) for j in range(10)]
 return dict(utc=now(),action='dry-run',new_FEM_solves=0,case='D05 3D stage2; 18 inner +2 main20x20; depth60; ROI35',geometry=info,final_geometry_feasible_FD_steps_deg=steps,environment=environment(),profiles={n:profile(n) for n in ['local','ec2_original']},default_action='No optimization, meshing or solving')
def smoke():
 import numpy as np
 info=dry_run();code_path()
 from roi_objective import analyze
 from material_inverse import InverseSteel
 checks=[]
 for p in (ROOT/'template').rglob('*.py'):ast.parse(p.read_text(encoding='utf8'));checks.append(p.relative_to(ROOT).as_posix())
 modules=['ngsolve','netgen.occ','numpy','scipy','psutil','matplotlib','design3d','forward3d','geometry3d','material_inverse','run_optimize']
 for m in modules:importlib.import_module(m)
 import ngsolve;ngsolve.SetNumThreads(1)
 inv=InverseSteel();material=inv.validate_native() # tiny unit-cube CF/AD check; no field solve
 errors={}
 for label in ['baseline','cold','p5','outer']:
  D=ROOT/'reference/fields'/label;a=np.load(D/'runs/state/ROI.npz');m=analyze(a['B_T'],a['weights'],a['points_mm'],.4);ref=read(D/'fit_result.json')
  e={k:abs(m[k]-ref[k]) for k in ['mean_mT','weighted_RMS_ppm','residual_RMS_ppm','total_RMS_ppm','gz_T_m']}
  assert e['mean_mT']<1e-8 and max(e[k] for k in ['weighted_RMS_ppm','residual_RMS_ppm','total_RMS_ppm'])<1e-6 and e['gz_T_m']<1e-10
  old=analyze(a['B_T'],a['weights'],a['points_mm'],1.);assert abs(old['weighted_RMS_ppm']-old['total_RMS_ppm'])<1e-6
  errors[label]=e
 info.update(action='light-smoke',syntax_files=len(checks),imports_resolved=modules,saved_ROI_reanalysis_absolute_errors=errors,material_native_check=material,small_unit_cube_created_for_coefficient_test=True,new_FEM_solves=0)
 return info
def saved_field_smoke():
 import numpy as np
 code_path();import ngsolve as ng
 from forward3d import field,evaluate,rings
 from material_inverse import InverseSteel
 from roi_objective import analyze
 D=ROOT/'reference/fields/p5';cfg=read(D/'config/case3d.json');r=read(D/'runs/state/result.json');ref=read(D/'fit_result.json')
 ng.SetNumThreads(1)
 with ng.TaskManager():
  mesh=ng.Mesh(str(D/'runs/state/mesh.vol'));assert 'steel' in mesh.GetMaterials() and all(n in mesh.GetMaterials() for n in cfg['magnets'])
  fes=ng.H1(mesh,order=r['order'],dirichlet='outer');assert fes.ndof==r['DOF'];phi=ng.GridFunction(fes);phi.Load(str(D/'runs/state/potential.sol'))
  B=field(mesh,phi,cfg,InverseSteel());z=np.array([30.,35.,50.]);pts=np.c_[z*0,z*0,z];bv=evaluate(B,mesh,pts)
  axis=np.genfromtxt(ROOT/'reference/output/final_axis.csv',delimiter=',',names=True);target=np.array([[axis[n][np.argmin(abs(axis['z_mm']-q))] for n in ['Bx_mT','By_mT','Bz_mT']] for q in z]);delta=float(np.max(abs(bv*1000-target)))
  p,w=rings(z=35.);m=analyze(evaluate(B,mesh,p),w,p,.4)
 assert delta<1e-5 and abs(m['mean_mT']-ref['mean_mT'])<1e-5 and abs(m['weighted_RMS_ppm']-ref['weighted_RMS_ppm'])<.01
 return dict(utc=now(),action='saved-field-smoke',new_meshes=0,new_FEM_solves=0,DOF=fes.ndof,threads=1,BLAS=1,axis_points_z_mm=z.tolist(),axis_vector_max_error_mT=delta,ROI_mean_error_mT=m['mean_mT']-ref['mean_mT'],weighted_RMS_error_ppm=m['weighted_RMS_ppm']-ref['weighted_RMS_ppm'],environment=environment())
def prepare(name,profile_name):
 run=checked_run(name);assert not run.exists(),'Existing runs are never overwritten'
 run.parent.mkdir(exist_ok=True);shutil.copytree(ROOT/'template',run)
 s=read(run/'config/experiment.json');p=profile(profile_name);s.update(p);s.update(resume_from_best=False,max_accepted_iterations=25,continuation_phase=1)
 write(run/'config/experiment.json',s)
 for n in ['results','output','evaluations','logs','validation','tmp','cache']:(run/n).mkdir(exist_ok=True)
 write(run/'prepared.json',dict(utc=now(),profile=profile_name,case='D05',new_FEM_solves=0,reference_project=str(ROOT)))
 return dict(action='prepare',run=str(run),profile=profile_name,new_FEM_solves=0)
def execute(run,script):
 spec=read(run/'config/experiment.json');env=dict(os.environ)
 env.update(D05_MEMORY_RESERVE_GIB=str(spec['memory_reserve_gib']),D05_FEM_MEMORY_LIMIT_GIB=str(spec['max_worker_RSS_gib']),TMPDIR=str(run/'tmp'),TMP=str(run/'tmp'),TEMP=str(run/'tmp'),XDG_CACHE_HOME=str(run/'cache'))
 with (run/'ACTIVE.lock').open('x') as f:f.write(json.dumps(dict(pid=os.getpid(),utc=now(),script=script)))
 child=None
 try:
  child=subprocess.Popen([sys.executable,'-u','-B',str(run/'code'/script)],cwd=run,env=env)
  write(run/'ACTIVE.lock',dict(pid=os.getpid(),child_pid=child.pid,utc=now(),script=script))
  rc=child.wait()
  if rc:raise subprocess.CalledProcessError(rc,child.args)
 except KeyboardInterrupt:
  (run/'STOP').write_text('Interrupted wrapper: no new evaluations; inspect child before resuming\n',encoding='utf8')
  raise
 finally:
  if child is None or child.poll() is not None:(run/'ACTIVE.lock').unlink()
def baseline(run):
 assert not (run/'ACTIVE.lock').exists();D=run/'baseline';assert not D.exists(),'Baseline already exists; do not repeat or overwrite'
 code_path();from design3d import build
 s=read(run/'config/experiment.json');t=read(run/'config/geometry_template.json');cfg=build(t,s['initial_x_rad'],s['mean_floor_T'])
 for n in ['code','config','runs','tmp','cache','logs']:(D/n).mkdir(parents=True,exist_ok=True)
 for n in ['evaluate_candidate.py','forward3d.py','geometry3d.py','material_inverse.py','roi_objective.py']:shutil.copy2(run/'code'/n,D/'code'/n)
 shutil.copytree(run/'inputs_2d',D/'inputs_2d');write(D/'config/case3d.json',cfg);write(D/'case3d.json',cfg)
 write(D/'request.json',dict(x_rad=s['initial_x_rad'],label='fresh_ROI35_baseline',order=4,scale=1.3,extent=480.,threads=s['worker_threads']))
 # Shared launcher expects this local run profile, but the field worker reads request.json.
 write(D/'config/experiment.json',s);execute(D,'evaluate_candidate.py')
 m=read(D/'fit_result.json');assert m['mean_feasible'] and m['nonlinear_residual']<1e-12
 s.update(initial_J=m['J'],initial_mean_mT=m['mean_mT']);write(run/'config/experiment.json',s);shutil.copy2(D/'runs/state/axis.csv',D/'axis.csv')
 return dict(action='baseline_complete',mean_mT=m['mean_mT'],weighted_RMS_ppm=m['weighted_RMS_ppm'])
def continue_phase(run):
 assert not (run/'ACTIVE.lock').exists();s=read(run/'config/experiment.json');assert not s.get('resume_from_best')
 old=read(run/'results/optimization_result.json');assert (run/'results/best_feasible.json').is_file()
 A=run/'phase_archive/phase1';A.mkdir(parents=True,exist_ok=False)
 for folder in ['config','results']:shutil.copytree(run/folder,A/folder)
 for n in ['status.json','heartbeat.json','progress.jsonl']:
  if (run/n).exists():shutil.copy2(run/n,A/n)
 s.update(resume_from_best=True,max_accepted_iterations=10,continuation_phase=2);write(run/'config/experiment.json',s)
 write(run/'phase2_launch.json',dict(utc=now(),previous_termination=old['termination'],initial_angles_rad=read(run/'results/best_feasible.json')['angles10_rad'],physical_and_FEM_settings_unchanged=True))
 execute(run,'run_optimize.py');return dict(action='continuation_complete',result=read(run/'results/optimization_result.json')['termination'])
def status(run):
 out={'utc':now(),'run':str(run)}
 for n in ['status.json','heartbeat.json','ACTIVE.lock']:
  out[n]=read(run/n) if (run/n).exists() else None
 return out
def plot_reference():
 D=ROOT/'artifacts'/('reference_plots_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'));D.mkdir(parents=True,exist_ok=False)
 for n in ['code','output','baseline','results']:(D/n).mkdir()
 shutil.copy2(ROOT/'template/code/plot_final.py',D/'code/plot_final.py')
 for n in ['final_config.json','final_metrics.json','final_central_plane_map.npz','final_axis.csv','final_ROI_height_scan.csv']:shutil.copy2(ROOT/'reference/output'/n,D/'output'/n)
 shutil.copy2(ROOT/'reference/fields/baseline/fit_result.json',D/'baseline/fit_result.json');shutil.copy2(ROOT/'reference/fields/baseline/runs/state/axis.csv',D/'baseline/axis.csv');shutil.copy2(ROOT/'reference/final/final_validation.json',D/'results/final_validation.json');(D/'validation').mkdir()
 subprocess.run([sys.executable,'-B',str(D/'code/plot_final.py')],cwd=D,check=True)
 return {'action':'plot-reference','folder':str(D),'new_FEM_solves':0}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',nargs='?',default='dry-run',choices=['dry-run','smoke','saved-field-smoke','plot-reference','prepare','baseline','optimize','continue','validate','postprocess','status','stop-request']);p.add_argument('--name',default='d05_cpu');p.add_argument('--profile',default='local',choices=['local','ec2_original']);args=p.parse_args()
 if args.action=='dry-run':result=dry_run()
 elif args.action=='smoke':result=smoke()
 elif args.action=='saved-field-smoke':result=saved_field_smoke()
 elif args.action=='plot-reference':result=plot_reference()
 elif args.action=='prepare':result=prepare(args.name,args.profile)
 else:
  run=checked_run(args.name);assert (run/'prepared.json').exists(),'Prepare a unique run first'
  if args.action=='baseline':result=baseline(run)
  elif args.action=='continue':result=continue_phase(run)
  elif args.action=='status':result=status(run)
  elif args.action=='stop-request':(run/'STOP').write_text('User stop: no new FEM evaluations\n',encoding='utf8');result={'action':'stop_requested','note':'Already-running field evaluations finish; this does not certify convergence.'}
  elif args.action=='postprocess':
   for script in ['export_final.py','plot_final.py','validate_deliverables.py']:execute(run,script)
   result={'action':'postprocessing_complete','new_FEM_solves':0}
  else:
   assert (run/'baseline/fit_result.json').exists(),'Run the fresh baseline first'
   script='run_optimize.py' if args.action=='optimize' else 'final_checks_adaptive.py';execute(run,script);result={'action':args.action+'_complete'}
 if args.action in ['dry-run','smoke','saved-field-smoke']:
  out=ROOT/'validation'/f'{args.action}_{datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")}.json';write(out,result)
 print(json.dumps(result,indent=2,ensure_ascii=True))
if __name__=='__main__':main()
