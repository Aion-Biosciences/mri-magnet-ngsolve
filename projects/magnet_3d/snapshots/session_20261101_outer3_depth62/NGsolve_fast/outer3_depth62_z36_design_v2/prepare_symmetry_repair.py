"""Preserve the invalid first attempt and prepare a corrected isolated v2 run."""
import hashlib,json,shutil,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
old=P/'runs/opt_outer3_depth62_z36_20261101_v1';R=P/'runs/opt_outer3_depth62_z36_20261101_v2'
newD=P/'outer3_depth62_z36_design_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
assert read(old/'validation/invalid_geometry_disposition.json')['needs_corrected_new_run']
assert not R.exists() and not newD.exists()
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
prepare(R.name,old.name,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
shutil.copy2(old/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copy2(R/'validation/code_manifest.json',R/'validation/inherited_code_manifest.json')
for name in ('geometry_template.json','experiment.json'):
 v=read(old/'config'/name)
 if name=='experiment.json':v.update(initial_J=None,initial_mean_mT=None,resume_from_best=False)
 else:v['yoke_connection']+=' Left-right mirrored boundary diagonals are enforced.'
 write(R/'config'/name,v)
for name in ('initial_mapping.json','segmented_configuration.json'):
 shutil.copy2(old/'validation'/name,R/'validation'/name)
newD.mkdir()
for p in D.iterdir():
 if p.is_file() and p.suffix in ('.py','.md'):shutil.copy2(p,newD/p.name)
for name in ('validate_static.py','validate_occ.py','finish_preflight.py','status_local.py'):
 p=newD/name;p.write_text(p.read_text(encoding='utf8').replace(old.name,R.name),encoding='utf8')
path=R/'code/design3d.py';s=path.read_text(encoding='utf8')
s=s.replace('def connection_tetrahedra(p,q):',"def connection_vertex_order(v):\n    mirror=(0,2,1,6,5,4,3)\n    return min(v,mirror[v]),v\n\ndef connection_tetrahedra(p,q):")
s=s.replace('sorted((0,i+1,(i+1)%6+1))','sorted((0,i+1,(i+1)%6+1),key=connection_vertex_order)')
path.write_text(s,encoding='utf8')
p=newD/'render_geometry.py';s=p.read_text(encoding='utf8')
s=s.replace('import argparse, hashlib, json','import argparse, hashlib, json, sys')
s=s.replace("source=R/'results/endpoint_cold/case3d.json'", "sys.path.insert(0,str(R/'code'))\nfrom design3d import connection_vertex_order\nsource=R/'results/endpoint_cold/case3d.json'")
s=s.replace('sorted((i,j))','sorted((i,j),key=lambda k:connection_vertex_order(k+1))')
p.write_text(s,encoding='utf8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
refs=read(old/'validation/previous_designs_before.json')
for base in (old,D):
 refs.update({p.relative_to(P).as_posix():sha(p) for p in base.rglob('*') if p.is_file()})
write(R/'validation/previous_designs_before.json',refs)
write(R/'validation/symmetry_repair_scope.json',dict(previous_attempt=old.name,previous_attempt_invalid=True,
 defect='Global vertex sorting gave opposite diagonals on mirrored nonplanar yoke-gap faces.',
 fix='Mirror-invariant vertex ranks select matching left/right boundary diagonals; planar invariant faces may use either diagonal.',
 physics_bounds_precision_changed=False,initial_angles_unchanged=True,previous_candidate_not_used=True,
 numerical_guard_root_cause_resolved=False))
print(json.dumps(dict(prepared=R.name,drivers=str(newD),preserved_files=len(refs))))
