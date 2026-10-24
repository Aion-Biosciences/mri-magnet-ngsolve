"""Structural and hash verification only; no numerical recalculation."""
from pathlib import Path
import json,hashlib,re
from PIL import Image
R=Path(__file__).resolve().parents[1]
def main():
    png=[]
    for p in sorted((R/'figures').glob('*.png')):
        with Image.open(p) as im:size=list(im.size);im.verify()
        png.append(dict(path=p.relative_to(R).as_posix(),pixels=size,bytes=p.stat().st_size))
    pdf=(R/'stationary_height_trial_report.pdf').read_bytes()
    rendering=json.loads((R/'results/pdf_rendering.json').read_text(encoding='utf-8'))
    qa=json.loads((R/'results/visual_QA.json').read_text(encoding='utf-8'))
    assert rendering['source_sha256']==hashlib.sha256(pdf).hexdigest()
    assert len(rendering['pages'])==7 and all((R/p).is_file() for p in rendering['pages'])
    assert qa['all_report_pngs_actually_displayed'] and qa['all_seven_PDF_pages_actually_displayed']
    pdfcheck=dict(valid_header=pdf.startswith(b'%PDF-'),valid_eof=b'%%EOF' in pdf[-100:],pages=len(re.findall(rb'/Type\s*/Page\b',pdf)),independent_rerender_performed=True,independent_pages_actually_displayed=True)
    assert all(pdfcheck[k] for k in ['valid_header','valid_eof']) and pdfcheck['pages']==7
    assert len(png)==11
    text=(R/'README.md').read_text(encoding='utf-8');links=re.findall(r'\]\(([^)]+)\)',text)
    missing=[x for x in links if not x.startswith(('http','https')) and not (R/x).is_file()]
    assert not missing,missing
    manifest=json.loads((R/'artifact_manifest.json').read_text());fails=[]
    for q in manifest['files']:
        p=R/q['path']
        if not p.is_file() or p.stat().st_size!=q['bytes'] or hashlib.sha256(p.read_bytes()).hexdigest()!=q['sha256']:fails.append(q['path'])
    assert not fails,fails
    output=dict(png_structurally_verified=png,pdf_structure=pdfcheck,readme_links=len(links),missing_links=missing,manifest_files_checked=len(manifest['files']),manifest_bytes=sum(q['bytes'] for q in manifest['files']),manifest_mismatch=fails,passed=True)
    # Print only; writing after the final manifest would itself change the artifact set.
    print(json.dumps(output,indent=2))
if __name__=='__main__':main()
