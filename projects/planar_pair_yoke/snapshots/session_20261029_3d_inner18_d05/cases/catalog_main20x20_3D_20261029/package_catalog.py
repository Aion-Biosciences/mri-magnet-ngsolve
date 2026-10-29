"""Create independently extractable ZIPs under10MB, verify every member."""
from pathlib import Path
import json,hashlib,zipfile,csv
R=Path(__file__).resolve().parent
pending=json.loads((R/'pending.json').read_text(encoding='utf-8'));assert not pending,'Wait for current case final validation'
assert json.loads((R/'visual_review.json').read_text(encoding='utf-8'))['all_pages_reviewed']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
cases=json.loads((R/'cases.json').read_text(encoding='utf-8'))
index=[]
def archive(name,files,description):
 files=sorted(set(files));z=R/name;manifest={p.relative_to(R).as_posix():dict(bytes=p.stat().st_size,sha256=sha(p)) for p in files}
 with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as a:
  for p in files:a.write(p,p.relative_to(R).as_posix())
  a.writestr('ZIP_CONTENTS_SHA256.json',json.dumps(manifest,indent=2))
 with zipfile.ZipFile(z) as a:
  assert a.testzip() is None
  for n,d in manifest.items():assert hashlib.sha256(a.read(n)).hexdigest()==d['sha256']
 assert z.stat().st_size<10_000_000,(name,z.stat().st_size)
 index.append(dict(file=name,bytes=z.stat().st_size,sha256=sha(z),files=len(files),description=description))
small=[p for p in R.glob('*.py')]+[R/n for n in ['README.txt','cases.json','pending.json','scope.json','source_hashes.json','catalog_metrics.json','catalog_metrics.csv','build_check.json','visual_review.json','map_metric_checks.json','palette.json']]
small+=list((R/'cards').glob('*'))+list((R/'data').glob('*/*.json'))
archive('main20x20_3D_catalog_figures_and_records.zip',small,'PNG/PDF図、数値、条件、出典、コード。FEM生データは原本所在・ハッシュで参照。')
groups=[]
for c in sorted(cases,key=lambda c:(R/'data'/c['id']/'map.npz').stat().st_size,reverse=True):
 p=R/'data'/c['id']/'map.npz';size=p.stat().st_size
 target=next((g for g in groups if g['bytes']+size<9_750_000),None)
 if target is None:target=dict(bytes=0,files=[],ids=[]);groups.append(target)
 target['bytes']+=size;target['files'].append(p);target['ids'].append(c['id'])
for i,g in enumerate(groups,1):
 archive(f"main20x20_3D_map_data_part{i}.zip",g['files'],','.join(g['ids'])+'の再描画用Bxyz格子。単独で通常展開可能。')
(R/'delivery_index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(index,ensure_ascii=False))
