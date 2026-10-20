"""Same-mesh nonlinear tolerance check for all Ma2015 sensitivity shapes."""
from pathlib import Path
from datetime import datetime,timezone
import json,time
import validate_d50_h18 as v
ROOT=v.ROOT
def main():
    start=time.perf_counter();s=v.load(ROOT/'study/final_summary.json');assert s['validation_passed']
    if s.get('all_material_nonlinear_tolerance_checked'):print('already completed');return
    v.write_json(ROOT/'study/main_summary_before_sensitivity_tolerance.json',s)
    rows=[];jobs=[]
    for label in ['flat_initial','previous_D45','optimized']:
        base=v.load(ROOT/'results'/f'{label}_sensitivity_medium/result.json')
        j=v.physical(label,'ma2015','sensitivity',h=base['h_factor'],order=base['order'],tol=1e-13,L=base['L_m'],name='sensitivity_tight',fixed_tag=f'{label}_sensitivity_medium')
        delta=j['result']['metrics']['192']['rms_ppm']-base['metrics']['192']['rms_ppm'];fd=v.differences(v.arrays(f'{label}_sensitivity_medium'),v.arrays(j['tag']))
        row={'case':label,'material':'ma2015','kind':'nonlinear_tolerance_same_physical_mesh','RMS_change_ppm':delta,'weighted_field_difference_RMS':fd,'base_tol':base['tol'],'tight_tol':1e-13,'passed':abs(delta)<.001 and fd['residual_ppm']<.002}
        rows.append(row);jobs.append(j);v.write_json(ROOT/'verification/sensitivity_nonlinear_tolerance.json',{'checks':rows,'wall_s':time.perf_counter()-start});print('TOLERANCE',label,delta,fd['residual_ppm'],row['passed'],flush=True)
        if not row['passed']:raise RuntimeError('Material tolerance check failed; diagnose without relaxing gate')
    s['checks'].extend(rows);s['independent_jobs'].extend(jobs);s['all_material_nonlinear_tolerance_checked']=True
    elapsed=time.perf_counter()-start;s['timing_s']['additional_material_tolerance_validation']=elapsed;s['timing_s']['validation_current_run']+=elapsed
    s['timing_s']['elapsed_from_execution_start_to_validation_complete']=(datetime.now(timezone.utc)-datetime.fromisoformat(v.load(ROOT/'study/execution_start.json')['utc'])).total_seconds()
    s['validation_passed']=all(r['passed'] for r in s['checks']) and s['final_gradient_validation']['passed'];v.write_json(ROOT/'study/final_summary.json',s);print('ALL MATERIAL TOLERANCES PASSED',elapsed,flush=True)
if __name__=='__main__':main()
