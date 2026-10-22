"""Cold fresh-mesh and independent accuracy checks, never optimizer iterations."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time,traceback
import numpy as np
import ngsolve as ng
from evaluate_stage2 import evaluate,resource_policy
from mesh_kernel import B
from material_law import SteelLaw,steel_statistics
from roi_evaluation import quadrature
from objective import value_and_derivative
from native_backend import PointLocationCache
from case_spec import read_case
from telemetry import ROOT,atomic_json,emit,status

def load_result(tag,cfg):
    path=ROOT/'evaluations'/tag;m=ng.Mesh(str(path/'mesh.vol'));f=ng.H1(m,order=cfg['numerics']['order'],dirichlet='outer');g=ng.GridFunction(f);g.Load(str(path/'solution.sol'));return m,f,g,B(g)

def main():
    resource_policy();cfg=read_case();opt=json.loads((ROOT/'results/optimization_result.json').read_text());best=opt['best_observed'];assert best is not None
    theta=np.asarray(best['angles_rad']);(ROOT/'evaluations').mkdir(exist_ok=True);started=time.perf_counter()
    status(stage='final_cold_validation',optimizer_iterations=opt['accepted_iterations'],objective_evaluations=opt['objective_and_gradient_evaluations'])
    cold=evaluate(theta,'final_cold');candidates=[dict(tag=cold['tag'],RMS_ppm=cold['RMS_ppm'],angles_rad=theta.tolist())]
    last_theta=np.asarray(opt['last_accepted_angles_rad']);angle_gap=np.max(abs(np.angle(np.exp(1j*(last_theta-theta)))))
    if angle_gap>1e-7:
        terminal=evaluate(last_theta,'last_accepted_cold');candidates.append(dict(tag=terminal['tag'],RMS_ppm=terminal['RMS_ppm'],angles_rad=last_theta.tolist()))
        if terminal['relative_variance']<cold['relative_variance']:cold=terminal;theta=last_theta
    atomic_json(ROOT/'results/final_solution_selection.json',{'candidates':candidates,'selected_tag':cold['tag'],'selection':'lowest RMS among fresh cold evaluations of best-observed and terminal angles; no new optimizer iteration'})
    atomic_json(ROOT/'results/final_cold_comparison.json',{'optimizer_observed_RMS_ppm':best['RMS_ppm'],'selected_fresh_cold_RMS_ppm':cold['RMS_ppm'],'delta_RMS_ppm_from_observed_best':cold['RMS_ppm']-best['RMS_ppm'],'angles_deg':cold['shape_angles_deg'],'selected_tag':cold['tag']})
    emit('final_cold_result',RMS_ppm=cold['RMS_ppm'],mean_mT=cold['mean_B_T']*1000,center_mT=cold['center_Bmag_T']*1000,angles_deg=cold['shape_angles_deg'],difference_from_observed_best_ppm=cold['RMS_ppm']-best['RMS_ppm'])
    mesh,fes,g,field=load_result(cold['tag'],cfg);t=time.perf_counter();x,z,w=quadrature(cfg['ROI'],nradius=200,nangle=800)
    cache=PointLocationCache();prepared=cache.prepare(mesh,(x,z),'final_cold_high_quadrature',.001);vals=cache.evaluate_prepared(field,prepared,mesh,'final_cold_high_quadrature');_,metrics=value_and_derivative(vals,w)
    high=dict(**metrics,points=int(w.size),timing_s=time.perf_counter()-t,delta_RMS_ppm=metrics['RMS_ppm']-cold['RMS_ppm'],delta_mean_T=metrics['mean_B_T']-cold['mean_B_T']);atomic_json(ROOT/'validation/final_ROI_integration.json',high)
    law=SteelLaw(cfg['steel']['selected'],cfg['steel']['tail'],cfg['steel']['tail_transition_T']);steel=steel_statistics(mesh,field,float(law.bh[-1,0]));steel['samples_above_table_endpoint']=round(steel['fraction_samples_above_table_endpoint']*steel['samples']);steel['fraction_is_sample_count_not_area_fraction']=True
    atomic_json(ROOT/'validation/final_steel_diagnostics.json',steel);atomic_json(ROOT/'config/material_metadata.json',law.metadata);emit('final_ROI_and_steel_check',ROI_delta_ppm=high['delta_RMS_ppm'],steel=steel)
    del mesh,fes,g,field,cache,prepared,vals
    status(stage='final_mesh_sensitivity');fine=evaluate(theta,'final_fine_mesh',h_factor=.5)
    status(stage='final_boundary_sensitivity');boundary=evaluate(theta,'final_boundary_1920',L_mm=1920.)
    deltas={name:dict(delta_RMS_ppm=q['RMS_ppm']-cold['RMS_ppm'],delta_mean_mT=(q['mean_B_T']-cold['mean_B_T'])*1000,delta_center_mT=(q['center_Bmag_T']-cold['center_Bmag_T'])*1000,delta_center_components_mT=((np.array(q['center_Bx_Bz_T'])-cold['center_Bx_Bz_T'])*1000).tolist()) for name,q in [('fine_mesh',fine),('expanded_boundary',boundary)]}
    with np.load(ROOT/'evaluations'/cold['tag']/'ROI.npz') as data:baseB=data['B'].copy();basew=data['weights'].copy();basex=data['x_mm'].copy();basez=data['z_mm'].copy()
    base_ppm=(np.linalg.norm(baseB,axis=-1)/cold['mean_B_T']-1)*1e6
    for name,tag,q in [('fine_mesh','final_fine_mesh',fine),('expanded_boundary','final_boundary_1920',boundary)]:
        with np.load(ROOT/'evaluations'/tag/'ROI.npz') as data:
            assert np.array_equal(basex,data['x_mm']) and np.array_equal(basez,data['z_mm']) and np.array_equal(basew,data['weights']);deltaB=data['B']-baseB;ppm=(np.linalg.norm(data['B'],axis=-1)/q['mean_B_T']-1)*1e6
        residual_difference=ppm-base_ppm
        deltas[name].update(ROI_component_max_abs_difference_T=np.max(abs(deltaB),axis=(0,1)).tolist(),ROI_component_weighted_RMS_difference_T=np.sqrt(np.sum(basew[...,None]*deltaB**2,axis=(0,1))).tolist(),mean_normalized_ppm_residual_difference_RMS=float(np.sqrt(np.sum(basew*residual_difference**2))),mean_normalized_ppm_residual_difference_max_abs=float(np.max(abs(residual_difference))))
    initial=json.loads((ROOT/'reference/initial_result.json').read_text())
    summary=dict(initial=initial,optimizer=opt,final_cold=cold,ROI_high_quadrature=high,fine_mesh=fine,expanded_boundary=boundary,sensitivity=deltas,steel=steel,improvement_RMS_percent=100*(1-cold['RMS_ppm']/initial['RMS_ppm']),verification_elapsed_s=time.perf_counter()-started,all_optimization_finished=True,final_validation_complete=True,figures_pending=True)
    atomic_json(ROOT/'results/final_summary.json',summary);status(stage='final_validation_complete',optimizer_iterations=opt['accepted_iterations'],final_RMS_ppm=cold['RMS_ppm'],final_mean_mT=cold['mean_B_T']*1000)
    emit('final_validation_complete',RMS_ppm=cold['RMS_ppm'],mean_mT=cold['mean_B_T']*1000,sensitivity=deltas,verification_elapsed_s=summary['verification_elapsed_s'])
if __name__=='__main__':
    try:main()
    except BaseException:
        (ROOT/'logs'/('final_validation_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');status(stage='final_validation_failed');raise
