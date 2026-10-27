"""Local lightweight packaging. No upload, Git, or numerical recomputation."""
from pathlib import Path
import hashlib,json,zipfile,datetime
R=Path(__file__).resolve().parents[1]
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def main():
 manifest=R/'artifact_manifest.json';archive=R/'fixedROI_z44_lightweight.zip'
 allowed={'.py','.json','.jsonl','.csv','.md','.txt','.png','.pdf'}
 files=[]
 for folder in ['code','config','reference','results','plots']:
  files.extend(p for p in (R/folder).rglob('*') if p.is_file() and p.suffix.lower() in allowed and '__pycache__' not in p.parts)
 files.extend([R/'README.md',R/'report_fixedROI_z44.pdf'])
 files=sorted(set(files))
 assert all(p.exists() for p in files)
 records=[{'path':p.relative_to(R).as_posix(),'bytes':p.stat().st_size,'sha256':digest(p)} for p in files]
 raw=[p for p in R.rglob('*') if p.is_file() and p.suffix.lower() in {'.sol','.npz','.vol'}]
 excluded=[{'path':str(p),'bytes':p.stat().st_size,'sha256':digest(p),'in_lightweight_archive':False} for p in raw]
 payload={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':records,'generated_raw_files_local_only':excluded,
          'readonly_mesh_and_initial_solution_dependencies':'config/large_readonly_dependencies.json;validation_mesh_sources.json;continuation_source_hashes.json',
          'raw_data_backup_complete':False,'originals_not_moved_or_deleted':True,'git_commit_or_push_performed':False}
 manifest.write_text(json.dumps(payload,indent=2)+'\n',encoding='utf8')
 with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for p in files+[manifest]:z.write(p,p.relative_to(R).as_posix())
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  for rec in records:assert hashlib.sha256(z.read(rec['path'])).hexdigest()==rec['sha256']
 result={'archive':str(archive),'bytes':archive.stat().st_size,'sha256':digest(archive),'payload_file_count':len(files)+1,
         'excluded_generated_raw_file_count':len(raw),'excluded_generated_raw_bytes':sum(p.stat().st_size for p in raw),
         'zip_CRC_verified':True,'all_payload_hashes_match':True}
 (R/'archive_verification.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps(result))
if __name__=='__main__':main()
