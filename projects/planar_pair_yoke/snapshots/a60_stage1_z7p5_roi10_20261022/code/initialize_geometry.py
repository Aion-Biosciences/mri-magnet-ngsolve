"""Create the authorized mesh and evaluate the moved-only initial magnetic setting."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time,hashlib,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from case_spec import read_case,layout,geometry_signature
from solve_initial import geometry
from engine8 import Engine8,emit,update_status
from roi_evaluation import quadrature
from objective import value_and_derivative
R=Path(__file__).resolve().parents[1]
def save(name,q):(R/'results'/name).write_text(json.dumps(q,indent=2),encoding='utf-8')
def main():
    assert not (R/'results/base_mesh/mesh.vol').exists(),'Inspect an existing mesh before restart'
    start=time.perf_counter();config=read_case();plan=layout(config);opt=json.loads((R/'config/optimization.json').read_text())
    centers=np.array(plan['inner_centers_x_mm']);size=config['geometry_mm']['inner_size']
    gaps=dict(left_main_mm=float(centers[0]-size/2+20),right_main_mm=float(20-centers[-1]-size/2),
        adjacent_inner_mm=(np.diff(centers)-size).tolist(),yoke_vertical_mm=config['geometry_mm']['inner_center_z']-size/2)
    assert abs(gaps['left_main_mm']-13/6)<1e-12 and abs(gaps['right_main_mm']-13/6)<1e-12
    assert all(g>0 for g in gaps['adjacent_inner_mm']) and gaps['yoke_vertical_mm']==6.0
    update_status(stage='new_geometry_mesh_generation')
    mesh,areas=geometry(config,plan,.960,.65)
    mesh.ngmesh.Save(str(R/'results/base_mesh/mesh.vol'))
    fes=ng.H1(mesh,order=3,dirichlet='outer');zero=ng.GridFunction(fes);zero.vec[:]=0;zero.Save(str(R/'results/zero_seed.sol'))
    mesh_sha=hashlib.sha256((R/'results/base_mesh/mesh.vol').read_bytes()).hexdigest()
    oldmesh=Path(opt['previous_run'])/'results/base_mesh/mesh.vol'
    old_sha=hashlib.sha256(oldmesh.read_bytes()).hexdigest();assert mesh_sha!=old_sha
    save('geometry_validation.json',dict(passed=True,centers_x_mm=centers.tolist(),centers_z_mm=[7.5]*4,
        shape_angles_deg=[0.]*4,gaps=gaps,intersections=False,positions_optimized=False,
        geometry_signature=geometry_signature(config),areas_m2=areas,ndof=fes.ndof,ne=mesh.ne,
        mesh_sha256=mesh_sha,previous_mesh_sha256=old_sha,old_mesh_reused=False,old_point_cache_reused=False,
        mesh_and_seed_s=time.perf_counter()-start))
    del mesh,fes,zero
    engine=Engine8();engine.phase='moved_only_initial'
    initial=np.array(opt['initial_parameters']);hc=engine.config['magnet']['Hc_A_m']
    sources=[]
    for i,x in enumerate(centers):
        pt=engine.mesh(x*.001,.0075);actual=np.array([engine.source_x(pt),engine.source_z(pt)])
        expected=hc*initial[4+i]*np.array([np.cos(initial[i]),np.sin(initial[i])])
        assert np.max(abs(actual-expected))<1e-7 and float(engine.mur_cf(pt))==1.05
        sources.append(dict(index=i,center_x_mm=float(x),center_z_mm=7.5,Hc_xz_A_m=actual.tolist(),mur=1.05))
    for x in [*centers,0.]:
        pt=engine.mesh(x*.001,.005);assert float(engine.mur_cf(pt))==1. and float(engine.source_x(pt))==0. and float(engine.source_z(pt))==0.
    for x,sign in [(-.025,1),(.025,-1)]:
        pt=engine.mesh(x,.005);assert abs(engine.source_x(pt))<1e-7 and abs(engine.source_z(pt)-sign*hc)<1e-7
    save('source_tests.json',dict(passed=True,sources=sources,vacated_inner_centers_and_center_are_air=True,all_four_shifted_up_mm=2.5,body_fixed_axis_aligned=True,main_fixed=True,
        strength_bounds=[0.,3.],zero_strength_keeps_mur_1p05=True))
    J,g,record=engine.evaluate(initial,gradient=True,cold=True)
    values=engine.locations.evaluate_prepared(engine.b,engine.prepared,engine.mesh,engine.revision)
    save('initial.json',record);engine.g.Save(str(R/'results/initial.sol'))
    np.savez_compressed(R/'results/initial_ROI.npz',B=values,weights=engine.w,x_mm=engine.x,z_mm=engine.z)
    opt['objective_reference_J']=J;(R/'config/optimization.json').write_text(json.dumps(opt,indent=2),encoding='utf-8')
    old=json.loads((R/'reference/previous_cold_verification.json').read_text())['cold']
    emit('moved_only_initial_complete',RMS_ppm=record['RMS_ppm'],mean_mT=record['mean_B_T']*1000,
        center_mT=record['center_Bmag_T']*1000,center_Bx_Bz_mT=(np.array(record['center_Bx_Bz_T'])*1000).tolist(),
        old_geometry_RMS_ppm=old['RMS_ppm'],cold_s=record['total_s'],ndof=engine.fes.ndof)
    qtests=[]
    for nr,na in [(50,200),(100,400),(160,640)]:
        x,z,w=quadrature(config['ROI'],nradius=nr,nangle=na)
        prep=engine.locations.prepare(engine.mesh,(x,z),engine.revision,.001)
        field=engine.locations.evaluate_prepared(engine.b,prep,engine.mesh,engine.revision)
        _,metric=value_and_derivative(field,w);qtests.append(dict(nradius=nr,nangle=na,**metric))
    error=qtests[-1]['RMS_ppm']-qtests[1]['RMS_ppm']
    save('initial_ROI_quadrature.json',dict(cases=qtests,high_minus_default_RMS_ppm=error,passed=abs(error)<.1))
    assert abs(error)<.1,'Review quadrature resolution before optimization'
    x,z,w=engine.x,engine.z,engine.w
    assert abs(w.sum()-1)<1e-12 and np.max((x/5)**2+(z-18)**2)<1.
    assert abs(np.sum(w*x*x)-6.25)<1e-12 and abs(np.sum(w*(z-18)**2)-.25)<1e-12
    synthetic=np.stack((.05+1e-4*x,np.zeros_like(x)),axis=-1)
    _,test=value_and_derivative(synthetic,w);assert abs(test['RMS_ppm']-5000.)<1e-7
    save('ROI_definition_tests.json',dict(passed=True,ROI=config['ROI'],points=int(w.size),area_weight_sum=float(w.sum()),
        synthetic_linear_gradient_RMS_ppm=test['RMS_ppm'],old_point_cache_reused=False))
    save('initial_counts.json',engine.counts());save('initial_preparation_timing.json',dict(total_s=time.perf_counter()-start))
    update_status(stage='moved_initial_and_quadrature_complete',initial_reported=True,optimizer_iteration=0,
        mesh_rebuilt=True,old_mesh_reused=False,gradient_validation_pending=True)
if __name__=='__main__':
    try:main()
    except BaseException:
        (R/'logs/initial_failure.log').write_text(traceback.format_exc(),encoding='utf-8');raise

