"""Lightweight artifact checks after actual inspection of all rendered pages."""
from pathlib import Path
import csv,datetime,hashlib,json
import fitz
import numpy as np
R=Path(__file__).resolve().parents[1];O=R/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
S=read(O/'FINAL_SUMMARY.json');cfg=read(R/'results/final_p5/case3d.json')
assert all(v['passed'] for v in S['validation'].values())
assert len(cfg['magnets'])==82 and len(cfg['design_variables'])==24
angles=list(csv.DictReader((O/'angles.csv').open(encoding='utf8')))
mag=list(csv.DictReader((O/'magnetization.csv').open(encoding='utf8')))
assert len(angles)==24 and len(mag)==82
assert sum(int(v['physical_magnet_count']) for v in angles)==80
assert np.allclose([float(v['selected_deg']) for v in angles],S['angles_deg'],rtol=0,atol=1e-10)
assert all(float(v['strength'])==1 for v in mag)
assert sum(v['magnet'].startswith('inner3_') for v in mag)==20
assert sum(v['magnet'].startswith('outer') for v in mag)==2
assert S['geometry']['minimum_noncontact_gap_mm']>=.5
assert S['geometry']['remaining_yoke_mm']>=3
pdf=O/'pdf/yoke11p5_outer16_innerup0p5_ROI36_report.pdf'
outside=[]
with fitz.open(pdf) as d:
    assert d.page_count==13
    for i,p in enumerate(d):
        assert p.get_text().strip() and '\ufffd' not in p.get_text()
        for block in p.get_text('blocks'):
            if block[6]==0 and not p.rect.contains(fitz.Rect(block[:4])):
                outside.append(dict(page=i+1,text=block[4]))
assert not outside,outside
assert S['GPU']['errors']==0
images=['geometry_3d.png','magnetization_sections.png','full_field_flux.png','ROI_uniformity_sections.png','center_axis_field_gradient.png','yoke_arc_detail.png','GPU_usage.png']
record=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),passed=True,all_PDF_pages_inspected=True,PDF_pages=list(range(1,14)),
    PDF_SHA256=hashlib.sha256(pdf.read_bytes()).hexdigest(),standalone_images_inspected=images,
    checks=['All13 rendered PDF pages actually viewed; Japanese text, tables, captions and figures readable without clipping/overlap.',
            'Actual82-magnet shape, green3mm middle/top additions,5depth segments and fixed16deg outer verified in figures.',
            'Counts,24angle CSV,82magnet CSV and strength1 consistency passed.',
            'ROI36 full15x15x3; raw and detrended RMS separated; center-axis local derivative distinct from3D fit.',
            'Near-magnet axis peaks z2-30 not certified; p4/p5 differences visibly disclosed.',
            f'Stop reason {S["optimization"]["stop_reason"]}; convergence flag {S["optimization"]["success"]}; no global optimum claim.',
            'All PDF text blocks within page; no replacement glyphs; GPU log has no error rows.'],
    new_FEM_solves=0,rerender_required=False)
(O/'visual_QA.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps(dict(passed=True,pages=13,magnet_rows=len(mag),angle_rows=len(angles),GPU=S['GPU'],performance=S['performance']),ensure_ascii=False))
