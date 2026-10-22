"""Render the generated PDF and check page/text/image bounds; no field evaluation.
Human/model image inspection is still required before visual_review.json is written.
"""
import json,hashlib
from pathlib import Path
import pymupdf
from PIL import Image
R=Path(__file__).resolve().parents[1]
out=R/'review';out.mkdir(exist_ok=True)
p=R/'figures/stage2_optimization_report.pdf';doc=pymupdf.open(p);assert len(doc)==7
page_checks=[]
for i,page in enumerate(doc):
    words=page.get_text('words')
    outside=[w for w in words if w[0]<-.5 or w[1]<-.5 or w[2]>page.rect.width+.5 or w[3]>page.rect.height+.5]
    pix=page.get_pixmap(matrix=pymupdf.Matrix(1.2,1.2),alpha=False);name=f'page_{i+1:02d}.png';pix.save(out/name)
    page_checks.append(dict(page=i+1,width=page.rect.width,height=page.rect.height,words=len(words),text_outside_page=outside,rendered_file=name))
    assert not outside,(i,outside)
names=json.loads((R/'results/figure_metadata.json').read_text())['figures'];pngs=[]
for name in names:
    path=R/'figures'/f'{name}.png'
    with Image.open(path) as image:
        image.verify()
    with Image.open(path) as image:
        pngs.append(dict(name=name,size=list(image.size),mode=image.mode,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
result=dict(passed=True,PDF_pages=page_checks,PNG_files=pngs,visual_inspection_still_required=True)
(R/'results/render_checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(dict(pages=len(doc),PNGs=len(pngs),text_outside_page=0,render_path=str(out))))

