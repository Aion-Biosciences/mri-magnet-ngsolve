"""Prepare a NEW stationary-height workspace; never run a solver or alter archives."""
import argparse,ast,hashlib,io,json,re,shutil,tokenize
from pathlib import Path

CATALOG='projects/planar_pair_yoke/catalog/stationary_height_20261024/manifest.json'

def rewrite_value(value,mappings):
 if isinstance(value,str):
  # A work folder can be below the original task root. Replace each span once
  # using its longest original prefix; never rewrite the new destination again.
  table=dict(mappings)
  if not table:return value
  pattern=re.compile('|'.join(re.escape(k) for k in sorted(table,key=len,reverse=True)))
  return pattern.sub(lambda match:table[match.group(0)],value)
 if isinstance(value,list):return [rewrite_value(v,mappings) for v in value]
 if isinstance(value,dict):return {k:rewrite_value(v,mappings) for k,v in value.items()}
 return value

def rewrite_python(text,mappings):
 tokens=[]
 for token in tokenize.generate_tokens(io.StringIO(text).readline):
  if token.type==tokenize.STRING:
   try:value=ast.literal_eval(token.string)
   except (ValueError,SyntaxError):value=None
   if isinstance(value,str):
    changed=rewrite_value(value,mappings)
    if changed!=value:token=token._replace(string=repr(changed))
  tokens.append(token)
 result=tokenize.untokenize(tokens);ast.parse(result);return result

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def inside(root,relative):
 p=(root/relative).resolve()
 if not p.is_relative_to(root.resolve()):raise ValueError('Path escapes root')
 return p

def prepare(repo,overlay,study_id,output,task3_root=None,data='none',fresh=False):
 def archive(rel):
  if overlay and inside(overlay,rel).is_file():return inside(overlay,rel)
  return inside(repo,rel)
 m=json.loads(archive(CATALOG).read_text(encoding='utf-8'))
 studies={s['id']:s for s in m['studies']}
 if study_id not in studies:raise ValueError('Unknown study')
 s=studies[study_id];output=output.resolve();task3_root=(task3_root or Path(m['source_roots']['task3'])).resolve()
 if output.exists():raise ValueError('Output exists; refusing overwrite')
 if any(t.lower() in {'snapshots','reports','experiments','.git'} for t in output.parts):raise ValueError('Frozen output path')
 if output==repo.resolve() or any(output.is_relative_to(Path(v['source_root_default']).resolve()) for v in studies.values()):raise ValueError('Output overlaps original')
 if any(output.is_relative_to((task3_root/v['source_folder']).resolve()) for v in studies.values()):raise ValueError('Output overlaps relocated original')
 # Only the latest case has a reviewed clean preparation path. Historical
 # recovery restarts remain evidence, not a guessed automated replay.
 if fresh and study_id!='a80_out15_yoke12_sym30':raise ValueError('Fresh preparation reviewed only for the latest five-layer case')
 if fresh and data!='none':raise ValueError('Fresh mode must not import old solutions')
 mappings=[]
 for old,new in [(s['source_root_default'],str(output)),(m['source_roots']['task3'],str(task3_root)),(m['original_repository'],str(repo.resolve()))]:
  mappings.extend([(old,new),(old.replace('\\','/'),new.replace('\\','/'))])
 chosen=[]
 for e in m['source_inventory']:
  if e['study']!=study_id:continue
  rel=e['source_relative']
  if fresh and not (rel.startswith(('code/','config/','inputs/')) or rel=='README.md'):continue
  if e['tracked']:
   src=archive(e['destination'])
  elif data=='all' and e['restorable_data']:
   src=inside(task3_root/s['source_folder'],rel)
  else:continue
  inside(output,rel)
  if not src.is_file() or sha(src)!=e['sha256']:raise ValueError('Missing/changed source: '+rel)
  chosen.append((e,src))
 # All source hashes and destinations checked before the first write.
 output.mkdir(parents=True)
 rewritten=[]
 for e,src in chosen:
  dst=inside(output,e['source_relative']);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
  if dst.suffix.lower() not in {'.json','.py'}:continue
  original=dst.read_text(encoding='utf-8-sig')
  if dst.suffix.lower()=='.json':
   obj=json.loads(original);changed=rewrite_value(obj,mappings)
   text=json.dumps(changed,ensure_ascii=False,indent=2)+'\n' if changed!=obj else original
  else:text=rewrite_python(original,mappings)
  if text!=original:dst.write_text(text,encoding='utf-8');rewritten.append(e['source_relative'])
 note=archive(s['snapshot']+'/IMPORT_NOTE.md')
 if note.is_file():shutil.copyfile(note,output/'IMPORT_NOTE.md')
 for rel in ['logs','results','figures','checkpoints','meshes/base','meshes/mesh_refined','meshes/boundary_expanded']:(output/rel).mkdir(parents=True,exist_ok=True)
 if fresh:
  p=output/'config/optimization.json';o=json.loads(p.read_text(encoding='utf-8'))
  o['mesh_file']=str(output/'meshes/base/mesh.vol');o['initial_solution']=None
  p.write_text(json.dumps(o,indent=2)+'\n',encoding='utf-8');rewritten.append('config/optimization.json: initial_solution=None (cold preparation)')
 report=dict(study=study_id,mode='fresh' if fresh else 'review',copied=len(chosen),data=data,path_rewrites=rewritten,
  numerical_runs=0,solver_imported=False,source_hashes_checked=len(chosen),
  warning='No automatic rerun. Review per-case instructions; code may write outputs. Use fresh mode before numerical execution. Case-specific bound restoration and recorded QA must not be blindly replayed.')
 (output/'WORKSPACE_PREPARATION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 return report

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--overlay',type=Path)
 p.add_argument('--study',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--task3-root',type=Path)
 p.add_argument('--data',choices=['none','all'],default='none');p.add_argument('--fresh',action='store_true')
 a=p.parse_args();print(json.dumps(prepare(a.repo,a.overlay,a.study,a.output,a.task3_root,a.data,a.fresh),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
