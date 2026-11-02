"""Record completed human/model visual inspection and prepare two authorized saves."""
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z40_20261102_v1';A=P/'artifacts/axis_z40_20261102_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
figs=[R/'output'/n for n in ['geometry_3d.png','yoke_connection_detail.png','lower_row_detail.png','field_final_detail.png','field_sections.png','residual_sections.png','geometry_sections.png','optimization_progress.png']]+[A/'center_axis_field_gradient.png']
pdf=R/'output/pdf/magnet_optimization_ROI40_report.pdf';pages=list((R/'tmp/pdf_qa').glob('page-*.png'));assert len(pages)==7
q=dict(utc=datetime.now(timezone.utc).isoformat(),passed=True,actual_pixels_viewed=True,pdf_pages_viewed=list(range(1,8)),pdf_renderer='Poppler110dpi',
 checks=['Japanese text and glyphs readable; no clipped body/table content or overlapping report objects','All report figures embedded;7pages','Actual96prisms,29angles,ROI40,1mm upper slits and3mm continuous base match adopted geometry','Field and residual planes have units,coordinates,and correct final values','Axis all-air2-100mm,ROI38.5-41.5mm;direct|B| derivative;nearfield uncertainty explicitly shown','No further numerical solves for axis figures'],
 files=[dict(path=str(p),bytes=p.stat().st_size,sha256=sha(p)) for p in [*figs,pdf]],
 screenshot_files=[str(p) for p in sorted(pages)])
write(R/'validation/visual_QA.json',q)
c=read(R/'output/pdf_creation.json');c.update(render_QA_pending=False,render_QA_passed=True,render_QA_record=str(R/'validation/visual_QA.json'));write(R/'output/pdf_creation.json',c)
request=dict(uploads=[dict(local_path=str(pdf),purpose='create_library_file',library_artifact_type='report'),dict(local_path=str(A/'center_axis_field_gradient.png'),purpose='create_library_file',library_artifact_type='image')])
for row in request['uploads']:assert Path(row['local_path']).is_absolute() and Path(row['local_path']).is_file()
write(R/'tmp/library_transfer_current/upload_request.json',request)
print(json.dumps(dict(visual_QA_passed=True,pdf_pages=7,upload_file_count=2,pdf_bytes=pdf.stat().st_size)))
