"""Prepare fixed-ROI first-stage evaluation; does not load FEM or optimize."""
from pathlib import Path
import json,hashlib,shutil,datetime,csv
R=Path(__file__).resolve().parents[1]
A=Path(r'C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x20_out15_wedges_yoke12_42inner_sym21_stationary_height43_upper90_20261025_080013')
B=Path(r'C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_four_inner3_outer2_inner_original_z7p5_ROI10x2_strength300_opt30_20261022')
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name in ('config','reference','results','logs','checkpoints','tests'):(R/name).mkdir(exist_ok=True)
manifest=[]
files=['case_spec.py','engine42.py','symmetry.py','solve_initial.py','material_law.py','native_backend.py','objective.py','roi_evaluation.py','live_csv.py']
for name in files:
    src=A/'code'/name;dest=R/'code'/name;shutil.copy2(src,dest)
    assert digest(src)==digest(dest)
    manifest.append(dict(source=str(src),copy=str(dest.relative_to(R)),sha256=digest(src)))
for name in ['stable_objective.py']:
    src=B/'code'/name;dest=R/'code'/name;shutil.copy2(src,dest)
    manifest.append(dict(source=str(src),copy=str(dest.relative_to(R)),sha256=digest(src)))
for src,rel in [(A/'config/case.json','source_42_case.json'),(A/'config/optimization.json','source_42_optimization.json'),(A/'config/trial.json','source_height_objective.json'),(A/'results/optimal_pairs.csv','source_final_pairs.csv'),(A/'checkpoints/best.json','source_best.json'),(B/'config/case.json','original_homogeneity_case.json'),(B/'config/optimization.json','original_homogeneity_optimization.json')]:
    dest=R/'reference'/rel;shutil.copy2(src,dest);assert digest(src)==digest(dest)
    manifest.append(dict(source=str(src),copy=str(dest.relative_to(R)),sha256=digest(src)))
best=read(A/'results/optimizer_result.json')['best_feasible']
checkpoint=read(A/'checkpoints/best.json')
assert best['components_xz']==checkpoint['components_xz']
c=read(A/'config/case.json')
c['source_run']=str(A);c['status']='preparation_waiting_for_ROI_coordinate'
c['ROI']['center_mm']=[0.,None]
c['ROI']['role']='ACTIVE fixed homogeneity objective; coordinate not yet confirmed'
c['ROI']['quadrature']={'radial_squared_Gauss':100,'azimuth_uniform':400}
c['angles']['magnetization_angles_deg_initial']=best['angles_deg']
c['angles']['initial_deg_by_index']=best['angles_deg']
c['angles']['stage_transition_note']='Fixed bodies; 21 pair directions and 21 pair strengths vary; ROI center and magnet centers fixed'
c['strengths']['inner_initial']=best['strengths']
c['execution']={'stage1_authorized':True,'stage2_authorized':False,'optimization_authorized':False,'initial_solve_released':False,'ROI_height_confirmed':False}
c['active_trial']='minimize fixed-ellipse mean-normalized |B| relative variance; no height optimization or stationary-gradient equalities'
c['change_from_source']='Objective and ROI center only; exact magnet/steel geometry, materials and pair symmetry retained.'
dump(R/'config/case.json',c)
opt=read(A/'config/optimization.json')
opt.update(initial_parameters=best['components_xz'],initial_solution=str(A/'results/final_cold_base.sol'),created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    active_optimization_parameter_count=42,source_run=str(A),max_iterations=30,time_guard_seconds=2700,objective_scale=1e6,
    objective='variance(|B|)/mean(|B|)^2',objective_role='uniformity',optimizer_plan='SLSQP with analytic objective and 21 source disk inequalities',
    constraints='21 disks qx_j^2+qz_j^2<=9 only; no stationarity or variable-height constraints',
    ftol_scaled=1e-10,optimizer_not_started=True,ROI_coordinate_pending=True,previous_height_mm=90.)
dump(R/'config/optimization.json',opt)
dump(R/'config/coordinate_choice_pending.json',{'user_value_mm':44,'magnet_top_mm':27,'possibilities':{'above_magnet_top':{'absolute_z_mm':71,'height_above_top_mm':44},'absolute_model_z':{'absolute_z_mm':44,'height_above_top_mm':17}},'selected':None,'optimizer_release':False,'parent_is_clarifying':True})
dump(R/'config/initialization.json',{'source':str(A),'selected_record':'results/optimizer_result.json:best_feasible, exactly matches checkpoints/best.json','components_xz':best['components_xz'],'pair_angles_deg':best['pair_angles_deg'],'pair_strengths':best['pair_strengths'],'source_candidate_height_mm':90,'new_ROI_height_mm':None,'FEM_state_may_be_reused_only_with_same_mesh_and_order':True,'source_cold_solution':str(A/'results/final_cold_base.sol'),'new_initial_field_not_evaluated':True})
dump(R/'config/source_manifest.json',manifest)
dump(R/'status.json',{'stage':'prepared_pending_coordinate','numerical_solve_started':False,'optimizer_started':False,'blocker':'Parent awaiting user clarification: absolute z44 or top+44=z71','denied':False})
print(json.dumps({'output':str(R),'files_copied_and_hashed':len(manifest),'parameters':42,'ROI_center_pending':True,'initial_strength_range':[min(best['pair_strengths']),max(best['pair_strengths'])]},indent=2))

