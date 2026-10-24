"""Finish the same case after a descriptive-label assertion; no new run/solve."""
from pathlib import Path
import ast,datetime,hashlib,json
R=Path(__file__).resolve().parents[1];W=R.parent
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
t=read(R/'config/trial.json');S=Path(t['source']);best=read(S/'checkpoints/best.json')
p=R/'code/finalize_report.py';s=p.read_text(encoding='utf-8')
changes=[
('main_magnetization_angles_deg=[100,260]','main_magnetization_angles_deg=[105,255]'),
('Fixed outward main15degree rigid rotations plus same-steel support wedges.','Fixed main tilt10to15degrees and corresponding same-steel wedge geometry.'),
('Main20x20mm left rectangle rotates+10deg','Main20x20mm left rectangle rotates+15deg'),
('right rotates-10deg','right rotates-15deg'),('100deg and260deg','105deg and255deg'),
('Steel wedges each34.2020143326mm2; total steel1028.4040286651mm2.','Steel wedges each50mm2; total steel1060mm2.'),
('x=+-43.4729635533,zmax23.1691186136mm','x=+-45.1763809021,zmax24.4948974278mm'),
('The user image was actually displayed from the explicitly supplied local path and byte-preserved under inputs/reference_user_image.png.','The previously displayed10-degree user image is byte-preserved as pivot/wedge context only. There is no new image; explicit15-degree numerical instructions define this run.'),
('Only main fixed shape/source rotation and wedges changed.','Only fixed main tilt10to15degrees and corresponding wedge geometry changed.'),
('old untilted mesh was never reused.','old10-degree mesh was never reused.')]
for a,b in changes:
    assert a in s,a
    s=s.replace(a,b)
ast.parse(s);p.write_text(s,encoding='utf-8')
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf-8'))
frozen=read(S/'config/optimizer_code_hashes.json')
save(R/'config/optimizer_code_hashes.json',[dict(path=q['path'],sha256=hashlib.sha256((R/q['path']).read_bytes()).hexdigest()) for q in frozen])
save(R/'results/execution_sessions.json',dict(all_owned_numerical_sessions_exited=True,all_owned_execution_sessions_exited=True,active_owned_sessions=0,detached_numerical_jobs=False,sessions=[]))
save(R/'logs/preparation_label_assertion.json',dict(error="AssertionError: ('finalize_report.py', 'Fixed outward main10degree rigid rotations plus same-steel support wedges.')",stage='Descriptive label adaptation before any mesh/solve',numerical_execution_started=False,repair='Used the already adapted main15degree source string; continued same folder, no duplicated solve.',resolved=True))
save(R/'results/preparation.json',dict(created_utc=t['created_utc'],completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_run=str(S),source_files_hashed=len(read(R/'config/source_preservation_manifest.json')['files']),copied_files=len(read(R/'config/copied_source_manifest.json')),source_z_mm=best['z_mm'],main_angles_deg=[105,255],new_mesh_required=True,source_solution_loaded=False))
(R/'README.md').write_text('New fixed-main15-degree continuation from validated10-degree final. Preparation; no new field result yet.\n',encoding='utf-8')
(W/'latest_A80_tilt15_yoke12_work_path.txt').write_text(str(R),encoding='utf-8')
print(json.dumps(dict(run=str(R),preparation_complete=True,no_solve_started=True)))
