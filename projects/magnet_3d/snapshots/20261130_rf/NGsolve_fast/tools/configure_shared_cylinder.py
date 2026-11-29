from pathlib import Path
import ast,json
R=Path(__file__).resolve().parents[1]/'runs/opt_cylinder16_outer1_noslit_yoke14_roi40_deer_20261105_v1'
C=R/'code'
p=C/'shape_motion.py';s=p.read_text(encoding='utf8');tail=s[s.index('class GeometryMotion:'):]
p.write_text('''"""Shared continuous-yoke shape motion; no small support tail triangle."""
import numpy as np
from cylinder_design import OUTERS,PIVOT,ANGLE_MIN,ANGLE_MAX,build,br_derivative
from shared_design import FLOOR,support_section,support_section_derivative

def boundary_columns(cfg):
    a=cfg['design_variables'][5]
    return [5] if -FLOOR-20*np.sin(a)<1e-6 else []

def prescribed(cfg,name,xyz,j):
    xyz=np.asarray(xyz,float);out=np.zeros((len(xyz),2))
    if j<5 or (name!='steel' and name not in OUTERS):return out
    if j!=5:raise IndexError(j)
    a=cfg['design_variables'][5];p=xyz[:,[0,2]]*1000
    if name in OUTERS:
        side=-1 if '_L_' in name else 1
        out[:,0]=side*p[:,1];out[:,1]=-side*(p[:,0]-side*PIVOT)
        return out*.001
    active=(np.abs(p[:,0])>PIVOT+1e-9)&(p[:,1]>FLOOR+1e-9)
    ids=np.where(active)[0];points=np.c_[np.abs(p[ids,0]),p[ids,1]]
    poly=support_section(a);delta=support_section_derivative(a);done=np.zeros(len(ids),bool)
    for tri in ((0,1,2),(0,2,3)):
        v=poly[list(tri)];d=delta[list(tri)];A=(v[1:]-v[0]).T
        assert abs(np.linalg.det(A))>1e-6
        bary=(points-v[0])@np.linalg.inv(A).T
        use=(bary.min(axis=1)>=-1e-7)&(bary.sum(axis=1)<=1+1e-7)&(~done)
        values=d[0]+bary[use]@(d[1:]-d[0]);values[:,0]*=np.sign(p[ids[use],0])
        out[ids[use]]=values;done[use]=True
    if not done.all():raise ValueError('Steel point outside continuous support partition')
    return out*.001

'''+tail,encoding='utf8')
p=C/'shape_adjoint.py';s=p.read_text(encoding='utf8').replace('range(5,11)','range(5,6)').replace('[None]*6','[None]').replace('all11 angles','all6 angles').replace('outer6 ALE including geometry and source','one shared outer ALE column including all six geometry/source contributions');p.write_text(s,encoding='utf8')
p=C/'optimize_outer6.py';s=p.read_text(encoding='utf8');start=s.index('            if missing:\n');end=s.index('            if not all(np.isfinite',start);s=s[:start]+s[end:];s=s.replace("'CPU_GPU','all11_total_gradients','nonlinear_Taylor','outer_range_avoids_topology_endpoints'","'native_CPU_GPU_tangent','shared_total_gradient','nonlinear_Taylor','outer_range_avoids_topology_endpoints'");p.write_text(s,encoding='utf8')
p=C/'run_pipeline.py';s=p.read_text(encoding='utf8').replace("for name in ('initial','interior'):step('validation_'+name,'validate_fields.py',name)","step('validation_limited','validate_shared.py')");p.write_text(s,encoding='utf8')
p=C/'plot_final.py';s=p.read_text(encoding='utf8').replace('Slits and independent outer supports','Continuous yoke, no slits').replace('six independent outer angles','one shared outer angle').replace('yoke: 1 mm upper slits, continuous 3 mm base','yoke:14 mm, continuous, no slits').replace('Outer angles are independently optimized on both sides.','One common outer angle; mirrored motion on both sides.').replace('ylim=(-13,45)','ylim=(-16,45)').replace('180 if i<5 else 10','180 if i<5 else 15');p.write_text(s,encoding='utf8')
for p in C.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print('Shared-angle source configured')
