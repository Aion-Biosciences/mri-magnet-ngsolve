"""Measure saved-state coarse Cholesky phases with a forwarding LD_PRELOAD hook.

No remeshing, Newton iteration, optimization, or altered numerical expression.
Run only after other benchmarks finish, with libprofile_cholesky.so preloaded.
"""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import argparse,ctypes,gc,hashlib,json,time
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import ngsolve as ng
from measure_setup import ROOT,PROJECT,CASES,save
from forward3d import form
from material_inverse import InverseSteel


def utc(ns):
    return datetime.fromtimestamp(ns/1e9,timezone.utc).isoformat()


def measure(out,label,func):
    prefix=out/label
    prefix.with_suffix('.begin').write_text('begin\n')
    start=time.time_ns(); mono_start=time.perf_counter()
    func()
    mono=time.perf_counter()-mono_start; end=time.time_ns()
    prefix.with_suffix('.end').write_text('end\n')
    return {'label':label,'linux_realtime_s':(end-start)*1e-9,'linux_monotonic_s':mono,
            'linux_utc_start':utc(start),'linux_utc_end':utc(end),
            'linux_realtime_start_ns':start,'linux_realtime_end_ns':end}


def derived_phases(bddc,hook):
    events=hook['events']
    secs=lambda name:events[name]['seconds']
    coarse=sum(t['sections']['coarse_inverse_wall']['seconds'] for t in bddc['threads'])
    ordering=secs('ordering'); allocate=secs('symbolic_allocate')
    factor_new=secs('factor_new_inclusive')
    numeric=secs('factor_spd_inclusive')+secs('factor_legacy_inclusive')
    fill=factor_new-numeric
    other=coarse-ordering-allocate-factor_new
    assert min(fill,other)>=-1e-6,{'coarse':coarse,'fill':fill,'other':other}
    return {'coarse_inverse_wall_s':coarse,
            'ordering_and_elimination_graph_s':ordering,
            'factor_structure_and_dependency_allocation_s':allocate,
            'matrix_fill_exclusive_s':fill,
            'numeric_factorization_s':numeric,
            'remaining_graph_build_allocation_and_infrastructure_s':other,
            'factor_spd1_nested_check_s':secs('factor_spd1_inclusive'),
            'semantics':'Disjoint wall components except the explicitly nested FactorSPD1 check. Ordering includes elimination/fill analysis. Remaining time is a residual, not an isolated graph-build timer.'}


