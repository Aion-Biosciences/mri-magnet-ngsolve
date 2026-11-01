"""Only edit the new isolated run; solver/material/objective remain unchanged."""
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z36_20261101_v1'
p=R/'code/design3d.py';s=p.read_text(encoding='utf8')
s=s.replace('connected lofted yoke.','localized bottom-connected slits.')
s=s.replace("shape='continuous_triangulated_gap_connection',connected_base_thickness_mm=float(12-20*max(np.sin(x[27:]))))", "shape='localized_bottom_connected_slit',connected_base_thickness_mm=3.,slit_floor_z_mm=-9.,slit_y_intervals_mm=[[-11.,-10.],[10.,11.]])")
a=s.index('def yoke_volume_mm3(');b=s.index('\ndef build(',a)
s=s[:a]+'''def yoke_volume_mm3(s):
    profiles=s['profiles_mm'];volume=0.
    for i,(p,q) in enumerate(zip(profiles[:-1],profiles[1:])):
        length=q['y_mm']-p['y_mm']
        if i%2==0:volume+=length*signed_area(p['vertices_mm'])
        else:
            xa=p['vertices_mm'][3][0];xb=q['vertices_mm'][3][0]
            volume+=length*(80.*3.+9.*(xa+xb))
    return volume

def slit_steel_displacement(x,xyz,direction=None,target=None):
    """Continuous interface-compatible x-z motion, in meters.

    Interior P1 mesh extension is arbitrary; each physical boundary plane and
    each rigid magnet-contact face maps exactly. Gap floors remain z=-9 mm.
    """
    xyz=np.asarray(xyz);p=xyz[:,[0,2]]*1000.;y=xyz[:,1]*1000.
    weights=outer_weights(y);angles=np.asarray(x[27:])
    xi=40.-20.*np.cos(angles);za=-20.*np.sin(angles)
    if target is None:
        dxi=20.*np.sin(angles)*np.asarray(direction[27:])
        dza=-20.*np.cos(angles)*np.asarray(direction[27:])
    else:
        dxi=40.-20.*np.cos(np.asarray(target[27:]))-xi
        dza=-20.*np.sin(np.asarray(target[27:]))-za
    local_xi=weights@xi;local_dx=weights@dxi
    absolute=np.abs(p[:,0]);sign=np.sign(p[:,0]);out=np.zeros_like(p)
    central=absolute<=local_xi+1e-8
    bottom=p[:,1]<=-9.+1e-8
    mask=central|bottom
    out[mask,0]=np.where(central[mask],p[mask,0]/local_xi[mask],
        sign[mask]*(40.-absolute[mask])/(40.-local_xi[mask]))*local_dx[mask]
    assigned=mask.copy()
    for k,inside in enumerate((y<=-11+1e-8,(y>=-10-1e-8)&(y<=10+1e-8),y>=11-1e-8)):
        ids=np.where(inside&(~assigned))[0]
        if not len(ids):continue
        poly=np.array([[xi[k],-9.],[40.,-9.],[40.,za[k]],[xi[k],0.]])
        delta=np.array([[dxi[k],0.],[0.,0.],[0.,dza[k]],[dxi[k],0.]])
        points=np.column_stack([absolute[ids],p[ids,1]])
        done=np.zeros(len(ids),bool)
        for tri in ((0,1,2),(0,2,3)):
            v=poly[list(tri)];A=(v[1:]-v[0]).T
            if abs(np.linalg.det(A))<1e-12:continue
            bary=(points-v[0])@np.linalg.inv(A).T
            use=(bary.min(axis=1)>=-1e-7)&(bary.sum(axis=1)<=1+1e-7)&(~done)
            d=delta[list(tri)];m=d[0]+bary[use]@(d[1:]-d[0])
            m[:,0]*=sign[ids[use]];out[ids[use]]=m;done[use]=True
        assert done.all(),'Unassigned upper outer yoke point'
        assigned[ids]=True
    assert assigned.all(),'A steel node lies in a slit air region'
    return out*.001

'''+s[b:]
s=s.replace("yoke_gap_connection='continuous piecewise planar surface across each1mm gap; conforming tetrahedral partition',manufacturability_certified=False", "yoke_gap_connection='localized 1mm slits in outer chamfer footprints; flat z=-9mm floors; continuous 3mm bottom and full-height central yoke',slit_bottom_thickness_mm=3.,slit_floor_z_mm=-9.,manufacturability_certified=False")
p.write_text(s,encoding='utf8')
p=R/'code/geometry3d.py';s=p.read_text(encoding='utf8');a=s.index('def yoke_shape(');b=s.index('\ndef make_geometry(',a)
s=s[:a]+'''def yoke_parts(data):
    pieces=[]
    for i,(p,q) in enumerate(zip(data['profiles_mm'][:-1],data['profiles_mm'][1:])):
        lo=p['y_mm'];hi=q['y_mm']
        if i%2==0:
            f=polygon_face([[x*.001,lo*.001,z*.001] for x,z in p['vertices_mm']])
            pieces.append(f.Extrude(Vec(0,(hi-lo)*.001,0)))
        else:
            pieces.append(box([-40.,lo,-12.,40.,hi,-9.]))
            xa=p['vertices_mm'][3][0];xb=q['vertices_mm'][3][0]
            f=polygon_face([[x*.001,y*.001,-.009] for x,y in ((-xa,lo),(xa,lo),(xb,hi),(-xb,hi))])
            pieces.append(f.Extrude(Vec(0,0,.009)))
    return pieces

def yoke_shape(data):
    pieces=yoke_parts(data);fused=pieces[0]
    for part in pieces[1:]:fused=fused+part
    assert len(fused.solids)==1,'Yoke must remain one connected solid'
    fused.mat('steel')
    return fused

'''+s[b:];p.write_text(s,encoding='utf8')
p=R/'code/adjoint.py';s=p.read_text(encoding='utf8')
s=s.replace('from design3d import build, valid,', 'from design3d import slit_steel_displacement, build, valid,')
a=s.index("        assert name=='steel'");b=s.index('\n    def make(',a)
s=s[:a]+"        assert name=='steel'\n        return slit_steel_displacement(self.x,xyz,direction=direction,target=target)\n"+s[b:]
p.write_text(s,encoding='utf8')
print('New slit CAD and exact boundary-motion definitions installed in the new run only; no field solves.')
