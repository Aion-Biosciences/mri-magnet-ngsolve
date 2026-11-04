"""Revise only unexecuted postprocessing, preserving the exact staged originals."""
import ast,hashlib,json
from pathlib import Path
P=Path(__file__).resolve().parents[1];A=P/'artifacts/lambda104_readonly_20261103'
old=ast.literal_eval(ast.parse((A/'remote_stage_post.py').read_text(encoding='utf8')).body[0].value)
names=['outer5_lower1_depth104_z40_a100_design/audit_final_geometry.py','outer5_lower1_depth104_z40_a100_design/render_geometry.py']
updates={n:{'before_sha256':hashlib.sha256(old[n].encode()).hexdigest(),'text':(P/n).read_text(encoding='utf8')} for n in names}
script='UPDATES='+repr(updates)+'\n'+r'''
import hashlib,json
from pathlib import Path
P=Path('/home/ubuntu/ngsolve_fast_104_20261103/project');R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1'
assert not (R/'postprocessing.begin').exists()
rows=[]
for name,row in UPDATES.items():
 p=P/name;assert p.resolve().is_relative_to(P/'outer5_lower1_depth104_z40_a100_design')
 assert hashlib.sha256(p.read_bytes()).hexdigest()==row['before_sha256']
 backup=R/'validation/post_source_before_revision'/p.name;assert not backup.exists()
 backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(p.read_bytes())
 p.write_text(row['text']);rows.append({'path':name,'before':row['before_sha256'],'after':hashlib.sha256(p.read_bytes()).hexdigest()})
(R/'validation/post_source_revision.json').write_text(json.dumps(rows,indent=2))
print(json.dumps({'postprocessing_only_revision':rows,'numerical_code_changed':False}))
'''
(A/'remote_update_post.py').write_text(script,encoding='utf8')
for n in names:ast.parse((P/n).read_text(encoding='utf8'))
print('Prepared exact-hash update of two unexecuted postprocessing files')
