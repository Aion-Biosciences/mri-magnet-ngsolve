"""Independent checks after reuse optimization, with residual reuse disabled.

Default is a dry-run. Explicit --execute runs at most three serial cold solves:
p4 on a fresh 480 mm mesh, p5 on that same mesh, and p4 with outer extent 960 mm.
All use the original native CPU tangent/BDDC implementation and CUDA CG, with
the unchanged material, integration, residual and physical acceptance rules.

The selected design is never adjusted here. The old adaptive validator's
28.12 mT target is a numerical-margin restoration policy, not the physical
28 mT acceptance threshold. If these checks fail, this tool preserves evidence
and stops; adopting a projected design requires an explicit separate action.

No optimization or benchmark may overlap execution. A lock, process checks,
one child at a time, and the original worker resource guards enforce this.
"""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback

import manage


CASES={'cold':(4,480.),'p5':(5,480.),'outer':(4,960.)}
NUMERICAL_SCRIPTS={'benchmark_acceleration.py','measure_setup.py','measure_coarse_phases.py',
                   'run_setup_sequence.py','run_optimize.py','evaluate_gpu_candidate.py',
                   'benchmark_sequence.py','run_end_to_end.py','validate_end_to_end.py',
                   'final_checks_adaptive.py','validate_single_setup_endpoint.py','validate_reuse_endpoint.py'}


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def paths(name,label):
    run=manage.checked_run(name)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,48}',label):raise ValueError('Use a simple unique label')
    return run,run/'independent_checks'/label


def no_overlap(run):
    import psutil
    if (run/'ACTIVE.lock').exists():raise RuntimeError('Optimization ACTIVE.lock exists; wait for completion')
    project=str(manage.ROOT.resolve())
    found=[]
    for process in psutil.process_iter(['pid','name','cmdline']):
        try:
            if process.info['pid']==os.getpid():continue
            argv=process.info['cmdline'] or []
            if not any(project in a for a in argv):continue
            scripts={Path(a).name for a in argv if isinstance(a,str)}
            if scripts & NUMERICAL_SCRIPTS:found.append(dict(pid=process.info['pid'],scripts=sorted(scripts & NUMERICAL_SCRIPTS)))
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    if found:raise RuntimeError(f'Numerical benchmark/optimization overlap is forbidden: {found}')


