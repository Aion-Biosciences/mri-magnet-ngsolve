"""At most two explicit source-bound projection checks, no optimizer iterations."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import json,time
from pathlib import Path
import numpy as np
from homogeneity_engine import HomogeneityEngine,ROOT
from fixed_roi_contract import source_disk_values_and_jacobian
from engine42 import emit

def main():
    result=json.loads((ROOT/'results/optimizer_result.json').read_text())
    best=result['best_feasible'];qbest=np.asarray(result['best_parameters'])
    records=[json.loads(line) for line in (ROOT/'results/evaluations.jsonl').read_text().splitlines()]
    candidates=[r for r in records if r.get('phase')=='optimizer' and np.all(np.isfinite(r.get('parameters',[])))]
    selected=dict(parameters=qbest.tolist(),record=best,selection='optimizer best feasible state',
        raw_optimizer_result_preserved=True,projection_test_performed=False)
    engine=None;checks=[];seen=[]
    # Last evaluated point and smallest unprojected objective need not coincide.
    # A low unprojected objective can owe part of its improvement to bound error.
    for trial in [candidates[-1],min(candidates,key=lambda r:r['relative_variance'])]:
        q=np.asarray(trial['parameters']);s=np.hypot(q[:21],q[21:])
        scale=np.minimum(1.,np.nextafter(3.,0.)/np.maximum(s,np.finfo(float).tiny))
        corrected=q*np.r_[scale,scale]
        projection=float(np.max(np.abs(corrected-q)))
        if any(np.linalg.norm(corrected-old)<1e-10 for old in seen):continue
        seen.append(corrected)
        if trial['relative_variance']>=best['relative_variance'] or projection==0:continue
        if engine is None:
            engine=HomogeneityEngine(initial_solution=str(ROOT/'results/final_best_warm.sol'))
            engine.phase='explicit_final_bound_projection_check'
        J,_,rec=engine.evaluate_uniformity(corrected,gradient=False)
        check=dict(unprojected_record=trial,projected_record=rec,maximum_source_component_change=projection,
            maximum_original_strength=float(s.max()),projection_rule='Radially clamp only strengths above3 to nextafter(3,0); angles unchanged',
            optimization_restarted=False,additional_optimizer_iterations=0)
        checks.append(check)
        if rec['strength_constraints_passed'] and J<selected['record']['relative_variance']:
            selected.update(parameters=corrected.tolist(),record=rec,selection='explicitly projected and re-evaluated best trial',
                projection_test_performed=True,maximum_source_component_change=projection)
            engine.g.Save(str(ROOT/'results/final_selected_warm.sol'))
    selected['projection_test_performed']=bool(checks);selected['projection_state_evaluations']=len(checks)
    (ROOT/'results/bound_projection_check.json').write_text(json.dumps(checks,indent=2)+'\n')
    selected['final_strength_disk_margin']=float(np.min(source_disk_values_and_jacobian(np.asarray(selected['parameters']))[0]))
    (ROOT/'results/selected_candidate.json').write_text(json.dumps(selected,indent=2)+'\n')
    emit('final_feasible_candidate_selected',selection=selected['selection'],RMS_ppm=selected['record']['RMS_ppm'],
        mean_mT=selected['record']['mean_B_T']*1000,margin=selected['final_strength_disk_margin'],projection_test=selected['projection_test_performed'])

if __name__=='__main__':main()
