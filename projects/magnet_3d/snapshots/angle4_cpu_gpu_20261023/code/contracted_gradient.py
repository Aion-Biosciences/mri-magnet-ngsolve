"""Equivalent scalar adjoint contractions avoid assembling four global vectors.

Same reference pullback and Br derivative; no finite-difference approximation.
Validated against saved full residual derivative vectors before adoption.
"""
import time,json
from types import SimpleNamespace
import numpy as np
import ngsolve as ng
from angle_shape import ShapeBenchmark,ROOT,dump,utc,close,MU0

def contractions(b,adjoint,order=None):
    lam=ng.GridFunction(b.fes);lam.vec.FV().NumPy()[:]=adjoint
    du=b.iFT*ng.grad(b.phi);dv=b.iFT*ng.grad(lam)
    L=b.detF*(b.mr*du*dv-b.rotBr/MU0*dv)
    terms=[L.Diff(p).Compile() for p in b.params]
    order=2*b.model['order']+2 if order is None else order
    vals=[];ts=[]
    for term in terms:
        t=time.perf_counter();vals.append(-ng.Integrate(term*ng.dx(definedonelements=b.active,intrules={ng.ET.TET:ng.IntegrationRule(ng.ET.TET,order)}),b.mesh));ts.append(time.perf_counter()-t)
    return np.asarray(vals),ts

class FastShape(ShapeBenchmark):
    def gradient(self,rhs,repeat_derivatives=1):
        start=time.perf_counter();before=dict(self.times)
        with self.timed('adjoint_final_tangent_BDDC'):self.a.AssembleLinearization(self.phi.vec)
        b=self.phi.vec.CreateVector();b.FV().NumPy()[:]=rhs;b.FV().NumPy()[~self.free]=0
        with self.timed('adjoint_CG'):
            cg=self.create_cg(self.a.mat,pre=self.pre.mat,tol=1e-12,maxiter=900,printrates=False);lam=cg.Solve(b)
            tmp=b.CreateVector();tmp.data=self.a.mat*lam-b;rel=float(np.linalg.norm(tmp.FV().NumPy()[self.free])/np.linalg.norm(b.FV().NumPy()[self.free]))
        assert rel<1e-8
        self.adjoint=lam.FV().NumPy().copy()
        with self.timed('four_scalar_AD_contractions'):g,ts=contractions(self,self.adjoint)
        out={'gradient_per_rad':g.tolist(),'adjoint_residual':rel,'adjoint_CG_iterations':cg.iterations,'contraction_samples_s':ts,'wall_s':time.perf_counter()-start,'timing_s':{k:v-before.get(k,0.) for k,v in self.times.items() if v-before.get(k,0.)>0},'direct_ROI_shape_term':0.,'includes_shape_and_Br_rotation':True,'gradient_algorithm':'-Integral(partial_theta pulled-back residual(phi,lambda)); same discrete derivative without assembling R_theta vectors'}
        self.emit('contracted_angle_gradient',**out);return out

def main():
    args=SimpleNamespace(tag='scalar_contraction_check_v2',model='depth60_boundary480_p4',threads=8,mode='gradient_kernels')
    ng.SetNumThreads(8);b=ShapeBenchmark(args)
    try:
        with ng.TaskManager():b.setup();b.make_roi();b.prepare_shape()
        source=ROOT/'results/production_cold_8';data=np.load(source/'adjoint_and_residual_derivatives.npz');b.phi.vec.FV().NumPy()[:]=np.load(source/'base_data.npz')['coeff'];ref=-data['derivatives']@data['adjoint'];result={}
        for nt in [8,1]:
            ng.SetNumThreads(nt);samples=[]
            with ng.TaskManager():
                warm,_=contractions(b,data['adjoint'])
                for _ in range(3):t=time.perf_counter();g,ts=contractions(b,data['adjoint']);samples.append({'wall_s':time.perf_counter()-t,'components_s':ts})
                high,_=contractions(b,data['adjoint'],12)
            err=float(np.linalg.norm(g-ref)/np.linalg.norm(ref));assert err<1e-9,(g,ref,err)
            result[str(nt)]={'gradient':g.tolist(),'relative_difference_vs_full_vectors':err,'quadrature_10_vs_12_max_absolute':float(np.max(abs(g-high))),'samples':samples,'median_s':float(np.median([s['wall_s'] for s in samples])),'warmups':1,'repetitions':3}
            b.emit('contraction_check_complete',threads=nt,**result[str(nt)])
        result['memory']=close(b);result['DOF']=b.fes.ndof;result['utc']=utc();result['source']='same saved baseline cold phi and adjoint, no new PDE solve';dump(b.out/'result.json',result)
    finally:
        if not b.stop.is_set():close(b)
if __name__=='__main__':main()
