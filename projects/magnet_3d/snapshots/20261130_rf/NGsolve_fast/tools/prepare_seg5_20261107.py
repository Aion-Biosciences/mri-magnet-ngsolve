"""New isolated five-segment run; no solver execution and no old-run writes."""
from pathlib import Path
import ast,datetime,hashlib,json,shutil
import numpy as np
P=Path(__file__).resolve().parents[1]
B=P/'runs/opt_rect5seg3_arc_outward45_depth70_roi36_cpupar_20261106_v1'
R=P/'runs/opt_rect5seg5_arc_outward45_depth70_roi36_cpupar_20261107_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,d:p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
assert (R/'prepared.json').is_file() and not (R/'source/provenance.json').exists()
for folder in ['code','inputs_2d']:shutil.copytree(B/folder,R/folder,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy2(B/'linux_python.sh',R/'linux_python.sh');(R/'source').mkdir(exist_ok=True)
for a,b in [('best_feasible.json','previous_best.json'),('output/FINAL_SUMMARY.json','previous_summary.json'),('validation/initial_field.json','previous_initial_field.json'),('validation/CPU_parallel_comparison.json','CPU_parallel_comparison.json')]:shutil.copy2(B/a,R/'source'/b)
cpu=read(B/'validation/CPU_parallel_comparison.json');cpu.update(reused_from_run=B.name,reuse_note='Previously measured1/2/4 fixed three-segment case; no new five-segment speedup measurement claimed. Four-thread policy inherited.')
write(R/'validation/CPU_parallel_comparison.json',cpu)
old=read(B/'best_feasible.json');q=[];mapping=[]
for r in range(3):
 for k in range(2):
  for depth,old_depth in [('middle',0),('adjacent',1),('ends',1)]:
   old_idx=4*r+2*k+old_depth;mapping.append(dict(new_index=len(q),new_group=f'r{r}_x{k}_{depth}',old_index=old_idx));q.append(old['q'][old_idx])
q.append(old['q'][12]);mapping.append(dict(new_index=18,new_group='outer_shared',old_index=12))
write(R/'config/initial_angles.json',dict(q=q,units='rad',source_run=B.name,source_evaluation=old['label'],mapping=mapping,
 note='Nearest old segment-center mapping: middle<-middle, adjacent and ends<-old ends. New adjacent segments cross old segment/gap boundaries; geometry/field is not an exact transplant.'))
s=read(B/'config/experiment.json')
for key in ['initial_J','initial_mean_mT']:s.pop(key,None)
s.update(run_id=R.name,model='rect5seg5_arc_outward45_depth70_ROI36',status='preparation',provenance_source_run=str(B),source_solver_run=str(B),variable_count=19,
 initial_q=q,bounds=[[-np.pi,np.pi]]*18+[[0.,float(np.deg2rad(13.))]],inner_angle_group_indices=list(range(18)),outer_angle_group_indices=[18],
 numerical_validation_pending=True,shape_gradient_validation_pending=True,worker_threads=4,max_accepted_iterations=30,
 human_authorization='User approved12mm x5 inner segments with2.5mm x4 gaps,70mm total,and new optimization. Other latest ROI36 conditions maintained.',
 initial_value_note='Previous verified selected3segment angles mapped by nearest segment centers; geometry changes and new initial field must be reevaluated.',
 acceleration_scope='Inherited validated NGSolve4,one worker,BLAS1; no new acceleration changes.')
write(R/'config/experiment.json',s)
def edit(name,a,b):
 p=R/'code'/name;t=p.read_text(encoding='utf8');assert a in t,(name,a);p.write_text(t.replace(a,b),encoding='utf8')
repls=[('38 rectangular magnets,13 angles','62 rectangular magnets,19 angles'),('INITIAL=np.zeros(13)',"INITIAL=np.array(json.loads((ROOT/'config/initial_angles.json').read_text())['q'],float)"),
 ('[[-np.pi,np.pi]]*12','[[-np.pi,np.pi]]*18'),('INTERVALS=[[-35.,-37/3],[-34/3,34/3],[37/3,35.]]','INTERVALS=[[-35.,-23.],[-20.5,-8.5],[-6.,6.],[8.5,20.5],[23.,35.]]'),
 ("('middle','ends')","('middle','adjacent','ends')"),('(13,)','(19,)'),('13 finite angles','19 finite angles'),('q[12]','q[18]'),
 ('j=4*row+2*col+(0 if seg==1 else 1)','j=6*row+3*col+abs(seg-2)'),('outer_variable=12','outer_variable=18'),("['rad']*13","['rad']*19"),
 ('q[:12]','q[:18]'),('range(12)','range(18)'),('outer_variable_indices=[12]','outer_variable_indices=[18]'),('physical_magnet_count=38,active_magnet_count=38','physical_magnet_count=62,active_magnet_count=62'),
 ('inner_segment_length_mm=68/3','inner_segment_length_mm=12.'),('inner_depth_gaps_mm=[1.,1.]','inner_depth_gaps_mm=[2.5]*4'),
 ("initial_direction='All36 inner Br=-x, shapes0deg; outer left+z right-z, alpha0deg'","initial_direction='Previous selected3segment angles mapped to19 groups; see config/initial_angles.json'"),('elif j==12','elif j==18')]
for a,b in repls:edit('rect_design.py',a,b)
for a,b in [('j<12','j<18'),('j==12','j==18'),("['design_variables'][12]","['design_variables'][18]")]:edit('arc_motion.py',a,b)
for a,b in [('range(13)','range(19)'),('[None]*13','[None]*19'),('13 total ALE derivatives: inner12','19 total ALE derivatives: inner18')]:edit('shape_adjoint.py',a,b)
edit('shape_adjoint.py','Two GPU adjoints for all11 angles','Two GPU adjoints for all19 angles')
for a,b in [('all13','all19'),('np.linspace(-1.2,1.2,12)','np.linspace(-1.2,1.2,18)'),('range(13)','range(19)'),('j==12 or j%2==0','j==18 or j%3==0'),('13 shared shape','19 shared shape')]:edit('check_shared_kinematics.py',a,b)
# Existing core residual, GPU assembly and solve modules are unchanged.
write(R/'source/provenance.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),base_run=str(B),
 physical_changes='Inner segments3->5, length68/3->12mm, gaps1->2.5mm; totaldepth70mm. Inner variables12->18,total13->19; all other geometry/material/objective/constraints/accuracy unchanged.',
 previous_inner_volume_mm3=20400,new_inner_volume_mm3=18000,relative_inner_volume_change=18000/20400-1,
 initial_mapping=mapping,source_code_SHA256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (B/'code').glob('*') if p.is_file()},
 active_pipeline='code/continue_after_validation.py',Git_or_cloud=False))
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print(json.dumps(dict(run=str(R),variables=19,inner_magnets=60,outer_magnets=2,initial_source=old['label'],inner_volume_reduction_percent=100*(1-18000/20400))))
