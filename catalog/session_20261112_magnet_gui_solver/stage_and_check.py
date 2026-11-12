"""Stage only this reviewed archive; never commit or push automatically."""
from pathlib import Path
import datetime,hashlib,json,re,subprocess
from prepare_archive import ROOT,CAT,SNAP,SOURCE,scan,sha,dump

def git(*args,**kwargs):return subprocess.run(['git',*args],cwd=ROOT,check=True,**kwargs)
def main():
 assert read_check()['passed'],'Final archive checks must pass first'
 existing=set(git('diff','--cached','--name-only','-z',capture_output=True).stdout.decode().strip('\0').split('\0'))-{''}
 rows=json.loads((CAT/'source_copies.json').read_text(encoding='utf8'));payload={r['repository_path']:r for r in rows}
 paths=[p for p in CAT.rglob('*') if p.is_file()]+[p for p in SNAP.rglob('*') if p.is_file()]+[ROOT/'projects/magnet_3d/README.md']
 for p in paths:
  assert p.stat().st_size<10*1024**2,p
  scan(p)
 links=re.findall(r'\]\(([^)]+)\)',(SNAP/'README.md').read_text(encoding='utf8'))
 assert all((SNAP/x).is_file() for x in links)
 rels=sorted(p.relative_to(ROOT).as_posix() for p in paths)
 assert existing<=set(rels),'Unrelated staged files require review'
 ignored=subprocess.run(['git','check-ignore','--no-index','--stdin','-z'],cwd=ROOT,input=('\0'.join(rels)+'\0').encode(),capture_output=True)
 assert ignored.returncode in (0,1)
 forced=set(ignored.stdout.decode().strip('\0').split('\0')) if ignored.stdout else set()
 assert all(p in payload and '/NGsolve_fast/gui/projects/' in p and p.endswith('.json') for p in forced),forced
 normal=[p for p in rels if p not in forced]
 git('add','--pathspec-from-file=-','--pathspec-file-nul',input=('\0'.join(normal)+'\0').encode(),capture_output=True)
 # Only explicitly reviewed immutable saved project JSON, not bulk ignored results.
 for p in sorted(forced):git('add','-f','--',p,capture_output=True)
 r=subprocess.run(['git','-c','core.whitespace=cr-at-eol','diff','--cached','--check'],cwd=ROOT,capture_output=True,text=True,encoding='utf8')
 warnings={}
 for line in r.stdout.splitlines():
  m=re.match(r'(.+?):(\d+): (trailing whitespace\.|new blank line at EOF\.|space before tab in indent\.)$',line)
  if m:
   path,number,msg=m.groups();is_raw_test_log=path.startswith(CAT.relative_to(ROOT).as_posix()+'/') and path.endswith('.log');assert path in payload or is_raw_test_log,(path,msg);warnings[path]=warnings.get(path,0)+1
 assert r.returncode in (0,2) and (r.returncode==0 or warnings)
 index=git('ls-files','-s','-z',capture_output=True).stdout;blobs={}
 for entry in index.decode().split('\0'):
  if entry:
   meta,path=entry.split('\t',1);blobs[path]=meta.split()[1]
 for p,row in payload.items():
  original=Path(row['source']);data=original.read_bytes()
  assert hashlib.sha256(data).hexdigest()==row['SHA256'] and original.stat().st_mtime_ns==row['mtime_ns']
  blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest();assert blobs[p]==blob,p
 staged=git('diff','--cached','--name-only','-z',capture_output=True).stdout.decode().strip('\0').split('\0')
 assert set(staged)==set(rels)
 report=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),payload_files=len(payload),staged_before_report=len(staged),
  source_bytes_and_timestamps_preserved=True,staged_blobs_match_originals=True,secret_pattern_hits=0,README_links_verified=len(links),
  explicitly_added_saved_projects=len(forced),diff_check_exit_code=r.returncode,whitespace_warning_count=sum(warnings.values()),
  whitespace_warning_files=warnings,all_whitespace_warnings_are_original_copies_or_raw_test_output=True,new_authored_whitespace_warnings=0,
  explanation='Original whitespace and raw test log output kept byte-for-byte. Only exact hashed saved project JSON files override their inherited GUI ignore rule.',
  GitHub_workflows=git('ls-files','.github/workflows',capture_output=True,text=True).stdout.splitlines())
 dump(CAT/'git_checks.json',report);git('add','--',(CAT/'git_checks.json').relative_to(ROOT).as_posix(),capture_output=True)
 print(json.dumps({k:v for k,v in report.items() if k!='whitespace_warning_files'},indent=2))
def read_check():return json.loads((CAT/'archive_checks.json').read_text(encoding='utf8'))
if __name__=='__main__':main()
