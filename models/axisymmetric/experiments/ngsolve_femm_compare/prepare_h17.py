"""Snapshot unchanged H17 eval56 geometry and saved fine readback, read-only source."""
from pathlib import Path
import hashlib,json,shutil,re
import numpy as np
import axisym as a
SRC=Path(r'C:\Users\shiro\Documents\Codex\2026-10-12\task\FemmOpt_one_sided\runs\H17_D10_T3_ppm100_20261017')
OUT=a.BASE/'H17_reevaluation';OUT.mkdir(exist_ok=True);CASE=a.BASE/'inputs/D50_H17_eval56';CASE.mkdir(exist_ok=True);snap=OUT/'source_snapshot';snap.mkdir(exist_ok=True)
names=['manifest.json','best_so_far.json','best_native_coefficients.json','best_profile_49.csv','best_model.fem','final_validation.json','H17_ppm100_verification_table.csv','workers/eval_000056/model.fem','verification_mesh_x0.25/mesh_x0.25/model.fem']
names += [f'verification_mesh_x0.25/best_fine_readback_{n}x{n}.csv' for n in [24,96,192]]
records=[]
for name in names:
    p=SRC/name;q=snap/name;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,q);records.append({'source':str(p),'snapshot':str(q),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size})
profile=np.genfromtxt(SRC/'best_profile_49.csv',names=True,delimiter=',');face=np.c_[profile['r_mm'],profile['front_z_mm']];identity=[]
def section(t,name):
    m=re.search(r'\['+name+r'\]\s*=\s*(\d+)\s*\n',t);return np.array([list(map(float,l.split())) for l in t[m.end():].splitlines()[:int(m[1])]])
for name in ['best_model.fem','workers/eval_000056/model.fem','verification_mesh_x0.25/mesh_x0.25/model.fem']:
    t=(SRC/name).read_text();nodes=section(t,'NumPoints');seg=section(t,'NumSegments');idx=[int(np.argmin(np.linalg.norm(nodes[:,:2]-p,axis=1))) for p in face];err=float(np.max(np.linalg.norm(nodes[idx,:2]-face,axis=1)))
    edges={tuple(sorted(map(int,s[:2]))) for s in seg};connected=all(tuple(sorted((i,j))) in edges for i,j in zip(idx[:-1],idx[1:]));assert err<1e-11 and connected
    for p in [(0,-15),(25,-15),(25,-5),(0,-5)]:assert np.min(np.linalg.norm(nodes[:,:2]-p,axis=1))<1e-11
    identity.append({'file':name,'max_vertex_difference_mm':err,'all48_face_segments_identical':connected,'magnet_corners_verified':True})
shutil.copy2(SRC/'best_model.fem',CASE/'initial_model.fem');shutil.copy2(SRC/'best_profile_49.csv',CASE/'profile.csv')
for n in [24,96,192]:
    p=SRC/f'verification_mesh_x0.25/best_fine_readback_{n}x{n}.csv';d=np.genfromtxt(p,names=True,delimiter=',');print('csv',n,d.dtype.names)
    shutil.copy2(p,CASE/f'femm_{n}.csv')
ref={'name':'D50_H17_eval56','radius_mm':25.,'H_mm':17.,'magnet_thickness_mm':10.,'pole_back_z_mm':-5.,'magnet_z_mm':[-15.,-5.],'roi_a_mm':5.,'roi_b_mm':1.5,'saved_center_T':.06673000191989754,'source':'unchanged H17 old eval56; original49-segment face; no optimization or CAD edit'}
(CASE/'reference.json').write_text(json.dumps(ref,indent=2));best=json.loads((SRC/'best_so_far.json').read_text());assert 'eval_000056' in best['data']['result_files']['fem']
bh,mur,hc=a.material_data(CASE/'initial_model.fem')
out={'source_run':str(SRC),'eval':56,'native_coefficients':best['x'],'shape_identity':identity,'source_files':records,'geometry':ref,'min_thickness_mm':float((face[:,1]+5).min()),'material':{'mur':mur,'Hc_A_m':hc,'BH':bh.tolist()},'old_fine_ans_readonly':str(SRC/'verification_mesh_x0.25/mesh_x0.25/model.ans'),'scope':'geometry, CAD and all source result files preserved; only boundary and numerical meshes differ in new reevaluation'}
(OUT/'source_audit.json').write_text(json.dumps(out,indent=2));print('H17 snapshot and exact face audit passed',identity)
