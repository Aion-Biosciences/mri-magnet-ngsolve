"""Check exact staged bytes and intended additive scope; read-only Git audit."""
import hashlib,json,re,subprocess
from collections import Counter
from pathlib import Path
import archive_20261104_a100_h100 as a

repo=Path('C:/dev/ngsolve-magnet-design');prefixes=[a.CAT.as_posix(),a.SNAP.parent.as_posix()]
def git(*args,input=None):
    q=subprocess.run(['git',*args],cwd=repo,input=input,capture_output=True)
    assert q.returncode==0,(args,q.stderr.decode(errors='replace'))
    return q.stdout
assert git('rev-parse','HEAD').decode().strip()==a.BASE
assert git('branch','--show-current').decode().strip()=='main'
assert not git('diff','--name-only') and not git('ls-files','--others','--exclude-standard')
paths=git('diff','--cached','--name-only','-z').decode().strip('\0').split('\0')
expected=sorted(p.relative_to(repo).as_posix() for pre in prefixes for p in (repo/pre).rglob('*') if p.is_file())
assert sorted(paths)==expected and all(any(p.startswith(pre+'/') for pre in prefixes) for p in paths)
status_lines=git('diff','--cached','--name-status').decode().splitlines()
assert len(status_lines)==len(paths) and {line.split('\t')[0] for line in status_lines}=={'A'}
index={}
for line in git('ls-files','--stage','-z','--',*prefixes).decode().strip('\0').split('\0'):
    meta,p=line.split('\t',1);mode,blob,st=meta.split();assert st=='0';index[p]=blob
batch=git('cat-file','--batch',input=('\n'.join(index[p] for p in paths)+'\n').encode());pos=0;total=0
for p in paths:
    end=batch.index(b'\n',pos);blob,kind,size=batch[pos:end].split();size=int(size);assert kind==b'blob'
    data=batch[end+1:end+1+size];pos=end+size+2
    assert data==(repo/p).read_bytes(),p;assert size<=10*1024**2;total+=size
assert pos==len(batch)
q=subprocess.run(['git','-c','core.whitespace=cr-at-eol','diff','--cached','--check'],cwd=repo,capture_output=True)
assert q.returncode in (0,2)
(a.P/'artifacts/github_session_20261104_whitespace.txt').write_bytes(q.stdout)
payload={}
for f in (repo/a.CAT).glob('payload_files_*.json'):
    for row in a.read(f):payload[row['path']]=row
warnings=Counter();diffs=set()
for line in q.stdout.decode(errors='replace').splitlines():
    m=re.match(r'^(.+):(\d+): (.+)\.$',line)
    if not m:continue
    p,number,kind=m.groups()
    assert all(x.strip() in {'trailing whitespace','new blank line at EOF','space before tab in indent'} for x in kind.split(',')),kind
    if p in payload:
        row=payload[p];assert row['sha256']==row['original_sha256']==a.sha(a.P/row['source_relative_path']),p
    else:
        assert p.startswith((a.CAT/'code_changes').as_posix()+'/') and p.endswith('.diff'),p
        diffs.add(p)
    warnings[kind]+=1
result=dict(passed=True,base_commit=a.BASE,branch='main',staged_files=len(paths),staged_bytes=total,all_additive=True,exact_expected_scope=True,git_blobs_match_reviewed_files=True,whitespace_warnings=dict(warnings),generated_diff_files_with_context_whitespace=len(diffs),whitespace_disposition='Pre-existing frozen-source whitespace and unified-diff context preserved; no global normalization.',new_solves=0)
a.write(a.P/'artifacts/github_session_20261104_precommit.json',result)
print(json.dumps(result))
