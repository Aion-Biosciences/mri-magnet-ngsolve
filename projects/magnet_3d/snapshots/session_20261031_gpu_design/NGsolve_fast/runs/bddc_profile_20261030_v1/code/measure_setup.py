"""Saved-state setup profiling. No remeshing, Newton solve, or optimization."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import argparse,ctypes,gc,hashlib,json,time
from pathlib import Path
import numpy as np
import ngsolve as ng
from forward3d import form
from material_inverse import InverseSteel
import profile_integrator as pi

ROOT=Path(__file__).resolve().parents[1]
PROJECT=ROOT.parents[1]
SOURCE=PROJECT/'runs/opt_e2e_gpu_v2_20261029T1900Z'
CASES={'initial':SOURCE/'baseline',
       'difficult':SOURCE/'evaluations/eval_0008_98cce1b016cf0880_linesearch',
       'final':SOURCE/'evaluations/eval_0032_63e363b8995641e7_linesearch'}

def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(x,indent=2)+'\n');tmp.replace(p)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--case',choices=CASES,required=True)
    ap.add_argument('--threads',type=int,required=True);ap.add_argument('--repeats',type=int,default=3)
    args=ap.parse_args();ng.SetNumThreads(args.threads)
    out=ROOT/'results'/f'{args.case}_t{args.threads}';out.mkdir(exist_ok=False)
    lib=ctypes.CDLL(str(ROOT/'code/libprofile_bddc.so'),mode=ctypes.RTLD_GLOBAL)
    lib.profile_bddc_json.restype=ctypes.c_char_p
    lib.profile_bddc_enable.argtypes=[ctypes.c_int]
    src=CASES[args.case];cfg=json.loads((src/'config/case3d.json').read_text())
    source_files=[src/'config/case3d.json',src/'results/field/mesh.vol',src/'results/field/potential.sol']
    hashes={str(p.relative_to(PROJECT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files}
    mesh=ng.Mesh(str(source_files[1]));fes=ng.H1(mesh,order=4,dirichlet='outer')
    phi=ng.GridFunction(fes);phi.Load(str(source_files[2]));inv=InverseSteel()
    free=np.asarray(fes.FreeDofs(),bool)
    vector=phi.vec.CreateVector();vector.FV().NumPy()[:]=np.random.default_rng(20261030).normal(size=fes.ndof)
    vector.FV().NumPy()[~free]=0
    base=form(mesh,fes,cfg,inv);tmp=phi.vec.CreateVector();zero=tmp.CreateVector();zero[:]=0
    with ng.TaskManager():
        base.Apply(zero,tmp);norm=np.linalg.norm(tmp.FV().NumPy()[free])
        base.Apply(phi.vec,tmp);residual=float(np.linalg.norm(tmp.FV().NumPy()[free])/norm)
    assert residual<1e-12
    records=[];reference={};matches=[]
    def measure(label,func):
        prefix=out/label
        (prefix.with_suffix('.begin')).write_text('begin\n')
        t=time.time_ns();m=time.perf_counter();func()
        mono=time.perf_counter()-m;real=(time.time_ns()-t)*1e-9
        (prefix.with_suffix('.end')).write_text('end\n')
        return dict(label=label,linux_realtime_s=real,linux_monotonic_s=mono)
    measure('clock_sleep',lambda:time.sleep(2))
    for mode in ('stock','clone_disabled','instrumented'):
        ng.SetNumThreads(args.threads)
        if mode=='stock':
            a=form(mesh,fes,cfg,inv);pre=ng.Preconditioner(a,'bddc')
        else:
            original=form(mesh,fes,cfg,inv);a=ng.BilinearForm(fes,symmetric=True)
            for bfi in pi.wrap_integrators(original):a+=bfi
            pre=ng.Preconditioner(a,'profile_bddc')
        enabled=mode=='instrumented';pi.set_enabled(enabled);lib.profile_bddc_enable(int(enabled))
        for rep in range(args.repeats+1):
            lib.profile_bddc_reset();pi.reset()
            label=f'{mode}_{rep}'
            save(ROOT/'status.json',dict(case=args.case,threads=args.threads,mode=mode,repeat=rep,stage='assembling',utc=time.time()))
            def assemble():
                with ng.TaskManager():a.AssembleLinearization(phi.vec)
            row=measure(label,assemble);row.update(mode=mode,repeat=rep,first_assembly=rep==0)
            row['bddc']=json.loads(lib.profile_bddc_json()) if enabled else None
            row['integrator']=pi.snapshot() if enabled else None
            # Validation is outside the timed region; no linear/nonlinear solve.
            with ng.TaskManager():
                av=vector.CreateVector();av.data=a.mat*vector
                pv=vector.CreateVector();pv.data=pre.mat*vector
            if mode=='stock' and rep==0:
                reference={'matrix':av.FV().NumPy().copy(),'preconditioner':pv.FV().NumPy().copy()}
            errs={k:float(np.linalg.norm(v.FV().NumPy()-reference[k])/np.linalg.norm(reference[k]))
                  for k,v in [('matrix',av),('preconditioner',pv)]}
            assert errs['matrix']<1e-12 and errs['preconditioner']<1e-10,errs
            row['relative_errors_vs_stock']=errs;records.append(row)
            save(out/'partial.json',dict(records=records))
            print(json.dumps(dict(case=args.case,threads=args.threads,mode=mode,repeat=rep,
                realtime_s=row['linux_realtime_s'],errors=errs)),flush=True)
        del pre,a;gc.collect()
    data=dict(complete=True,case=args.case,threads=args.threads,BLAS_threads=1,DOF=fes.ndof,elements=mesh.ne,
        source_SHA256=hashes,base_nonlinear_residual=residual,records=records,
        scope='Fixed converged tangent setup only; fresh preconditioner each assembly; no new physical solve',
        timing='Windows NTFS begin/end times must be collected separately; summed worker-times are not parallel wall time')
    save(out/'result.json',data)

if __name__=='__main__':main()
