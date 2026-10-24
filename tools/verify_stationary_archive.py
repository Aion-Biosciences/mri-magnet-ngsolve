"""Read-only archive checks; numerical validation is preserved evidence, not rerun."""
import argparse,ast,collections,hashlib,json,re
from pathlib import Path
from urllib.parse import unquote
from prepare_stationary_workspace import CATALOG,inside,sha

def verify(repo,overlay=None,originals=False):
 def resolve(rel):
  if overlay and inside(overlay,rel).is_file():return inside(overlay,rel)
  return inside(repo,rel)
 m=json.loads(resolve(CATALOG).read_text(encoding='utf-8'))
 counts=collections.Counter();problems=[];references=[];secret_hits=[]
 inventory={e['destination']:e for e in m['source_inventory'] if e['tracked']}
 expected_local={s['snapshot']+'/'+e['source_relative']:e for s in m['studies'] for e in m['source_inventory'] if e['study']==s['id'] and not e['tracked']}
 extra=['README.md','projects/planar_pair_yoke/GIT_README.md','projects/planar_pair_yoke/catalog/README.md',
  'docs/STATIONARY_HEIGHT_20261024.md','docs/STATIONARY_HEIGHT_REPRODUCE_20261024.md',
  'tools/prepare_stationary_workspace.py','tools/verify_stationary_archive.py','tools/test_stationary_workspace.py']
 extra += [s['snapshot']+'/IMPORT_NOTE.md' for s in m['studies']]
 cat=Path(CATALOG).parent
 extra += [(cat/n).as_posix() for n in ['README.md','manifest.json','runs.json','comparison.csv','archive_checks.json','reference_review.json']]
 paths=sorted(set(inventory)|set(extra))
 patterns={
  'github_token':r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b',
  'api_secret':r'\bsk-(?:proj-)?[A-Za-z0-9_-]{30,}\b',
  'aws_key':r'\bAKIA[A-Z0-9]{16}\b',
  'private_key':r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
  'url_credentials':r'https?://[^/\s:@]+:[^/\s@]+@',
  'secret_assignment':r'''(?i)(?:password|api_key|access_token)\s*[:=]\s*["'][A-Za-z0-9_./+=-]{12,}["']''',
  'personal_email':r'\b[A-Za-z0-9._%+-]+@(?:gmail|outlook|hotmail|yahoo|icloud)\.[A-Za-z.]+\b'}
 for rel in paths:
  p=resolve(rel)
  if not p.is_file():problems.append({'missing':rel});continue
  counts['files']+=1
  if rel in inventory:
   e=inventory[rel]
   if sha(p)!=e['sha256'] or p.stat().st_size!=e['bytes']:problems.append({'hash_mismatch':rel})
   counts['copied_hashes']+=1
  ext=p.suffix.lower()
  if ext in {'.png','.pdf'}:
   head=p.read_bytes()[:8]
   if ext=='.png' and head!=b'\x89PNG\r\n\x1a\n':problems.append({'png_header':rel})
   if ext=='.pdf' and not head.startswith(b'%PDF-'):problems.append({'pdf_header':rel})
   counts[ext[1:]+'_headers']+=1
  if ext in {'.py','.json','.jsonl','.md','.csv','.txt','.log','.ps1','.html'}:
   text=p.read_text(encoding='utf-8-sig')
   try:
    if ext=='.py':ast.parse(text);counts['python_syntax']+=1
    if ext=='.json':json.loads(text);counts['json']+=1
    if ext=='.jsonl':
     for line in text.splitlines():
      if line.strip():json.loads(line);counts['jsonl_records']+=1
   except (SyntaxError,ValueError) as exc:problems.append({'parse_error':rel,'type':type(exc).__name__})
   for name,pat in patterns.items():
    for hit in re.finditer(pat,text):secret_hits.append({'file':rel,'line':text.count('\n',0,hit.start())+1,'kind':name})
   if ext=='.md':
    for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)',text):
     target=unquote(link.strip('<>').split('#',1)[0])
     if not target or re.match(r'^[A-Za-z][A-Za-z0-9+.-]*:',target):continue
     candidate=(Path(rel).parent/target)
     import posixpath
     norm=posixpath.normpath(candidate.as_posix())
     try:exists=resolve(norm).exists()
     except ValueError:exists=False
     counts['markdown_links']+=1
     if not exists:
      why='local_only_in_manifest' if norm in expected_local else 'missing_relative_reference'
      references.append({'file':rel,'link':target,'normalized':norm,'classification':why})
 for e in m['source_inventory']:
  if originals:
   p=Path(e['source_absolute'])
   if not p.is_file() or sha(p)!=e['sha256']:problems.append({'original_changed':e['source_absolute']})
   counts['original_hashes']+=1
 # Original links may name raw files or retain historical run names. They are
 # reported, never rewritten inside frozen snapshots. New guidance must work.
 new_doc_errors=[r for r in references if r['file'] not in inventory and r['file'] not in ['README.md','projects/planar_pair_yoke/GIT_README.md','projects/planar_pair_yoke/catalog/README.md']]
 problems.extend(new_doc_errors)
 return dict(passed=not problems and not secret_hits,counts=dict(counts),problems=problems,
  potential_secret_hits=secret_hits,reference_review=references,numerical_runs=0,
  scope='Archive byte hashes, static syntax/JSON, local links and targeted secret patterns; no numerical revalidation or PDF rerender.')

def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1]);a.add_argument('--overlay',type=Path);a.add_argument('--originals',action='store_true')
 q=a.parse_args();r=verify(q.repo,q.overlay,q.originals);print(json.dumps(r,ensure_ascii=False,indent=2))
 if not r['passed']:raise SystemExit(1)

if __name__=='__main__':main()
