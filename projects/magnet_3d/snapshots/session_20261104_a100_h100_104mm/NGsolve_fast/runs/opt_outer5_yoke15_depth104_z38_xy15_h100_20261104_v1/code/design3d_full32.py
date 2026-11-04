"""Inner27 + five physical outer angles (32 before symmetry reduction); localized bottom-connected slits."""
import math
import numpy as np
from outer_geometry import derive,LO,HI,YOKE_THICKNESS_MM,CONTINUOUS_BOTTOM_MM,SLIT_FLOOR_Z_MM
from case_spec import solids as polygons,signed_gap,signed_area
KINDS=('center','near','outer')
GROUP={'center':0,'front_near':1,'back_near':1,'front_outer':2,'back_outer':2}
OUTER_NAMES=('front_outer','front_near','center','back_near','back_outer')
OUTER_INTERVALS=((-52.,-32.),(-31.,-11.),(-10.,10.),(11.,31.),(32.,52.))
SLIT_INTERVALS=tuple((a[1],b[0]) for a,b in zip(OUTER_INTERVALS[:-1],OUTER_INTERVALS[1:]))
def slab_geometry(template):
    assert template['physical_depth_mm']==104.
    names=('front_outer','front_near','center','back_near','back_outer')
    return 104.,19.6,{n:(round(-52+i*21.1,10),round(-52+i*21.1+19.6,10)) for i,n in enumerate(names)}
def parent_angles(template,x,segment):
    a=np.zeros(18)
    for j,p in enumerate(template['symmetry']['pairs']):
        t=x[3*j+KINDS.index(segment)];a[p['left_index_0based']]=-t;a[p['right_index_0based']]=t
    return a
def prism_gap(a,b):
    dy=max(0.,a['y_interval_mm'][0]-b['y_interval_mm'][1],b['y_interval_mm'][0]-a['y_interval_mm'][1])
    planar=signed_gap(a['vertices_mm'],b['vertices_mm'])
    return math.hypot(dy,max(0.,planar)) if dy>0 else planar
def yoke_polygon(alpha):
    z=-20*math.sin(alpha);xi=40-20*math.cos(alpha)
    return np.array([[-40,-YOKE_THICKNESS_MM],[40,-YOKE_THICKNESS_MM],[40,z],[xi,0],[-xi,0],[-40,z]],float)
def yoke_vertex_derivative(alpha):
    z=-20*math.cos(alpha);dx=20*math.sin(alpha)
    return np.array([[0,0],[0,0],[0,z],[dx,0],[-dx,0],[0,z]])
def outer_weights(y):
    y=np.asarray(y,float);w=np.zeros((len(y),len(OUTER_INTERVALS)))
    for k,(lo,hi) in enumerate(OUTER_INTERVALS):
        mask=(y>=lo)&(y<=hi)
        if k==0:mask|=y<lo
        if k==len(OUTER_INTERVALS)-1:mask|=y>hi
        w[mask,k]=1.
    for k,(lo,hi) in enumerate(SLIT_INTERVALS):
        mask=(y>lo)&(y<hi);w[mask,k]=(hi-y[mask])/(hi-lo);w[mask,k+1]=(y[mask]-lo)/(hi-lo)
    assert np.max(abs(w.sum(axis=1)-1))<1e-10
    return w

def yoke_profile_at(x,y):
    return np.einsum('nk,kij->nij',outer_weights(np.atleast_1d(y)),np.array([yoke_polygon(a) for a in x[27:32]]))
def connection_vertex_order(v):
    mirror=(0,2,1,6,5,4,3)
    return min(v,mirror[v]),v

def connection_tetrahedra(p,q):
    a=np.vstack([[0.,-YOKE_THICKNESS_MM/2],p['vertices_mm']]);b=np.vstack([[0.,-YOKE_THICKNESS_MM/2],q['vertices_mm']])
    vertices=np.array([[v[0],y,v[1]] for poly,y in ((a,p['y_mm']),(b,q['y_mm'])) for v in poly])
    tets=[]
    for i in range(6):
        u,v,w=sorted((0,i+1,(i+1)%6+1),key=connection_vertex_order)
        tets.extend(((u,v,w,w+7),(u,v,v+7,w+7),(u,u+7,v+7,w+7)))
    return vertices,np.asarray(tets)
def tetra_volume_mm3(vertices,tets):
    a=vertices[tets];return float(np.abs(np.linalg.det(a[:,1:]-a[:,:1])).sum()/6)
