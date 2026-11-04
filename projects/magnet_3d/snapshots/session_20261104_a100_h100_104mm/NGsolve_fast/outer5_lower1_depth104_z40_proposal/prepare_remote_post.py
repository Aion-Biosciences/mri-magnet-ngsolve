from pathlib import Path
P=Path(__file__).resolve().parents[1];D=P/'outer5_lower1_depth104_z40_a100_design';A=P/'artifacts/lambda104_readonly_20261103';Q=P/'artifacts/axis_depth104_z40_a100_20261103_v1'
names=('audit_final_geometry.py','export_surface.py','render_geometry.py','render_slit_detail.py','render_lower_row.py','render_global_field.py')
files={p.relative_to(P).as_posix():p.read_text(encoding='utf8') for p in [*(D/n for n in names),Q/'evaluate_axis.py',Q/'axis_features.py']}
script='FILES='+repr(files)+'\n'+r'''
import hashlib,json
from pathlib import Path
P=Path('/home/ubuntu/ngsolve_fast_104_20261103/project');report=[]
for name,text in FILES.items():
 path=P/name;assert path.resolve().is_relative_to(P)
 if path.exists():assert path.read_text()==text,'Refuse to overwrite different source '+name
 else:path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
 report.append({'path':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
(P/'postprocessing_source_manifest.json').write_text(json.dumps(report,indent=2))
print(json.dumps({'postprocessing_scripts_staged':len(report),'new_solves':0,'postprocessing_started':False}))
'''
(A/'remote_stage_post.py').write_text(script,encoding='utf8')
print('Prepared postprocessing transfer, no execution')