def run_case(case,threads,repeats,bddc,hook):
    ng.SetNumThreads(threads)
    out=ROOT/'results'/f'{case}_coarse_t{threads}'
    out.mkdir(exist_ok=False)
    source=CASES[case]
    paths=[source/'config/case3d.json',source/'results/field/mesh.vol',source/'results/field/potential.sol']
    hashes={str(p.relative_to(PROJECT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    cfg=json.loads(paths[0].read_text())
    mesh=ng.Mesh(str(paths[1])); fes=ng.H1(mesh,order=4,dirichlet='outer')
    phi=ng.GridFunction(fes); phi.Load(str(paths[2])); inverse=InverseSteel()
    free=np.asarray(fes.FreeDofs(),bool)
    vector=phi.vec.CreateVector()
    vector.FV().NumPy()[:]=np.random.default_rng(20261030).normal(size=fes.ndof)
    vector.FV().NumPy()[~free]=0
    a=form(mesh,fes,cfg,inverse)
    tmp=phi.vec.CreateVector(); zero=tmp.CreateVector(); zero[:]=0
    with ng.TaskManager():
        a.Apply(zero,tmp); norm=float(np.linalg.norm(tmp.FV().NumPy()[free]))
        a.Apply(phi.vec,tmp); residual=float(np.linalg.norm(tmp.FV().NumPy()[free])/norm)
    assert np.isfinite(residual) and residual<1e-12,residual
    pre=ng.Preconditioner(a,'profile_bddc')
    bddc.profile_bddc_enable(1)
    clock_check=measure(out,'clock_sleep',lambda:time.sleep(2))
    records=[]; reference=None
    for repeat in range(repeats+1):
        enabled=repeat>0
        hook.profile_cholesky_set_enabled(int(enabled))
        hook.profile_cholesky_reset(); bddc.profile_bddc_reset()
        label=f'coarse_{repeat}'
        marker_prefix=out/f'{label}_phase'
        os.environ['PROFILE_CHOLESKY_MARKER_PREFIX']=str(marker_prefix)
        save(ROOT/'coarse_status.json',{'case':case,'threads':threads,'repeat':repeat,
             'stage':'assembling','hook_enabled':enabled,'utc':time.time()})
        def assemble():
            with ng.TaskManager(): a.AssembleLinearization(phi.vec)
        row=measure(out,label,assemble)
        row.update(case=case,threads=threads,repeat=repeat,first_assembly=repeat==0,hook_enabled=enabled)
        row['bddc']=json.loads(bddc.profile_bddc_json())
        row['cholesky']=json.loads(hook.profile_cholesky_json())
        assert row['cholesky']['marker_errors']==0,row['cholesky']
        row['phase_marker_files']={event:[
            {'call':call,'begin':f'{marker_prefix}_{event}_{call}.begin','end':f'{marker_prefix}_{event}_{call}.end'}
            for call in range(1,values['calls']+1)]
            for event,values in row['cholesky']['events'].items() if values['calls']}
        if enabled:
            events=row['cholesky']['events']
            for name in ('ordering','symbolic_allocate','factor_new_inclusive','factor_spd_inclusive','factor_spd1_inclusive'):
                assert events[name]['calls']>0,(name,events)
                assert events[name]['seconds']>=0,(name,events)
            assert events['factor_new_inclusive']['seconds']>=events['factor_spd_inclusive']['seconds']>=events['factor_spd1_inclusive']['seconds']
            row['coarse_phases']=derived_phases(row['bddc'],row['cholesky'])
        # Fixed-vector action comparisons are outside all timed assembly scopes.
        with ng.TaskManager():
            av=vector.CreateVector(); av.data=a.mat*vector
            pv=vector.CreateVector(); pv.data=pre.mat*vector
        current={'matrix':av.FV().NumPy(),'preconditioner':pv.FV().NumPy()}
        if reference is None: reference={key:value.copy() for key,value in current.items()}
        errors={key:float(np.linalg.norm(value-reference[key])/max(np.linalg.norm(reference[key]),1e-300)) for key,value in current.items()}
        row['relative_errors_vs_hook_disabled']=errors
        row['bitwise_equal_vs_hook_disabled']={key:bool(np.array_equal(value,reference[key])) for key,value in current.items()}
        assert errors['matrix']<1e-12 and errors['preconditioner']<1e-10,errors
        records.append(row)
        save(out/'partial.json',{'records':records})
        print(json.dumps({'case':case,'repeat':repeat,'realtime_s':row['linux_realtime_s'],
             'errors':errors,'coarse_phases':row.get('coarse_phases')}),flush=True)
    result={'complete':True,'case':case,'threads':threads,'BLAS_threads':1,'DOF':fes.ndof,'elements':mesh.ne,
            'source_SHA256':hashes,'base_nonlinear_residual':residual,'clock_check':clock_check,'records':records,
            'scope':'Fixed saved converged tangent assembly, original stock BFIs, instrumented exact BDDC clone. First assembly disables Cholesky timing; later assemblies enable it. No new physical solve.',
            'numerical_validation':'Original operators forwarded unchanged; action errors checked at existing 1e-12 matrix and 1e-10 preconditioner tolerances; parallel roundoff bitwise status recorded.',
            'timing':'Collect Windows NTFS .begin/.end times separately, including phase_marker_files. Coarse hook events are whole-method wall times including internal parallel workers; inclusive nested counters must not be added. Own marker I/O lies outside its Linux method timer; nested marker I/O is inside parent phase times. Use host phase durations for conclusions when guest clocks drift.'}
    save(out/'result.json',result)
    del pre,a,mesh,fes,phi;gc.collect()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--case',choices=CASES)
    parser.add_argument('--threads',type=int,default=8)
    parser.add_argument('--repeats',type=int,default=3)
    args=parser.parse_args()
    hookpath=ROOT/'code/libprofile_cholesky.so'
    preload=os.environ.get('LD_PRELOAD','').split(':')
    assert any(Path(item).resolve()==hookpath.resolve() for item in preload if item),'Set LD_PRELOAD to libprofile_cholesky.so before launching Python'
    bddc=ctypes.CDLL(str(ROOT/'code/libprofile_bddc.so'),mode=ctypes.RTLD_GLOBAL)
    bddc.profile_bddc_json.restype=ctypes.c_char_p
    bddc.profile_bddc_enable.argtypes=[ctypes.c_int]
    hook=ctypes.CDLL(str(hookpath))
    hook.profile_cholesky_json.restype=ctypes.c_char_p
    hook.profile_cholesky_set_enabled.argtypes=[ctypes.c_int]
    for case in ([args.case] if args.case else CASES): run_case(case,args.threads,args.repeats,bddc,hook)
    save(ROOT/'coarse_status.json',{'complete':True,'utc':time.time()})


if __name__=='__main__':main()
