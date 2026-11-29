"""Prepare the user-authorized 98-magnet / 27-angle run; never start a solve."""
from pathlib import Path
import ast,copy,datetime,hashlib,json,re,shutil
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1'
S=ROOT/'runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1'
P=ROOT/'runs/proposal_3mm6seg_raise_addlower_depth70_roi36_20261107_v1'
assert (R/'prepared.json').is_file() and not (R/'source/setup27.json').exists()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,d:p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(R/'source').mkdir(exist_ok=True)
for p in (S/'code').iterdir():
    if p.suffix in ('.py','.cpp','.so'):shutil.copy2(p,R/'code'/p.name)
shutil.copytree(S/'inputs_2d',R/'inputs_2d',dirs_exist_ok=True)
shutil.copy2(S/'linux_python.sh',R/'linux_python.sh')
source=read(S/'results/final_p5/case3d.json');proposal=read(P/'config/proposal.json')
write(R/'source/selected_previous_case3d.json',source)
write(R/'source/approved_proposal.json',proposal)
write(R/'source/previous_summary.json',read(S/'output/FINAL_SUMMARY.json'))
write(R/'source/proposal_clearance_all_angles.json',read(P/'validation/clearance_all_angles.json'))
q=np.array(source['design_variables']);initial=np.r_[q,q[18:21]]
assert len(initial)==27
mapping=[]
for k,g in enumerate(proposal['section_groups']):
    old_k=6 if g['name']=='3mm_lower' else k
    for j in range(3):
        mapping.append(dict(variable=3*k+j,section=g['name'],source_variable=3*old_k+j,
            new_abs_y_mm=([0,14.5,29] if g['side']==5 else [6,18,30])[j],source_abs_y_mm=[0,14.5,29][j],
            angle_rad=float(initial[3*k+j]),reason='same column and depth group' if g['side']==5 else 'nearest previous depth center; new lower row inherits previous middle row'))
write(R/'config/initial_angles.json',dict(q=initial.tolist(),source_run=str(S),source_selected='eval_0036',mapping=mapping,
    note='Warm start from previous independently verified feasible design; old 30-iteration result is not certified optimal. No all-left reset.'))
spec=read(S/'config/experiment.json')
for key in ['initial_J','initial_mean_mT','CPU_thread_candidates']:spec.pop(key,None)
spec.update(run_id=R.name,model='3mm6seg_raise_addlower_98magnets_27angles',variable_count=27,initial_q=initial.tolist(),bounds=[[-float(np.pi),float(np.pi)]]*27,
    inner_angle_group_indices=list(range(27)),outer_angle_group_indices=[],status='host_identity_pending',numerical_validation_pending=True,shape_gradient_validation_pending=True,
    solve_authorized=True,optimization_authorized=True,configuration_confirmation_pending=False,remote_deployment_ready=False,
    target_environment=dict(host='192.222.53.15',GPU='unverified',user='ubuntu',host_identity_verified=False),worker_threads=4,
    max_accepted_iterations=30,max_field_evaluations=200,CPU_thread_selection_pending=True,
    source_solver_run=str(S),CPU_benchmark_scope='Historical Deer CPU4 evidence only; new server environment and policy must be confirmed.',
    acceleration_scope='Existing FP64 GPU assembly/solve and inner adjoint; one worker,BLAS1. No relaxed tolerance.',
    shape_gradient_method='27 ALE shape and Br columns; outer/yoke fixed',
    human_authorization='User approved the 98-magnet proposal and requested optimization on 192.222.53.15.',
    validation_plan='27 cheap coordinate/Br column checks, one initial CAD, one mixed 2-step nonlinear Taylor and CPU/GPU tangent; final cold/p5/outer/ROI checks.')
write(R/'config/experiment.json',spec)
core=read(S/'source/bootstrap.json')['unchanged_solver_files']
for x in core:assert hashlib.sha256((R/'code'/x['name']).read_bytes()).hexdigest()==x['sha256']
write(R/'source/bootstrap.json',dict(source=str(S),unchanged_solver_files=core,historical_CPU_validation_reused=False))
write(R/'source/historical_CPU_parallel_comparison.json',read(S/'validation/CPU_parallel_comparison.json'))
for name in ['validate24.py','certify24.py','pipeline24.py']:
    text=(S/'code'/name).read_text(encoding='utf8')
    text=re.sub(r'\b24\b','27',text).replace('new24','new27').replace('all24','all27')
    text=text.replace('validate24.py','validate27.py').replace('certify24.py','certify27.py')
    if name=='pipeline24.py':
        text=text.replace("cpu=json.loads((R/'validation/CPU_parallel_comparison.json').read_text())","cpu=json.loads((R/'validation/runtime_policy.json').read_text())")
        text=text.replace("cpu['selected_threads']>1","cpu['selected_threads']>=1").replace("'validation/CPU_parallel_comparison.json'","'validation/runtime_policy.json'")
        text=text.replace("record['CPU_benchmark']","record['CPU_policy']")
    if name=='validate24.py':
        text=text.replace("R/'validation/CPU_parallel_comparison.json'","R/'validation/runtime_policy.json'")
        text=text.replace("parallel['selected_threads']==4","parallel['selected_threads']>=1")
        text=text.replace("'Inherited CPU4,one worker,BLAS1; historical benchmark is not a new-case timing claim'","'Runtime policy selected after server inventory; one worker,BLAS1; historical Deer timing is not a server benchmark'")
    if name=='certify24.py':text=text.replace('CPU_threads=4',"CPU_threads=read(ROOT/'config/experiment.json')['worker_threads']")
    (R/'code'/name.replace('24','27')).write_text(text,encoding='utf8')
(R/'code/rect_design.py').write_text('from model27 import *\n',encoding='utf8')
(R/'code/arc_motion.py').write_text('from motion27 import *\n',encoding='utf8')
shutil.copy2(S/'code/motion24.py',R/'code/motion27.py')
text=(S/'code/shape_adjoint.py').read_text().replace('24 inner ALE','27 inner ALE')
(R/'code/shape_adjoint.py').write_text(text)
(R/'ACTIVE_WORKFLOW.txt').write_text('Active model: code/model27.py. Active preflight: prepare27.py and check_kinematics27.py. Active numerical pipeline: pipeline27.py. Older inherited numbered scripts/reports are INACTIVE and must not be used for this run. GPU server host identity and environment must be validated before deployment/solve.\n')
write(R/'source/setup27.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source=str(S),proposal=str(P),initial_mapping=mapping,
    selected_server='192.222.53.15',new_FEM_solves=0,optimization_started=False,source_solver_hashes_unchanged=True))
print(json.dumps(dict(run=str(R),variables=27,magnets=98,new_FEM_solves=0)))

