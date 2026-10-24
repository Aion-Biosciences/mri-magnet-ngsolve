"""Independent cold verification of the saved best; no optimizer or remeshing."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import argparse,json,time
import numpy as np
from scipy.optimize import root
from scipy.interpolate import BSpline
from height_engine import HeightEngine,emit,update_status
from stationary_fit import StationaryFit
from roi_evaluation import quadrature,metrics_from_vectors
from material_law import steel_statistics
from symmetry import measure_field_symmetry
R=Path(__file__).resolve().parents[1]


def main(name):
    start=time.perf_counter();trial=json.loads((R/'config/trial.json').read_text());source=Path(trial['source'])
    best=json.loads((R/'checkpoints/best.json').read_text());p=np.array(best['components_xz']);z0=best['z_mm'];y=np.r_[p,z0/10.]
    options={}
    if name!='base':options=dict(mesh_file=R/f'meshes/{name}/mesh.vol',initial_solution=False)
    engine=HeightEngine(**options);engine.phase='final_cold_'+name
    g,j,record=engine.evaluate31(y,False,True);engine.g.Save(str(R/'results'/f'final_cold_{name}.sol'))
    variations=[]
    for radius,knot,degree,dz in [(.8,.5,4,.05),(.4,.5,4,.05),(1.2,.5,4,.05),(.8,.25,4,.05),(.8,.5,6,.05),(.8,.5,4,.025)]:
        fit=StationaryFit(radius=radius,knot_step=knot,degree_x=degree,dz=dz,nx=13 if degree==6 else 9)
        values=engine.locations.evaluate(engine.b,engine.mesh,(fit.xx,fit.zz),engine.revision,.001);coeff,mag=fit.field_coefficients(values)
        recovered=fit.evaluate(coeff,z0);recovered={k:(v.tolist() if isinstance(v,np.ndarray) else v) for k,v in recovered.items()}
        roots=fit.roots(coeff);spline=BSpline(fit.knots,coeff,5)
        def gradient2(xz):
            x,z=xz;t=x/radius;c=spline(z);dc=spline(z,1)
            return np.array([sum(i*c[i]*t**(i-1) for i in range(1,len(c)))/radius,sum(dc[i]*t**i for i in range(len(c)))])
        stationary=root(gradient2,[0,z0],tol=1e-10)
        variations.append(dict(radius_mm=radius,knot_step_mm=knot,x_degree=degree,sampling_dz_mm=dz,
             **recovered,vertical_roots_z_mm=roots,local_2d_stationary_xz_mm=stationary.x.tolist(),
             local_2d_root_success=bool(stationary.success),gradient2d_root_T_per_mm=gradient2(stationary.x).tolist(),
             signs_x=[float(gradient2([x,z0])[0]) for x in [-.2,0,.2]],
             signs_z=[float(gradient2([0,z0+d])[1]) for d in [-.2,0,.2]]))
    finite_differences=[]
    for h in [.025,.05,.1,.2,.4,.8]:
        values=engine.locations.evaluate(engine.b,engine.mesh,(np.array([h,-h,0,0]),np.array([z0,z0,z0+h,z0-h])),engine.revision,.001)
        mag=np.linalg.norm(values,axis=-1);grad=np.array([mag[0]-mag[1],mag[2]-mag[3]])/(2*h)
        finite_differences.append(dict(step_mm=h,gradient_T_per_mm=grad.tolist()))
    # Raw-FEM local signs and curvatures, independently of spline recovery.
    neighbor=[]
    for x,z in [(-.2,z0),(0,z0),(.2,z0),(0,z0-.2),(0,z0+.2)]:
        h=.025
        v=engine.locations.evaluate(engine.b,engine.mesh,(np.array([x+h,x-h,x,x]),np.array([z,z,z+h,z-h])),engine.revision,.001)
        m=np.linalg.norm(v,axis=-1);neighbor.append(dict(x_mm=x,z_mm=z,h_mm=h,gradient_T_per_mm=((m[[0,2]]-m[[1,3]])/(2*h)).tolist()))
    native_curvature=[];b0=float(np.linalg.norm(engine.b(engine.mesh(0,z0*.001))))
    for h in [.05,.1,.2]:
        xx=np.array([h,-h,0,0,h,h,-h,-h]);zz=z0+np.array([0,0,h,-h,h,-h,h,-h])
        v=engine.locations.evaluate(engine.b,engine.mesh,(xx,zz),engine.revision,.001);m=np.linalg.norm(v,axis=-1)
        cross=float((m[4]-m[5]-m[6]+m[7])/(4*h*h));native_curvature.append(dict(h_mm=h,hessian_T_per_mm2=[[(m[0]+m[1]-2*b0)/(h*h),cross],[cross,(m[2]+m[3]-2*b0)/(h*h)]]))
    roi=dict(engine.config['ROI']);roi['center_mm']=[0,z0];roi_results=[]
    for nr,na in [(50,200),(100,400),(160,640)]:
        xx,zz,w=quadrature(roi,nradius=nr,nangle=na)
        values=engine.locations.evaluate(engine.b,engine.mesh,(xx,zz),engine.revision,.001)
        center=np.asarray(engine.b(engine.mesh(0,z0*.001)))
        metrics,_=metrics_from_vectors(values,w,center)
        mag=np.linalg.norm(values,axis=-1)
        metrics.update(nradius=nr,nangle=na,p2p_T=float(np.ptp(mag)),p2p_mean_ppm=float(np.ptp(mag)/metrics['ROI_mean_Bmag_T']*1e6))
        roi_results.append(metrics)
        if nr==100:np.savez_compressed(R/'results'/f'final_ROI_{name}.npz',x_mm=xx,z_mm=zz,weights=w,B=values)
    steel=steel_statistics(engine.mesh,engine.b,engine.law.bh[-1,0])
    steel.update(samples_above_table_endpoint=int(round(steel['samples']*steel['fraction_samples_above_table_endpoint'])),
                 extension_law=engine.config['steel']['tail'],
                 extension_transition_T=engine.config['steel']['tail_transition_T'],
                 extension_formula=engine.law.metadata['tail_formula'],
                 material_provenance=engine.law.metadata['provenance_class'],
                 sample_fraction_is_area_fraction=False)
    output=dict(case=name,cold=record,recovery_checks=variations,native_central_differences=finite_differences,
                reference_ROI=roi,ROI_metrics=roi_results,steel=steel,total_s=time.perf_counter()-start,
                geometry_and_materials_unchanged_from_current_A80_base=True,geometry_changed_from_previous_fourlayer_yoke12=True,independently_cold_started=True,mesh_regenerated=False,
                numerical_clearance='fixed geometry inherited, all derivative samples in source-free near-air',
                native_neighborhood=neighbor,native_curvature=native_curvature,field_symmetry=measure_field_symmetry(engine,z0))
    (R/'results'/f'final_validation_{name}.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    emit('final_check_complete',case=name,z_mm=z0,gradient_T_per_mm=g.tolist(),B_mT=record['B_native_T']*1000,
         ROI_RMS_ppm=roi_results[1]['ROI_RMS_mean_ppm'],ndof=engine.fes.ndof,total_s=output['total_s'])


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--case',choices=['base','mesh_refined','boundary_expanded'],required=True)
    main(ap.parse_args().case)
