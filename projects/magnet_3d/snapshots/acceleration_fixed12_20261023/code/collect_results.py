"""Read-only numerical collection, source hashes and local report tables."""
import json,csv,hashlib,math
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_text())
def table(path,rows):
    with (ROOT/path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
p1=read('results/production_1/result.json');p8=read('results/production_8/result.json')
s=read('results/cold_split_strict_8/result.json');a=read('results/cold_split_reuse2_inexact_8/result.json')
old=read('inputs/depth60_boundary480_p4/result.json')
rows=[]
getters={
    'Original compiled residual median':lambda p:p['residual']['original']['median_s'],
    'Split compiled residual median':lambda p:p['residual']['split']['median_s'],
    'Original compiled tangent, matrix only, repeat':lambda p:p['assembly']['original']['reuse_structure_s'],
    'Split compiled tangent, matrix only, repeat':lambda p:p['assembly']['split']['reuse_structure_s'],
    'Split tangent + BDDC, repeat':lambda p:p['assembly']['BDDC_combined']['repeat_s'],
    'BDDC increment estimate (difference)':lambda p:p['assembly']['BDDC_combined']['increment_over_matrix_only_repeat_s'],
    'State adjoint strict CG':lambda p:p['adjoint'][0]['seconds']}
for name,f in getters.items():rows.append({'operation':name,'threads1_s':f(p1),'threads8_s':f(p8),'CPU_speedup_1_to_8':f(p1)/f(p8)})
table('results/thread_and_kernel_comparison.csv',rows)
def kernel_parts(r,old=False):
    t=r['timing_s']
    if old:return [t['nonlinear_residual'],t['tangent_assembly_and_BDDC_setup'],t['linear_solve']]
    return [sum(t.get(k,0) for k in ['cold_initial_residual','nonlinear_residual','nonlinear_line_search_residual']),
            t['tangent_and_BDDC_refresh']+t.get('tangent_only_reuse_BDDC',0),t['linear_CG']]
forward=[]
for name,r,isold in [('Original saved cold',old,True),('Split strict cold',s,False),('Split reuse2 + inexact cold',a,False)]:
    parts=kernel_parts(r,isold)
    mem=r['memory']
    forward.append({'case':name,'threads':8,'DOF':r['DOF'],'Newton_updates':r['Newton_updates'],
        'CG_iterations':r['Krylov_iterations'] if isold else r['CG_iterations_total'],'BDDC_refreshes':r['Newton_updates'] if isold else r['BDDC_refreshes'],
        'residual_s':parts[0],'tangent_and_preconditioner_s':parts[1],'linear_CG_s':parts[2],'common_compute_sum_s':sum(parts),
        'Python_total_scope_differs_s':r['total_Python_entry_wall_s'] if isold else r['Python_entry_total_s'],
        'relative_nonlinear_residual':r['nonlinear_residual'] if isold else r['original_form_relative_residual'],
        'peak_RSS_GiB':mem['peak_working_set_bytes' if isold else 'peak_RSS_bytes']/1024**3,
        'peak_private_GiB':mem['peak_private_commit_bytes' if isold else 'peak_private_bytes']/1024**3,
        'mean_other_busy_cores':r['mean_other_busy_logical_cores_estimate' if isold else 'mean_other_busy_logical_cores']})
table('results/cold_forward_comparison.csv',forward)
exact_difference=[]
for r in [s,a]:
    for field,value in r['difference_vs_original_saved_cold'].items():exact_difference.append({'case':r['arguments']['tag'],'quantity':field,'value':value})
table('results/cold_accuracy.csv',exact_difference)
lambda1=np.load(ROOT/'results/production_1/state_adjoint_strict.npy');lambda8=np.load(ROOT/'results/production_8/state_adjoint_strict.npy')
rhschecks=p8['ROI']['state_direction_checks'];slopes=[]
for r0,r1 in zip(rhschecks[:-1],rhschecks[1:]):slopes.append(math.log(r0['Taylor_remainder']/r1['Taylor_remainder'])/math.log(r0['epsilon']/r1['epsilon']))
preserved=[]
for r in read('provenance.json')['sources']:
    src=Path(r['source']);dest=ROOT/r['copy'];h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    preserved.append({'source':str(src),'copy':r['copy'],'source_unchanged':h(src)==r['sha256'],'copy_matches':h(dest)==r['sha256'],'sha256':r['sha256']})
assert all(r['source_unchanged'] and r['copy_matches'] for r in preserved)
summary={'utc':datetime.now(timezone.utc).isoformat(),'threads':rows,'forward':forward,
         'relative_state_adjoint_difference_1_vs_8':float(np.linalg.norm(lambda1-lambda8)/np.linalg.norm(lambda1)),
         'state_objective_Taylor_orders':slopes,'best_new_common_compute_speedup_vs_saved':forward[0]['common_compute_sum_s']/forward[2]['common_compute_sum_s'],
         'strict_split_common_compute_speedup_vs_saved':forward[0]['common_compute_sum_s']/forward[1]['common_compute_sum_s'],
         'combined_trial_speedup_vs_strict_new_solver_loop':s['solver_loop_wall_s']/a['solver_loop_wall_s'],
         'ROI_cache_construction_s':p8['timing_s']['ROI_element_search']+p8['timing_s']['ROI_sparse_matrix_build'],
         'ROI_field_speedup':p8['ROI']['timing']['native_relocate']['median_s']/p8['ROI']['timing']['sparse_field']['median_s'],
         'GPU_linear_only_infinite_speed_upper_bound_after_CPU_improvements':forward[2]['common_compute_sum_s']/(forward[2]['residual_s']+forward[2]['tangent_and_preconditioner_s']),
         'upper_bound_note':'Amdahl arithmetic, not GPU prediction. Assumes the entire linear_CG category, including CPU BDDC applications, becomes free, with no transfers; already optimistic.',
         'cold_best':a,'compile_followup':read('results/production_compile_followup_8/result.json'),'preservation':preserved,
         'all_numerical_trials_finished':True,'optimization_iterations':0,'GPU_measured':False}
(ROOT/'results/summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k not in ['cold_best','preservation','compile_followup','threads']},indent=2))
