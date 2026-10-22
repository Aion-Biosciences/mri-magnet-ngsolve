"""One-time copy from the completed eight-variable case; source is immutable."""
import pathlib,json,hashlib,shutil,datetime
R=pathlib.Path(__file__).resolve().parents[1]
S=R.parent/'A60_stage2_angle_height8_ROI10x2_opt30_20261022'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
assert not (R/'config/case.json').exists(),'Already prepared; do not overwrite'
assert json.loads((S/'status.json').read_text())['stage']=='complete'
for folder in ('config','reference','results','validation','checkpoints','evaluations','meshes','logs','figures'):(R/folder).mkdir(exist_ok=False)
copied={}
core=['case_spec.py','design_coordinates.py','shape_adjoint.py','evaluate_stage2.py','mesh_kernel.py','material_law.py','native_backend.py','objective.py','roi_evaluation.py','telemetry.py','live_csv.py','stop_control.py','objective_smoke.py']
for name in core:
    shutil.copyfile(S/'code'/name,R/'code'/name);copied[name]=sha(S/'code'/name)
for old,new in [('optimize8.py','optimize12.py'),('validate8.py','validate12.py'),('final_validate8.py','final_validate12.py'),('draw8.py','draw12.py'),('package8.py','package12.py')]:
    shutil.copyfile(S/'code'/old,R/'code'/new);copied[old]=sha(S/'code'/old)
f=json.loads((S/'evaluations/final_cold/result.json').read_text());c=json.loads((S/'config/case.json').read_text());manifest=[]
for name in ('mesh.vol','solution.sol','ROI.npz','result.json'):
    src=S/'evaluations/final_cold'/name;dst=R/'reference'/('initial_'+name);shutil.copyfile(src,dst)
    assert sha(src)==sha(dst)
    if name!='result.json':assert sha(src)==f['artifacts_sha256'][name]
    manifest.append(dict(source=str(src),copy=str(dst),sha256=sha(src),bytes=src.stat().st_size))
shutil.copyfile(S/'validation/gradient8.json',R/'reference/prior_gradient8.json')
shutil.copyfile(S/'config/environment.json',R/'config/environment.json')
c.update(status='angle_x_height12_preparation',source_run=str(S),created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
g=c['geometry_mm'];g['initial_centers_z_mm']=f['heights_mm'];g['initial_centers_x_mm']=g['inner_centers_x_mm'].copy();g['horizontal_bounds_mm']=[[x-2,x+2] for x in g['inner_centers_x_mm']];g['position_update']='Independent x within original fixed centers +/-2 mm; independent z within original z5 +/-2 mm. Dimensions and material fixed.'
for key in ('initial_deg_left_to_right','shape_angles_deg_initial','magnetization_angles_deg_initial'):c['angles'][key]=f['shape_angles_deg']
c['angles']['stage_transition_note']='Four coupled body/magnetization angles, four heights and four horizontal positions. Source coefficients stay 1.'
d=c['design'];d.update(variables=12,horizontal_count=4,clearance_mm=.02,smooth_support_delta=1e-8,smooth_normal_delta=1e-6,smooth_min_eta_mm=1e-6,horizontal_parameterization='Angle-dependent main clearance and smooth separating-support certificates for adjacent pairs; exact polygon distance gate before FEM.',clearance_reason='20 micrometres positive numerical gap for conforming air meshes, not a manufacturing allowance.')
c['execution']['optimization_authorized']=True
write(R/'config/case.json',c)
o=json.loads((S/'config/optimization.json').read_text());o['local_max_horizontal_step_mm']=.25;write(R/'config/optimization.json',o)
write(R/'reference/provenance.json',dict(utc=c['created_utc'],files=manifest,source_run=str(S),source_code_sha256=copied,initial_selection='Exact final cold eight-variable solution; no starting-point search',old_runs_written=False))
write(R/'status.json',dict(utc=c['created_utc'],stage='implementation',active=False,optimization_started=False,optimizer_iterations=0))
print(json.dumps(dict(created=str(R),initial_RMS_ppm=f['RMS_ppm'],mean_mT=f['mean_B_T']*1000,source_files_hashed=len(manifest))))
