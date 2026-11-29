"""Configure the new prepared run only; preserve all earlier runs."""
import ast,json,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'runs/opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1';C=R/'code'
old=ROOT/'runs/opt_cylinder16_outer6_yoke14_roi40_deer_20261105_v1/code'
shutil.copy2(old/'shape_adjoint.py',C/'shape_adjoint.py')
p=C/'shape_motion.py';s=(old/'shape_motion.py').read_text(encoding='utf8');tail=s[s.index('class GeometryMotion:'):]
header='''"""Independent no-ledge supports separated by1mm air slits; fixed3mm base."""
import numpy as np
from cylinder_design import OUTERS,PIVOT,ANGLE_MIN,ANGLE_MAX,build,br_derivative
from slit_design import FLOOR,support_section,support_section_derivative

def boundary_columns(cfg):
    return [j for j in range(5,11) if -FLOOR-20*np.sin(cfg['design_variables'][j])<1e-6]

def prescribed(cfg,name,xyz,j):
    xyz=np.asarray(xyz,float);out=np.zeros((len(xyz),2))
    if j<5:return out
    if not 5<=j<11:raise IndexError(j)
    n=OUTERS[j-5]
    if name not in ('steel',n):return out
    if j in boundary_columns(cfg):raise ValueError('Degenerate support endpoint')
    side=-1 if '_L_' in n else 1;k=int(n[-1]);a=cfg['design_variables'][j]
    p=xyz[:,[0,2]]*1000
    if name==n:
        out[:,0]=side*p[:,1];out[:,1]=-side*(p[:,0]-side*PIVOT)
        return out*.001
    y=xyz[:,1]*1000;absolute=p[:,0]*side
    lo,hi=((-31,-11),(-10,10),(11,31))[k]
    active=(absolute>PIVOT+1e-9)&(p[:,1]>FLOOR+1e-9)&(y>=lo-1e-8)&(y<=hi+1e-8)
    ids=np.where(active)[0];points=np.c_[absolute[ids],p[ids,1]]
    poly=support_section(a);delta=support_section_derivative(a);done=np.zeros(len(ids),bool)
    for tri in ((0,1,2),(0,2,3)):
        v=poly[list(tri)];d=delta[list(tri)];A=(v[1:]-v[0]).T
        assert abs(np.linalg.det(A))>1e-6
        bary=(points-v[0])@np.linalg.inv(A).T
        use=(bary.min(axis=1)>=-1e-7)&(bary.sum(axis=1)<=1+1e-7)&(~done)
        values=d[0]+bary[use]@(d[1:]-d[0]);values[:,0]*=side
        out[ids[use]]=values;done[use]=True
    if not done.all():raise ValueError('Steel point outside support partition')
    return out*.001

'''
p.write_text(header+tail,encoding='utf8')
p=C/'certify_readiness.py';s=p.read_text(encoding='utf8').replace("==6 and len", "==11 and len").replace('shared_total_gradient','all_outer_total_gradient');p.write_text(s,encoding='utf8')
p=C/'optimize_outer6.py';s=p.read_text(encoding='utf8').replace('shared_total_gradient','all_outer_total_gradient');p.write_text(s,encoding='utf8')
p=C/'run_pipeline.py';s=p.read_text().replace("'validate_shared.py'","'validate_shifted.py'");p.write_text(s,encoding='utf8')
p=C/'export_final_fields.py';s=p.read_text().replace('[0., 0., 40.]','[0., 0., 36.]').replace('ROI_axis_interval_mm=[38,42]','ROI_axis_interval_mm=[34,38]')
s=s.replace('39.123,40.123','35.123,36.123').replace('z_mm=40.','z_mm=36.').replace('[40.]','[36.]')
s=s.replace('0.,0.,40.','0.,0.,36.').replace("'ROI38_42',(z>=38)&(z<=42)","'ROI34_38',(z>=34)&(z<=38)")
p.write_text(s,encoding='utf8')
sys.path.insert(0,str(C));from cylinder_design import build,INITIAL,BOUNDS
cfg=build();spec=json.loads((R/'config/experiment.json').read_text(encoding='utf8'))
spec.update(initial_variables=INITIAL.tolist(),bounds=BOUNDS.tolist(),outer_angle_group_indices=list(range(5,11)))
(R/'config/experiment.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(R/'config/case3d.json').write_text(json.dumps(cfg,indent=2)+'\n')
for p in C.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print(json.dumps(dict(variables=len(INITIAL),ROI=cfg['ROI'],magnets=len(cfg['magnets']),no_FEM_solve=True)))
