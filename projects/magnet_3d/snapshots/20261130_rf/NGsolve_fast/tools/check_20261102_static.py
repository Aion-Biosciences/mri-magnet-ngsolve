"""Read-only bounded checks for archived model/reduction/ROI consistency; no FEM."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import argparse,json,sys
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);a=ap.parse_args();R=P/'runs'/a.run;sys.path.insert(0,str(R/'code'))
import design3d as d
from roi_objective import roi_points
read=lambda p:json.loads(p.read_text(encoding='utf8'))
t=read(R/'config/geometry_template.json');s=read(R/'config/experiment.json');summary=read(R/'output/FINAL_SUMMARY.json')
x=np.array(s['initial_x_rad']);c=d.build(t,x);selected=np.array(read(R/'results/selected_candidate.json')['angles_rad']);final=d.build(t,selected)
assert len(c['magnets'])==96 and len(final['magnets'])==96 and d.valid(t,x) and d.valid(t,selected)
assert c['ROI']['center_xyz_mm']==final['ROI']['center_xyz_mm']==t['ROI']['center_xyz_mm']
q,w=roi_points(c);center=np.array(t['ROI']['center_xyz_mm']);unit=(q-center)/[7.5,5,1.5]
assert max((unit**2).sum(1))<=1+1e-12 and np.linalg.norm(np.average(q,weights=w,axis=0)-center)<1e-9
assert c['objective']['gradient_weight']==4.562227340614752e-5
v=np.random.default_rng(20261102).normal(size=len(x));v/=np.linalg.norm(v);h=2e-6
fd=(d.constraints(t,x+h*v)-d.constraints(t,x-h*v))/(2*h);err=np.linalg.norm(d.constraint_jac(t,x)@v-fd)/np.linalg.norm(fd);assert err<1e-5
share=None
if len(x)==29:
 import design3d_full30 as full
 ex=d.expand(x);f=full.build(t,ex);assert c['layout']==f['layout'] and c['magnets']==f['magnets'] and ex[27]==ex[29]
 pts=np.array([[a,y,z] for a in [-35,-20,0,20,35] for y in [-25,-10.5,0,10.5,25] for z in [-11,-10]])*.001
 aa=d.slit_steel_displacement(x,pts,direction=np.eye(29)[27]);bb=sum(full.slit_steel_displacement(ex,pts,direction=np.eye(30)[j]) for j in (27,29));share=float(np.max(abs(aa-bb)));assert share<1e-15
assert summary['independent_checks']['accepted'] and not summary['termination']['optimizer_success']
print(json.dumps({'run':a.run,'passed':True,'variables':len(x),'ROI_center_mm':center.tolist(),'constraint_Jacobian_relative_error':float(err),'shared_outer_displacement_sum_error_m':share,'initial_and_adopted_geometry_feasible':True,'new_field_solves':0,'source_writes':0}))
