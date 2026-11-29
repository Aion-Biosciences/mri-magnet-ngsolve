"""Prepare a separate ROI38 run. Numerical execution remains gated on direction scope."""
from pathlib import Path
import ast, datetime, hashlib, json, math, shutil, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'runs/opt_cylinder16_d15_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1'
NAME='opt_cylinder16_d15_shift2_outer6_slit_yoke14_roi38_right_20261105_v1'
R=ROOT/'runs'/NAME
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
assert not R.exists()
subprocess.run([sys.executable,'-B',str(ROOT/'tools/manage.py'),'prepare','--name',NAME,'--profile','local'],check=True)
(R/'source').mkdir(exist_ok=True)
for folder in ('code','config','inputs_2d'):
    old=(R/folder).resolve(); new=(R/'source'/('default_template_'+folder)).resolve()
    assert old.is_relative_to(R.resolve()) and new.is_relative_to(R.resolve())
    shutil.move(str(old),str(new))
    shutil.copytree(SRC/folder,R/folder,ignore=shutil.ignore_patterns('__pycache__','check_diameter_delta.py'))
shutil.copy2(SRC/'linux_python.sh',R/'linux_python.sh')
best=read(SRC/'best_feasible.json')
q=[0.]*5+best['q'][5:]
for a,b in [('best_feasible.json','previous_best_feasible.json'),
            (f'results/{best["label"]}/case3d.json','previous_selected_case.json'),
            ('validation/initial_field.json','previous_initial_validation.json'),
            ('validation/preparation.json','previous_geometry_validation.json'),
            ('validation/field_readiness.json','previous_field_readiness.json'),
            ('output/FINAL_SUMMARY.json','previous_FINAL_SUMMARY.json')]:shutil.copy2(SRC/a,R/'source'/b)
write(R/'source/previous_run_manifest.json',dict(source_run=SRC.name,selected=best['label'],
    files={p.relative_to(SRC).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
           for folder in ('code','config','validation') for p in (SRC/folder).rglob('*')
           if p.is_file() and '__pycache__' not in p.parts}))
write(R/'config/initial_angles.json',dict(q=q,source_run=SRC.name,selected=best['label'],
    reason='PROPOSED: all16 inner cylinders +x at theta0; six outer geometric angles retained from previous selected candidate',
    direction_scope_confirmation_pending=True))
C=R/'code'
def edit(name,pairs):
    p=C/name;s=p.read_text(encoding='utf8')
    for before,after in pairs:
        assert before in s,(name,before)
        s=s.replace(before,after)
    p.write_text(s,encoding='utf8')
edit('run_pipeline.py',[("try:\n    assert json.loads((ROOT/'validation/preparation.json').read_text())['passed']",
    "try:\n    spec=json.loads((ROOT/'config/experiment.json').read_text())\n    assert spec.get('solve_authorized') and not spec.get('configuration_confirmation_pending'), 'Initial direction scope must be resolved before a field solve'\n    assert json.loads((ROOT/'validation/preparation.json').read_text())['passed']")])
edit('slit_design.py',[
    ('[[0,2*np.pi]]*5','[[-np.pi,np.pi]]*5'),
    ("initial_direction='Previous independently verified eval_0034 angles, all strengths1'",
     "initial_direction='All16 inner cylinders +x at theta0; outer6 prior geometric angles, all strengths1'")])
# Same physical 360deg freedom, with the angular chart centered on the new +x start.
edit('validate_shifted_geometry.py',[
    ('q[:5]+=[.2,-.15,.3,-.1,.12]','q[:5]=[.2,-.15,.3,-.1,.12]'),
    ('[0,0,36]','[0,0,38]'),('np.min(p[:,2])>34 and np.max(p[:,2])<38','np.min(p[:,2])>36 and np.max(p[:,2])<40')])
edit('validate_shifted.py',[
    ("assert prior['passed'] and len(prior['independent_outer_column_residual_FD_errors'])==6",
     "errors=prior.get('independent_outer_column_residual_FD_errors',prior.get('reused_outer_column_residual_FD_errors'))\n    assert prior['passed'] and len(errors)==6"),
    ("    errors=prior['independent_outer_column_residual_FD_errors']\n",''),
    ('on diameter15 field','on ROI38 all-inner-right initial field')])
edit('export_final_fields.py',[
    ('[0., 0., 36.]','[0., 0., 38.]'),('[34,38]','[36,40]'),
    ('[36.]','[38.]'),('z_mm=36.','z_mm=38.'),
    ('35.123,36.123','37.123,38.123'),("'ROI34_38',(z>=34)&(z<=38)","'ROI36_40',(z>=36)&(z<=40)"),
    ('[0.,0.,36.]','[0.,0.,38.]')])
edit('plot_final.py',[
    ('z = 36 mm','z = 38 mm'),('Ellipse((0,36)','Ellipse((0,38)'),('xy=(7.5,36)','xy=(7.5,38)'),
    ('p-[0,0,36]','p-[0,0,38]'),('ax.axvspan(34,38','ax.axvspan(36,40'),('ax.axvline(36','ax.axvline(38'),
    ('[(2,100),(30,40)]','[(2,100),(30,42)]'),('z = 30-40 mm','z = 30-42 mm')])
