"""Only after independent validation demonstrates a mean-floor discrepancy."""
import json,math,shutil,os,numpy as np
from pathlib import Path
from run_resume import ROOT,atomic_json,start_worker,finish,valid,utc
assert all((r:=json.loads(p.read_text()))['status']!='running' or r.get('child_pid')==os.getpid() for p in (ROOT/'.progress').glob('*/status.json'))
s=json.loads((ROOT/'results/selected_candidate.json').read_text());vs=json.loads((ROOT/'results/independent_validation.json').read_text())
minimum=min(r['mean_B_T'] for r in vs.values());assert minimum<.06,'No restoration needed'
base=vs['cold']['mean_B_T'];target=.06+(base-minimum)+.000020
derivative=s['mean_gradient'][-1];assert derivative<0
delta=(target-base)/derivative;assert -math.radians(.25)<delta<0,'Required correction is not small'
x=np.array(s['x_rad']);x[-1]+=delta;assert valid(x)
assert not (ROOT/'results/raw_optimizer_selected.json').exists()
atomic_json(ROOT/'results/raw_optimizer_selected.json',s)
atomic_json(ROOT/'results/raw_independent_validation.json',vs)
(ROOT/'final_checks').rename(ROOT/'final_checks_raw_optimizer')
jobs=[start_worker(ROOT/'final_checks'/label,x,'restored_validation_'+label,False,24,h,L) for label,h,L in [('cold',.65,960),('fine',.5,960),('outer',.65,1920)]]
atomic_json(ROOT/'active_batch.json',dict(label='restored_independent_validation',started_utc=utc(),status='running',workers=[str(d) for p,d,t in jobs]))
rows=finish(jobs);newvs=dict(zip(['cold','fine','outer'],rows));atomic_json(ROOT/'results/restoration_checks.json',newvs)
assert all(r['mean_feasible'] for r in rows),'Restoration verification failed; keep raw and trial records, do not claim success'
new=dict(s,x_rad=x.tolist(),pair_angles_rad=x[:9].tolist(),outer_angle_deg=math.degrees(x[-1]),J=rows[0]['weighted_objective'],record=rows[0],gradient=None,mean_gradient=None,central_folder=str(ROOT/'final_checks/cold'),fd=None)
new['feasibility_restoration']={'utc':utc(),'reason':'Expanded boundary / discretization verification found mean below60mT; physical floor unchanged','outer_delta_deg':math.degrees(delta),'inner_angles_changed':False,'raw_outer_deg':s['outer_angle_deg'],'raw_minimum_validation_mean_mT':minimum*1000,'predicted_base_target_mean_mT':target*1000,'verified_means_mT':[r['mean_B_T']*1000 for r in rows],'note':'No optimizer rerun. Saved raw endpoint and independent validation remain separate. Derivatives at corrected point not computed.'}
assert new['J']<=json.loads((ROOT/'results/initial_candidate.json').read_text())['J']
atomic_json(ROOT/'results/selected_candidate.json',new);atomic_json(ROOT/'results/independent_validation.json',newvs);atomic_json(ROOT/'results/feasibility_restoration.json',new['feasibility_restoration'])
atomic_json(ROOT/'active_batch.json',dict(label='restored_independent_validation',finished_utc=utc(),status='completed',workers=[]))
print(json.dumps(new['feasibility_restoration']),flush=True)
