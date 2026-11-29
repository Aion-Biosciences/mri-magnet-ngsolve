"""Explicit RF acceleration benchmark on the SAME saved mesh and physical input.

Prepares a unique local run through manage.py, snapshots code/input, then starts
one bounded numerical child. No solve occurs without --execute. New work never
modifies the source RF/DC results. Run baseline and candidates sequentially.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.tmp')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(temporary,path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def child(run):
    sys.path.insert(0,str(run/'gui'))
    import numpy as np
    import ngsolve as ng
    from magnet_gui.rf_device_solver import load_device_state, solve_device
    from magnet_gui.rf_bias_reader import RfBiasReader
    from magnet_gui.rf_device_worker import evaluate_pipeline
    from magnet_gui.rf_schema import normalize_design
    from magnet_gui.rf_results import make_record
    from magnet_gui.rf_geometry import build_geometry
    from magnet_gui.rf_nmr import evaluate_rf_nmr
    request=read(run/'config/benchmark.json')
    for relative, expected in read(run/'validation/input_code_manifest.json').items():
        if sha(run/relative)!=expected:
            raise ValueError('Benchmark snapshot changed: '+relative)
    project=read(run/'rf_project.json')
    design=normalize_design(read(run/'rf_design.json')['design'])
    from magnet_gui.rf_runtime_worker import runtime_record
    write(run/'validation/rf_worker_runtime.json', runtime_record(design))
    reference=load_device_state(run/'initial_native')
    mesh=(reference.mesh,reference.config['geometry'])
    f0=reference.config['frequency_hz']
    with np.load(run/'reference_roi.npz') as data:
        points=data['points_m'];reference_B=data['B1_per_A_T'];b0=data['B0_T'];weights=data['weights_m3']
    started=time.perf_counter()
    def cancel():
        if (run/'STOP').exists(): raise InterruptedError('Benchmark stopped')
        if time.perf_counter()-started>request['max_seconds']: raise TimeoutError('Benchmark deadline')
    def progress(value):
        cancel();write(run/'status.json',dict(status='running',progress=value))
        print(json.dumps(value,ensure_ascii=False),flush=True)
    try:
        if request['mode']=='pipeline':
            result=evaluate_pipeline(run,progress,cancel,prepared_mesh=mesh)
            state=load_device_state(run/'output/rf_device/native')
            em=result['em']
            snr=result['nmr']['snr_terminal_ideal_t0']
            q_internal=result['circuit']['Qinternal']
        else:
            with_reader=RfBiasReader(run/'source_dc')
            try:
                em,state=solve_device(project,design,f0,bias_reader=with_reader,
                    check_stop=cancel,progress=progress,prepared_mesh=mesh,
                    max_dofs=design['numerics']['max_complex_dofs'])
            finally:
                with_reader.close()
            state.save(run/'output/native')
            snr=q_internal=None
        elapsed=time.perf_counter()-started
        sampled=state.sample(points)['B_T']
        np.savez_compressed(run/'output/observations.npz',points_m=points,B1_per_A_T=sampled)
        center_B=np.asarray(read(run/'reference_result.json')['nmr']['center_B0_T'])
        nmr=evaluate_rf_nmr(b0,sampled,weights,center_B,design,em['losses_per_A2'],
                            frequency_hz=f0,expected_resistance_ohm=em['resistance_ohm'])
        old=read(run/'reference_result.json')['em']
        z=lambda r:complex(**r['impedance_ohm'])
        comparison=dict(impedance_relative=abs(z(em)-z(old))/abs(z(old)),
            R_relative=abs(em['resistance_ohm']/old['resistance_ohm']-1),
            Qcoil_relative=abs(em['q_coil']/old['q_coil']-1),
            B1_L2_relative=float(np.linalg.norm(sampled-reference_B)/np.linalg.norm(reference_B)),
            B1_max_absolute_T_A=float(np.max(np.abs(sampled-reference_B))))
        packages={}
        for name in ('ngsolve','netgen-mesher','numpy','scipy','mkl','intel-openmp','psutil'):
            try: packages[name]=importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError: packages[name]=None
        output=dict(accepted=em['accepted'],mode=request['mode'],source_rf=request['source_rf'],
            backend=design['numerics']['linear_backend'],threads=design['numerics']['worker_threads'],
            elapsed_s=elapsed,em=em,nmr_winding_basis=nmr,full_pipeline_snr=snr,Qinternal=q_internal,
            comparison_to_chapter3=comparison,mesh_sha256=sha(run/'initial_native/mesh.native.json'),
            python=sys.executable,packages=packages)
        write(run/'validation/benchmark_result.json',output)
        write(run/'status.json',dict(status='completed',accepted=True,elapsed_s=elapsed))
        print(json.dumps(dict(result=str(run/'validation/benchmark_result.json'),elapsed_s=elapsed,
                              comparison=comparison),ensure_ascii=False),flush=True)
    except BaseException as error:
        write(run/'status.json',dict(status='failed',accepted=False,error=str(error)))
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name',required=True)
    p.add_argument('--source-rf',required=True)
    p.add_argument('--backend',choices=('umfpack','pardiso','cudss'),default='umfpack')
    p.add_argument('--threads',type=int,default=1)
    p.add_argument('--mode',choices=('frequency','pipeline'),default='frequency')
    p.add_argument('--max-seconds',type=float,default=1800.)
    p.add_argument('--max-memory-gib',type=float,default=32.)
    p.add_argument('--reuse-eqs-order',action='store_true')
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    if not a.execute:
        print(json.dumps(dict(action='dry-run',new_FEM_solves=0,requested=vars(a)),indent=2));return
    sys.path.insert(0,str(ROOT/'gui'))
    from magnet_gui.rf_schema import normalize_design
    from magnet_gui.rf_results import make_record
    from magnet_gui.rf_geometry import build_geometry
    import manage
    source=(ROOT/'runs'/a.source_rf).resolve()
    if source.parent!=ROOT/'runs' or not (source/'output/rf_device/result.json').is_file():
        raise ValueError('Use a completed RF run inside this workspace')
    run=Path(manage.prepare(a.name,'local')['run'])
    shutil.copytree(ROOT/'gui/magnet_gui',run/'gui/magnet_gui',ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(__file__,run/'benchmark_driver.py')
    shutil.copytree(source/'source_dc',run/'source_dc')
    shutil.copytree(source/'output/rf_device/native',run/'initial_native')
    shutil.copy2(source/'output/rf_device/roi_samples.npz',run/'reference_roi.npz')
    shutil.copy2(source/'output/rf_device/result.json',run/'reference_result.json')
    project=read(source/'rf_project.json')
    design=normalize_design(read(source/'rf_design.json')['design'])
    design['numerics'].update(backend='gpu' if a.backend=='cudss' else 'cpu',linear_backend=a.backend,
        profile='local' if a.threads==1 else 'workstation',worker_threads=a.threads,blas_threads=1,
        fallback_backend=None,reuse_eqs_order=a.reuse_eqs_order,max_memory_gib=a.max_memory_gib)
    design=normalize_design(design)
    write(run/'rf_design.json',make_record(design,build_geometry(project,design)))
    write(run/'rf_project.json',project)
    write(run/'config/benchmark.json',vars(a))
    input_paths=[run/'rf_project.json',run/'rf_design.json',run/'reference_result.json',run/'reference_roi.npz',
                 *sorted((run/'source_dc').rglob('*')),*sorted((run/'initial_native').rglob('*')),
                 *sorted((run/'gui').rglob('*.py')),run/'benchmark_driver.py',run/'config/benchmark.json']
    write(run/'validation/input_code_manifest.json',
          {path.relative_to(run).as_posix():sha(path) for path in input_paths if path.is_file()})
    write(run/'validation/rf_runtime_manifest.json',
          {path.relative_to(run).as_posix():sha(path) for path in (run/'gui').rglob('*.py')})
    write(run/'validation/rf_input_manifest.json',
          {path.relative_to(run).as_posix():sha(path) for path in input_paths if path.is_file() and not str(path).endswith('.py')})
    before={path.relative_to(source).as_posix():sha(path) for path in source.rglob('*') if path.is_file()}
    env=os.environ.copy()
    env.update(OMP_NUM_THREADS=str(a.threads),MKL_NUM_THREADS=str(a.threads),OPENBLAS_NUM_THREADS='1',
               NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',
               OMP_DYNAMIC='FALSE',MKL_DYNAMIC='FALSE',RF_NGSOLVE_THREADS=str(a.threads),
               RF_JOB_RUN=str(run),RF_WORKSPACE_ROOT=str(ROOT),PYTHONPATH=str(run/'gui'))
    started=time.monotonic();peak=0
    from magnet_gui.rf_resources import ProcessTreeMemory, external_memory
    from magnet_gui.rf_jobs import RfJobManager
    from magnet_gui.rf_gpu_backend import terminate_gpu_bridges
    failure=None;cleanup=True
    with (run/'logs/benchmark.log').open('w',encoding='utf-8') as log:
        process=subprocess.Popen([sys.executable,'-u','-B',str(run/'benchmark_driver.py'),'--child',str(run)],
                                 cwd=run,env=env,stdout=log,stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        print(json.dumps(dict(run=run.name,pid=process.pid,backend=a.backend,threads=a.threads)),flush=True)
        monitor=ProcessTreeMemory(process)
        previous=None
        while process.poll() is None:
            try:
                local=monitor.sample();external=external_memory(run)
                used=local['accounted_bytes']+external['rss_bytes'];peak=max(peak,used)
                write(run/'validation/resources.json',dict(local=local,external=external,peak_accounted_bytes=peak))
                if used>a.max_memory_gib*1024**3 or time.monotonic()-started>a.max_seconds:
                    failure='Benchmark resource budget reached'
            except Exception as error:
                failure='Benchmark resource monitoring failed: '+str(error)
            if failure:
                (run/'STOP').write_text(failure,encoding='utf-8')
                RfJobManager._terminate_owned(process,known_descendants=monitor.descendants)
                try: cleanup=terminate_gpu_bridges(run)
                except Exception as error: cleanup=False;failure+='; GPU cleanup: '+str(error)
                break
            try:
                state=read(run/'status.json') if (run/'status.json').exists() else {}
            except (json.JSONDecodeError, OSError):
                # Progress is advisory; never abandon an owned numerical worker
                # because a diagnostic file could not be read at this instant.
                state={}
            key=(state.get('status'),state.get('progress',{}).get('stage'),state.get('progress',{}).get('frequency_hz'))
            if key!=previous:
                print(json.dumps(state,ensure_ascii=False),flush=True);previous=key
            time.sleep(.5)
        code=process.wait()
    after={path.relative_to(source).as_posix():sha(path) for path in source.rglob('*') if path.is_file()}
    if a.backend=='cudss' and cleanup:
        try: cleanup=terminate_gpu_bridges(run)
        except Exception as error: cleanup=False;failure='GPU cleanup: '+str(error)
    write(run/'validation/host.json',dict(elapsed_s=time.monotonic()-started,peak_accounted_bytes=peak,
          returncode=code,source_rf_unchanged=before==after,resource_failure=failure,external_cleanup_confirmed=cleanup))
    if before!=after: raise AssertionError('Original source RF/DC changed')
    if failure or not cleanup: raise RuntimeError(failure or 'GPU exit was not verified')
    if code:
        print((run/'logs/benchmark.log').read_text(encoding='utf-8')[-10000:]);raise SystemExit(code)
    print(json.dumps(read(run/'validation/benchmark_result.json')['comparison_to_chapter3']),flush=True)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--child': child(Path(sys.argv[2]).resolve())
    else: main()
