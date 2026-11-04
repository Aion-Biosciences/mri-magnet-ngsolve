"""Authorized staged segmented design study. Each numerical stage is explicit."""
import argparse, json, os, shutil, sys, time, traceback
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--name',required=True)
p.add_argument('--stage',required=True,choices=['initial','baseline','optimize'])
args=p.parse_args();PROJECT=Path(__file__).resolve().parents[1];R=PROJECT/'runs'/args.name
assert R.parent==PROJECT/'runs' and (R/'validation/proposal_geometry_proposal.json').exists()
sys.path.insert(0,str(R/'code'))
from run_optimize_cpu import save,utc

def read(p):return json.loads(p.read_text())

def initial():
    from gpu_search import prepare_field,worker
    spec=read(R/'config/experiment.json');template=read(R/'config/geometry_template.json')
    folder=R/'initial_evaluation'
    prepare_field(folder,spec['initial_x_rad'],spec,template)
    seconds,peak=worker(folder,'field',spec)
    row=read(folder/'fit_result.json')
    assert row['nonlinear_residual']<1e-12
    row.update(initial_mean_feasible=row['mean_mT']>=28.,wall_s=seconds,peak_RSS_bytes=peak)
    save(folder/'fit_result.json',row)
    save(R/'output/initial_evaluation.json',row)
    print(json.dumps(dict(stage='initial_complete',metrics={k:row[k] for k in
        ('mean_mT','total_RMS_ppm','residual_RMS_ppm','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','nonlinear_residual','DOF')})),flush=True)

def baseline():
    import numpy as np
    import ngsolve as ng
    from forward3d import field
    from material_inverse import InverseSteel
    from roi_objective import roi_points,analyze
    from gpu_search import prepare_field
    ng.SetNumThreads(1)
    source=R/'initial_evaluation';cfg=read(source/'config/case3d.json');state=source/'results/field'
    mesh=ng.Mesh(str(state/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
    phi=ng.GridFunction(fes);phi.Load(str(state/'potential.sol'))
    spec=read(R/'config/experiment.json');template=read(R/'config/geometry_template.json')
    with ng.TaskManager():
        Bcf=field(mesh,phi,cfg,InverseSteel());variants=[]
        for resolution in ([24,32,64],[32,48,96]):
            pts,w=roi_points(cfg,resolution);xyz=pts*.001;mp=mesh(*xyz.T)
            B=np.asarray(Bcf(mp)).reshape(-1,3);m=analyze(B,w,pts,cfg['objective'])
            variants.append(dict(resolution=resolution,points=len(pts),metrics=m))
        base,fine=[q['metrics'] for q in variants]
        diffs=dict(mean_T=abs(base['mean_mT']-fine['mean_mT'])*.001,
                   residual_relative=abs(base['residual_variance_normalized']/fine['residual_variance_normalized']-1),
                   gradient_vector_T_m=float(np.linalg.norm([base[k]-fine[k] for k in ('gx_T_m','gy_T_m','gz_T_m')])))
        passed=diffs['mean_T']<1e-6 and diffs['residual_relative']<1e-3 and diffs['gradient_vector_T_m']<1e-4
        save(R/'validation/initial_ROI_quadrature.json',dict(passed=passed,variants=variants,differences=diffs,
             thresholds=dict(mean_T=1e-6,residual_relative=1e-3,gradient_vector_T_m=1e-4)))
        if not passed:raise RuntimeError('ROI quadrature must be resolved before optimization')
        lam=4.562227340614752e-5
        assert cfg['objective']['gradient_weight']==lam
        template['optimization_objective'].update(gradient_weight=lam,weight_pending=False,
            selection_rule='Fixed from three-segment initial evaluation; no recalibration for five segments')
        save(R/'config/geometry_template.json',template)
        folder=R/'baseline';prepare_field(folder,spec['initial_x_rad'],spec,template)
        shutil.copytree(state,folder/'results/field')
        cfg=read(folder/'config/case3d.json');pts,w=roi_points(cfg);xyz=pts*.001;mp=mesh(*xyz.T)
        B=np.asarray(Bcf(mp)).reshape(-1,3);metrics=analyze(B,w,pts,cfg['objective'])
        mapping={'mapped_'+k:mp[k] for k in ('x','y','z','nr','VorB','facetnr','eb')}
        np.savez_compressed(folder/'results/field/ROI.npz',points_mm=pts,weights=w,B_T=B,**mapping)
        result=read(folder/'results/field/result.json');result['metrics']=metrics
        result['reused_converged_initial_field_for_baseline']=True
        save(folder/'results/field/result.json',result)
        row=read(source/'fit_result.json');row.update(metrics,source_folder=str(folder),
            field_source=str(source),fixed_weight_baseline_reuses_same_physical_field=True)
        save(folder/'fit_result.json',row)
        shutil.copy2(folder/'results/field/axis.csv',folder/'axis.csv')
        spec.update(initial_J=row['J'],initial_mean_mT=row['mean_mT'],objective_weight_pending_initial_evaluation=False)
        save(R/'config/experiment.json',spec)
        report=dict(utc=utc(),gradient_weight=lam,gradient_reference_T_m=1.,hard_gradient_limit=False,
                    interpretation='Lambda retained exactly from three-segment study; no outer-segmentation recalibration.',
                    initial_metrics=metrics,quadrature=diffs,physical_field_reused_without_resolve=True)
        save(R/'output/initial_evaluation_fixed_weight.json',report)
        print(json.dumps(report),flush=True)

def optimize():
    from observed_search import ObservedSearch
    spec=read(R/'config/experiment.json')
    assert not spec['objective_weight_pending_initial_evaluation']
    assert read(R/'validation/a100_preflight.json')['passed']
    validation=read(R/'validation/segmented_gradient_validation.json')
    assert validation['passed'], 'New geometry/ROI gradient checks must pass first'
    lock=R/'ACTIVE.lock'
    with lock.open('x') as f:json.dump(dict(pid=os.getpid(),utc=utc()),f)
    s=ObservedSearch()
    try:s.optimize()
    finally:
        s.close()
        if lock.exists() and read(lock)['pid']==os.getpid():lock.unlink()
    result=read(R/'results/optimization_result.json')
    save(R/'end_to_end.json',dict(complete=True,method='gpu-adjoint-segmented30-A100',finished_utc=utc(),
                                selected=result['selected'],termination=result['termination'],iterations=result['iterations']))

marker=R/'validation'/('stage_'+args.stage)
if marker.with_suffix('.begin').exists():raise RuntimeError('Stage already attempted; preserve evidence and choose an explicit recovery')
marker.with_suffix('.begin').write_text(utc())
try:
    globals()[args.stage]()
    marker.with_suffix('.end').write_text(utc())
except BaseException:
    save(marker.with_suffix('.failure.json'),dict(utc=utc(),traceback=traceback.format_exc()))
    raise
