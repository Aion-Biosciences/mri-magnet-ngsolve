"""Read-only verification of results and original sources; write local manifests."""
import ast,datetime,hashlib,json,pathlib,re
ROOT=pathlib.Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
script_checks=[]
for p in sorted((ROOT/'scripts').glob('*.py')):
    ast.parse(p.read_text(encoding='utf-8'),filename=str(p));script_checks.append({'path':str(p.relative_to(ROOT)),'AST_valid':True,'sha256':sha(p)})
originals=read(ROOT/'metadata/source_manifest.json');integrity=[]
for row in originals:
    valid=sha(pathlib.Path(row['source']))==row['sha256']==sha(ROOT/row['copy']);assert valid
    integrity.append({'source':row['source'],'sha256':row['sha256'],'unchanged':valid})
report=(ROOT/'COMPARISON_REPORT.md').read_text(encoding='utf-8');links=[]
for target in re.findall(r'\]\(([^)]+)\)',report):
    if '://' not in target:
        exists=(ROOT/target).is_file();assert exists,target;links.append({'target':target,'exists':exists})
runs=[]
for run in sorted((ROOT/'runs').iterdir()):
    if not run.is_dir():continue
    result=read(run/'result.json');proc=read(run/'process.json');assert result['status']=='completed' and proc['exit_code']==0 and proc['termination_reason'] is None
    runs.append({'id':run.name,'status':result['status'],'exit_code':proc['exit_code'],'wall_s':proc['elapsed_process_wall_s']})
assert sha(ROOT/'scripts/fem_backend.py')==sha(ROOT/'metadata/historical_scripts/fem_backend_postrun_verified.py')
check={'checked_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scripts':script_checks,'originals':integrity,'report_links':links,'runs':runs,
       'no_active_run_launched_by_this_verification':True,'material_summary_correction':'Use results/material_audit_corrected.json for the two scalar-CF shape corrections; original run retained.',
       'post_run_edits':'Only local reporting/monitor scripts. audit_saved_material.py scalar CF output flattened after saved-array audit; no physics solution changed. Launcher now accepts the material-audit entry point.'}
save(ROOT/'metadata/final_check.json',check)
files=[]
for p in sorted(ROOT.rglob('*')):
    if not p.is_file() or p==ROOT/'metadata/execution_manifest.json':continue
    files.append({'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':sha(p)})
save(ROOT/'metadata/execution_manifest.json',{'created_utc':check['checked_utc'],'files':files,'scope':'This comparison folder only; independent environment package inventory is in ../radia_validation_20261023/results/probe.json.'})
print(json.dumps({'files_hashed':len(files),'scripts_parsed':len(script_checks),'original_files_verified':len(integrity),'report_links_checked':len(links),'runs':runs},indent=2))