def geometry(template,x):
    x=np.asarray(x,float);assert x.shape==(32,) and np.isfinite(x).all()
    _,_,intervals=slab_geometry(template)
    ps={k:polygons(derive(template,math.degrees(x[29]),np.rad2deg(parent_angles(template,x,k)).tolist(),check=False),np.rad2deg(parent_angles(template,x,k)).tolist()) for k in KINDS}
    profiles=[]
    for i,(lo,hi) in enumerate(OUTER_INTERVALS):
        profiles.extend([dict(y_mm=lo,vertices_mm=yoke_polygon(x[27+i]).tolist()),dict(y_mm=hi,vertices_mm=yoke_polygon(x[27+i]).tolist())])
    steel=dict(name='steel',vertices_mm=profiles[4]['vertices_mm'],y_interval_mm=[-52.,52.],profiles_mm=profiles,
               shape='localized_bottom_connected_slit',connected_base_thickness_mm=CONTINUOUS_BOTTOM_MM,slit_floor_z_mm=SLIT_FLOOR_Z_MM,yoke_thickness_mm=YOKE_THICKNESS_MM,slit_y_intervals_mm=[list(q) for q in SLIT_INTERVALS])
    result=[steel];outer={};mapping={}
    for i,(layer,interval) in enumerate(zip(OUTER_NAMES,OUTER_INTERVALS)):
        c=derive(template,math.degrees(x[27+i]),np.rad2deg(parent_angles(template,x,'center')).tolist(),check=False)
        for side in ('left','right'):
            name=f'mag_outer_{side}_{layer}'
            result.append(dict(name=name,vertices_mm=c['geometry_mm'][f'main_{side}_polygon'],y_interval_mm=list(interval),outer_layer=layer,side=side))
            outer[name]=dict(variable=27+i,side=side,layer=layer,direction_xz=c['magnet'][f'main_{side}_direction_xz'])
    for j,pair in enumerate(template['symmetry']['pairs']):
        for side,sign in (('left',-1.),('right',1.)):
            index=pair[side+'_index_0based']
            for segment,interval in intervals.items():
                variable=3*j+GROUP[segment];poly=ps[KINDS[GROUP[segment]]][3+index]
                name=f'mag_inner_{index}_{segment}'
                result.append(dict(name=name,vertices_mm=poly,y_interval_mm=list(interval),parent_index=index,segment=segment))
                mapping[name]=dict(variable=variable,sign=sign,parent_index=index,center_xz_mm=template['geometry_mm']['inner_centers_xz_mm'][index])
    return result,mapping,outer
def constraints(template,x):
    s,_,_=geometry(template,x);outer=s[1:11];inner=s[11:];gaps=[]
    for layer in ('center','back_near','back_outer'):
        group=[q for q in inner if q['segment']==layer]
        for i,a in enumerate(group):
            gaps.append(min(z for _,z in a['vertices_mm'])-.5)
            gaps.extend(signed_gap(a['vertices_mm'],b['vertices_mm'])-.5 for b in group[:i])
    for a in inner:
        for b in outer:
            if min(a['y_interval_mm'][1],b['y_interval_mm'][1])>max(a['y_interval_mm'][0],b['y_interval_mm'][0]):
                gaps.append(signed_gap(a['vertices_mm'],b['vertices_mm'])-.5)
    return np.asarray(gaps)
def constraint_jac(template,x):
    x=np.asarray(x);h=1e-6;e=np.eye(len(x))
    return np.column_stack([(constraints(template,x+h*d)-constraints(template,x-h*d))/(2*h) for d in e])
def valid(template,x):
    return len(x)==32 and np.isfinite(x).all() and np.min(x[27:])>=LO-1e-12 and np.max(x[27:])<=HI+1e-12 and np.min(constraints(template,x))>=-1e-8
def yoke_volume_mm3(s):
    profiles=s['profiles_mm'];volume=0.
    for i,(p,q) in enumerate(zip(profiles[:-1],profiles[1:])):
        length=q['y_mm']-p['y_mm']
        if i%2==0:volume+=length*signed_area(p['vertices_mm'])
        else:
            xa=p['vertices_mm'][3][0];xb=q['vertices_mm'][3][0]
            volume+=length*(80.*CONTINUOUS_BOTTOM_MM-SLIT_FLOOR_Z_MM*(xa+xb))
    return volume

