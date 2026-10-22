"""Existing report Python: PDF assembly, readable previews, then reviewed ZIP/hash verification."""
import argparse,datetime,hashlib,json,zipfile,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,q):(R/p).write_text(json.dumps(q,indent=2,ensure_ascii=False),encoding='utf-8')
def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def prepare():
    import pymupdf
    from PIL import Image
    save('config/report_environment.json',dict(python=sys.version,executable=sys.executable,
        pymupdf=pymupdf.__version__,Pillow=Image.__version__))
    output=R/'A60_z7p5_ROI10_report.pdf'
    assert not output.exists(),'Review an existing PDF before overwriting'
    document=pymupdf.open()
    for name in ['summary_page.pdf','z7p5_optimization_core.pdf','A60_z7p5_ROI10_Bnorm.pdf']:
        with pymupdf.open(R/name) as source:document.insert_pdf(source)
    document.save(output);document.close()
    records=[]
    with pymupdf.open(output) as pdf:
        assert pdf.page_count==8
        for i,page in enumerate(pdf):
            target=R/'review'/f'report_page_{i+1:02d}.png'
            page.get_pixmap(matrix=pymupdf.Matrix(1.2,1.2),alpha=False).save(target)
            blocks=[b for b in page.get_text('blocks') if len(b)>6 and b[6]==0]
            overflow=[b[:4] for b in blocks if b[0]<-1 or b[1]<-1 or b[2]>page.rect.width+1 or b[3]>page.rect.height+1]
            records.append(dict(page=i+1,text_chars=len(page.get_text()),out_of_page_text_blocks=overflow,render=str(target)))
            assert not overflow,(i,overflow)
    png=[]
    for path in sorted((R/'figures').glob('*.png')):
        with Image.open(path) as im:im.verify()
        with Image.open(path) as im:png.append(dict(path=str(path),size=im.size,bytes=path.stat().st_size))
    save('results/artifact_machine_review.json',dict(passed=True,pdf_pages=records,png_files=png,visual_review_pending=True,utc=utc()))
    print(json.dumps(dict(pdf=str(output),pages=8,figures=len(png),renders=str(R/'review'))))
def finalize():
    review=read('results/visual_review.json');assert review['passed'] and review['actually_displayed']
    assert read('results/accuracy_validation.json')['complete']
    assert read('results/optimizer_result.json')['actual_iterations']<=30
    assert read('control/pipeline_state.json')['active'] is False
    assert not (R/'control/solver_active.lock').exists()
    meta=read('results/plot_metadata.json')
    assert sha(R/'results/base_mesh/mesh.vol')==meta['source_SHA256']['mesh.vol']
    assert sha(R/'results/final_cold.sol')==meta['source_SHA256']['solution.sol']
    provenance=read('reference/source_copy_manifest.json')
    assert all(sha(Path(q['source']))==q['sha256'] for q in provenance['copied_files'])
    status=read('results/status.json');status.update(stage='complete',substage='saved_and_visually_reviewed',updated_utc=utc(),
        artifacts_complete=True,visual_review_complete=True,repository_imported=False,commit_push_performed=False)
    save('results/status.json',status)
    files=[]
    exclude={'checksums_manifest.json','delivery_integrity.json','A60_z7p5_ROI10_light.zip'}
    for p in sorted(R.rglob('*')):
        if not p.is_file() or p.name in exclude or any(v in p.parts for v in ['.mplconfig','__pycache__','review']):continue
        files.append(dict(path=p.relative_to(R).as_posix(),bytes=p.stat().st_size,sha256=sha(p)))
    save('checksums_manifest.json',dict(utc=utc(),run=str(R),files=files,
        excludes=['self','ZIP and its integrity receipt','rendered review previews','.mplconfig/__pycache__'],
        raw_arrays_mesh_solutions_retained_locally=True))
    allowed_roots={'code','config','reference','figures'}
    chosen=[]
    for q in files:
        p=Path(q['path'])
        if p.suffix.lower() in ['.sol','.vol','.npz','.npy','.zip','.lock']:continue
        if p.parts[0] in allowed_roots or p.suffix.lower() in ['.json','.jsonl','.csv','.md','.pdf','.log','.txt']:
            chosen.append(q)
    chosen.append(dict(path='checksums_manifest.json',bytes=(R/'checksums_manifest.json').stat().st_size,sha256=sha(R/'checksums_manifest.json')))
    target=R/'A60_z7p5_ROI10_light.zip'
    assert not target.exists(),'Do not replace an existing delivered archive'
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for q in chosen:z.write(R/q['path'],q['path'])
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(chosen)==len(set(z.namelist()))
        assert all(hashlib.sha256(z.read(q['path'])).hexdigest()==q['sha256'] for q in chosen)
    assert all(sha(R/q['path'])==q['sha256'] for q in files)
    receipt=dict(passed=True,utc=utc(),manifest_files=len(files),ZIP_files=len(chosen),
        ZIP=str(target),ZIP_bytes=target.stat().st_size,ZIP_sha256=sha(target),
        report=str(R/'A60_z7p5_ROI10_report.pdf'),report_bytes=(R/'A60_z7p5_ROI10_report.pdf').stat().st_size,
        original_sources_unchanged=len(provenance['copied_files']),
        no_repository_copy=True,no_commit_push=True,no_Library_or_external_transfer=True)
    save('delivery_integrity.json',receipt);print(json.dumps(receipt,indent=2))
if __name__=='__main__':
    mode=argparse.ArgumentParser();mode.add_argument('phase',choices=['prepare','finalize']);args=mode.parse_args()
    prepare() if args.phase=='prepare' else finalize()
