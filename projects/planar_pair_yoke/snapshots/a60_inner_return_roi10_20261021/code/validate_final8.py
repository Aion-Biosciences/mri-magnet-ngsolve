"""Final fixed-angle cold solves on a finer mesh and a larger boundary."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import json,time
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
from case_spec import read_case,layout
from material_law import SteelLaw,MU0
from steel_diagnostics import quantified_steel_statistics as steel_statistics
from solve_initial import geometry,B,magnetic_source
from native_backend import PointLocationCache
from roi_evaluation import quadrature
from objective import value_and_derivative
from engine8 import emit,update_status
R=Path(__file__).resolve().parents[1]
def save(p,data):p.write_text(json.dumps(data,indent=2),encoding='utf-8')

def solve_accuracy_case(name,L,h,angles,strengths,config):
    dest=R/'results/accuracy'/name
    if (dest/'result.json').exists():
        record=json.loads((dest/'result.json').read_text());data=np.load(dest/'roi.npz')
        assert record['L_m']==L and record['h_factor']==h
        assert record['shape_angles_deg']==[0]*4 and np.max(abs(np.array(record['theta_deg'])-np.rad2deg(angles)))<1e-12
        assert np.max(abs(np.array(record['strengths'])-strengths))<1e-12
        assert record['nonlinear'][-1]['relative_residual']<2e-14
        emit('accuracy_reuse_saved_case',case=name,nonlinear_solve_repeated=False)
        return record,data['B'],data['weights']
    dest.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();plan=layout(config,shape_angles_deg=[0]*4,
                                        magnetization_angles_deg=np.rad2deg(angles))
    assert plan['shape_angles_deg']==[0.]*4
    update_status(stage='accuracy_validation',substage='mesh_generation',accuracy_case=name)
    mesh,areas=geometry(config,plan,L,h);meshed=time.perf_counter()
    fes=ng.H1(mesh,order=3,dirichlet='outer');u,v=fes.TnT();g=ng.GridFunction(fes)
    bu,bv=B(u),B(v);mag=ng.sqrt(bu*bu+1e-24)
    law=SteelLaw(config['steel']['selected'],config['steel']['tail'],config['steel']['tail_transition_T'])
    nu=mesh.MaterialCF({'steel':law.cf(mag)/mag,**{
        p['name']:1/(MU0*config['magnet']['mur']) for p in plan['solids'] if p['name'].startswith('mag_')}},default=1/MU0)
    hc=config['magnet']['Hc_A_m']
    sx=mesh.MaterialCF({f'mag_inner_{i}':hc*strengths[i]*np.cos(angles[i]) for i in range(4)},default=0)
    sz=mesh.MaterialCF({'mag_left':hc,'mag_right':-hc,
        **{f'mag_inner_{i}':hc*strengths[i]*np.sin(angles[i]) for i in range(4)}},default=0)
    form=ng.BilinearForm(fes,symmetric=True)
    form+=(MU0*(nu*bu*bv-sx*bv[0]-sz*bv[1]))*ng.dx(bonus_intorder=6)
    res=g.vec.CreateVector();delta=g.vec.CreateVector();trial=g.vec.CreateVector()
    free=np.array(fes.FreeDofs(),dtype=bool);history=[];r0=None
    for it in range(55):
        form.Apply(g.vec,res);norm=float(np.linalg.norm(res.FV().NumPy()[free]))
        if r0 is None:r0=norm
        relative=norm/r0;history.append(dict(iteration=it,relative_residual=relative))
        update_status(stage='accuracy_validation',substage='cold_nonlinear_solve',accuracy_case=name,
            accuracy_Newton_iteration=it,accuracy_relative_residual=relative)
        emit('accuracy_newton',case=name,iteration=it,relative_residual=relative)
        if relative<2e-14:break
        form.AssembleLinearization(g.vec)
        delta.data=form.mat.Inverse(fes.FreeDofs(),inverse='sparsecholesky')*res
        old=g.vec.FV().NumPy().copy();alpha=1.
        for ls in range(20):
            g.vec.FV().NumPy()[:]=old-alpha*delta.FV().NumPy()
            form.Apply(g.vec,trial);nr=float(np.linalg.norm(trial.FV().NumPy()[free]))
            if nr<norm*(1-1e-4*alpha):break
            alpha*=.5
        else:raise RuntimeError('Accuracy-case backtracking failed')
        history[-1]['step']=alpha
    else:raise RuntimeError('Accuracy-case nonlinear convergence failed')
    solved=time.perf_counter();field=B(g);cache=PointLocationCache()
    x,z,w=quadrature(config['ROI'],nradius=100,nangle=400)
    values=cache.evaluate(field,mesh,(x,z),name,.001)
    J,metric=value_and_derivative(values,w)
    center=np.asarray(field(mesh(0,.018)))
    mesh.ngmesh.Save(str(dest/'mesh.vol'));g.Save(str(dest/'solution.sol'))
    np.savez_compressed(dest/'roi.npz',x_mm=x,z_mm=z,weights=w,B=values)
    record=dict(case=name,L_m=L,h_factor=h,ndof=fes.ndof,ne=mesh.ne,areas_m2=areas,
        theta_deg=np.rad2deg(angles).tolist(),strengths=strengths.tolist(),shape_angles_deg=[0]*4,cold_start=True,
        **metric,center_Bx_Bz_T=center.tolist(),center_Bmag_T=float(np.linalg.norm(center)),
        nonlinear=history,timings_s=dict(mesh=meshed-start,nonlinear_solve=solved-meshed,
            ROI_and_save=time.perf_counter()-solved,total=time.perf_counter()-start),
        steel_statistics=steel_statistics(mesh,field,law.bh[-1,0]))
    save(dest/'result.json',record)
    emit('accuracy_case_complete',case=name,mean_mT=metric['mean_B_T']*1000,
         RMS_ppm=metric['RMS_ppm'],ndof=fes.ndof,timings_s=record['timings_s'])
    return record,values,w

def main():
    start=time.perf_counter();config=read_case()
    import ctypes
    try:
        from threadpoolctl import threadpool_info
        pools=threadpool_info()
    except ImportError:pools='threadpoolctl unavailable; environment settings only'
    resource=dict(ngsolve_threads=ng.GetNumThreads(),BLAS_pools=pools,
        environment={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')})
    if os.name=='nt':
        ctypes.windll.kernel32.GetPriorityClass.argtypes=[ctypes.c_void_p]
        resource['process_priority_class']=int(ctypes.windll.kernel32.GetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess()))
    save(R/'results/accuracy_resource_policy.json',resource)
    opt=json.loads((R/'results/optimizer_result.json').read_text())
    cold=json.loads((R/'results/cold_verification.json').read_text())['cold']
    angles=np.array(opt['best']['theta_rad']);strengths=np.array(opt['best']['strengths'])
    source=Path(json.loads((R/'config/optimization.json').read_text())['source_run'])
    raw=NGMesh(dim=2);raw.Load(str(source/'results/base_mesh/mesh.vol'));mesh=ng.Mesh(raw)
    fes=ng.H1(mesh,order=3,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(R/'results/final_cold.sol'));field=B(g)
    baseline_steel=steel_statistics(mesh,field,SteelLaw(config['steel']['selected'],config['steel']['tail'],config['steel']['tail_transition_T']).bh[-1,0])
    save(R/'results/baseline_steel_statistics.json',baseline_steel)
    emit('baseline_steel_diagnostics',**baseline_steel)
    cache=PointLocationCache();qtests=[]
    for nr,na in [(50,200),(100,400),(160,640)]:
        x,z,w=quadrature(config['ROI'],nradius=nr,nangle=na)
        values=cache.evaluate(field,mesh,(x,z),'fixed960',.001);J,metric=value_and_derivative(values,w)
        qtests.append(dict(radial_order=nr,angular_points=na,**metric))
    base=np.load(R/'results/final_ROI.npz')
    reference=base['B'];weights=base['weights'];reference_mean=cold['mean_B_T']
    ref_ppm=(np.linalg.norm(reference,axis=-1)/reference_mean-1)*1e6
    records={};comparisons={}
    for name,L,h in [('mesh_refined',.960,.50),('boundary_expanded',1.920,.65)]:
        record,values,w=solve_accuracy_case(name,L,h,angles,strengths,config);records[name]=record
        difference=values-reference;ppm=(np.linalg.norm(values,axis=-1)/record['mean_B_T']-1)*1e6
        comparisons[name]=dict(mean_B_difference_T=record['mean_B_T']-reference_mean,
            mean_B_relative_difference_ppm=(record['mean_B_T']/reference_mean-1)*1e6,
            RMS_difference_ppm=record['RMS_ppm']-cold['RMS_ppm'],
            max_ROI_vector_difference_T=float(np.linalg.norm(difference,axis=-1).max()),
            RMS_ROI_vector_difference_T=float(np.sqrt(np.sum(w*np.sum(difference**2,axis=-1)))),
            RMS_ppm_residual_difference=float(np.sqrt(np.sum(w*(ppm-ref_ppm)**2))),
            independently_generated_mesh=True)
        save(R/'results/accuracy_validation.json',dict(complete=False,quadrature=qtests,cases=records,comparison_to_optimizer_mesh=comparisons))
    # ROI p2p includes dense interior and boundary samples; no complete-window grid.
    cx,cz=config['ROI']['center_mm'];a=config['ROI']['width_mm']/2;b=config['ROI']['thickness_mm']/2
    x,z=np.meshgrid(np.linspace(cx-a,cx+a,801),np.linspace(cz-b,cz+b,161))
    mask=((x-cx)/a)**2+((z-cz)/b)**2<=1+1e-14
    phi=np.linspace(0,2*np.pi,1440,endpoint=False)
    xx=np.r_[x[mask],cx+a*np.cos(phi)];zz=np.r_[z[mask],cz+b*np.sin(phi)]
    values=cache.evaluate(field,mesh,(xx,zz),'fixed960',.001);mag=np.linalg.norm(values,axis=-1)
    p2p=dict(sample_points=len(xx),min_B_T=float(mag.min()),max_B_T=float(mag.max()),
        p2p_T=float(np.ptp(mag)),p2p_mean_ppm=float(np.ptp(mag)/reference_mean*1e6),
        sampled_not_certified_global=True)
    resume_wall=time.perf_counter()-start
    prior_completed=records['mesh_refined']['timings_s']['total'] if (R/'logs/accuracy_failure.log').exists() else 0.
    out=dict(complete=True,quadrature=qtests,cases=records,comparison_to_optimizer_mesh=comparisons,baseline_steel_statistics=baseline_steel,
        primary_result_remains_optimizer_mesh_L960=True,p2p=p2p,elapsed_s=time.perf_counter()-start,
        current_process_wall_s=resume_wall,previous_completed_case_s=prior_completed,
        measured_active_work_s=resume_wall+prior_completed,
        timing_note=('Resumed process plus previously completed fine-mesh case; failed work and repair downtime excluded.' if prior_completed else 'Full validation process wall time.'),
        stages_executed=['stage1_only'],shape_angles_deg=[0]*4,no_linear_detrending=True)
    save(R/'results/accuracy_validation.json',out)
    update_status(stage='accuracy_validation_complete',substage='pending_figures_and_report',accuracy_validation_pending=False)
    emit('accuracy_validation_complete',comparisons=comparisons,quadrature_RMS_delta_ppm=qtests[-1]['RMS_ppm']-qtests[-2]['RMS_ppm'],
         elapsed_s=out['elapsed_s'])
if __name__=='__main__':
    try:main()
    except BaseException:
        import traceback
        (R/'logs/accuracy_failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        raise