def worker(args):
    # Only the serial controller calls this internal entry point.
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
    run,root=paths(args.name,args.label)
    lock=run/'INDEPENDENT_CHECKS.lock'
    if not lock.exists() or manage.read(lock).get('pid')!=os.getppid():
        raise RuntimeError('Internal worker requires its active serial controller')
    context=manage.read(root/'context.json');cfg=manage.read(root/'case3d.json')
    sys.path.insert(0,str(run/'code'))
    import numpy as np
    import ngsolve as ng
    from accelerated_solver import ROOT,Events,solve
    from geometry3d import make_geometry
    from forward3d import dump,field
    from material_inverse import InverseSteel
    assert ROOT.resolve()==run.resolve(),'Unexpected implementation module path'
    case=args.worker_case;order,extent=CASES[case]
    ng.SetNumThreads(context['threads'])
    ev=Events(run/'results'/f'{args.label}_{case}')
    try:
        with ng.TaskManager(),ev.markers.phase('endpoint_check_total'):
            dump(ev.folder/'case3d.json',cfg)
            meshpath=ev.folder/'mesh.vol'
            if case=='p5':
                cold=run/'results'/f'{args.label}_cold'
                if not (cold/'endpoint.json').exists():raise RuntimeError('p4 must finish before p5')
                shutil.copy2(cold/'mesh.vol',meshpath)
                mesh=ng.Mesh(str(meshpath))
                geom=manage.read(cold/'geometry.json')
                geom=dict(geom,same_fresh_mesh_as_p4=True,p4_mesh_sha256=sha(cold/'mesh.vol'))
                assert sha(meshpath)==geom['p4_mesh_sha256']
            else:
                with ev.markers.phase('fresh_geometry_and_mesh'):
                    mesh,geom=make_geometry(cfg,extent,1.3,ev.emit)
                    mesh.ngmesh.Save(str(meshpath))
            dump(ev.folder/'geometry.json',geom)
            fes=ng.H1(mesh,order=order,dirichlet='outer')
            if fes.ndof>2500000:raise RuntimeError('Original 2,500,000 DOF guard exceeded')
            phi,result=solve(mesh,fes,cfg,backend='gpu',initial=None,events=ev,setup_backend='stock',reuse_residual=False)
            if result['setup']['backend']!='stock' or result['backend']!='gpu':raise RuntimeError('Unexpected validation backend')
            row=dict(result['metrics'],complete=True,case=case,order=order,scale=1.3,extent=extent,
                setup_backend='stock',linear_backend='gpu',CPU_fallback_allowed=False,residual_reuse=False,
                DOF=fes.ndof,nonlinear_residual=result['nonlinear_relative_residual'],
                angles10_rad=cfg['angles10_rad'],angles10_deg=np.rad2deg(cfg['angles10_rad']).tolist(),
                depth_mm=cfg['depth_mm'],minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],
                geometry_guard=cfg['geometry_guard'],mean_floor_T=cfg['mean_floor_T'],
                source_folder=str(ev.folder),mesh_sha256=sha(meshpath),
                Newton_updates=result['Newton_updates'],CG_iterations=result['CG_iterations'],
                accuracy=dict(order=order,scale=1.3,extent=extent),
                source_config_sha256=context['source_config_sha256'])
            if case=='cold':
                source=Path(context['selected_source_folder'])/'results/field'
                source_mesh=source/'mesh.vol'
                same=sha(source_mesh)==row['mesh_sha256']
                with np.load(ev.folder/'ROI.npz') as current,np.load(source/'ROI.npz') as previous:
                    assert np.array_equal(current['points_mm'],previous['points_mm'])
                    assert np.array_equal(current['weights'],previous['weights'])
                    delta=current['B_T']-previous['B_T']
                    fresh_roi_error=float(np.max(np.abs(delta)))
                    fresh_roi_relative=float(np.linalg.norm(delta)/np.linalg.norm(previous['B_T']))
                    roi_error=fresh_roi_error;roi_relative=fresh_roi_relative;mapping={}
                    if same:
                        # A .vol reload may locate an ROI point in its adjacent
                        # element. Preserve the selected solve's actual sampler
                        # for strict operator comparison, while keeping this
                        # fresh mesh pointer and leaving independent metrics alone.
                        keys=('x','y','z','nr','VorB','facetnr','eb')
                        for key in keys:
                            if 'mapped_'+key not in previous.files or 'mapped_'+key not in current.files:
                                raise RuntimeError('Same-mesh comparison requires both saved ROI mappings')
                        xyz=previous['points_mm']*.001
                        mapped=mesh(xyz[:,0],xyz[:,1],xyz[:,2])
                        changed=np.zeros(len(xyz),dtype=bool)
                        for key in keys:
                            changed|=current['mapped_'+key]!=previous['mapped_'+key]
                            mapped[key]=previous['mapped_'+key]
                        physical=np.asarray(ng.CF((ng.x,ng.y,ng.z))(mapped)).reshape(-1,3)
                        np.testing.assert_allclose(physical,xyz,rtol=0,atol=1e-12)
                        paired=np.asarray(field(mesh,phi,cfg,InverseSteel())(mapped)).reshape(-1,3)
                        paired_delta=paired-previous['B_T']
                        roi_error=float(np.max(np.abs(paired_delta)))
                        roi_relative=float(np.linalg.norm(paired_delta)/np.linalg.norm(previous['B_T']))
                        mapping=dict(paired_mapping_ROI_component_max_error_T=roi_error,
                            paired_mapping_ROI_vector_relative_error=roi_relative,
                            mapping_point_count=len(xyz),changed_mapping_point_count=int(np.count_nonzero(changed)),
                            changed_element_assignment_count=int(np.count_nonzero(current['mapped_nr']!=previous['mapped_nr'])),
                            saved_mapping_physical_max_error_m=float(np.max(np.abs(physical-xyz))),
                            note='Strict ROI comparison uses the selected solve saved element/local coordinates on the fresh identical mesh. Independent metrics still use the original fresh ROI sampler; its raw delta is retained separately.')
                original=context['raw_optimizer_endpoint']
                comp=dict(same_saved_mesh_sha256=same,ROI_component_max_error_T=roi_error,
                    ROI_vector_relative_error=roi_relative,
                    fresh_mapping_ROI_component_max_error_T=fresh_roi_error,
                    fresh_mapping_ROI_vector_relative_error=fresh_roi_relative,
                    strict_ROI_uses_saved_mapping=same,mapping=mapping,
                    J_absolute_difference=abs(row['J']-original['J']),
                    mean_mT_difference=row['mean_mT']-original['mean_mT'],
                    weighted_RMS_ppm_difference=row['weighted_RMS_ppm']-original['weighted_RMS_ppm'],
                    interpretation='Exact-discretization comparison at the selected saved ROI mapping; fresh-mapping metrics reported separately' if same else 'Fresh-remesh physical ROI comparison; no identical-discretization claim')
                if same:
                    other=ng.GridFunction(fes);other.Load(str(source/'potential.sol'))
                    free=np.asarray(fes.FreeDofs(),bool)
                    potential_error=float(np.linalg.norm((phi.vec.FV().NumPy()-other.vec.FV().NumPy())[free])/
                                          np.linalg.norm(other.vec.FV().NumPy()[free]))
                    comp['potential_relative_error']=potential_error
                    assert potential_error<1e-9 and roi_error<1e-10,comp
                row['comparison_to_selected_p4']=comp
            dump(ev.folder/'endpoint.json',row)
            ev.emit('endpoint_check_complete',case=case,mean_mT=row['mean_mT'],J=row['J'])
    except BaseException:
        dump(ev.folder/'endpoint_failure.json',dict(error=traceback.format_exc()));raise
    finally:ev.close()
    del phi,fes,mesh
    gc.collect()


