"""Read exact staged blobs/scope and preserved-source whitespace before commit."""
import difflib,hashlib,json,re,subprocess
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];repo=Path('C:/dev/ngsolve-magnet-design');tag='session_20261102_segmented_outer20';prefixes=['catalog/'+tag,'projects/magnet_3d/snapshots/'+tag]
def git(*args):
 r=subprocess.run(['git',*args],cwd=repo,capture_output=True);assert r.returncode==0,(args,r.stderr.decode(errors='replace'));return r.stdout
base=git('rev-parse','HEAD').decode().strip();assert base=='e330e93586e23e268260019e229e1de5f701ab80'
paths=git('diff','--cached','--name-only','-z').decode().strip('\0').split('\0');assert paths
expected=sorted(f.relative_to(repo).as_posix() for pre in prefixes for f in (repo/pre).rglob('*') if f.is_file())
assert sorted(paths)==expected and all(any(p.startswith(q+'/') for q in prefixes) for p in paths)
assert not git('diff','--name-only') and not git('ls-files','--others','--exclude-standard'), 'Unexpected unstaged/untracked changes'
index={}
for entry in git('ls-files','--stage','-z','--',*prefixes).decode().strip('\0').split('\0'):
 meta,path=entry.split('\t',1);mode,blob,stage=meta.split();assert stage=='0';index[path]=blob
r=subprocess.run(['git','cat-file','--batch'],cwd=repo,input=('\n'.join(index[p] for p in paths)+'\n').encode(),capture_output=True);assert r.returncode==0
pos=0;total=0;rows=[]
for path in paths:
 end=r.stdout.index(b'\n',pos);blob,kind,size=r.stdout[pos:end].split();assert kind==b'blob';size=int(size);data=r.stdout[end+1:end+1+size];pos=end+size+2
 assert data==(repo/path).read_bytes(),path;assert size<=10*1024*1024,path;total+=size
 rows.append({'path':path,'bytes':size,'sha256':hashlib.sha256(data).hexdigest()})
assert pos==len(r.stdout)
payload={}
for f in (repo/'catalog'/tag).glob('payload_files_*.json'):
 for q in json.loads(f.read_text()):payload[q['path']]=q
wc=subprocess.run(['git','-c','core.whitespace=cr-at-eol','diff','--cached','--check'],cwd=repo,capture_output=True)
assert wc.returncode in (0,2),wc.stderr.decode(errors='replace')
(P/'artifacts/github_session_20261102_whitespace.txt').write_bytes(wc.stdout)
warnings=Counter();files=set();verified_diffs=set()
diff_pairs={'slit_z36_to_z32':('opt_outer3_slit_depth62_z36_20261101_v1','opt_outer3_slit_depth62_z32_20261102_v1'),'z32_to_lower1_z50':('opt_outer3_slit_depth62_z32_20261102_v1','opt_outer2_lower1_depth62_z50_20261102_v1'),'boundary_recovery_v1_to_v2':('opt_outer2_lower1_depth62_z50_20261102_v1','opt_outer2_lower1_depth62_z50_20261102_v2'),'z50_to_z40':('opt_outer2_lower1_depth62_z50_20261102_v2','opt_outer2_lower1_depth62_z40_20261102_v1')}
for line in wc.stdout.decode(errors='replace').splitlines():
 m=re.match(r'^(.+):(\d+): (.+)\.$',line)
 if not m:continue
 path,number,kind=m.groups()
 assert all(x.strip() in {'trailing whitespace','new blank line at EOF','space before tab in indent'} for x in kind.split(',')),kind
 if path in payload:
  original=P/payload[path]['source_relative_path'];assert hashlib.sha256(original.read_bytes()).hexdigest()==payload[path]['original_sha256'],path
 else:
  assert path.startswith('catalog/'+tag+'/code_changes/') and Path(path).stem in diff_pairs,path
  if path not in verified_diffs:
   old,new=diff_pairs[Path(path).stem];lines=[]
   for f in sorted((P/'runs'/new/'code').glob('*.py')):
    prev=P/'runs'/old/'code'/f.name;aa=prev.read_text(encoding='utf-8-sig') if prev.exists() else '';bb=f.read_text(encoding='utf-8-sig')
    if aa!=bb:lines.extend(difflib.unified_diff(aa.splitlines(True),bb.splitlines(True),fromfile=f'{old}/code/{f.name}',tofile=f'{new}/code/{f.name}',n=3))
   assert (repo/path).read_text(encoding='utf8')==''.join(lines),path
   verified_diffs.add(path)
 warnings[kind]+=1;files.add(path)
result={'utc':datetime.now(timezone.utc).isoformat(),'passed':True,'base_commit':base,'staged_files':len(rows),'staged_bytes':total,'max_file_bytes':max(q['bytes'] for q in rows),'scope_exact':True,'all_staged_blobs_match_verified_worktree':True,'unstaged_or_untracked_changes':False,'source_whitespace_warnings':dict(warnings),'source_whitespace_files':len(files),'regenerated_diff_files_verified':len(verified_diffs),'whitespace_disposition':'Pre-existing whitespace in frozen originals (including PDF syntax) and exact regenerated unified diffs; preserved. CRLF recognized per command; no persistent Git config edits.','new_FEM_solves':0}
(P/'artifacts/github_session_20261102_precommit.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
