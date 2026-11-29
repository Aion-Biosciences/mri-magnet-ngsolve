"""Snapshot the approved outward-shift geometry into an isolated solve run."""
from pathlib import Path
import ast, datetime, hashlib, json, shutil
R = Path(__file__).resolve().parents[1]
B = R/'runs/opt_rect5seg3_arc_depth70_roi40_deer_20261106_v1'
P = R/'runs/geom_rect5seg3_arc_depth70_outward45_20261106_v1'
N = R/'runs/opt_rect5seg3_arc_outward45_depth70_roi40_deer_20261106_v1'
assert (N/'prepared.json').exists() and not (N/'source/provenance.json').exists()
(N/'source').mkdir(exist_ok=True)
for folder in ('code','inputs_2d'):
    shutil.copytree(B/folder, N/folder, dirs_exist_ok=True)
shutil.copy2(B/'linux_python.sh', N/'linux_python.sh')
for f in ('geometry_proposal.json','inner_centers.csv','outward_placement_section.png'):
    shutil.copy2(P/'output'/f, N/'source'/f)
shutil.copy2(P/'validation/all_angle_clearance.json',N/'source/approved_all_angle_clearance.json')
spec=json.loads((B/'config/experiment.json').read_text(encoding='utf8'))
for k in ('initial_J','initial_mean_mT'):spec.pop(k,None)
spec.update(provenance_source_run=str(B),run_id=N.name,status='new_run_preparation',max_accepted_iterations=30)
(N/'config/experiment.json').write_text(json.dumps(spec,indent=2)+'\n',encoding='utf8')
def edit(name, replacements):
    p=N/'code'/name; s=p.read_text(encoding='utf8')
    for a,b in replacements:
        assert a in s,(name,a)
        s=s.replace(a,b)
    p.write_text(s,encoding='utf8',newline='\n')
edit('rect_design.py',[
    ('(3.8,11.4)','(8.3,15.9)'),
    ('[-11.4,-3.8,3.8,11.4]','[-15.9,-8.3,8.3,15.9]'),
    ('all_angle_inner_gap_lower_bound_mm=', 'outward_shift_each_side_mm=4.5,all_angle_inner_outer_gap_lower_bound_mm=20-15.9-5/np.sqrt(2),\n            all_angle_inner_gap_lower_bound_mm=')])
edit('plot_final.py',[('(3.8,11.4)','(8.3,15.9)')])
edit('prepare_validate.py',[
    ("model='rect5seg3_arc_depth70_ROI40'","model='rect5seg3_arc_outward45_depth70_ROI40'"),
    ("human_authorization='All inner left;", "human_authorization='User approved outward4.5mm each side, start optimization and produce PDF; All inner left;"),
    ('depth=1.)','depth=1.,inner_outer=20-15.9-5/np.sqrt(2))')])
edit('continue_after_validation.py',[
    ("    assert json.loads((R/'validation/initial_field.json').read_text())['passed']", "    step('geometry_preparation','prepare_validate.py')\n    step('kinematics','check_shared_kinematics.py')\n    step('initial_validation','validate_rect.py')\n    assert json.loads((R/'validation/initial_field.json').read_text())['passed']")])
edit('postprocess_when_complete.py',[("('plot_final.py','report_rect.py')","('plot_final.py','report_rect.py','report_pdf.py')")])
# The previous report's model is unchanged except the fixed inner x locations.
edit('report_rect.py',[("conditions='", "conditions='内側の全36磁石を左右それぞれ4.5 mm外側へ移動。中心xは±8.3、±15.9 mm、高さは4.05、11.65、19.25 mmで固定。")])
files={str(p.relative_to(B)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (B/'code').glob('*') if p.is_file()}
record=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),base_run=str(B),proposal_run=str(P),
    initial='All inner -x, all shape angles0deg; outer alpha0deg. Not a continuation from old final angles.',
    change='All36 inner centers shifted outward4.5mm per side; z and y unchanged.',
    validation='Initial FP64 field,13-column kinematics/Br algebra,mixed two-step Taylor,two independent outer remesh points; no full per-variable field FD sweep.',
    source_code_SHA256=files,optimization_limit=30,PDF_requested=True,Git_or_cloud=False)
(N/'source/provenance.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8')
for p in (N/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print(N)
