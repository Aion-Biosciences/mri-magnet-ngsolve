import json,hashlib,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT.parent/'A60_stage2_angle_x_height12_ROI10x2_opt30_20261022'
for n in ['inputs_2d','config','results','runs','figures','logs','validation']: (ROOT/n).mkdir(exist_ok=True)
files=[SOURCE/'config/case.json',SOURCE/'checkpoints/accepted_030/checkpoint.json',SOURCE/'code/material_law.py',SOURCE/'code/case_spec.py',SOURCE/'RESULTS.md']
manifest=[]
for p in files:
    name={'case.json':'source_case.json','checkpoint.json':'accepted_030.json'}.get(p.name,p.name)
    q=ROOT/'inputs_2d'/name
    if q.exists():assert q.read_bytes()==p.read_bytes()
    else:shutil.copyfile(p,q)
    manifest.append({'source':str(p),'copy':str(q.relative_to(ROOT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
cfg=json.loads((SOURCE/'config/case.json').read_text())
cp=json.loads((SOURCE/'checkpoints/accepted_030/checkpoint.json').read_text())
p=cp['design_physical']
settings={'source_run':SOURCE.name,'source_design_physical':p,'angles_deg':cp['record']['angles_deg'],
'centers_x_mm':[v*1000 for v in p[8:]],'centers_z_mm':[v*1000 for v in p[4:8]],'sizes_mm':[5,3,3,5],
'depth_mm':60,'depth_center_y_mm':0,'source_config':cfg,'mu0':1.2566370614359173e-6,
'Br_T':1.2566370614359173e-6*cfg['magnet']['mur']*cfg['magnet']['Hc_A_m'],
'formulation':'3D full-domain magnetic scalar potential H=-grad(phi), no free currents; B(H) in steel, recoil B=mu0*mur*H+Br*m in magnets',
'geometry_convention':'Bodies rotate from +x toward +z about fixed centers (rotation about -y). Extrusion y=-30..30 mm.',
'optimization_authorized':False,'threads':8,'BLAS_threads':1,
'ROI':{'cross_section':'ellipse','center_xz_mm':[0,18],'semiaxes_xz_mm':[5,1],'volume_length_scan_mm':[0,2,5,10,15,20,30,40,50,60],'normalization':'CV uses volume mean; every center-normalized deviation uses fixed B(0,0,18mm), never slice-dependent recentering','acceptance_threshold':None},
'geometry_changes_from_2d':'Only finite y-depth; all 12 design parameters fixed at saved accepted_030.'}
(ROOT/'config/case3d.json').write_text(json.dumps(settings,indent=2)+'\n')
(ROOT/'inputs_2d/source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps({'root':str(ROOT),'angles':settings['angles_deg'],'x':settings['centers_x_mm'],'z':settings['centers_z_mm'],'Br_T':settings['Br_T']}))
print((SOURCE/'RESULTS.md').read_text(encoding='utf-8')[:6500])