edit('finish_deliverables.py',[
    ('ROI center36mm','ROI center38mm'),('interval34..38mm','interval36..40mm'),('zoom30..40mm','zoom30..42mm')])
p=C/'report_case.py';s=p.read_text(encoding='utf8')
s=s.replace('ROI36','ROI38').replace('(0,0,36)','(0,0,38)').replace('z36','z38')
s=s.replace('previous_large_diameter_mm=13.','previous_large_diameter_mm=15.')
s=s.replace('初期値は前回φ13 mmの独立検証済みeval_0034の11角度を継承。',
            '内側16本は全て右向き(+x、0度)から開始。外側6角度は前回の検証済みeval_0031から継承。内側は同じ全周の自由度を-180〜180度で表現。')
cut=s.index("previous=read(R/'source/previous_FINAL_SUMMARY.json')")
s=s[:cut]+'''previous=read(R/'source/previous_FINAL_SUMMARY.json')
comparison=[('previous_z36_final_p4',36.,previous['selected_p4']),('z38_right_initial_p4',38.,base),('z38_final_p4',38.,final),
            ('previous_z36_final_p5',36.,previous['independent_p5']),('z38_final_p5',38.,checks['p5']['metrics'])]
keys=['J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m']
with (O/'ROI_height_comparison.csv').open('w',newline='',encoding='utf8') as f:
    w=csv.writer(f);w.writerow(['case','ROI_center_z_mm',*keys])
    for name,z,m in comparison:w.writerow([name,z,*[m[k] for k in keys]])
with (O/'CALCULATION_REPORT.txt').open('a',encoding='utf8') as f:
    f.write('\\n今回は直径15 mmを維持。ROI中心を36から38 mmへ移し、内側16本を全て右向きから開始しました。\\n')
    f.write('前回との比較はROI高さと初期値が異なるため、単純な性能順位とは扱えません。今回の初期・最終は同一ROIで評価しています。\\n')
'''
p.write_text(s,encoding='utf8')
spec=read(R/'config/experiment.json')
spec.update(model='cylinder16_d15_up2_outer6_slit_yoke14_roi38_right',status='prepared_direction_scope_pending',
    optimization_authorized=False,solve_authorized=False,configuration_confirmation_pending=['initial_direction_scope'],
    numerical_validation_pending=True,shape_gradient_validation_pending=True,initial_J=None,initial_mean_mT=None,
    initial_variables=q,bounds=[[-math.pi,math.pi]]*5+spec['bounds'][5:],
    human_authorization='2026-11-05 user requested ROI38 and all-right initial directions; scope asked before starting fields.',
    initial_values_policy='All16 inner +x proposed, outer6 inherited eval_0031; no warm start of inner magnetization',
    angle_bounds_note='Inner -180..180 instead of0..360 is the same full-circle physical freedom, centered on the right-pointing start. Outer12..28 unchanged.',
    validation_plan='Unchanged geometry/operator evidence reused; verify new ROI, all-right initial field, CPU/GPU tangent and one mixed two-step Taylor test')
write(R/'config/experiment.json',spec)
model=read(R/'config/model_spec.json');model['ROI_center_z_mm']=38.;write(R/'config/model_spec.json',model)
sys.path.insert(0,str(C));from cylinder_design import build
cfg=build();write(R/'config/case3d.json',cfg)
assert cfg['ROI']['center_xyz_mm']==[0.,0.,38.]
assert cfg['layout']==read(R/'source/previous_selected_case.json')['layout']
for n,m in cfg['magnets'].items():
    if not n.startswith('outer'):assert m['Br_xyz_T']==[cfg['Br_full_T'],0.,0.]
write(R/'change_request.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_run=SRC.name,
    requested='ROI center38mm, all-right initial magnetization, reoptimize on local RTX5090',direction_scope_pending=True,
    proposed_scope='all16 inner cylinders +x; outer6 physical angle/magnetization coupling unchanged at prior angles',
    ROI_previous_z_mm=36.,ROI_new_z_mm=38.,initial_variables=q,maximum_optimizer_iterations=30,
    physical_geometry_unchanged=True,material_objective_constraints_unchanged=True,
    periodic_inner_angle_chart='-pi..pi, physically identical to0..2pi; avoids an artificial initial bound at0'))
(R/'README_CASE.txt').write_text('ROI38 / diameter15 / all-inner-right proposal. Initial direction scope pending: no fields or optimization permitted until resolved.\nAll physical geometry/material/objective/precision retained from source ROI36.\nInner periodic angle chart -180..180 degrees; same full360 freedom. Outer6 bounds12..28 and magnetization/shape coupling retained.\nReproduce: validate_shifted_geometry.py, run_pipeline.py, then plot_final.py, plot_slit_detail.py, report_case.py.\nPrevious results preserved; no Git or cloud operations.\n',encoding='utf8')
for p in C.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print(json.dumps(dict(run=str(R),variables=len(q),ROI=cfg['ROI'],initial_q=q,new_FEM_solves=0,direction_scope_pending=True)))
