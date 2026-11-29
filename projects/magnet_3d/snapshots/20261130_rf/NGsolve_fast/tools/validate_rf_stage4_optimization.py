"""Run one explicitly authorized, bounded RF optimization via the GUI service.

Uses the Chapter-three representative PCB or Litz design with fixed source DC,
ROI, materials, receive band and NF. Only inner diameter is enabled. Default is
a dry run. Numerical work is performed by the normal isolated RF job manager.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    parser.add_argument('--source-rf', required=True)
    parser.add_argument('--backend', choices=('pardiso','umfpack','cudss'), default='pardiso')
    parser.add_argument('--threads', type=int, default=8)
    parser.add_argument('--max-evaluations', type=int, default=6)
    parser.add_argument('--max-seconds', type=float, default=3600.)
    parser.add_argument('--id-upper-mm', type=float, default=4.)
    parser.add_argument('--conductor-maxh-mm', type=float)
    parser.add_argument('--order', type=int, choices=(1,2,3),
                        help='Optional higher-order numerical verification; source result remains unchanged')
    parser.add_argument('--mesh-refinement-level', type=int, choices=(0,1,2,3), default=0,
                        help='Start from source mesh controls multiplied by 0.75**level; never changes source data')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0,str(ROOT/'gui'))
    from magnet_gui.jobs import read, write
    from magnet_gui.rf_schema import normalize_design
    from magnet_gui.rf_results import digest
    source = (ROOT/'runs'/args.source_rf).resolve()
    if source.parent != ROOT/'runs' or not (source/'output/rf_device/result.json').is_file():
        raise ValueError('Use a completed representative RF run in this workspace')
    design = normalize_design(read(source/'rf_design.json',{})['design'])
    source_dc = design['source_dc']['result_id']
    design['numerics'].update(backend='gpu' if args.backend=='cudss' else 'cpu',
        linear_backend=args.backend, fallback_backend=None, worker_threads=args.threads,
        profile='local' if args.threads==1 else 'workstation', blas_threads=1,
        max_complex_dofs=500000, max_wall_seconds=args.max_seconds, reuse_eqs_order=True)
    if args.mesh_refinement_level:
        controls=read(source/'output/rf_device/result.json')['em']['mesh_controls']
        for key in ('maxh_m','conductor_maxh_m','body_maxh_m','observation_maxh_m'):
            design['numerics'][key]=controls[key]*(.75**args.mesh_refinement_level)
        design['numerics']['domain_padding_m']=controls['domain_padding_m']
    if args.conductor_maxh_mm is not None:
        design['numerics']['conductor_maxh_m'] = args.conductor_maxh_mm*.001
    if args.order is not None:
        design['numerics']['order'] = args.order
    design['optimization'].update(objective='snr_terminal', max_evaluations=args.max_evaluations,
                                  max_seconds=args.max_seconds)
    for parameter in design['optimization']['parameters']:
        parameter['enabled'] = parameter['path']=='coil.inner_diameter_m'
        if parameter['enabled']:
            parameter.update(lower=design['coil']['inner_diameter_m'],upper=args.id_upper_mm*.001)
    design = normalize_design(design)
    from magnet_gui.rf_optimization import validate_optimization
    validate_optimization(read(source/'rf_project.json',{}), design)
    if not args.execute:
        print(json.dumps(dict(action='dry-run',new_FEM_solves=0,source_dc=source_dc,
            numerics=design['numerics'], optimization=design['optimization']),ensure_ascii=False,indent=2))
        return
    import manage
    control = Path(manage.prepare(args.name,'local')['run'])
    shutil.copy2(__file__,control/'validation_driver.py')
    write(control/'validation/optimization_request.json',dict(source_rf=args.source_rf,
        source_dc=source_dc,design=design,design_digest=digest(design),arguments=vars(args)))
    from magnet_gui.server import App
    app = App(ROOT)
    started = time.perf_counter()
    job = app.rf.optimize(source_dc,design)
    identifier = job['id']
    write(control/'validation/job.json',dict(id=identifier,run=str(ROOT/'runs'/identifier)))
    print(json.dumps(dict(validation_run=control.name,job_id=identifier),ensure_ascii=False),flush=True)
    previous = None
    while True:
        state = app.rf.jobs.get(identifier)
        signature = (state.get('status'),state.get('stage'),state.get('message'))
        if signature != previous:
            print(json.dumps({key:state.get(key) for key in ('id','status','stage','message','error','numerical_progress')},ensure_ascii=False),flush=True)
            previous = signature
        write(control/'status.json',state)
        lease = ROOT/'gui/solver.active'
        owns_lease = lease.is_file() and lease.read_text(encoding='utf-8').strip()==identifier
        if state['status'] in ('completed','failed','cancelled','interrupted') and not owns_lease:
            break
        if (control/'STOP').exists():
            app.rf.jobs.cancel(identifier)
        time.sleep(1.)
    elapsed = time.perf_counter()-started
    report = app.rf.optimization_report(identifier)
    write(control/'validation/optimization_report.json',report)
    write(control/'validation/host.json',dict(elapsed_s=elapsed,status=state['status'],
        job_id=identifier,source_rf=args.source_rf,static_FEM_solves=0,
        note='Full GUI RF job including preparation, new CAD/meshes, all evaluations, refinement and archive publication'))
    print(json.dumps(dict(job_id=identifier,elapsed_s=elapsed,status=state['status']),ensure_ascii=False),flush=True)
    if state['status'] != 'completed':
        raise SystemExit(1)


if __name__=='__main__':
    os.environ.setdefault('OMP_NUM_THREADS','1')
    os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
    os.environ.setdefault('MKL_NUM_THREADS','1')
    main()
