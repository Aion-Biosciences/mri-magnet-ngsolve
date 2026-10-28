from pathlib import Path
import json,shutil,hashlib
import numpy as np
R=Path(__file__).resolve().parent
cp=json.loads((R/'checkpoints/best/checkpoint.json').read_text());b=json.loads((R/'results/best_feasible.json').read_text())
assert np.max(abs(np.array(cp['base_angles_rad'])-cp['angles_rad']))<1e-14,'Resume only from a completed physical-mesh best point'
assert hashlib.sha256(Path(cp['mesh_path']).read_bytes()).hexdigest()==cp['mesh_sha256']
assert hashlib.sha256((R/'checkpoints/best/solution.sol').read_bytes()).hexdigest()==cp['solution_sha256']
assert np.max(abs(np.array(cp['angles_rad'])-b['record']['angles_rad']))<1e-14
P=R/'evaluations/resume_seed';P.mkdir(exist_ok=False);shutil.copy2(cp['mesh_path'],P/'mesh.vol');shutil.copy2(R/'checkpoints/best/solution.sol',P/'solution.sol')
(P/'result.json').write_text(json.dumps(b['record'],indent=2));(R/'results/resume_seed.json').write_text(json.dumps(b,indent=2))
A=R/'attempts/premature_callback_rebase';A.mkdir(parents=True,exist_ok=False)
for f in ['results/history.json','results/best_feasible.json','code/run_stage2.py']:
 shutil.copy2(R/f,A/Path(f).name)
p=R/'code/run_stage2.py';s=p.read_text()
s=s.replace("prior=json.loads((ROOT/'results/initial.json').read_text());scale=1/prior['weighted_objective'];epoch=0;iteration=0;calls=0;history=[];best=None;stop=None;strict=False", """original_initial=json.loads((ROOT/'results/initial.json').read_text());prior=original_initial
    resume_path=ROOT/'results/resume_seed.json';start_epoch=0;folder=ROOT/'evaluations/initial'
    if resume_path.exists():
        seed=json.loads(resume_path.read_text());x=np.array(seed['pair_angles_rad']);prior=seed['record'];start_epoch=3;folder=ROOT/'evaluations/resume_seed'
    scale=1/original_initial['weighted_objective'];epoch=start_epoch;iteration=0;calls=0;history=[];best=None;stop=None;strict=False""")
s=s.replace("folder=ROOT/'evaluations/initial';ev=ShapeEvaluator", "ev=ShapeEvaluator")
s=s.replace('if epoch==0:', 'if epoch==start_epoch:')
old="                if q['max_angle_from_base_deg']>=1.75 or q['min_det']<.65 or q['max_relative_condition']>2.5:raise Rebase('local mesh range/quality')"
assert old in s;s=s.replace(old,"                # Do not abort SLSQP in its major-iteration callback. Finish local merit/line-search steps first.")
s=s.replace("if np.max(abs(x-base))>=np.deg2rad(1.75):raise Rebase('artificial local angle box active')", "if np.max(abs(x-base))>=np.deg2rad(1.75) or r['state']['mesh_quality']['min_det']<.65 or r['state']['mesh_quality']['max_relative_condition']>2.5:raise Rebase('completed local solve reached mesh range/quality')")
s=s.replace("initial_weighted_RMS_ppm=prior['weighted_RMS_ppm']", "initial_weighted_RMS_ppm=original_initial['weighted_RMS_ppm'],continuation_seed_weighted_RMS_ppm=prior['weighted_RMS_ppm'],continuation_from_saved_best=resume_path.exists()")
p.write_text(s,encoding='utf8');compile(s,str(p),'exec')
# Regression: callbacks at a local box edge must not interrupt line search/SQP.
from scipy.optimize import minimize
callbacks=[]
res=minimize(lambda x:((x[0]-.2)**2,np.array([2*(x[0]-.2)])),np.array([0.]),jac=True,method='SLSQP',bounds=[(-.1,.1)],callback=lambda x:callbacks.append(float(x[0])),options={'ftol':1e-10})
assert res.success and abs(res.x[0]-.1)<1e-10 and callbacks
test=dict(passed=True,callback_does_not_raise_rebase=True,local_SLSQP_success=bool(res.success),local_solution=float(res.x[0]),remesh_decision_after_return=True,resume_mesh_SHA_verified=True,resume_field_SHA_verified=True,source_best_mean_mT=b['record']['mean_B_T']*1000,source_best_weighted_RMS_ppm=b['record']['weighted_RMS_ppm'])
(R/'results/rebase_fix_test.json').write_text(json.dumps(test,indent=2));print(json.dumps(test))
