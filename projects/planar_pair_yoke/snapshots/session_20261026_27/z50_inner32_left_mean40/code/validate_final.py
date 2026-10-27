"""Sequential independent cold validation. No optimization."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import argparse,json,time,hashlib,traceback
from pathlib import Path
import numpy as np
import psutil
from homogeneity_engine import HomogeneityEngine,ROOT
from engine42 import emit,update_status
from objective import value_and_derivative
from roi_evaluation import quadrature
from material_law import steel_statistics
from symmetry import measure_field_symmetry
from case_spec import read_case,layout
from constraint_tools import diagnostics

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--case',choices=['base','refined','expanded'],required=True);args=ap.parse_args()
    label=args.case;started=time.perf_counter()
    opt=json.loads((ROOT/'config/optimization.json').read_text());result=json.loads((ROOT/'results/optimizer_result.json').read_text())
    selection=json.loads((ROOT/'results/selected_candidate.json').read_text())
    q=np.asarray(selection['parameters'])
    parent=Path(opt['source_run']);folder={'base':'base','refined':'mesh_refined','expanded':'boundary_expanded'}[label]
    sourcecase=json.loads((parent/'config/case.json').read_text());case=read_case()
    cx,cz=case['ROI']['center_mm'];rx=case['ROI']['width_mm']/2;rz=case['ROI']['thickness_mm']/2
    for key in ('geometry_mm','steel','magnet'):assert sourcecase[key]==case[key],key
    meshfile=parent/'meshes'/folder/'mesh.vol'
    e=HomogeneityEngine(mesh_file=meshfile,initial_solution='')
    e.phase='final_'+label+'_cold'
    J,_,record=e.evaluate_uniformity(q,gradient=False,cold=True)
    e.g.Save(str(ROOT/'results'/('final_'+label+'_cold.sol')))
    vals=e.locations.evaluate_prepared(e.b,e.prepared,e.mesh,e.revision)
    phi=np.linspace(0,2*np.pi,1600,endpoint=False)
    bx=cx+rx*np.cos(phi);bz=cz+rz*np.sin(phi)
    boundary=e.locations.evaluate(e.b,e.mesh,(bx,bz),e.revision,.001)
    mags=np.r_[np.linalg.norm(vals,axis=-1).ravel(),np.linalg.norm(boundary,axis=-1)]
    record.update(case=label,selection=selection['selection'],ndof=e.fes.ndof,mesh_file=str(meshfile),mesh_sha256=hashlib.sha256(meshfile.read_bytes()).hexdigest(),
        mesh_generation_s=0.,mesh_reused_readonly=True,mesh_metadata=json.loads((meshfile.parent/'mesh_metadata.json').read_text()),
        sampled_min_mT=float(mags.min()*1000),sampled_max_mT=float(mags.max()*1000),
        sampled_p2p_mean_ppm=float(np.ptp(mags)/record['mean_B_T']*1e6),p2p_sampling='40000 interior quadrature points plus1600 ellipse-boundary points',
        symmetry=measure_field_symmetry(e,cz))
    qr=[]
    for nr,na in [(50,200),(100,400),(150,600),(200,800)]:
        x,z,w=quadrature(case['ROI'],nradius=nr,nangle=na)
        v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
        _,m=value_and_derivative(v,w,coordinates_mm=np.stack((x,z),axis=-1),center_mm=case['ROI']['center_mm'],slope_weight=opt['slope_weight']);qr.append(dict(radial=nr,azimuth=na,points=w.size,**m))
    record['quadrature_checks']=qr
    record['steel']=steel_statistics(e.mesh,e.b,1.91)
    record['steel']['count_samples_above_table']=int(round(record['steel']['fraction_samples_above_table_endpoint']*record['steel']['samples']))
    record['steel']['tail']='vacuum_c1';record['steel']['fraction_is_not_area_fraction']=True
    raw=[]
    for h in [.1,.05,.025]:
        xx=cx+np.array([h,-h,0,0]);zz=np.array([cz,cz,cz+h,cz-h])
        m=np.linalg.norm(e.locations.evaluate(e.b,e.mesh,(xx,zz),e.revision,.001),axis=-1)
        raw.append(dict(halfwidth_mm=h,gx_uT_per_mm=float((m[0]-m[1])/(2*h)*1e6),gz_uT_per_mm=float((m[2]-m[3])/(2*h)*1e6)))
    record['raw_point_gradients_diagnostic_only']=raw
    if label!='base':
        xx,zz=np.meshgrid(np.linspace(cx-rx,cx+rx,401),np.linspace(cz-rz,cz+rz,161))
        vv=e.locations.evaluate(e.b,e.mesh,(xx,zz),e.revision,.001)
        np.savez_compressed(ROOT/'results'/('final_ROI_map_'+label+'.npz'),x_mm=xx,z_mm=zz,vectors=vv,ellipse_mask=((xx-cx)/rx)**2+((zz-cz)/rz)**2<=1)
    if label=='base':
        gradient,gtiming=e.objective_gradient(vals)
        scaled=gradient*result['actual_objective_scale']
        trial=q-scaled;sr=np.hypot(trial[:16],trial[16:])
        projector=np.minimum(1,3/np.maximum(sr,np.finfo(float).tiny))
        projected=trial*np.r_[projector,projector]
        strengths=np.hypot(q[:16],q[16:])
        angular=-q[16:]*gradient[:16]+q[:16]*gradient[16:]
        radial=(q[:16]*gradient[:16]+q[16:]*gradient[16:])/np.maximum(strengths,np.finfo(float).tiny)
        polar_gradient=np.r_[angular,radial]*result['actual_objective_scale']
        polar_projected=polar_gradient.copy()
        pr=polar_projected[16:]
        pr[(strengths<=1e-12)&(pr>0)]=0
        pr[(strengths>=3-1e-12)&(pr<0)]=0
        record['objective_stationarity_diagnostic']=dict(source_gradient=gradient.tolist(),
            angle_gradient_per_rad=angular.tolist(),strength_gradient=radial.tolist(),
            projected_gradient_mapping_norm_scaled=float(np.linalg.norm(q-projected)),
            projected_gradient_mapping_max_scaled=float(np.max(abs(q-projected))),
            projected_polar_gradient_inf_scaled=float(np.max(abs(polar_projected))),
            polar_gradient_scaled=polar_gradient.tolist(),
            continuation_g_tol=result.get('gtol_scaled'),
            objective_scale=result['actual_objective_scale'],sensitivity_timing=gtiming,
            interpretation='Diagnostic only; no additional optimizer iteration or claim of convergence')
        pp=np.r_[np.arctan2(q[16:],q[:16]),strengths]
        record['constrained_KKT']=diagnostics(pp,gradient,np.asarray(gtiming['mean_source_gradient']),record['mean_B_T'],result['actual_objective_scale'],opt['mean_field_lower_bound_T'])
        from nnls_kkt import diagnostics as nnls_diagnostics
        record['strict_active_set_KKT']=record['constrained_KKT']
        record['constrained_KKT']=nnls_diagnostics(pp,gradient,np.asarray(gtiming['mean_source_gradient']),record['mean_B_T'],result['actual_objective_scale'],opt['mean_field_lower_bound_T'])
        x,z=np.meshgrid(np.linspace(cx-rx,cx+rx,401),np.linspace(cz-rz,cz+rz,161))
        v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
        np.savez_compressed(ROOT/'results/final_ROI_map.npz',x_mm=x,z_mm=z,vectors=v,ellipse_mask=((x-cx)/rx)**2+((z-cz)/rz)**2<=1)
        x,z=np.meshgrid(np.linspace(-50,50,401),np.linspace(-14,max(60,cz+16),361))
        v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
        np.savez_compressed(ROOT/'results/final_field_map.npz',x_mm=x,z_mm=z,vectors=v)
        x=np.zeros(481);z=np.linspace(28,100,481)
        v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
        np.savez_compressed(ROOT/'results/final_centerline.npz',z_mm=z,vectors=v)
        # Exact same plot grid and same fixed ROI, using the preserved initial state.
        e.g.Load(str(ROOT/'results/initial_savedmesh.sol'))
        iv=e.locations.evaluate_prepared(e.b,e.prepared,e.mesh,e.revision)
        ib=e.locations.evaluate(e.b,e.mesh,(bx,bz),e.revision,.001)
        im=np.r_[np.linalg.norm(iv,axis=-1).ravel(),np.linalg.norm(ib,axis=-1)]
        initial=json.loads((ROOT/'results/initial_metrics.json').read_text())
        initial_p2p=dict(sampled_p2p_mean_ppm=float(np.ptp(im)/initial['mean_B_T']*1e6),
            sampled_min_mT=float(im.min()*1000),sampled_max_mT=float(im.max()*1000),sampling=record['p2p_sampling'])
        (ROOT/'results/initial_p2p.json').write_text(json.dumps(initial_p2p,indent=2)+'\n')
        x,z=np.meshgrid(np.linspace(cx-rx,cx+rx,401),np.linspace(cz-rz,cz+rz,161))
        v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
        np.savez_compressed(ROOT/'results/initial_ROI_map.npz',x_mm=x,z_mm=z,vectors=v,ellipse_mask=((x-cx)/rx)**2+((z-cz)/rz)**2<=1)
        x,z=np.meshgrid(np.linspace(-50,50,401),np.linspace(-14,max(60,cz+16),361))
        v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
        np.savez_compressed(ROOT/'results/initial_field_map.npz',x_mm=x,z_mm=z,vectors=v)
    record['validation_wall_s']=time.perf_counter()-started
    record['peak_working_set_bytes']=getattr(psutil.Process().memory_info(),'peak_wset',psutil.Process().memory_info().rss)
    record['actual_process_priority']=int(psutil.Process().nice())
    record['thread_environment']={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')}
    vp=ROOT/'results'/('validation_'+label+'.json');vt=vp.with_suffix('.pending');vt.write_text(json.dumps(record,indent=2,allow_nan=False)+'\n',encoding='utf8');os.replace(vt,vp)
    update_status(stage='validation_'+label+'_complete',RMS_ppm=record['RMS_ppm'],mean_mT=record['mean_B_T']*1000,elapsed_validation_s=record['validation_wall_s'])
    emit('validation_complete',case=label,RMS_ppm=record['RMS_ppm'],mean_mT=record['mean_B_T']*1000,center_mT=record['center_Bmag_T']*1000,
        p2p_ppm=record['sampled_p2p_mean_ppm'],ndof=e.fes.ndof,wall_s=record['validation_wall_s'])

if __name__=='__main__':
    try:main()
    except Exception:
        (ROOT/'logs/final_validation_failure.txt').write_text(traceback.format_exc(),encoding='utf8');raise
