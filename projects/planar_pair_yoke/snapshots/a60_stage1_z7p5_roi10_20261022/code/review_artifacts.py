"""Combine the report and color-field PDFs, render all pages for actual review."""
from pathlib import Path
import json
import pymupdf as fitz
from PIL import Image
R=Path(__file__).resolve().parents[1]
def main():
    out=R/'review';out.mkdir(exist_ok=True)
    document=fitz.open()
    for name,n in [('inner_return_optimization_core.pdf',4),('A60_inner_return_ROI10_Bnorm.pdf',2)]:
        with fitz.open(R/name) as source:
            assert len(source)==n;document.insert_pdf(source)
    assert len(document)==6
    document.save(R/'A60_inner_return_ROI10_optimization_report.pdf',garbage=4,deflate=True)
    page_records=[];thumbnails=[]
    for i,page in enumerate(document):
        pix=page.get_pixmap(matrix=fitz.Matrix(1.4,1.4),alpha=False)
        path=out/f'pdf_page_{i+1}.png';pix.save(path)
        im=Image.open(path).convert('RGB');im.thumbnail((960,720));thumbnails.append(im)
        page_records.append(dict(page=i+1,width=pix.width,height=pix.height,text_characters=len(page.get_text())))
    sheet=Image.new('RGB',(1920,2160),'#ffffff')
    for i,im in enumerate(thumbnails):sheet.paste(im,((i%2)*960,(i//2)*720))
    sheet.save(out/'pdf_contact_sheet.png')
    png=[]
    for path in sorted((R/'figures').glob('*.png')):
        with Image.open(path) as im:
            im.load();png.append(dict(name=path.name,width=im.width,height=im.height,bytes=path.stat().st_size))
    assert len(png)==6
    record=dict(PDF_pages=page_records,PNG_files=png,decoding_passed=True,visual_inspection_pending=True)
    (R/'results/artifact_review.json').write_text(json.dumps(record,indent=2))
    print(json.dumps(record))
if __name__=='__main__':main()

