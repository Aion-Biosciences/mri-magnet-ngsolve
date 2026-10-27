"""Assemble the visually reviewed scientific PNG figures without recomputation."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
HERE=Path(__file__).resolve().parent
out=HERE/'field_visualizations.pdf'
c=canvas.Canvas(str(out),pagesize=A4,pageCompression=1)
c.setTitle('Validated left-initialized final field | 32 inner magnets | ROI z50')
c.setAuthor('Codex - scientific postprocessing of saved FE data')
w,h=A4
for i,stem in enumerate(['gradient_magnitude','flux_density_streamlines'],1):
    top=HERE/'figures'/(stem+'_whole.png'); bottom=HERE/'figures'/(stem+'_ROI.png')
    for img,x,y,width,height in [(top,15,260,w-30,565),(bottom,15,35,w-30,224)]:
        c.drawImage(ImageReader(str(img)),x,y,width=width,height=height,preserveAspectRatio=True,anchor='c')
    c.setFont('Helvetica',7)
    c.drawString(22,18,'Saved 2D field only. No EC2 restart, new optimization, or model change. See verification.json for checks.')
    c.drawRightString(w-22,18,f'{i}/2')
    c.showPage()
c.save()
print(out)
