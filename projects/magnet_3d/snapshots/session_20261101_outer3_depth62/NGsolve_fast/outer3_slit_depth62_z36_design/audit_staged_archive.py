"""Read the index and confirm only the verified, byte-identical scoped archive is staged."""
import hashlib,json,subprocess
from pathlib import Path
P=Path(__file__).resolve().parents[1];REPO=Path('C:/dev/ngsolve-magnet-design');TAG='session_20261101_outer3_depth62'
PREFIXES=['catalog/'+TAG+'/', 'projects/magnet_3d/snapshots/'+TAG+'/']
def git(*args,input=None):return subprocess.run(['git',*args],cwd=REPO,input=input,check=True,capture_output=True).stdout
paths=git('diff','--cached','--name-only','-z').decode().strip('\0').split('\0')
assert paths and all(any(p.startswith(pre) for pre in PREFIXES) for p in paths)
assert not git('diff','--name-only'),'Unstaged tracked changes exist'
expected=sorted(f.relative_to(REPO).as_posix() for pre in PREFIXES for f in (REPO/pre).rglob('*') if f.is_file())
assert sorted(paths)==expected,'Ignored,missing or unexpected archive file'
raw=git('ls-files','--stage','-z','--',*(p.rstrip('/') for p in PREFIXES)).decode().strip('\0').split('\0')
index={}
for row in raw:
 meta,path=row.split('\t',1);mode,oid,stage=meta.split();assert stage=='0';index[path]=oid
data=git('cat-file','--batch',input=('\n'.join(index[p] for p in paths)+'\n').encode());position=0;size_sum=0;maximum=0
for path in paths:
 end=data.index(b'\n',position);oid,kind,size=data[position:end].split();size=int(size);assert kind==b'blob'
 start=end+1;blob=data[start:start+size];position=start+size+1
 assert blob==(REPO/path).read_bytes(),path
 assert size<=2*1024*1024,path
 size_sum+=size;maximum=max(maximum,size)
assert position==len(data)
staged_types=git('diff','--cached','--name-status').decode().splitlines();assert all(line.startswith('A\t') for line in staged_types)
out=dict(passed=True,repository='Aion-Biosciences/mri-magnet-ngsolve',base_commit=git('rev-parse','HEAD').decode().strip(),
 staged_files=len(paths),staged_bytes=size_sum,maximum_file_bytes=maximum,only_additions=True,exact_scope=True,
 index_blobs_identical_to_verified_worktree=True,new_field_solves=0)
(P/'artifacts'/('github_'+TAG+'_precommit.json')).write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
