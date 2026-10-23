"""Check local artifacts, record explicit limits, and bundle the fixed-design evaluator."""
import ast,json,hashlib,re,zipfile
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
FINAL='depth60_boundary480_p4'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,obj):p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def main():
    scripts=list((ROOT/'code').glob('*.py'))
    for p in scripts:ast.parse(p.read_text(encoding='utf-8'))
    jsons=list(ROOT.rglob('*.json'))
    for p in jsons:read(p)
    images=[]
    for p in (ROOT/'figures').rglob('*.png'):
        with Image.open(p) as im:
            dims=im.size;im.verify()
        images.append({'path':p.relative_to(ROOT).as_posix(),'pixels':dims,'bytes':p.stat().st_size})
    pdfs=[]
    for p in ROOT.rglob('*.pdf'):
        b=p.read_bytes();assert b.startswith(b'%PDF') and b.rstrip().endswith(b'%%EOF')
        count=len(re.findall(rb'/Type\s*/Page\b',b));assert count>0
        pdfs.append({'path':p.relative_to(ROOT).as_posix(),'page_objects':count,'bytes':len(b)})
    assert next(p['page_objects'] for p in pdfs if p['path']=='3D_evaluation_report.pdf')==9
    checks={'utc':datetime.now(timezone.utc).isoformat(),'Python_syntax_files':len(scripts),'JSON_files_read':len(jsons),'PNG_structure_checked':images,'PDF_structure_checked':pdfs,
      'visual_inspection':'All six scientific PNGs and all three report-text page source images viewed. Labels, scales, magnet directions and ROI checked.',
      'independent_PDF_render':{'action':'Run code/render_report_pdf.ps1 using Windows.Data.Pdf','target':'3D_evaluation_report.pdf','outcome':'denied by Windows PowerShell script execution policy before renderer execution','error':'PSSecurityException / UnauthorizedAccess: script execution is disabled on this system','settings_changed':False,'retried_or_bypassed':False,'remaining':'Independent PDF renderer inspection only; PDF structure and source page images checked.'},
      'workspace_dependencies_lookup':{'outcome':'unavailable','reason':'Codex dependency locator supports local threads only; no installation attempted'},
      'no_new_optimization':True,'no_GPU_or_MPI_execution':True,'no_external_transfer':True,'no_repo_write_or_push':True}
    write(ROOT/'results/artifact_checks.json',checks)
    diag=read(ROOT/'results'/('diagnostics_'+FINAL)/'diagnostics.json');r=read(ROOT/'runs'/FINAL/'result.json')
    write(ROOT/'status.json',{'utc':checks['utc'],'event':'complete','stage':'reports_and_integrity_checks_complete','final_run':FINAL,'numerical_workers':'Final and numerical validation solver sessions completed; two early setup/DOF-guard failures preserved. No optimizer was started. All owned workers have exited.','center_mT':diag['cross_model_comparison']['3D_center_mT'],'mean_mT':diag['central_section']['mean_T']*1000,'CV_ppm':diag['central_section']['CV_ppm'],'cold_total_s':r['total_Python_entry_wall_s'],'remaining_blocker':'Independent PDF rendering denied by Windows script policy; files generated and source pages visually checked.'})
    files=[p for p in ROOT.rglob('*') if p.is_file() and p.suffix not in ('.zip','.pyc') and p.name not in ('artifact_manifest.json','bundle_receipt.json')]
    manifest=[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(files)]
    write(ROOT/'artifact_manifest.json',{'utc':checks['utc'],'scope':'All local experiment files except ZIP, pyc, bundle receipt and this self-referential manifest','files':manifest})
    bundle=ROOT/'reproduction_bundle.zip'
    include=[]
    for p in files+[ROOT/'artifact_manifest.json']:
        rel=p.relative_to(ROOT)
        if rel.parts[0]=='runs':
            if p.name=='checkpoint.sol':continue
            if p.suffix in ('.sol','.vol','.npz') and rel.parts[1]!=FINAL:continue
        if rel.parts[0]=='figures' and p.suffix=='.npz':continue
        include.append(p)
    with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in include:z.write(p,p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(bundle) as z:
        assert z.testzip() is None
        names=set(z.namelist())
        for name in ['README.md','METHOD.md','config/case3d.json','code/evaluate3d.py',f'runs/{FINAL}/mesh.vol',f'runs/{FINAL}/potential.sol','inputs_2d/final_cold/mesh.vol','inputs_2d/final_cold/solution.sol']:assert name in names
    write(ROOT/'bundle_receipt.json',{'file':bundle.name,'bytes':bundle.stat().st_size,'sha256':sha(bundle),'entries':len(include),'CRC_check':'passed','scope':'Forward evaluator, input copies, chosen 3D and original 2D cold solution, reports, evidence, figures; auxiliary raw solutions excluded but preserved locally.'})
    print(json.dumps({'manifest_files':len(manifest),'total_local_MiB':sum(p['bytes'] for p in manifest)/1024**2,'bundle_MiB':bundle.stat().st_size/1024**2,'entries':len(include),'original_source_check':read(ROOT/'results/source_preservation.json')['original_files_checked'],'PDFs':pdfs,'remaining_blocker':checks['independent_PDF_render']},indent=2))
if __name__=='__main__':main()
