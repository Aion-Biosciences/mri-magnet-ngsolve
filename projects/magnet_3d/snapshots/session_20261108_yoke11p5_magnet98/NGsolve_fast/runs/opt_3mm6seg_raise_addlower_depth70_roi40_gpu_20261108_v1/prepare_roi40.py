"""Prepare new ROI only; no connection, FEM solve, optimization or installation."""
from pathlib import Path
import os,ast,copy,datetime,hashlib,json,shutil,sys
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
R=Path(__file__).resolve().parent;P=R.parents[1]
S=P/'runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert not (R/'source/roi40_preparation.json').exists()
done=read(S/'completion.json');assert done['completed'] and done['numerical_verification_passed']
b=read(S/'best_feasible.json');old=read(S/'results'/b['label']/'case3d.json')
assert old['physical_magnet_count']==98 and len(b['q'])==27
for d in ('code','source','config','validation','logs','output','results','transfer'): (R/d).mkdir(exist_ok=True)
workflow={'pipeline27.py','validate27.py','certify27.py','export_final_fields.py','validate_final.py'}
copied=[]
for ent in read(S/'transfer/bundle_manifest.json')['files']:
    name=ent['path'];src=S/name
    if '__pycache__' in Path(name).parts:continue
    if not name.startswith(('code/','inputs_2d/')):continue
    dest=R/name
    if src.name in workflow:dest=R/'source/workflow_templates'/src.name
    dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest)
    copied.append({'source':str(src),'destination':str(dest.relative_to(R)),'SHA256':sha(src)})
for n in ('plot27.py','report27.py','finalize27.py','geometry_renderer.py'):
    dest=R/'source/workflow_templates'/n;shutil.copy2(S/'code'/n,dest)
for n in ('approved_proposal.json','bootstrap.json','historical_CPU_parallel_comparison.json','proposal_clearance_all_angles.json'):
    shutil.copy2(S/'source'/n,R/'source'/n)
write(R/'source/selected_previous_case3d.json',old)
write(R/'source/previous_summary.json',read(S/'output/FINAL_SUMMARY.json'))
write(R/'config/initial_angles.json',{'q':b['q'],'source_run':S.name,'source_label':b['label'],
    'source_SHA256':sha(S/'best_feasible.json'),'mapping':'All27 angles preserved without remapping; outer16deg fixed. Only ROI center z36->40.'})
model=R/'code/model27.py';text=model.read_text(encoding='utf8')
assert 'z=36. if roi_z is None' in text
text=text.replace('z=36. if roi_z is None','z=40. if roi_z is None')
text=text.replace('Previous independently checked eval_0036, mapped to nearest depth centers; new lower3 inherits previous middle3.',
    'Previous independently checked98-magnet ROI36 eval_0033; all27 angles retained. ROI center moved to40mm.')
model.write_text(text,encoding='utf8')
sys.path.insert(0,str(R/'code'))
import model27
import numpy as np
new=model27.build()
def match(a,b):
    if isinstance(a,dict):return a.keys()==b.keys() and all(match(a[k],b[k]) for k in a)
    if isinstance(a,list):return len(a)==len(b) and all(match(x,y) for x,y in zip(a,b))
    if isinstance(a,(int,float)) and not isinstance(a,bool):return abs(float(a)-float(b))<=1e-12
    return a==b
for k in ('layout','magnets','objective','constraints','mur','depth_mm','material_assumptions','design_variables'):
    assert match(new[k],old[k]),k
assert new['ROI']['center_xyz_mm']==[0.,0.,40.]
assert new['ROI']['full_dimensions_xyz_mm']==[15.,15.,3.]
write(R/'config/case3d.json',new)
prior=read(S/'validation/initial_field.json')
inherit={'source_run':S.name,'source_selected':b['label'],'layout_and_materials_identical':True,
    'precision_and_physical_constraints_unchanged':True,'current_ROI_changed_only':True,
    'shared_Taylor':prior['shared_Taylor'],'source_files':{},
    'notes':'Prior checks remain prior evidence; not labelled as newly run at ROI40.'}
for name in ('validation/initial_field.json','validation/shared_kinematics.json','validation/final_cold.json','validation/final_p5.json','validation/final_outer.json','validation/final_ROI_quadrature.json','validation/final_mesh_quality.json'):
    p=S/name;inherit['source_files'][name]={'SHA256':sha(p),'record':read(p) if 'initial_field' not in name and 'shared_kinematics' not in name else {'passed':read(p)['passed']}}
write(R/'source/validation_inheritance.json',inherit)
spec=read(S/'config/experiment.json')
for k in ('initial_J','initial_mean_mT'):spec.pop(k,None)
spec.update(run_id=R.name,target_environment={'host':'192.222.52.131','user':'ubuntu','GPU':'pending inventory','host_identity_verified':False},
    ROI_center_z_mm=40.,initial_q=b['q'],status='waiting_for_host_identity_confirmation',
    configuration_confirmation_pending=True,remote_deployment_ready=False,CPU_thread_selection_pending=True,
    numerical_validation_pending=True,shape_gradient_validation_pending=False,
    source_solver_run=str(S),initial_source_label=b['label'],
    human_authorization='User requestedROI40 optimization on192.222.52.131 and omission of routine repeated validations.',
    validation_plan='Reuse identical geometry, kinematics, prior nonlinear Taylor and outer-domain checks. Fresh GPU initial field and required initial adjoint, one new-device native CPU/GPU tangent check. Final independent zero-initial-field p5 plus cheap ROI quadrature. No separate cold-p4 or repeated outer-domain solve unless a concrete failure warrants it.')
write(R/'config/experiment.json',spec)
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'),filename=str(p))
write(R/'source/host_identity_observed.json',{'host':'192.222.52.131','port':22,'algorithm':'ssh-ed25519',
    'observed_fingerprint':'SHA256:RxYOvTw1s3AucKlVGu+37MFOzz6wB/4gXJy5BlmSUS8',
    'independently_confirmed':False,'authenticated':False,'known_hosts_registered':False,
    'probe':'SSH exchange with strict host checking and all authentication disabled; stopped before authentication.'})
rec={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'run':R.name,'source_run':S.name,
    'initial_source_label':b['label'],'magnets':98,'variables':27,'geometry_materials_constraints_unchanged':True,
    'ROI_center_xyz_mm':[0,0,40],'ROI_full_dimensions_xyz_mm':[15,15,3],
    'new_FEM_solves':0,'remote_connections_authenticated':0,'implementation_templates_pending_reduced_pipeline':True,'copied':copied}
write(R/'source/roi40_preparation.json',rec)
(R/'CONTINUE.txt').write_text('ROI40 preparation only. Host identity confirmation required. No authenticated login or transfer yet.\nUse initial eval_0033 from prior98-magnet ROI36 run. Complete the reduced verification pipeline from source/workflow_templates before any launch. Do not run copied legacy pipeline.\n',encoding='utf8')
print(json.dumps({k:v for k,v in rec.items() if k!='copied'},ensure_ascii=False,indent=2))
