"""Lightweight artifact checks and manifest. No NGSolve import or solver invocation."""
import ast,csv,hashlib,json,re
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
syntax=[]
for p in (ROOT/'scripts').glob('*.py'):
    ast.parse(p.read_text(encoding='utf-8'),filename=str(p));syntax.append(p.name)
jsons=list((ROOT/'results').rglob('*.json'))
for p in jsons:read(p)
links=[]
for ref in re.findall(r'\[[^\]]*\]\(([^)]+)\)',(ROOT/'README.md').read_text(encoding='utf-8')):
    if not ref.startswith(('https://','http://')):
        assert (ROOT/ref).exists(),ref
        links.append(ref)
png=ROOT/'figures/production_cpu_profile.png';pdf=ROOT/'figures/production_cpu_profile.pdf'
assert png.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
assert pdf.read_bytes().startswith(b'%PDF-') and b'%%EOF' in pdf.read_bytes()[-100:]
with (ROOT/'results/benchmark_comparison.csv').open(newline='',encoding='utf-8') as f:rows=list(csv.DictReader(f))
assert len(rows)==11
source=read(ROOT/'source_baseline.json');sp=Path(source['source'])
assert all((sp/f['path']).is_file() and sha(sp/f['path'])==f['sha256'] for f in source['files'])
now=datetime.now(timezone.utc).isoformat()
save(ROOT/'status.json',{'updated_utc':now,'stage':'completed','numerical_benchmarks_complete':True,'active_owned_numerical_sessions':0,
    'completed_numerical_sessions':[17656,33246,47969,85326,57633,66824,60469,11109],
    'execution_evidence':'Every listed owned exec session returned exit code 0. No optimizer started; no further numeric runs scheduled.',
    'optimization_iterations_started':0,'source_files_hash_verified':len(source['files']),
    'report':'README.md','GPU_numerics_run':False,'cloud_instances_started':0,'external_files_sent':0,'git_mutations':0,
    'permission_denials':[],'limitations':['Current NGSolve CUDA/MPI build flags disabled; GPU API uses host backend.',
    'Native JIT wrapper targets missing paths; compiler/JIT not invoked.',
    '3D depth/ROI/boundary inputs not finalized; no 3D solve.',
    'Git status read returned work-tree error; HEAD read directly and 338 source hashes independently verified.']})
save(ROOT/'results/artifact_checks.json',{'utc':now,'AST_parse_pass':syntax,'JSON_parse_count':len(jsons),'local_report_links_checked':links,
    'benchmark_CSV_rows':len(rows),'original_source_hashes_match':len(source['files']),
    'PNG_signature_ok':True,'PDF_header_EOF_ok':True,
    'visual_review':'production_cpu_profile.png displayed with view_image; legend, units, 1/8 thread timings, memory distinction and caveats readable; no overlaps or clipping observed.',
    'scope':'Artifact/data checks only; no solver, optimization, installation, upload or Git operation.'})
files=[]
for p in sorted(ROOT.rglob('*')):
    if p.is_file() and p.name!='artifact_manifest.json':
        files.append({'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)})
save(ROOT/'artifact_manifest.json',{'created_utc':now,'files':files,'total_files':len(files),'total_bytes':sum(x['bytes'] for x in files),
    'scope':'Local investigation files, including copied inputs and benchmark states; original run remains separately preserved.'})
print(json.dumps({'stage':'completed','artifact_files':len(files),'artifact_bytes':sum(x['bytes'] for x in files),
    'source_hashes_match':len(source['files']),'numerical_sessions_active':0,'AST_scripts':len(syntax),'report_links_checked':len(links)},indent=2))

