"""Independent cold, integration, mesh and boundary checks of the saved best."""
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
from case_spec import read_case,layout
from telemetry import ROOT,atomic_json,emit,status
from stop_control import check_stop

def main():
    check_stop();resource_policy();cfg=read_case();opt=json.loads((ROOT/'results/optimization_result.json').read_text());best=opt['best_observed'];assert best
    p=np.array(best['design_physical']);started=time.perf_counter();status(stage='final_cold_validation',optimization_started=False)
    cold=evaluate(p[:4],'final_cold',heights_mm=p[4:8]*1000,xs_mm=p[8:]*1000)
    # The saved best may be a trial rather than the last accepted point; preserve this distinction.
    atomic_json(ROOT/'results/final_solution_selection.json',dict(selected_tag='final_cold',selection='saved best-observed candidate, independently cold re-evaluated; no additional optimizer iterations',best_observed=best,last_accepted_design=opt['last_accepted_design_physical']))
    atomic_json(ROOT/'results/final_cold_comparison.json',dict(optimizer_RMS_ppm=best['RMS_ppm'],cold_RMS_ppm=cold['RMS_ppm'],delta_RMS_ppm=cold['RMS_ppm']-best['RMS_ppm']))
    emit('final_cold_result',RMS_ppm=cold['RMS_ppm'],mean_mT=cold['mean_B_T']*1000,center_mT=cold['center_Bmag_T']*1000,angles_deg=cold['shape_angles_deg'],heights_mm=cold['heights_mm'],xs_mm=cold['xs_mm'],delta_from_optimizer_ppm=cold['RMS_ppm']-best['RMS_ppm'])
    check_stop();mesh=ng.Mesh(str(ROOT/'evaluations/final_cold/mesh.vol'));fes=ng.H1(mesh,order=3,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(ROOT/'evaluations/final_cold/solution.sol'));field=B(g)
    t=time.perf_counter();x,z,w=quadrature(cfg['ROI'],nradius=200,nangle=800);cache=PointLocationCache();prepared=cache.prepare(mesh,(x,z),'high_roi',.001);values=cache.evaluate_prepared(field,prepared,mesh,'high_roi');_,m=value_and_derivative(values,w)
    high=dict(**m,points=int(w.size),timing_s=time.perf_counter()-t,delta_RMS_ppm=m['RMS_ppm']-cold['RMS_ppm'],delta_mean_T=m['mean_B_T']-cold['mean_B_T']);atomic_json(ROOT/'validation/final_ROI_integration.json',high)
    law=SteelLaw(cfg['steel']['selected'],cfg['steel']['tail'],cfg['steel']['tail_transition_T']);steel=steel_statistics(mesh,field,float(law.bh[-1,0]));steel['samples_above_table_endpoint']=round(steel['fraction_samples_above_table_endpoint']*steel['samples']);steel['fraction_is_sample_count_not_area_fraction']=True
    atomic_json(ROOT/'validation/final_steel_diagnostics.json',steel);atomic_json(ROOT/'config/material_metadata.json',law.metadata);emit('final_ROI_and_steel_check',ROI_delta_ppm=high['delta_RMS_ppm'],steel=steel)
    del mesh,fes,g,field,cache,prepared,values
    check_stop();status(stage='final_mesh_sensitivity');fine=evaluate(p[:4],'final_fine_mesh',h_factor=.5,heights_mm=p[4:8]*1000,xs_mm=p[8:]*1000)
    check_stop();status(stage='final_boundary_sensitivity');boundary=evaluate(p[:4],'final_boundary_1920',L_mm=1920.,heights_mm=p[4:8]*1000,xs_mm=p[8:]*1000)
    sensitivity={}
    with np.load(ROOT/'evaluations/final_cold/ROI.npz') as d:baseB=d['B'].copy();basew=d['weights'].copy();basex=d['x_mm'].copy();basez=d['z_mm'].copy()
    baseppm=(np.linalg.norm(baseB,axis=-1)/cold['mean_B_T']-1)*1e6
    for name,q in [('fine_mesh',fine),('expanded_boundary',boundary)]:
        with np.load(ROOT/'evaluations'/q['tag']/'ROI.npz') as d:
            assert np.array_equal(basew,d['weights']) and np.array_equal(basex,d['x_mm']) and np.array_equal(basez,d['z_mm']);db=d['B']-baseB;ppm=(np.linalg.norm(d['B'],axis=-1)/q['mean_B_T']-1)*1e6
        dp=ppm-baseppm;sensitivity[name]=dict(delta_RMS_ppm=q['RMS_ppm']-cold['RMS_ppm'],delta_mean_mT=(q['mean_B_T']-cold['mean_B_T'])*1000,delta_center_mT=(q['center_Bmag_T']-cold['center_Bmag_T'])*1000,delta_center_components_mT=((np.array(q['center_Bx_Bz_T'])-cold['center_Bx_Bz_T'])*1000).tolist(),ROI_component_max_abs_difference_T=np.max(abs(db),axis=(0,1)).tolist(),ROI_component_weighted_RMS_difference_T=np.sqrt(np.sum(basew[...,None]*db**2,axis=(0,1))).tolist(),mean_normalized_ppm_residual_difference_RMS=float(np.sqrt(np.sum(basew*dp**2))),mean_normalized_ppm_residual_difference_max_abs=float(np.max(abs(dp))))
    initial=json.loads((ROOT/'reference/initial_result.json').read_text());plan=layout(cfg,cold['shape_angles_deg'],cold['heights_mm'],cold['xs_mm'])
    summary=dict(initial=initial,optimizer=opt,final_cold=cold,ROI_high_quadrature=high,fine_mesh=fine,expanded_boundary=boundary,sensitivity=sensitivity,steel=steel,improvement_RMS_percent=100*(1-cold['RMS_ppm']/initial['RMS_ppm']),actual_yoke_gaps_mm=plan['actual_yoke_gaps_mm'],pair_clearances_mm=plan['pair_clearances_mm'],minimum_clearance_mm=plan['minimum_clearance_mm'],verification_elapsed_s=time.perf_counter()-started,final_validation_complete=True,figures_pending=True)
    atomic_json(ROOT/'results/final_summary.json',summary);status(stage='final_validation_complete',final_RMS_ppm=cold['RMS_ppm'],final_mean_mT=cold['mean_B_T']*1000);emit('final_validation_complete',RMS_ppm=cold['RMS_ppm'],mean_mT=cold['mean_B_T']*1000,sensitivity=sensitivity,verification_elapsed_s=summary['verification_elapsed_s'])
if __name__=='__main__':
    try:main()
    except BaseException:
        (ROOT/'logs'/('final_validation12_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');status(stage='final_validation_failed');raise
