"""Serial fixed-mesh comparison of frozen setup acceleration and context reuse.

Launch exactly one process at a time. This driver never writes to the frozen
implementation or source meshes. Windows NTFS marker times are authoritative.
"""
import argparse
import copy
import hashlib
import gc
import json
import os
from pathlib import Path
import sys
import time
import traceback

for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parents[1]
PRIOR = PROJECT/'runs/opt_setup_gpu_20261030_v1'
SOURCE = PROJECT/'runs/opt_e2e_gpu_v2_20261029T1900Z'
CASES = {
    'initial': SOURCE/'baseline',
    'difficult': SOURCE/'evaluations/eval_0008_98cce1b016cf0880_linesearch',
    'final': SOURCE/'evaluations/eval_0032_63e363b8995641e7_linesearch',
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024*1024), b''):
            h.update(part)
    return h.hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2)+'\n', encoding='utf-8')


class BenchmarkEvents:
    """The frozen solver's Events intentionally cannot write outside its run."""
    def __init__(self, label, marker_class):
        assert label and Path(label).name == label and label not in ('.', '..')
        self.folder = ROOT/'results'/label
        self.folder.mkdir(parents=True, exist_ok=False)
        self.markers = marker_class(self.folder/'timing')
        self.start = time.perf_counter()

    def emit(self, stage, **values):
        row = dict(stage=stage, diagnostic_guest_elapsed_s=time.perf_counter()-self.start, **values)
        write(self.folder/'status.json', row)
        with (self.folder/'progress.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row)+'\n')
        print(json.dumps(row), flush=True)


def load_saved(args, ng):
    source = CASES[args.case]
    paths = [source/'config/case3d.json', source/'results/field/mesh.vol',
             source/'results/field/potential.sol']
    hashes = {p.relative_to(PROJECT).as_posix(): sha(p) for p in paths}
    cfg = read(paths[0]); mesh = ng.Mesh(str(paths[1]))
    fes = ng.H1(mesh, order=args.order, dirichlet='outer')
    saved = ng.GridFunction(fes); saved.Load(str(paths[2]))
    return source, cfg, mesh, fes, saved, hashes


def relative(a, b, np):
    return float(np.linalg.norm(a-b)/max(np.linalg.norm(b), 1e-300))


def stats_delta(before, after):
    keys = ('analysis_calls', 'factor_calls', 'refactor_calls', 'solve_calls',
            'constructors', 'device_apply_calls', 'host_apply_calls',
            'analysis_realtime_s', 'factor_realtime_s', 'factor_cuda_event_s',
            'values_upload_realtime_s')
    delta = {key: after[key]-before[key] for key in keys}
    assert all(value >= 0 for value in delta.values()), delta
    return delta


def compare_field(phi, other, mesh, fes, cfg, api):
    ng, np, field, rings, InverseSteel = api
    free = np.asarray(fes.FreeDofs(), dtype=bool)
    potential = relative(phi.vec.FV().NumPy()[free], other.vec.FV().NumPy()[free], np)
    points, _ = rings(z=cfg['ROI']['center_mm'][1]); xyz = points*.001
    mapped = mesh(xyz[:, 0], xyz[:, 1], xyz[:, 2]); inv = InverseSteel()
    a = np.asarray(field(mesh, phi, cfg, inv)(mapped))
    b = np.asarray(field(mesh, other, cfg, inv)(mapped))
    roi = float(np.max(np.abs(a-b)))
    assert potential < 1e-9 and roi < 1e-10, (potential, roi)
    return dict(potential_relative_error=potential, ROI_component_max_error_T=roi)


def compare_gradients(current, previous, np):
    rng = np.random.default_rng(20261030)
    directions = np.vstack([np.eye(10), rng.normal(size=(4, 10))])
    directions /= np.linalg.norm(directions, axis=1)[:, None]
    rows = {}
    for key in ('J', 'mean_T'):
        a = np.asarray(current['gradients_per_radian'][key], dtype=float)
        b = np.asarray(previous['gradients_per_radian'][key], dtype=float)
        assert a.shape == b.shape == (10,) and np.isfinite(a).all() and np.isfinite(b).all()
        error = relative(a, b, np)
        projections_a, projections_b = directions@a, directions@b
        # Use the full gradient norm so a nearly zero directional derivative
        # does not create a meaningless relative division by zero.
        directional = float(np.max(np.abs(projections_a-projections_b))/max(np.linalg.norm(b), 1e-300))
        assert error < 1e-8 and directional < 1e-8, (key, error, directional)
        rows[key] = dict(relative_gradient_error=error,
            direction_error_scaled_by_reference_gradient_norm=directional,
            current_components=a.tolist(), reference_components=b.tolist(),
            current_directional_derivatives=projections_a.tolist(),
            reference_directional_derivatives=projections_b.tolist())
    return dict(rows=rows, directions=directions.tolist(),
        note='Direct two-RHS gradient comparison in 10 coordinate and 4 deterministic random directions; this is not a finite-difference Taylor test.')


def independent_native_check(phi, mesh, fes, cfg, context, ng, np, form, InverseSteel):
    """Native CPU assembly at the identical final phi, outside timed work."""
    a = form(mesh, fes, cfg, InverseSteel())
    free = np.asarray(fes.FreeDofs(), dtype=bool)
    zero = phi.vec.CreateVector(); zero[:] = 0
    residual = zero.CreateVector(); source = zero.CreateVector()
    a.Apply(zero, source); a.Apply(phi.vec, residual)
    norm = float(np.linalg.norm(source.FV().NumPy()[free])); assert norm > 0
    rel = float(np.linalg.norm(residual.FV().NumPy()[free])/norm)
    assert rel < 1e-12, rel
    result = dict(native_CPU_nonlinear_relative_residual=rel,
        tangent_action_checked=False,
        note='Independent original CPU form.Apply; final tangent check uses CPU AssembleLinearization with no coarse factorization.')
    if context:
        a.AssembleLinearization(phi.vec)
        rng = np.random.default_rng(20261030); errors = []
        for _ in range(2):
            vector = phi.vec.CreateVector(); vector.FV().NumPy()[:] = rng.normal(size=fes.ndof)
            vector.FV().NumPy()[~free] = 0
            cpu = vector.CreateVector(); cpu.data = a.mat*vector
            device = context['linear'].da
            x = device.CreateColVector(); x.data = vector
            y = device.CreateRowVector(); y.data = device*x
            host = vector.CreateVector(); host.data = y
            error = relative(host.FV().NumPy(), cpu.FV().NumPy(), np)
            assert error < 1e-12, error
            errors.append(error)
        result.update(tangent_action_checked=True, GPU_vs_native_CPU_action_errors=errors,
            tangent_action_scope='Final exact tangent after shared-context adjoint assembly')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--implementation', choices=('prior', 'reuse'), required=True)
    parser.add_argument('--label', required=True)
    parser.add_argument('--comparison', help='Prior implementation label under this new run/results')
    parser.add_argument('--threads', type=int, default=8)
    parser.add_argument('--order', type=int, choices=(4,), default=4)
    parser.add_argument('--no-residual-reuse', action='store_true')
    parser.add_argument('--no-shared-context', action='store_true')
    parser.add_argument('--no-resident-csr', action='store_true')
    args = parser.parse_args()
    assert args.threads > 0
    assert args.implementation == 'reuse' or not (args.no_residual_reuse or args.no_shared_context or args.no_resident_csr)
    os.environ['NGSOLVE_RESIDENT_CSR'] = '0' if args.no_resident_csr else '1'
    # Select one complete implementation before importing any numerical module.
    implementation = PRIOR if args.implementation == 'prior' else ROOT
    sys.path.insert(0, str(implementation/'code'))
    import numpy as np
    import ngsolve as ng
    from accelerated_solver import solve
    from adjoint_runtime import gradient
    from forward3d import field, rings, form
    from material_inverse import InverseSteel
    from phase_markers import PhaseMarkers
    ng.SetNumThreads(args.threads)
    ev = BenchmarkEvents(args.label, PhaseMarkers)
    try:
        with ev.markers.phase('load_saved_mesh'):
            source, cfg, mesh, fes, saved, hashes = load_saved(args, ng)
        reference = None
        if args.comparison:
            assert Path(args.comparison).name == args.comparison
            reference = read(ROOT/'results'/args.comparison/'benchmark.json')
            assert reference['complete'] and reference['implementation'] == 'prior'
            assert (reference['case'], reference['order'], reference['threads'], reference['source_SHA256']) == (args.case, args.order, args.threads, hashes)
        context = {}; shared = args.implementation == 'reuse' and not args.no_shared_context
        with ng.TaskManager():
            with ev.markers.phase('field_and_adjoint_including_validation'):
                options = dict(backend='gpu', events=ev, setup_backend='gpu-assembly')
                if args.implementation == 'reuse':
                    options.update(reuse_residual=not args.no_residual_reuse)
                    if shared:
                        options['context_out'] = context
                with ev.markers.phase('cold_solve_total'):
                    phi, field_result = solve(mesh, fes, cfg, **options)
                # setup.info().assembly may alias mutable metadata retained by
                # the shared context. Freeze this boundary before the adjoint.
                field_result = copy.deepcopy(field_result)
                # These are the actual samples created by this field solve.
                with np.load(ev.folder/'ROI.npz') as archive:
                    samples = {key: archive[key] for key in archive.files}
                options = dict(backend='gpu', emit=ev.emit, mapped_points=samples,
                    setup_backend='gpu-assembly' if shared else 'cudss', markers=ev.markers)
                if shared:
                    options['shared_context'] = context
                with ev.markers.phase('adjoint_total'):
                    adjoint_result = gradient(mesh, fes, cfg, phi, **options)
                write(ev.folder/'gradient.json', adjoint_result)
                # Validation is explicitly excluded from measured solver totals.
                with ev.markers.phase('validation_actions'):
                    assert field_result['complete'] and adjoint_result['complete']
                    assert field_result['nonlinear_relative_residual'] < 1e-12
                    assert adjoint_result['base_nonlinear_residual'] < 1e-12
                    assert adjoint_result['saved_sample_max_error_T'] < 1e-12
                    assert all(s['actual_relative_residual'] < 1e-9 for s in adjoint_result['linear'].values())
                    assert abs(field_result['metrics']['J']-adjoint_result['values']['J']) < 1e-12
                    assert abs(field_result['metrics']['mean_mT']-1000*adjoint_result['values']['mean_T']) < 1e-8
                    delta = stats_delta(field_result['setup']['gpu_coarse'], adjoint_result['setup']['gpu_coarse'])
                    if shared:
                        assert delta['analysis_calls'] == delta['constructors'] == 0, delta
                        assert delta['factor_calls'] == delta['refactor_calls'] <= 1, delta
                    api = (ng, np, field, rings, InverseSteel)
                    validation = dict(field_vs_frozen_saved=compare_field(phi, saved, mesh, fes, cfg, api),
                        native_CPU=independent_native_check(phi, mesh, fes, cfg, context if shared else None, ng, np, form, InverseSteel))
                    if reference:
                        other = ng.GridFunction(fes)
                        other.Load(str(ROOT/'results'/args.comparison/'potential.sol'))
                        validation['field_vs_prior'] = compare_field(phi, other, mesh, fes, cfg, api)
                        validation['gradients_vs_prior'] = compare_gradients(adjoint_result, reference['adjoint'], np)
                        validation['objective_abs_error_vs_prior'] = abs(field_result['metrics']['J']-reference['field']['metrics']['J'])
                        assert validation['objective_abs_error_vs_prior'] < 1e-12
                    for row in (field_result, adjoint_result):
                        coarse = row['setup']['gpu_coarse']
                        assert coarse['device_apply_calls'] > 0 and coarse['host_apply_calls'] == 0
                        assert coarse['precision'] == 'float64' and not coarse['hybrid_execute']
                        assembly = row['setup'].get('assembly', {})
                        if args.implementation == 'reuse' and assembly:
                            assert assembly['resident_matrix_enabled'] == (not args.no_resident_csr)
                            if not args.no_resident_csr:
                                resident = assembly['resident_matrix']
                                assert resident['csr_values_reupload_bytes'] == 0
                                assert resident['graph_allocations'] == resident['graph_uploads'] == 1
                                assert resident['device_apply_entry_calls'] > 0 and resident['host_apply_entry_calls'] == 0
                with ev.markers.phase('state_cleanup'):
                    context.clear()
                    gc.collect()
        result = dict(complete=True, case=args.case, mode='field_and_adjoint', implementation=args.implementation,
            comparison_label=args.comparison,
            comparison_benchmark_SHA256=sha(ROOT/'results'/args.comparison/'benchmark.json') if args.comparison else None,
            implementation_run=implementation.name, source_run=SOURCE.name, source_SHA256=hashes,
            driver_SHA256=sha(__file__), code_SHA256={p.name: sha(p) for p in sorted((implementation/'code').glob('*')) if p.suffix in ('.py', '.so')},
            order=args.order, DOF=fes.ndof, threads=args.threads, BLAS_threads=1,
            policy=dict(field='gpu-assembly', adjoint='gpu-assembly' if shared else 'cudss',
                shared_context=shared, residual_reuse=args.implementation == 'reuse' and not args.no_residual_reuse,
                resident_csr=args.implementation == 'reuse' and not args.no_resident_csr),
            field=field_result, adjoint=adjoint_result, validation=validation,
            adjoint_gpu_coarse_delta=delta,
            stats_note='Setup counters are process cumulative for both implementations. Difference final adjoint and field snapshots; never sum them as independent counters.',
            timing_note='Use Windows NTFS field_and_adjoint_including_validation minus nested validation_actions. This includes state_cleanup; cold_solve_total and adjoint_total are nested. load_saved_mesh is outside. Guest timers are diagnostic only.')
        write(ev.folder/'benchmark.json', result)
        ev.emit('benchmark_complete', label=args.label)
    except BaseException:
        write(ev.folder/'failure.json', dict(error=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main()