def launch_worker(args,case,root,spec):
    import psutil
    if psutil.virtual_memory().available<float(spec['memory_before_eval_gib'])*2**30:
        raise RuntimeError('Insufficient memory before independent check')
    command=[sys.executable,'-u','-B',str(Path(__file__).resolve()),'--name',args.name,
             '--label',args.label,'--worker-case',case]
    env=dict(os.environ)
    env.update(NGSOLVE_SETUP_BACKEND='stock',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',
               MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    start=time.monotonic();peak=0
    with (root/f'{case}.log').open('x') as log:
        process=subprocess.Popen(command,cwd=manage.ROOT,env=env,stdin=subprocess.DEVNULL,
                                 stdout=log,stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                try:peak=max(peak,psutil.Process(process.pid).memory_info().rss)
                except psutil.NoSuchProcess:pass
                if time.monotonic()-start>float(spec['evaluation_timeout_s']):
                    raise RuntimeError(f'{case}: original per-worker time guard exceeded')
                if peak>float(spec['max_worker_RSS_gib'])*2**30 or psutil.virtual_memory().available<float(spec['memory_reserve_gib'])*2**30:
                    raise RuntimeError(f'{case}: original worker memory guard exceeded')
                time.sleep(.5)
            if process.returncode:raise RuntimeError(f'{case}: independent solve failed; inspect {root/case}.log')
        except BaseException:
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=30)
                except subprocess.TimeoutExpired:process.kill();process.wait()
            raise
    return dict(diagnostic_guest_wall_s=time.monotonic()-start,peak_RSS_bytes=peak)


def execute(args):
    if os.name=='nt':raise RuntimeError('Execute with the prepared run/linux_python.sh in WSL, not Windows Python')
    run,root=paths(args.name,args.label)
    if not (run/'prepared.json').exists():raise RuntimeError('Managed run required')
    end=manage.read(run/'end_to_end.json')
    if not end.get('complete'):raise RuntimeError('Optimization must complete before endpoint checks')
    no_overlap(run)
    if (run/'INDEPENDENT_CHECKS.lock').exists():raise RuntimeError('An independent-check controller already holds this run')
    if root.exists():raise FileExistsError('Check label already exists; do not overwrite evidence')
    for case in CASES:
        if (run/'results'/f'{args.label}_{case}').exists():raise FileExistsError('Check result already exists')
    raw=end['selected'];source=Path(raw['source_folder']).resolve()
    if not source.is_relative_to(run.resolve()):raise RuntimeError('Selected source must belong to this run')
    cfg=manage.read(source/'config/case3d.json');spec=manage.read(run/'config/experiment.json')
    sys.path.insert(0,str(run/'code'))
    import numpy as np
    from design3d import valid
    template=manage.read(run/'config/geometry_template.json')
    x=np.asarray(raw['angles10_rad'])
    assert valid(template,x),'Selected geometry is infeasible'
    assert np.max(np.abs(x-np.asarray(cfg['angles10_rad'])))<1e-12
    assert abs(cfg['mean_floor_T']-.028)<1e-15 and cfg['depth_mm']==60.
    baseline=manage.read(run/'baseline/fit_result.json')
    root.mkdir(parents=True,exist_ok=False)
    context=dict(raw_optimizer_endpoint=raw,selected_source_folder=str(source),threads=args.threads,
        source_config_sha256=sha(source/'config/case3d.json'),baseline_J=baseline['J'],
        selected_source_SHA256={name:sha(source/name) for name in ('config/case3d.json','results/field/mesh.vol',
            'results/field/potential.sol','results/field/ROI.npz','results/field/result.json')},
        setup_backend='stock',linear_backend='gpu',concurrent_workers=1,BLAS_threads=1,
        margin_policy=dict(design_adjustment=False,original_restoration_target_mT=28.12,
            original_projection_would_be_considered=raw['mean_mT']<28.12,
            explanation='The old adaptive validator could project angles toward a 28.12 mT margin. This tool checks the unchanged selected design; the physical acceptance floor remains 28 mT. Failure is preserved without automatic projection.'))
    manage.write(root/'context.json',context);manage.write(root/'case3d.json',cfg)
    lock=run/'INDEPENDENT_CHECKS.lock'
    with lock.open('x') as f:json.dump(dict(pid=os.getpid(),utc=manage.now(),folder=str(root)),f)
    state=run/'validation/endpoint_status.json'
    result=dict(complete=False,accepted=False,raw_optimizer_endpoint=raw,checks={},margin_policy=context['margin_policy'],
        result_path=str((root/'results.json').relative_to(run)),
        host_timing=dict(begin=str((root/'validation.begin').relative_to(run)),
                         end=str((root/'validation.end').relative_to(run)),
                         note='Read NTFS LastWriteTime from Windows; never add validation time to the optimization-only speed ratio'))
    (root/'validation.begin').write_text('begin\n')
    try:
        for case in CASES:
            no_overlap(run)
            manage.write(state,dict(stage='independent_check',case=case,utc=manage.now(),result_path=result['result_path']))
            print(json.dumps(dict(stage='independent_check',case=case,backend='stock',linear_backend='gpu')),flush=True)
            resource=launch_worker(args,case,root,spec)
            row=manage.read(run/'results'/f'{args.label}_{case}'/'endpoint.json')
            row.update(resource);result['checks'][case]=row
            manage.write(root/'partial.json',result)
        checks=result['checks']
        assert all(sha(source/name)==value for name,value in context['selected_source_SHA256'].items()),'Selected evidence changed'
        accepted=all(c['nonlinear_residual']<1e-12 and c['mean_mT']>=28.
            and c['minimum_gap_mm']>=.5-1e-8 and c['geometry_guard']['outer_remaining_thickness_mm']>=3.-1e-12
            for c in checks.values()) and checks['cold']['J']<=baseline['J']
        result.update(complete=accepted,accepted=accepted,adopted_design=checks['cold'] if accepted else None,
            source_p4_comparison=checks['cold']['comparison_to_selected_p4'],
            discretization_comparisons={case:{key:checks[case][key]-checks['cold'][key]
                for key in ('J','mean_mT','weighted_RMS_ppm','total_RMS_ppm')} for case in ('p5','outer')},
            thresholds=dict(nonlinear_relative_residual_lt=1e-12,mean_mT_ge=28.,minimum_gap_mm_ge=.5-1e-8,
                            remaining_thickness_mm_ge=3.-1e-12,cold_J_le=baseline['J']),
            design_angles_unchanged=True,strict_KKT_certified=False,reference_for_final_plot='p5')
        manage.write(root/'results.json',result)
        if not accepted:raise RuntimeError('Independent physical/accuracy acceptance failed; no design adopted and no angle projection performed')
        manage.write(state,dict(stage='complete',utc=manage.now(),result_path=result['result_path']))
    except BaseException:
        result.update(complete=False,accepted=False,error=traceback.format_exc())
        manage.write(root/'results.json',result)
        manage.write(state,dict(stage='failed',utc=manage.now(),result_path=result['result_path']))
        raise
    finally:
        (root/'validation.end').write_text('end\n')
        if lock.exists() and manage.read(lock).get('pid')==os.getpid():lock.unlink()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name',required=True)
    parser.add_argument('--label',default='endpoint_stock_v1')
    parser.add_argument('--threads',type=int,default=8)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--worker-case',choices=CASES,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if not 1<=args.threads<=8:raise ValueError('Use 1 through 8 NGSolve threads and one worker')
    if args.worker_case:
        worker(args);return
    if not args.execute:
        run,root=paths(args.name,args.label)
        print(json.dumps(dict(action='dry-run',run=str(run),output=str(root),new_solves=0,files_written=0,
            proposed_cases=CASES,setup_backend='stock',linear_backend='gpu',threads=args.threads,concurrent_workers=1,
            design_adjustment=False,execution='Add --execute only after optimization and other benchmarks have finished'),indent=2))
        return
    execute(args)


if __name__=='__main__':main()
