"""Identical h=.25/order4 reference mesh for every shape and both steel inputs."""
import json,time,hashlib,gc
import numpy as np
import axisym as a
from shape_adjoint import Model
from material_law import SteelLaw
from optimization_run import write_json

ROOT=a.BASE;REF=ROOT/'results/common_precision_reference'
def load(path):return json.loads(path.read_text())
def signature(mesh):
    points=np.array([v.point for v in mesh.vertices],dtype='<f8')
    triangles=np.array([[v.nr for v in el.vertices] for el in mesh.Elements()],dtype='<i8')
    materials='|'.join(el.mat for el in mesh.Elements()).encode()
    return hashlib.sha256(points.tobytes()+triangles.tobytes()+materials).hexdigest()
def model(material):
    original=a.geometry
    if not (REF/'mesh.vol').exists():
        ts=time.perf_counter();mesh,ref=original(ROOT/'inputs/D100_H25_T8_ROI25_flat',4.8,.25,order=4)
        REF.mkdir(exist_ok=True);mesh.ngmesh.Save(str(REF/'mesh.vol'));write_json(REF/'reference.json',ref)
        write_json(REF/'generation.json',{'wall_s':time.perf_counter()-ts,'note':'Every comparison model, including the first, loads this exact saved reference mesh.'})
        del mesh
    def geometry(case,L,h,boundary='finite',order=3):
        assert case.name=='D100_H25_T8_ROI25_flat' and L==4.8 and h==.25 and order==4 and boundary=='finite'
        return a.ng.Mesh(str(REF/'mesh.vol')),load(REF/'reference.json')
    a.geometry=geometry
    try:m=Model(case_name='D100_H25_T8_ROI25_flat',h=.25,order=4,L=4.8,n=192,tol=1e-11,steel_law=SteelLaw(material))
    finally:a.geometry=original
    sig=signature(m.mesh)
    if not (REF/'signature.json').exists():
        write_json(REF/'signature.json',{'sha256':sig,'vertices':len(m.mesh.vertices),'elements':m.mesh.ne,'ndof':m.fes.ndof,'h':.25,'order':4,'n':192,'L_m':4.8,'tol':1e-11})
    else:assert sig==load(REF/'signature.json')['sha256']
    return m,sig
def evaluate_one(m,sig,material,label,p):
    dest=ROOT/'results'/f'common_{label}_{material}'
    if dest.exists():
        saved=load(dest/'result.json');np.testing.assert_array_equal(saved['p_mm'],p)
        assert saved['reference_mesh_sha256']==sig;return saved
    ts=time.perf_counter();metrics=m.solve(p,zero=True);br,bz,b,C,e=m.fields
    fitted,residual=a.fit_metrics(m.data,br,bz,C,25.)
    assert abs(fitted['rms_ppm']-metrics['rms_ppm'])<1e-7
    dest.mkdir();arrays={'r_mm':m.data['r_mm'],'z_mm':m.data['z_mm'],'weight_mm3':m.data['weight_mm3'],'Br_T':br,'Bz_T':bz,'Bmag_T':b,'residual_ppm':residual}
    np.savez_compressed(dest/'field_192.npz',**arrays);m.g.Save(str(dest/'solution.sol'))
    ret={'case':label,'material':material,'p_mm':np.asarray(p).tolist(),'reference_mesh_sha256':sig,
         'metrics':{'192':fitted},'model_metrics':metrics,'setup_s':m.setup_s,'wall_s':time.perf_counter()-ts,
         'h_factor':.25,'order':4,'L_m':4.8,'tol':1e-11,'ne':m.mesh.ne,'ndof':m.fes.ndof,
         'coordinate_convention':'Solution on identical flat reference mesh. Physical field uses nonlinear mesh pullback. ROI deformation is zero, so stored ROI coordinates are physical.',
         'solution_warning':'Outside fixed ROI, use Model.Bp and inverse deformation; plain axisym.B on this reference solution is not the physical field.'}
    write_json(dest/'result.json',ret);print('COMMON PRECISION',label,material,fitted['rms_ppm'],ret['wall_s'],flush=True)
    return ret
def evaluate_phase(phase,p):
    baseline=np.array(load(ROOT/'baseline/selected_candidate.json')['p_mm']);out={};start=time.perf_counter()
    for material in ['sensors2024','ma2015']:
        m,sig=model(material)
        evaluate_one(m,sig,material,'unregularized',baseline)
        out[material]=evaluate_one(m,sig,material,'phase'+phase,p)
        del m;gc.collect()
    write_json(ROOT/'study'/('phase'+phase)/'common_precision.json',{'results':out,'wall_s':time.perf_counter()-start})
    return out
