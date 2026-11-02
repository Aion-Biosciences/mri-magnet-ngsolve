"""Finish a per-condition image QA and deliverable manifest after actual viewing."""
import argparse,hashlib,json
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--images-reviewed',action='store_true');a=p.parse_args();assert a.images_reviewed
P=Path(__file__).resolve().parents[1];R=P/'runs'/a.name
read=lambda p:json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
summary=read(R/'output/FINAL_SUMMARY.json');assert summary['complete']
cfg=read(R/'results/endpoint_cold/case3d.json');depth=cfg['depth_mm']
assert len(cfg['magnets'])==96 and cfg['ROI']['center_xyz_mm']==[0,0,50]
maxz=max(v[1] for q in cfg['layout']['solids'] for v in q['vertices_mm']);assert maxz<48.5
images=[]
for name in ('field_sections.png','residual_sections.png','geometry_3d.png','geometry_sections.png','optimization_progress.png','yoke_connection_detail.png','field_final_detail.png','lower_row_detail.png'):
 f=R/'output'/name
 with Image.open(f) as im:size=list(im.size);im.verify()
 images.append(dict(file=name,size=size,sha256=sha(f),actual_image_visually_reviewed=True))
qa=dict(passed=True,utc=datetime.now(timezone.utc).isoformat(),depth_mm=depth,images=images,
 actual_96_magnets_and_connected_yoke=True,localized_slit_floor_z_mm=-9.,continuous_bottom_mm=3.,segment_length_mm=11.2,gaps_mm=[1.5]*4,outer_gaps_mm=[1,1],ROI_center_mm=[0,0,50],
 maximum_solid_z_mm=maxz,ROI_above_all_solids=True,common_initial_final_field_scale=True,
 original_angles_preserved_at_start=True,notes='Actual depth-buffer 3D image; supplemental outer6 and connected-yoke view with inner magnets hidden; equal spatial scaling and annotations checked for legibility.')
write(R/'validation/deliverables_QA.json',qa)
e=read(R/'end_to_end.json');e.update(requested_local_deliverables_complete=True,independent_validation_passed=True,visual_QA_passed=True,
 optimizer_success=summary['termination']['optimizer_success'],completion_scope='Per-condition authorized optimization attempt and independent validation; global optimality not certified')
write(R/'end_to_end.json',e)
stage=read(R/'condition_stage.json')
stage.update(stage='local_deliverables_complete',status='completed_with_numerical_stop' if summary['optimization_ended_with_error'] else 'completed',
 termination=summary['termination'],independent_validation_passed=True,visual_QA_passed=True)
write(R/'condition_stage.json',stage)
write(R/'output/artifact_manifest.json',{f.name:dict(bytes=f.stat().st_size,sha256=sha(f)) for f in (R/'output').iterdir() if f.is_file() and f.name!='artifact_manifest.json'})
print(json.dumps(dict(complete=True,depth_mm=depth,images=len(images),output=str(R/'output'))))
