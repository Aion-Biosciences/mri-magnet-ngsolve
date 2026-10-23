"""Check nonlinear steel as well as air, with a global state direction."""
import argparse,json,time,traceback
import numpy as np
import ngsolve as ng
from benchmark import Benchmark,ROOT,dump
args=argparse.Namespace(model='depth60_coarse_p2',tag='global_split_validation',threads=8,mode='validation')
ng.SetNumThreads(8);b=Benchmark(args)
try:
    with ng.TaskManager():
        b.setup();d=b.phi.vec.CreateVector();d.data=.01*b.phi.vec
        rp=d.CreateVector();rm=d.CreateVector();ks=[]
        for a in [b.original,b.split]:
            a.AssembleLinearization(b.phi.vec);kd=d.CreateVector();kd.data=a.mat*d;ks.append(kd.FV().NumPy().copy())
        kd_error=float(np.linalg.norm((ks[0]-ks[1])[b.free])/np.linalg.norm(ks[0][b.free]))
        checks=[]
        for eps in [.01,.003,.001]:
            b.phi.vec.FV().NumPy()[:]=b.base+eps*d.FV().NumPy();b.split.Apply(b.phi.vec,rp)
            b.phi.vec.FV().NumPy()[:]=b.base-eps*d.FV().NumPy();b.split.Apply(b.phi.vec,rm)
            fd=(rp.FV().NumPy()-rm.FV().NumPy())/(2*eps)
            err=float(np.linalg.norm((fd-ks[0])[b.free])/np.linalg.norm(ks[0][b.free]))
            checks.append({'epsilon':eps,'FD_vs_original_tangent_relative_error':err})
        b.phi.vec.FV().NumPy()[:]=b.base
        result={'DOF':b.fes.ndof,'global_direction':'.01 * saved potential, including steel; not only ROI-supported DOFs',
                'split_vs_original_global_Kd_relative_error':kd_error,'central_FD_checks':checks,
                'steel_elements':sum(el.mat=='steel' for el in b.mesh.Elements(ng.VOL)),'total_elements':b.mesh.ne}
        assert kd_error<1e-12 and checks[-1]['FD_vs_original_tangent_relative_error']<1e-7
        dump(b.out/'result.json',result);b.emit('passed',**result)
finally:b.stop.set();b.watchthread.join()
