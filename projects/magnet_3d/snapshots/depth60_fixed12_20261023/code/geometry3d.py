"""Finite-depth actual 3D solids; SI metre geometry; no symmetry constraint."""
import json,sys,math,time
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.occ import Box,Pnt,Axis,Dir,Glue,OCCGeometry
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'inputs_2d'))
from case_spec import layout
def box(bounds):
    a=np.array(bounds)*.001
    return Box(Pnt(*a[:3]),Pnt(*a[3:]))
def make_geometry(config,extent_mm=160,scale=1.,unit=False,depth_mm=None):
    started=time.perf_counter()
    depth=config['depth_mm'] if depth_mm is None else depth_mm
    half=depth/2
    solids=[];directions={}
    if unit:
        solids=[box([-5,-half,0,5,half,10])];names=['mag_unit'];directions={'mag_unit':[1,0,0]}
        expected={'mag_unit':10*10*depth*1e-9};minimum=None
    else:
        old=config['source_config']
        plan=layout(old,config['angles_deg'],config['centers_z_mm'],config['centers_x_mm'])
        minimum=plan['minimum_clearance_mm']
        solids=[box([-30,-half,-5,30,half,0]),box([-30,-half,0,-20,half,10]),box([20,-half,0,30,half,10])]
        names=['steel','mag_left','mag_right'];directions={'mag_left':[0,0,1],'mag_right':[0,0,-1]}
        expected={'steel':60*5*depth*1e-9,'mag_left':100*depth*1e-9,'mag_right':100*depth*1e-9}
        for i,(x,z,s,t) in enumerate(zip(config['centers_x_mm'],config['centers_z_mm'],config['sizes_mm'],config['angles_deg'])):
            obj=box([x-s/2,-half,z-s/2,x+s/2,half,z+s/2]).Rotate(Axis(Pnt(x*.001,0,z*.001),Dir(0,-1,0)),t)
            solids.append(obj);name=f'mag_inner_{i}';names.append(name);directions[name]=[math.cos(math.radians(t)),0,math.sin(math.radians(t))]
            expected[name]=s*s*depth*1e-9
    for obj,name in zip(solids,names):
        obj.mat(name);obj.faces.name='interface';obj.maxh=(2.2 if name=='steel' else 2.0)*scale*.001
        obj.faces.maxh=2.0*scale*.001
    union=solids[0]
    for s in solids[1:]:union=union+s
    outer=box([-extent_mm]*3+[extent_mm]*3);outer.faces.name='outer'
    # A fixed central sampling box remains air and introduces only mesh interfaces.
    roi=box([-6,-max(45,half+10),16,6,max(45,half+10),20])
    near=box([-42,-max(43,half+8),-12,42,max(43,half+8),32])
    # ROI can extend beyond the near box in y: cut their overlap explicitly.
    roi_air=roi-union;roi_air.mat('air_roi');roi_air.maxh=1.8*scale*.001
    near_air=(near-roi)-union;near_air.mat('air_near');near_air.maxh=4.5*scale*.001
    far_air=(outer-near)-roi;far_air.mat('air_far');far_air.maxh=extent_mm*.001/3
    shape=Glue([far_air,near_air,roi_air]+solids)
    geo=OCCGeometry(shape)
    construction_s=time.perf_counter()-started;t=time.perf_counter()
    ngmesh=geo.GenerateMesh(maxh=extent_mm*.001/3,grading=.35,curvaturesafety=1.5)
    meshing_s=time.perf_counter()-t;t=time.perf_counter()
    mesh=ng.Mesh(ngmesh)
    volumes={n:float(ng.Integrate(1,mesh,definedon=mesh.Materials(n))) for n in mesh.GetMaterials()}
    for n,v in expected.items():
        if abs(volumes.get(n,0)/v-1)>1e-7:raise RuntimeError('Volume/material partition mismatch: '+n)
    assert 'outer' in mesh.GetBoundaries()
    return mesh,{'expected_volumes_m3':expected,'measured_volumes_m3':volumes,'directions_xyz':directions,'depth_mm':depth,'extent_mm':extent_mm,'scale':scale,'minimum_2d_clearance_mm':minimum,'materials':list(mesh.GetMaterials()),'boundary_names':list(mesh.GetBoundaries()),'unit_validation_only':unit,'timing_s':{'geometry_construction':construction_s,'mesh_generation':meshing_s,'mesh_volume_checks':time.perf_counter()-t}}

