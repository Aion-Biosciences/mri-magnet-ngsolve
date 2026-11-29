"""Prepare an isolated diameter15mm continuation; does not execute a field solve."""
from pathlib import Path
import ast,datetime,hashlib,json,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'runs/opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1'
NAME='opt_cylinder16_d15_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1'
R=ROOT/'runs'/NAME
assert not R.exists(),'Unique run required'
subprocess.run([sys.executable,'-B',str(ROOT/'tools/manage.py'),'prepare','--name',NAME,'--profile','local'],check=True)
(R/'source').mkdir(exist_ok=True)
for folder in ('code','config','inputs_2d'):
    old=(R/folder).resolve();new=(R/'source'/('default_template_'+folder)).resolve()
    assert old.is_relative_to(R.resolve()) and new.is_relative_to(R.resolve())
    shutil.move(str(old),str(new))
    shutil.copytree(SRC/folder,R/folder,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy2(SRC/'linux_python.sh',R/'linux_python.sh')
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,d:p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
best=read(SRC/'best_feasible.json');q=best['q']
for source,destination in [('best_feasible.json','previous_best_feasible.json'),
    (f'results/{best["label"]}/case3d.json','previous_selected_case.json'),
    ('validation/initial_field.json','previous_initial_validation.json'),
    ('validation/field_readiness.json','previous_field_readiness.json'),
    ('output/FINAL_SUMMARY.json','previous_FINAL_SUMMARY.json')]:
    shutil.copy2(SRC/source,R/'source'/destination)
write(R/'source/previous_run_manifest.json',dict(source_run=SRC.name,selected=best['label'],
    files={p.relative_to(SRC).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for folder in ('code','config','validation') for p in (SRC/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts}))
write(R/'config/initial_angles.json',dict(q=q,source_run=SRC.name,selected=best['label'],reason='Warm start from independently validated preceding local optimum; diameter is the only physical change'))
C=R/'code'
p=C/'base_cylinder_model.py';s=p.read_text(encoding='utf8')
assert "('large',6.5,9." in s
s=s.replace("('large',6.5,9.","('large',7.5,9.").replace('large_cylinder_yoke_gap_mm=2.5','large_cylinder_yoke_gap_mm=1.5').replace('np.hypot(8,9)-8.5','np.hypot(8,9)-9.5')
p.write_text(s,encoding='utf8')
p=C/'slit_design.py';s=p.read_text(encoding='utf8')
s=s.replace('INITIAL=np.r_[np.full(5,np.pi),np.full(6,np.deg2rad(15.))]',"INITIAL=np.array(json.loads((ROOT/'config/initial_angles.json').read_text())['q'],float)")
s=s.replace('inner_shift_z_mm=2.,large_cylinder_center_z_mm=11.,small_cylinder_center_z_mm=20.,','inner_shift_z_mm=2.,large_cylinder_center_z_mm=11.,small_cylinder_center_z_mm=20.,\n        large_cylinder_diameter_mm=15.,small_cylinder_diameter_mm=4.,')
s=s.replace("initial_direction='All16 inner cylinders -x at full Br; six outer15deg'","initial_direction='Previous independently verified eval_0034 angles, all strengths1'")
p.write_text(s,encoding='utf8')
p=C/'validate_shifted_geometry.py';s=p.read_text(encoding='utf8')
s=s.replace("q=INITIAL.copy();q[:5]+=[.2,-.15,.3,-.1,.12]","q=INITIAL.copy();q[:5]+=[.2,-.15,.3,-.1,.12];q[5:]=np.deg2rad(20.)")
s=s.replace("cfg=build();p,w=roi_points(cfg);", "cfg=build();\nfor solid in cfg['layout']['solids']:\n    if solid['kind']=='cylinder':assert solid['radius_mm']==(7.5 if solid['name'].startswith('large') else 2.)\np,w=roi_points(cfg);")
s=s.replace('variables=11,physical_magnets=22,ROI=cfg[\'ROI\']','large_diameter_mm=15.,small_diameter_mm=4.,variables=11,physical_magnets=22,ROI=cfg[\'ROI\']')
p.write_text(s,encoding='utf8')
# The prior independent six-column tests are reused: geometry motion/source algorithms are unchanged.
# One new combined inward Taylor direction verifies the changed-radius field response, including all11 variables.
p=C/'validate_shifted.py';s=p.read_text(encoding='utf8')
start=s.index('    free=np.array(fes.FreeDofs(),bool);');end=s.index('    velocity=ng.GridFunction(velocities[5].space)',start)
s=s[:start]+'''    prior=json.loads((R/'source/previous_initial_validation.json').read_text())
    assert prior['passed'] and len(prior['independent_outer_column_residual_FD_errors'])==6
    reference=json.loads((R/'source/previous_run_manifest.json').read_text())['files']
    import hashlib
    for name in ('shape_motion.py','shape_adjoint.py','residual_shape.py'):
        assert hashlib.sha256((R/'code'/name).read_bytes()).hexdigest()==reference['code/'+name]
    errors=prior['independent_outer_column_residual_FD_errors']
    velocities={j:motion.make(j) for j in range(5,11)}
    direction=np.array([.1,-.12,.08,.07,-.06,-.31,-.17,-.23,-.11,-.29,-.19]);direction/=np.linalg.norm(direction)
''' + s[end:]
s=s.replace('independent_outer_column_residual_FD_errors=errors','reused_outer_column_residual_FD_errors=errors,outer_column_reuse_source="source/previous_initial_validation.json"')
s=s.replace("validation_scope='Six outer residual derivatives, one combined nonlinear direction including inner angles; no repeated per-angle nonlinear solves'","validation_scope='Reuse unchanged six-column ALE residual tests; new CPU/GPU tangent and one combined inward two-step nonlinear Taylor direction on diameter15 field'")
s=s.replace("unchanged_inner5_validation_source='../opt_cylinder16_outer6_slit_roi40_deer_20261105_v1/validation/initial_field.json'","unchanged_inner5_validation_source='source/previous_initial_validation.json'")
p.write_text(s,encoding='utf8')
p=C/'plot_final.py';s=p.read_text(encoding='utf8').replace('Raised cylindrical magnets + six independent outer angles','Diameter15 mm cylinders + six independent outer angles')
s=s.replace("w.writerow([name,180 if i<5 else 15,np.rad2deg(best['q'][i]),1])","w.writerow([name,np.rad2deg(read(ROOT/'config/initial_angles.json')['q'][i]),np.rad2deg(best['q'][i]),1])")
p.write_text(s,encoding='utf8')
p=C/'report_case.py';s=p.read_text(encoding='utf8')
s=s.replace("geometry_roundoff_observation=read(R/'validation/cache_roundoff_observation.json')","geometry_roundoff_observation=read(R/'validation/cache_roundoff_observation.json') if (R/'validation/cache_roundoff_observation.json').exists() else None")
s=s.replace('円柱内側磁石+2 mm','φ15 mm円柱内側磁石+2 mm').replace('φ13 mm中心z=11 mm','φ15 mm中心z=11 mm')
s=s.replace('初期値は内側すべて180度（左向き）、外側各15度。','初期値は前回φ13 mmの独立検証済みeval_0034の11角度を継承。')
s=s.replace('検証は初期場、CPU/GPU接線行列照合、外側6列の残差差分、全変数を含む1方向2段階Taylorに限定。','検証は初期場、CPU/GPU接線行列照合、全変数を含む1方向2段階Taylorに限定。変更していない外側6列の検証は前回証拠を再利用。')
s=s.replace('別初期値や角度範囲の拡張は今回実行していません。','角度範囲の拡張は今回実行していません。')
s=s.replace('inner_shift_z_mm=2.,yoke_thickness_mm=14.,','inner_shift_z_mm=2.,yoke_thickness_mm=14.,large_cylinder_diameter_mm=15.,previous_large_diameter_mm=13.,')
p.write_text(s,encoding='utf8')
p=C/'finish_deliverables.py';s=p.read_text(encoding='utf8').replace("assert selected=='eval_0034'","assert selected.startswith('eval_')")
s=s.replace('PIDs=[407,456,707,713,720,757]','PIDs=[v["child_pid"] for v in read(R/"pipeline_summary.json")["steps"]]')
s=s.replace("ps_result='No listed PIDs remained; numerical session25314 exited0; telemetry94981 exited0'","ps_result='See validation/process_exit.json'")
p.write_text(s,encoding='utf8')
spec=read(R/'config/experiment.json')
spec.update(model='cylinder16_d15_up2_outer6_slit_yoke14_roi36',status='prepared_not_solved',
    optimization_authorized=False,numerical_validation_pending=True,shape_gradient_validation_pending=True,
    initial_J=None,initial_mean_mT=None,initial_variables=q,solve_authorized=True,configuration_confirmation_pending=[],
    human_authorization='2026-11-05 user requested large cylinders diameter15mm and reoptimization. Current source is diameter13mm, explicitly disclosed; six large cylinders are the unique target.',
    initial_values_policy='Previous verified eval_0034; no reset to all-left',
    validation_plan='New CAD checks and initial field/tangent plus one combined inward Taylor pair; reuse unchanged six-column operator validation',
    angle_bounds_note='Six independent outer angles12..28deg unchanged; previous selected outer angles28deg',
    large_cylinder_diameter_mm=15.)
write(R/'config/experiment.json',spec)
model=read(R/'config/model_spec.json');model['large_cylinder_diameter_mm']=15.;write(R/'config/model_spec.json',model)
sys.path.insert(0,str(C));from cylinder_design import build
cfg=build();write(R/'config/case3d.json',cfg)
write(R/'change_request.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_run=SRC.name,
    requested='Change phi14 magnets to phi15 and reoptimize',observed_source_large_diameter_mm=13.,new_diameter_mm=15.,
    target='all six large inner cylinders; small ten cylinders remain diameter4',
    inherited=['ROI36 full15x15x4 volume','centers raised2mm, unchanged positions','slit1, base3, yoke14, depth62',
               '11 angle variables: inner5 and independent outer6','all strengths1','N40 and nonlinear steel','bounds, objective, mean and gap constraints, numerical accuracy'],
    initial_source=SRC.name+'/best_feasible.json',initial_label=best['label'],maximum_optimizer_iterations=30))
(R/'README_CASE.txt').write_text('Diameter15mm continuation of six large inner cylinders; source geometry was diameter13mm.\nROI36, all centers unchanged from the +2mm model; phi4 magnets retained.\nWarm start: source/previous_best_feasible.json eval_0034. Eleven variables, all strengths1, six independent outer angles12..28deg.\nUnique local RTX5090 run. Use validate_shifted_geometry.py then run_pipeline.py; render via plot_final.py, plot_slit_detail.py, report_case.py.\nOld source runs preserved. No Git/cloud operations.\n',encoding='utf8')
for p in C.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print(json.dumps(dict(run=str(R),variables=len(q),large_diameters=[2*s['radius_mm'] for s in cfg['layout']['solids'] if s['name'].startswith('large')],initial_label=best['label'],new_FEM_solves=0)))
