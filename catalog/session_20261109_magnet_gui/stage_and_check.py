"""Stage only this session and verify staged payload and publication hygiene."""
from pathlib import Path
import collections, datetime, hashlib, json, re, subprocess
from prepare_archive import ROOT, CAT, SNAP, SOURCE, scan, dump, sha

def git(*args, **kwargs):
    return subprocess.run(['git',*args], cwd=ROOT, check=True, **kwargs)

def main():
    rows=json.loads((CAT/'source_copies.json').read_text(encoding='utf8'))
    payload={r['repository_path']:r for r in rows}
    explicit=[ROOT/'README.md',ROOT/'projects/magnet_3d/README.md',SNAP/'README.md',SNAP/'AGENTS.md']
    explicit += [p for p in CAT.iterdir() if p.is_file()]
    explicit += [ROOT/p for p in payload]
    for p in explicit: scan(p)
    links=re.findall(r'\]\(([^)]+)\)',(SNAP/'README.md').read_text(encoding='utf8'))
    assert all((SNAP/link).is_file() for link in links)
    rels=sorted(p.relative_to(ROOT).as_posix() for p in explicit)
    git('add','-f','--pathspec-from-file=-','--pathspec-file-nul',input=('\0'.join(rels)+'\0').encode('utf8'),stdout=subprocess.PIPE)
    result=subprocess.run(['git','-c','core.whitespace=cr-at-eol','diff','--cached','--check'],cwd=ROOT,capture_output=True,text=True,encoding='utf8')
    warnings={}
    for line in result.stdout.splitlines():
        m=re.match(r'(.+?):(\d+): (.*)',line)
        if m:
            path,number,msg=m.groups()
            assert path in payload,(path,msg)
            warnings[path]=warnings.get(path,0)+1
    assert result.returncode in (0,2) and (result.returncode==0 or warnings), result.stdout
    index=git('ls-files','-s','-z',stdout=subprocess.PIPE).stdout
    staged_blobs={}
    for entry in index.decode('utf8').split('\0'):
        if not entry:continue
        meta,p=entry.split('\t',1)
        staged_blobs[p]=meta.split()[1]
    for p,row in payload.items():
        original=Path(row['source']);data=original.read_bytes()
        assert hashlib.sha256(data).hexdigest()==row['SHA256']
        assert original.stat().st_mtime_ns==row['mtime_ns']
        blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
        assert staged_blobs[p]==blob,p
    changed=git('diff','--cached','--name-only','-z',stdout=subprocess.PIPE).stdout.decode('utf8').strip('\0').split('\0')
    assert set(changed)==set(rels),(set(changed)-set(rels),set(rels)-set(changed))
    report=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),payload_files=len(payload),
        staged_files_before_this_report=len(changed),secret_pattern_hits=0,README_links_verified=len(links),
        staged_blobs_match_originals=True,source_bytes_and_timestamps_preserved=True,
        diff_check_exit_code=result.returncode,whitespace_warning_count=sum(warnings.values()),warning_files=warnings,
        all_whitespace_warnings_are_exact_source_copies=True,new_authored_content_whitespace_warnings=0,
        explanation='Historical source trailing whitespace is preserved byte-for-byte. No frozen or original content was reformatted.',
        GitHub_Actions_workflow_files=git('ls-files','.github/workflows',stdout=subprocess.PIPE,text=True).stdout.splitlines())
    dump(CAT/'git_checks.json',report)
    git('add','--',(CAT/'git_checks.json').relative_to(ROOT).as_posix())
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
