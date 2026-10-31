"""Final geometry/ROI checks and local deliverable manifest after visual review."""
import argparse,hashlib,json,os
from pathlib import Path
import numpy as np
from PIL import Image
from datetime import datetime,timezone
p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--images-reviewed',action='store_true');a=p.parse_args()
assert a.images_reviewed,'Actual images must be inspected first'
P=Path(__file__).resolve().parents[1];R=P/'runs'/a.name
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
s=read(R/'output/FINAL_SUMMARY.json');assert s['complete']
cfg=read(R/'results/endpoint_cold/case3d.json');spec=read(R/'config/experiment.json')
x=np.array(cfg['angles_rad']);bounds=np.array(spec['angle_bounds_rad'])
margin=float(np.min(np.minimum(x-bounds[:,0],bounds[:,1]-x)))
assert len(x)==28 and margin>=-1e-12 and len(cfg['magnets'])==92
assert cfg['depth_mm']==80 and cfg['ROI']['center_xyz_mm']==[0,0,40]
assert cfg['objective']['gradient_weight']==4.562227340614752e-5
maxz=max(v[1] for q in cfg['layout']['solids'] for v in q['vertices_mm'])
assert maxz<38.5
npz=np.load(R/'results/endpoint_cold/ROI.npz');pts=npz['points_mm'];w=npz['weights'];center=w@pts/w.sum()
assert np.max(abs(center-[0,0,40]))<1e-10
assert np.max(np.sum(((pts-[0,0,40])/[7.5,5,1.5])**2,axis=1))<1
files=['field_sections.png','residual_sections.png','field_z35_vs_z40_native_ROIs.png','residual_z35_vs_z40_native_ROIs.png',
 'geometry_sections.png','geometry_3d.png','optimization_progress.png']
images=[]
for name in files:
 f=R/'output'/name
 with Image.open(f) as im:
  size=list(im.size);im.verify()
 images.append(dict(file=name,size=size,sha256=sha(f),actual_image_visually_reviewed=True))
qa=dict(passed=True,utc=datetime.now(timezone.utc).isoformat(),images=images,
 field_sections='Three orthogonal sections; absolute magnitude and detrended residual in separate figures; initial/final at z40 on common scales',
 cross_native_sections='Previous design at z35 versus new design at z40; row-specific locations explicitly labeled',
 geometry='Actual final prisms,92 magnets,80mm,5x15.2mm and four1mm gaps; translucent ROI40; supplementary view hides outer/yoke only',
 angle_bound_min_margin_rad=margin,maximum_solid_z_mm=maxz,ROI_center_weighted_mm=center.tolist(),ROI_entirely_above_solids=True,
 errors_or_cropping_found=False,notes='3D ROI annotations overlap a small part of the projected assembly but remain readable; actual depth-buffer geometry unchanged.')
write(R/'validation/deliverables_QA.json',qa)
write(R/'validation/design_driver_manifest.json',{f.relative_to(P).as_posix():sha(f) for f in Path(__file__).parent.iterdir() if f.is_file()})
e=read(R/'end_to_end.json');e.update(requested_local_deliverables_complete=True,independent_validation_passed=True,
 visual_QA_passed=True,cross_ROI_accuracy_passed=s['cross_ROI_comparison']['cross_evaluation_accuracy_passed'],
 optimizer_success=s['optimizer_success'],stopping_reason=s['termination']['reason'],
 completion_scope='Requested local optimization attempt, independent validation, cross evaluation and local deliverables; convergence/global optimality not certified')
write(R/'end_to_end.json',e)
write(R/'output/artifact_manifest.json',{f.name:dict(bytes=f.stat().st_size,sha256=sha(f)) for f in (R/'output').iterdir() if f.is_file() and f.name!='artifact_manifest.json'})
print(json.dumps(dict(complete=True,QA=qa,output=str(R/'output')),ensure_ascii=False))