def slit_steel_displacement(x,xyz,direction=None,target=None):
    """Continuous interface-compatible x-z motion, in meters.

    Interior P1 mesh extension is arbitrary; each physical boundary plane and
    each rigid magnet-contact face maps exactly. Gap floors remain at the configured fixed slit floor.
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
    bottom=p[:,1]<=SLIT_FLOOR_Z_MM+1e-8
    mask=central|bottom
    out[mask,0]=np.where(central[mask],p[mask,0]/local_xi[mask],
        sign[mask]*(40.-absolute[mask])/(40.-local_xi[mask]))*local_dx[mask]
    assigned=mask.copy()
    for k,(lo,hi) in enumerate(OUTER_INTERVALS):
        inside=(y>=lo-1e-8)&(y<=hi+1e-8)
        ids=np.where(inside&(~assigned))[0]
        if not len(ids):continue
        poly=np.array([[xi[k],SLIT_FLOOR_Z_MM],[40.,SLIT_FLOOR_Z_MM],[40.,za[k]],[xi[k],0.]])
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


def build(template,x,mean_floor=.028):
    x=np.asarray(x,float);assert valid(template,x),'Infeasible segmented geometry'
    s,mapping,outer=geometry(template,x);magnets={};gaps=[]
    for i,a in enumerate(s[1:]):
        for b in s[1:i+1]:gaps.append(dict(a=a['name'],b=b['name'],distance_mm=prism_gap(a,b),exact=True))
    magnet_min=min(q['distance_mm'] for q in gaps)
    # Entire yoke z<=0. Every inner prism is above z=0, giving an inactive
    # rigorous distance lower bound >=0.964mm for all permitted inner angles.
    lower=min(min(z for _,z in q['vertices_mm']) for q in s[11:])
    for a in s[11:]:gaps.append(dict(a=a['name'],b='steel',distance_mm=min(z for _,z in a['vertices_mm']),exact=False,certificate='vertical lower bound; entire yoke z<=0'))
    gap=min(q['distance_mm'] for q in gaps);assert gap>=.5-1e-8
    br=4*math.pi*1e-7*template['magnet']['mur']*template['magnet']['Hc_A_m']
    for name,v in outer.items():
        a,b=v['direction_xz'];magnets[name]=dict(Br_xyz_T=[br*a,0.,br*b],strength=1.)
    for name,v in mapping.items():
        a=v['sign']*x[v['variable']];magnets[name]=dict(Br_xyz_T=[br*math.cos(a),0.,br*math.sin(a)],strength=1.)
    for i,q in enumerate(s):q['domain']=i+3
    guard=dict(outer_remaining_thickness_mm=float(min(YOKE_THICKNESS_MM-20*np.sin(x[27:]))),outer_remaining_thickness_each_mm=(YOKE_THICKNESS_MM-20*np.sin(x[27:])).tolist(),
        whole_width_mm=float(max(80+40*np.sin(x[27:]))),width_is_recorded_not_constrained=True,minimum_noncontact_gap_mm=.5,
        axial_split_gap_mm=1.5,outer_split_gap_mm=1.,axial_total_length_mm=104.,segment_length_mm=19.6,
        yoke_gap_connection='localized 1mm slits in outer chamfer footprints; fixed z=-12mm floors; continuous 3mm bottom and full-height central yoke',slit_bottom_thickness_mm=CONTINUOUS_BOTTOM_MM,slit_floor_z_mm=SLIT_FLOOR_Z_MM,yoke_thickness_mm=YOKE_THICKNESS_MM,manufacturability_certified=False)
    return dict(formulation='3D_H1_scalar_potential_full_domain',depth_mm=104.,
        layout=dict(solids=s,gaps=gaps,minimum_inner_clearance_mm=gap,minimum_gap_is_exact=magnet_min<=lower,geometry_fixed=False,
                    intentional_contacts=[['steel',name] for name in outer],yoke_volume_mm3=yoke_volume_mm3(s[0])),
        magnets=magnets,mur=template['magnet']['mur'],steel=template['steel'],ROI=template['ROI'],objective=template['optimization_objective'],
        air_partition_policy='original',mean_floor_T=mean_floor,outer_angles_deg=np.degrees(x[27:]).tolist(),angles_rad=x.tolist(),
        geometry_guard=guard,segment_variables=mapping,outer_variables=outer,ROI_definition='uniform volume ellipsoid '+ 'x'.join(f'{v:g}' for v in template['ROI']['full_dimensions_xyz_mm'])+' mm at z'+str(template['ROI']['center_xyz_mm'][2]))
def stencil(template,x,j,h):
    for scale in (1.,.5,.25,.125,.0625):
        for sign in (1.,-1.):
            y=np.array(x,float);step=h*scale*sign;y[j]+=step
            if valid(template,y):return y,step
    raise RuntimeError('No feasible finite-difference stencil')
