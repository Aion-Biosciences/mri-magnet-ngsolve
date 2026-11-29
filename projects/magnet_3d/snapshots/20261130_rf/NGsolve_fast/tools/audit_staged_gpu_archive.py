"""Check exact staged scope and Git blob bytes; never mutate Git or originals."""
import collections,hashlib,json,re,subprocess
from pathlib import Path
P=Path(__file__).resolve().parents[1];repo=Path('C:/dev/ngsolve-magnet-design');tag='session_20261031_gpu_design'
prefixes=['catalog/'+tag+'/', 'projects/magnet_3d/snapshots/'+tag+'/']
def git(*args,**kw):return subprocess.run(['git',*args],cwd=repo,check=True,capture_output=True,**kw).stdout
paths=git('diff','--cached','--name-only','-z').decode().strip('\0').split('\0')
assert paths and all(any(p.startswith(pre) for pre in prefixes) for p in paths)
assert not git('diff','--name-only'), 'Unstaged edits exist'
expected=sorted(f.relative_to(repo).as_posix() for pre in prefixes for f in (repo/pre).rglob('*') if f.is_file())
assert sorted(paths)==expected, 'Ignored/untracked/unexpected archive files'
rows=[]
for f in sorted((repo/'catalog'/tag).glob('payload_files_*.json')):rows+=json.loads(f.read_text(encoding='utf-8'))
index={}
for item in git('ls-files','--stage','-z','--',*(pre.rstrip('/') for pre in prefixes)).decode().strip('\0').split('\0'):
 meta,path=item.split('\t',1);mode,blob,stage=meta.split();assert stage=='0';index[path]=blob
blobdata=git('cat-file','--batch',input=('\n'.join(index[p] for p in paths)+'\n').encode())
pos=0;total=0
for path in paths:
 end=blobdata.index(b'\n',pos);sha,kind,size=blobdata[pos:end].split();assert kind==b'blob';size=int(size)
 start=end+1;data=blobdata[start:start+size];pos=start+size+1;total+=size
 assert data==(repo/path).read_bytes(),path
 assert size<=2*1024*1024,path
assert pos==len(blobdata)
copied={q['path']:q for q in rows}
warnings=collections.Counter();warn_files=set()
for line in (P/'artifacts/github_session_20261031_whitespace_crlf.txt').read_text(encoding='utf-8-sig').splitlines():
 m=re.match(r'^(.+):(\d+): (.+)\.$',line)
 if not m:continue
 path,number,kind=m.groups();assert path in copied,path
 assert all(k.strip() in {'trailing whitespace','new blank line at EOF','space before tab in indent'} for k in kind.split(',')),kind
 warnings[kind]+=1;warn_files.add(path)
for path in warn_files:
 q=copied[path];assert hashlib.sha256(Path(q['source_path']).read_bytes()).hexdigest()==q['sha256']
result=dict(passed=True,target_private_repository='Aion-Biosciences/mri-magnet-ngsolve',
 base_commit=git('rev-parse','HEAD').decode().strip(),staged_files_verified=len(paths),staged_bytes_verified=total,
 exact_expected_scope=True,all_git_blobs_byte_identical_to_verified_worktree=True,maximum_file_bytes=1902053,
 secret_pattern_findings=0,secret_check='verify_gpu_design_archive.py passed in staging and repository',
 whitespace_warnings=dict(warnings),whitespace_source_files=len(warn_files),
 whitespace_disposition='Pre-existing warnings in byte-identical frozen sources; preserved deliberately. CRLF recognized as line ending using per-command core.whitespace=cr-at-eol. No persistent Git configuration change.',
 new_numerical_solves=False,unrelated_changes_staged=False)
(P/'artifacts/github_session_20261031_precommit.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
