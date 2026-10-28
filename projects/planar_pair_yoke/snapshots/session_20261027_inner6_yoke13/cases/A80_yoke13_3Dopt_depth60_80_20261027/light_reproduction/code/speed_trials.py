"""Bounded controlled same-mesh/cold-state tests after all optimization jobs finish."""
from pathlib import Path
import os,sys,shutil,json,subprocess,hashlib,time,datetime
import numpy as np
import psutil
from roi_objective import analyze
R=Path(__file__).resolve().parents[1]
assert json.loads((R/'results/final_checks_status.json').read_text())['stage']=='complete'
for depth in [60,80]:assert json.loads((R/f'depth{depth}/results/job_optimize.json').read_text())['exit_code']==0
for p in psutil.process_iter(['pid','cmdline']):
 try:
  a=p.info['cmdline'] or []
  assert not any(s.endswith('/evaluate_candidate.py') or s.endswith('/forward3d.py') for s in a),('Numerical job still active',p.pid)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
V=R/'speed_trials';V.mkdir(exist_ok=False)
for n in ['config','code','logs','runs','tmp','cache','output','original_code']:(V/n).mkdir()
shutil.copytree(R/'inputs_2d',V/'inputs_2d');shutil.copy2(R/'guard3d.py',V/'guard3d.py')
P=R/'depth80/final_checks';shutil.copy2(P/'config/case3d.json',V/'config/case3d.json')
ref=V/'runs/reference';ref.mkdir()
for n in ['mesh.vol','geometry.json']:shutil.copy2(P/'runs/p4'/n,ref/n)
for n in ['forward3d.py','geometry3d.py','material_inverse.py']:shutil.copy2(R/'code'/n,V/'code'/n)
fp=V/'code/forward3d.py';shutil.copy2(fp,V/'original_code/forward3d.py');s=fp.read_text();assert 'refresh=it%2==0 or need_refresh' in s
s=s.replace('refresh=it%2==0 or need_refresh','refresh=it%args.bddc_period==0 or need_refresh')
s=s.replace("p.add_argument('--threads',type=int,default=8);args=p.parse_args()","p.add_argument('--bddc-period',type=int,default=2);p.add_argument('--threads',type=int,default=8);args=p.parse_args()")
assert 'args.bddc_period' in s and "add_argument('--bddc-period'" in s;fp.write_text(s)
meta={'source_depth_mm':80,'same_mesh_sha256':hashlib.sha256((ref/'mesh.vol').read_bytes()).hexdigest(),'original_code_sha256':hashlib.sha256((V/'original_code/forward3d.py').read_bytes()).hexdigest(),'variant_code_sha256':hashlib.sha256(fp.read_bytes()).hexdigest(),'physics_and_accuracy':'unchangedp4; same mesh and config, coldzero scalarpotential, residual<1e-12; fresh tangent at everyNewton; actual CGresidual check; onlythreads orBDDC refreshfrequency varies','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
rows=[]
def run(name,threads,period):
 env=dict(os.environ);env.update(TMPDIR=str(V/'tmp'),XDG_CACHE_HOME=str(V/'cache'))
 with (V/f'logs/{name}_supervisor.log').open('x') as f:p=subprocess.Popen([sys.executable,'-u','-B',str(V/'guard3d.py'),name,'1800','--tag',name,'--order','4','--scale','1.3','--extent','480','--mesh-from','reference','--threads',str(threads),'--bddc-period',str(period)],cwd=V,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
 p.wait(timeout=1830);assert p.returncode==0,f'Speed trial failed {name}; preserve logs, no adoption'
 a=np.load(V/f'runs/{name}/ROI35.npz');r=json.loads((V/f'runs/{name}/result.json').read_text());fit=analyze(a['B_T'],a['weights'],a['points_mm'])
 row={'name':name,'threads':threads,'BDDC_period':period,'total_s':r['Python_entry_total_s'],'solver_loop_s':r['solver_loop_wall_s'],'timing_s':r['timing_s'],'Newton_updates':r['Newton_updates'],'CG_iterations':r['CG_iterations_total'],'BDDC_refreshes':r['BDDC_refreshes'],'nonlinear_residual':r['nonlinear_relative_residual'],'weighted_RMS_ppm':fit['weighted_RMS_ppm'],'mean_mT':fit['mean_mT']}
 if rows:
  b=np.load(V/'runs/cold8_period2/ROI35.npz')['B_T'];row['max_ROI_vector_difference_T']=float(abs(a['B_T']-b).max());row['weighted_RMS_difference_ppm']=fit['weighted_RMS_ppm']-rows[0]['weighted_RMS_ppm'];row['agreement_passed']=bool(row['max_ROI_vector_difference_T']<1e-10 and abs(row['weighted_RMS_difference_ppm'])<.001 and row['nonlinear_residual']<1e-12)
 else:row['agreement_passed']=True
 rows.append(row);(V/'output/progress.json').write_text(json.dumps({'metadata':meta,'rows':rows},indent=2));print(json.dumps(row),flush=True)
run('cold8_period2',8,2);run('cold16_period2',16,2)
fast=min([r for r in rows if r['agreement_passed']],key=lambda r:r['total_s']);run('coldfast_period3',fast['threads'],3)
valid=[r for r in rows if r['agreement_passed']];winner=min(valid,key=lambda r:r['total_s'])
out={'metadata':meta,'rows':rows,'best_verified':winner['name'],'measured_single_evaluation_speedup':rows[0]['total_s']/winner['total_s'],'scope':'Three sequential independent coldp4 solves on identical mesh and physicalstate, all other optimization/validationjobs complete. This is singleevaluation speed, not measured end-to-endoptimization speedup. No physical or accuracychange.','recommendation':'Use only verifiedsettings; choose P*T within96logicalCPU with BLAS1. Parallel batch throughput still requires separate measurement if changing P/T.'}
(V/'output/speed_comparison.json').write_text(json.dumps(out,indent=2));print(json.dumps(out),flush=True)
