"""Prepare one GPU optimization run using the validated setup implementation.

Default: describe the preparation only. Never installs, meshes, solves, or starts
an optimization. The parent benchmark must validate the selected implementation
before explicitly starting this independently prepared run.
"""
import argparse
import ast
import hashlib
import json
import re
import shutil
from pathlib import Path

import manage


CHOICES=('stock','cached','cudss','gpu-assembly')
DEFAULT_SOURCE='setup_accel_20261030_v1'
DEFAULT_ENV='/home/yashiro/.local/share/ngsolve-fast-envs/gpu_adjoint_20261029T123102Z'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def worker_files(source):
    # Parse the literal dependency list without importing NGSolve or launching
    # the optimizer. This also avoids maintaining a second divergent list.
    tree=ast.parse((source/'code/gpu_search.py').read_text())
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='WORKER_FILES' for t in node.targets):
            files=ast.literal_eval(node.value)
            assert all(isinstance(n,str) and Path(n).name==n for n in files)
            assert len(set(files))==len(files)
            return files
    raise RuntimeError('Source gpu_search.py does not define a literal WORKER_FILES list')


def prepare(name,source_name,backend,environment,adjoint_backend=None):
    source=manage.checked_run(source_name)
    destination=manage.checked_run(name)
    if destination.exists():raise ValueError('Existing runs cannot be overwritten')
    if not (source/'prepared.json').is_file():raise ValueError('Source must be an existing managed implementation run')
    if backend not in CHOICES:raise ValueError(f'Unsupported setup backend: {backend}')
    adjoint_backend=backend if adjoint_backend is None else adjoint_backend
    if adjoint_backend not in CHOICES:raise ValueError(f'Unsupported adjoint setup backend: {adjoint_backend}')
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+',environment):
        raise ValueError('Use an absolute Linux environment path without shell metacharacters')
    required=worker_files(source)
    for filename in required:
        if not (source/'code'/filename).is_file():raise FileNotFoundError(source/'code'/filename)
    for filename in ('linux_python.sh','requirements-gpu-linux.txt'):
        if not (manage.ROOT/'acceleration'/filename).is_file():raise FileNotFoundError(filename)

    info=manage.prepare(name,'local');run=Path(info['run'])
    copied={}
    def copy(src,dst):
        before=sha(src);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
        if sha(dst)!=before or sha(src)!=before:raise RuntimeError(f'Source changed during preparation: {src}')
        copied[dst.relative_to(run).as_posix()]=dict(source=str(src),sha256=before)

    # The original CPU optimizer remains available for the inherited SLSQP
    # policy. All later overlay files live exclusively in the new managed run.
    copy(manage.ROOT/'template/code/run_optimize.py',run/'code/run_optimize_cpu.py')
    for src in sorted((source/'code').iterdir()):
        if not src.is_file() or src.suffix not in ('.py','.so','.cpp','.hpp','.json','.txt'):continue
        if src.name in ('run_optimize.py','run_optimize_cpu.py'):continue
        copy(src,run/'code'/src.name)
    for filename in ('linux_python.sh','requirements-gpu-linux.txt'):
        copy(manage.ROOT/'acceleration'/filename,run/filename)
    wrapper=(run/'linux_python.sh').read_text()
    old='ENV_ROOT="${NGSOLVE_FAST_ENV:-$HOME/.local/share/ngsolve-fast-envs/$(basename "$RUN_DIR")}"'
    assert wrapper.count(old)==1
    wrapper=wrapper.replace(old,'ENV_ROOT="${NGSOLVE_FAST_ENV:-'+environment+'}"')
    (run/'linux_python.sh').write_text(wrapper,newline='\n')
    (run/'code/run_optimize.py').write_text("from gpu_search import main\nif __name__=='__main__':main()\n")

    spec=manage.read(run/'config/experiment.json')
    spec.update(worker_threads=8,maximum_concurrent_workers=1,BLAS_threads=1,
                memory_before_eval_gib=16,memory_reserve_gib=8,max_worker_RSS_gib=24,
                evaluation_timeout_s=1200,setup_backend=backend,adjoint_setup_backend=adjoint_backend,
                linear_backend='gpu',CPU_fallback_allowed=False)
    manage.write(run/'config/experiment.json',spec)
    manage.write(run/'benchmark_settings.json',dict(method='gpu-adjoint',setup_backend=backend,adjoint_setup_backend=adjoint_backend,
        threads_per_worker=8,maximum_workers=1,BLAS_threads=1,process_priority='Linux nice0',
        CPU_fallback_allowed=False,environment_root=environment,
        scope='Original initial point and SLSQP policy:25 iterations plus10 only on iteration limit; unchanged ftol/practical stagnation/constraints; p4/scale1.3/extent480; fresh mesh and cold field each candidate',
        automatic_execution=False,validation_required_before_execution=True))
    dependencies=dict(environment_root=environment,environment_override='NGSOLVE_FAST_ENV',
        install_performed=False,ngsolve_expected='6.2.2608',runtime='WSL2 Ubuntu 24.04 / CUDA / FP64',
        external_dependency_note='Copied plugins retain their compiled RPATH to the existing ABI-compatible NGSolve and NVIDIA libraries. No runtime dependency on prior run source folders is needed.')
    if (source/'code/gpu_coarse_build.json').exists():
        build=manage.read(source/'code/gpu_coarse_build.json')
        dependencies.update(cudss_version=build.get('cudss_version'),cudss_dependency_root=build.get('dependency_root'),
                            cudss_notice='code/cudss_LICENSE.txt',gpu_coarse_build='code/gpu_coarse_build.json')
    manage.write(run/'validation/dependencies.json',dependencies)
    references=[dict(path=p.relative_to(manage.ROOT).as_posix(),length=p.stat().st_size,sha256=sha(p))
                for p in sorted((manage.ROOT/'reference').rglob('*')) if p.is_file()]
    manage.write(run/'validation/reference_before.json',references)
    manifest={p.relative_to(run).as_posix():sha(p) for p in sorted((run/'code').iterdir()) if p.is_file()}
    for item in copied.values():
        if sha(Path(item['source']))!=item['sha256']:
            raise RuntimeError(f"Source changed during preparation: {item['source']}")
    manage.write(run/'validation/code_manifest.json',manifest)
    manage.write(run/'validation/setup_source_manifest.json',dict(utc=manage.now(),source_run=str(source),
        setup_backend=backend,adjoint_setup_backend=adjoint_backend,copied_sources=copied,final_code_SHA256=manifest,
        wrapper_sha256=sha(run/'linux_python.sh'),required_worker_files=required,
        source_and_reference_unchanged=True,new_solves=0,installations=0,automatic_execution=False))
    (run/'README_SETUP_OPTIMIZATION.txt').write_text(
        f'GPU optimization prepared from {source_name}; field setup: {backend}; adjoint setup: {adjoint_backend}.\n'
        'No solver or optimization was started by preparation.\n'
        'Use this run/linux_python.sh with tools/run_end_to_end.py --name '+name+' --method gpu-adjoint only after validation.\n'
        'The wrapper defaults to the existing validated environment; it performs no installation.\n'
        'Use Windows host timestamps for end-to-end wall time; guest clocks are diagnostic.\n'
        'Field and adjoint setup selections are recorded in config/experiment.json and every worker request.json.\n'
        'When not specified at preparation, the adjoint setup explicitly defaults to the field setup.\n'
        'CUDA CG is required. Unsupported setup variants and missing libraries raise errors; there is no CPU fallback.\n'
        'The original SLSQP optimizer is preserved as code/run_optimize_cpu.py.\n'
        'Source hashes, runtime dependency paths and the cuDSS notice are recorded in validation/ and code/.\n')
    return dict(**info,setup_backend=backend,adjoint_setup_backend=adjoint_backend,source_run=str(source),worker_files=len(required),
                installations=0,automatic_execution=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',metavar='UNIQUE_RUN_NAME')
    parser.add_argument('--source-name',default=DEFAULT_SOURCE)
    parser.add_argument('--setup-backend',choices=CHOICES,default='cudss')
    parser.add_argument('--adjoint-setup-backend',choices=CHOICES,help='Defaults to --setup-backend, then both choices are recorded explicitly')
    parser.add_argument('--environment',default=DEFAULT_ENV)
    args=parser.parse_args()
    adjoint_backend=args.setup_backend if args.adjoint_setup_backend is None else args.adjoint_setup_backend
    if args.prepare is None:
        print(json.dumps(dict(action='dry-run',source_name=args.source_name,setup_backend=args.setup_backend,adjoint_setup_backend=adjoint_backend,
            environment_root=args.environment,new_solves=0,installations=0,files_written=0,
            usage='python -B tools/prepare_setup_optimization.py --prepare UNIQUE_RUN_NAME --setup-backend '+args.setup_backend+' --adjoint-setup-backend '+adjoint_backend),indent=2))
        return
    print(json.dumps(prepare(args.prepare,args.source_name,args.setup_backend,args.environment,adjoint_backend),indent=2))


if __name__=='__main__':main()
