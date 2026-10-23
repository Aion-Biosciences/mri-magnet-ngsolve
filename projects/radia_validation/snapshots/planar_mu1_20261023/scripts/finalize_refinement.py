"""Verify saved bounded-extension outputs and write final local manifests."""
import ast,datetime,hashlib,json,pathlib,re
ROOT=pathlib.Path(__file__).resolve().parents[1];ADD=ROOT/'refinement_20261023'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False),encoding='utf-8')
summary=read(ADD/'results/summary.json');assert summary['status']=='COMPLETED_BOUNDED_REFINEMENT'
assert summary['new_FEM']['nonlinear_history'][-1]['relative_residual']<1e-10
assert summary['new_Radia']['nonlinear_residual']<1e-7
assert all(r['matches_saved_metrics'] for r in summary['saved_array_checks'])
source=[]
for manifest,base in [(ROOT/'metadata/source_manifest.json',ROOT),(ADD/'metadata/source_manifest.json',ADD)]:
    for row in read(manifest):
        ok=sha(pathlib.Path(row['source']))==row['sha256']==sha(base/row['copy']);assert ok;source.append({'source':row['source'],'sha256':row['sha256'],'unchanged':True})
scripts=[]
for p in sorted((ROOT/'scripts').glob('*.py')):
    ast.parse(p.read_text(encoding='utf-8'));scripts.append({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'AST_valid':True})
links=[]
for target in re.findall(r'\]\(([^)]+)\)',(ADD/'REFINEMENT_REPORT.md').read_text(encoding='utf-8')):
    if '://' not in target:
        assert (ADD/target).is_file(),target;links.append({'path':target,'exists':True})
for r in summary['resources']:
    assert r['termination_reason'] is None
    if r['mode']=='fem':
        assert r['exit_code']==1
        recovery=read(ADD/'metadata/FEM_output_recovery.json');assert recovery['status']=='RECOVERED_WITHOUT_RESOLVE'
        log=(ADD/'runs'/r['run_id']/'run.log').read_text();assert 'TypeError: Object of type ndarray is not JSON serializable' in log
    else:assert r['exit_code']==0
identity=read(ADD/'metadata/library_save.json');assert identity['status']=='saved'
check={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_files':source,'scripts':scripts,'report_links':links,
       'solves_completed':True,'nonlinear_stopping_met':True,'mesh_convergence_certified':False,
       'FEM_final_console_error':'Recovered from complete saved outputs without a second solve',
       'figure':{'file':'figures/refinement_trend.png','bytes':(ADD/'figures/refinement_trend.png').stat().st_size,'sha256':sha(ADD/'figures/refinement_trend.png'),'visually_checked':True,'library_file_id':identity['library_file_id'],
                 'library_saved':True,'local_xattrs_applied':False,'reason':'Official helper cannot use os.setxattr on Windows; no alternate transfer or duplicate upload.'}}
save(ADD/'metadata/final_check.json',check)
save(ROOT/'metadata/current_status.json',{'status':'COMPLETED_BOUNDED_REFINEMENT','report':'refinement_20261023/REFINEMENT_REPORT.md','summary':'refinement_20261023/results/summary.json','prior_report':'COMPARISON_REPORT.md','library_file_id':identity['library_file_id']})
files=[]
for p in sorted(ADD.rglob('*')):
    if p.is_file() and p!=ADD/'metadata/artifact_manifest.json':files.append({'path':str(p.relative_to(ADD)),'bytes':p.stat().st_size,'sha256':sha(p)})
save(ADD/'metadata/artifact_manifest.json',{'utc':check['utc'],'files':files,'script_hashes':scripts})
print(json.dumps({'additional_files_hashed':len(files),'source_files_unchanged':len(source),'report_links_valid':len(links),'scripts_parsed':len(scripts),'library_file_id':identity['library_file_id']},indent=2))
