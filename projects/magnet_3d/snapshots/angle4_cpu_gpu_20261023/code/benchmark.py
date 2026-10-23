"""Fixed 3D state/adjoint benchmarks; no geometric design variables or optimization."""
import time
ENTRY=time.perf_counter()
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import argparse,json,sys,threading,traceback,gc
from pathlib import Path
from datetime import datetime,timezone
from contextlib import contextmanager
from collections import defaultdict
import numpy as np
from scipy.sparse import coo_matrix,save_npz
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
import psutil
from material_inverse import InverseSteel,MU0
from postprocess3d import quadrature,stats
ROOT=Path(__file__).resolve().parents[1]
IMPORT_S=time.perf_counter()-ENTRY
def utc():return datetime.now(timezone.utc).isoformat()
def dump(path,obj):
    p=path.with_suffix(path.suffix+'.tmp');p.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n');os.replace(p,path)

class Benchmark:
    def __init__(self,args):
        self.args=args;self.out=ROOT/'results'/args.tag;self.out.mkdir(exist_ok=False)
        self.times=defaultdict(float,imports=IMPORT_S);self.stage='setup';self.proc=psutil.Process();self.proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        self.stop=threading.Event();self.maxprivate=0;self.maxrss=0;self.host0=psutil.cpu_times();self.cpu0=self.proc.cpu_times();self.samples=[]
        self.watchthread=threading.Thread(target=self.watch,daemon=True);self.watchthread.start()
        dump(self.out/'request.json',vars(args));self.emit('started',pid=os.getpid())
    def watch(self):
        while not self.stop.wait(1):
            m=self.proc.memory_info();self.maxprivate=max(self.maxprivate,m.private);self.maxrss=max(self.maxrss,m.rss)
            av=psutil.virtual_memory().available
            cpu=self.proc.cpu_times()
            with (self.out/'resources.jsonl').open('a') as resource_log:
                resource_log.write(json.dumps({'utc':utc(),'stage':self.stage,'CPU_seconds':cpu.user+cpu.system,'CPU_percent_one_core100':self.proc.cpu_percent(),'host_CPU_percent':psutil.cpu_percent(),'RSS_bytes':m.rss,'private_bytes':m.private,'available_RAM_bytes':av})+'\n')
            # Append-only resource records remain readable without Windows replace/read locks.
            if av<4*1024**3 or m.private>18*1024**3:
                dump(self.out/'memory_guard.json',{'reason':'available RAM <4 GiB or own private >18 GiB','utc':utc()});os._exit(86)
    def emit(self,event,**kw):
        r={'utc':utc(),'event':event,'elapsed_s':time.perf_counter()-ENTRY,**kw}
        with (self.out/'progress.jsonl').open('a') as f:f.write(json.dumps(r)+'\n');f.flush()
        dump(self.out/'status.json',{'tag':self.args.tag,**r});print(json.dumps(r),flush=True)
    @contextmanager
    def timed(self,name):
        old=self.stage;self.stage=name;t=time.perf_counter()
        try:yield
        finally:self.times[name]+=time.perf_counter()-t;self.stage=old
    def setup(self):
        self.source=ROOT/'inputs'/self.args.model
        self.config=json.loads((ROOT/'config/case3d.json').read_text());self.model=json.loads((self.source/'model.json').read_text());self.geo=self.model['geometry']
        with self.timed('mesh_load'):self.mesh=ng.Mesh(str(self.source/'mesh.vol'))
        with self.timed('FES_and_state_load'):
            self.fes=ng.H1(self.mesh,order=self.model['order'],dirichlet='outer');self.phi=ng.GridFunction(self.fes);self.phi.Load(str(self.source/'potential.sol'))
            self.free=np.asarray(self.fes.FreeDofs(),bool);self.base=self.phi.vec.FV().NumPy().copy()
        with self.timed('material_and_forms_setup'):
            self.inv=InverseSteel();self.u,self.v=self.fes.TnT();self.mur=self.config['source_config']['magnet']['mur']
            self.br=self.mesh.MaterialCF({n:ng.CF(tuple(self.config['Br_T']*np.asarray(d))) for n,d in self.geo['directions_xyz'].items()},default=ng.CF((0,0,0)))
            h=ng.sqrt(ng.grad(self.phi)*ng.grad(self.phi)+1e-16)
            mu=self.mesh.MaterialCF({'steel':self.inv.cf(h)/h,**{n:MU0*self.mur for n in self.geo['directions_xyz']}},default=MU0)
            self.B=(-mu*ng.grad(self.phi)+self.br).Compile()
            self.original=self.form('original');self.split=self.form('split')
        self.emit('setup_complete',DOF=self.fes.ndof,elements=self.mesh.ne,threads=ng.GetNumThreads(),materials=list(self.mesh.GetMaterials()))
    def form(self,kind='original',compiled=True):
        u,v=self.u,self.v;du=ng.grad(u);dv=ng.grad(v);h=ng.sqrt(du*du+1e-16)
        a=ng.BilinearForm(self.fes,symmetric=True)
        cf=lambda x:x.Compile() if compiled else x
        if kind=='original':
            mu=self.mesh.MaterialCF({'steel':self.inv.cf(h)/h,**{n:MU0*self.mur for n in self.geo['directions_xyz']}},default=MU0)
            a+=cf((mu/MU0)*du*dv-(self.br/MU0)*dv)*ng.dx(bonus_intorder=2)
        else:
            names=[n for n in self.mesh.GetMaterials() if n!='steel']
            mr=self.mesh.MaterialCF({n:self.mur for n in self.geo['directions_xyz']},default=1.)
            a+=cf(mr*du*dv-(self.br/MU0)*dv)*ng.dx(definedon=self.mesh.Materials('|'.join(names)),bonus_intorder=2)
            a+=cf((self.inv.cf(h)/(MU0*h))*du*dv)*ng.dx(definedon=self.mesh.Materials('steel'),bonus_intorder=2)
        return a
    def metrics(self,B):
        b=np.linalg.norm(B,axis=1);w=self.weights;m=float(w@b)
        if not np.isfinite(m) or m<=0:raise ValueError('Nonpositive/nonfinite mean; no denominator clipping')
        return {'mean_mT':m*1000,'CV_ppm':float(np.sqrt(w@(b-m)**2)/m*1e6),'variance_relative':float(w@(b-m)**2/m**2)}
    def objective_gradient(self,state):
        B=(self.G@state).reshape(-1,3);b=np.linalg.norm(B,axis=1);w=self.weights;m=float(w@b)
        if m<=0 or np.any(b<=0):raise ValueError('Degenerate field norm')
        dev=b-m;variance=float(w@(dev*dev));J=variance/m**2
        db=2*w*(dev/m**2-variance/m**3)
        rhs=self.G.T@((db/b)[:,None]*B).ravel()
        return J,rhs,B
    def make_roi(self):
        x,z,self.weights=quadrature(30,144);xyz=np.c_[x,np.zeros_like(x),z]*.001
        with self.timed('ROI_element_search'):
            self.points=self.mesh(xyz[:,0],xyz[:,1],xyz[:,2])
            assert np.all(self.points['nr']>=0)
        with self.timed('ROI_sparse_matrix_build'):
            elems=list(self.mesh.Elements(ng.VOL));cache={};rows=[];cols=[];values=[]
            for i,p in enumerate(self.points):
                k=int(p['nr'])
                if k not in cache:
                    el=elems[k];assert el.mat.startswith('air_') and len(el.vertices)==4
                    verts=np.asarray([self.mesh[v].point for v in el.vertices]);J=np.column_stack([verts[j]-verts[3] for j in range(3)])
                    dofs=np.asarray(self.fes.GetDofNrs(el));assert np.all(dofs>=0)
                    cache[k]=(self.fes.GetFE(el),dofs,np.linalg.inv(J))
                fe,dofs,invJ=cache[k]
                d=np.asarray(fe.CalcDShape(float(p['x']),float(p['y']),float(p['z']))).copy()@invJ
                for j in range(3):
                    rows.extend([3*i+j]*len(dofs));cols.extend(dofs);values.extend(-MU0*d[:,j])
            self.G=coo_matrix((values,(rows,cols)),shape=(3*len(self.points),self.fes.ndof)).tocsr()
        with self.timed('ROI_native_field_check'):native=np.asarray(self.B(self.points)).reshape(-1,3)
        J,rhs,B=self.objective_gradient(self.base)
        self.roi={'points':len(self.points),'elements':len(cache),'matrix_nnz':self.G.nnz,'matrix_bytes':self.G.data.nbytes+self.G.indices.nbytes+self.G.indptr.nbytes,
                  'B_max_abs_difference_T':float(np.max(abs(B-native))),'B_relative_L2_difference':float(np.linalg.norm(B-native)/np.linalg.norm(native)),
                  'metrics':self.metrics(B),'native_metrics':self.metrics(native),'applicability':'Unchanged straight tetrahedral mesh, H1 scalar, fixed air ROI; exact FE basis derivatives. Invalidate on mesh/FES/ROI change; not validated for curved elements.'}
        assert self.roi['B_relative_L2_difference']<1e-12
        # Each timing uses one warmup and 30 repetitions; native relocation includes identical ROI points.
        records={}
        methods={'native_relocate':lambda:np.asarray(self.B(self.mesh(xyz[:,0],xyz[:,1],xyz[:,2]))).reshape(-1,3),
                 'native_cached_points':lambda:np.asarray(self.B(self.points)).reshape(-1,3),
                 'sparse_field':lambda:(self.G@self.base).reshape(-1,3),
                 'sparse_objective_and_RHS':lambda:self.objective_gradient(self.base)}
        for name,fn in methods.items():
            fn();ts=[]
            for j in range(30):t=time.perf_counter();fn();ts.append(time.perf_counter()-t)
            records[name]={'median_s':float(np.median(ts)),'min_s':float(min(ts)),'max_s':float(max(ts)),'repetitions':30,'warmups':1}
        self.roi['timing']=records
        rng=np.random.default_rng(74013);d=np.zeros(self.fes.ndof);active=np.unique(self.G.indices)
        d[active]=rng.standard_normal(len(active));d[~self.free]=0
        # Scale state perturbation to 0.1% of baseline ROI vector L2 at epsilon=1.
        d*=.001*np.linalg.norm(B)/np.linalg.norm((self.G@d).reshape(-1,3));self.direction=d
        gdot=float(rhs@d);checks=[]
        for eps in [1.,.3,.1,.03]:
            jp=self.objective_gradient(self.base+eps*d)[0];jm=self.objective_gradient(self.base-eps*d)[0]
            fd=(jp-jm)/(2*eps)
            checks.append({'epsilon':eps,'FD':fd,'analytic':gdot,'relative_error':abs(fd-gdot)/max(abs(gdot),1e-30),'Taylor_remainder':abs(jp-J-eps*gdot)})
        self.roi['state_direction_checks']=checks
        assert checks[-1]['relative_error']<1e-5
        self.rhs=self.phi.vec.CreateVector();self.rhs.FV().NumPy()[:]=rhs;self.rhs.FV().NumPy()[~self.free]=0
        dump(self.out/'ROI_cache_and_derivative.json',self.roi)
        np.savez_compressed(self.out/'ROI_reference.npz',B_T=B,weights=self.weights,state_rhs=rhs)
        self.emit('ROI_and_state_derivative_verified',**self.roi['metrics'],mapping_relative_error=self.roi['B_relative_L2_difference'],state_FD_relative_error=checks[-1]['relative_error'])
    def residuals(self):
        v=self.phi.vec.CreateVector();zero=self.phi.vec.CreateVector();zero[:]=0
        with self.timed('source_residual'):self.original.Apply(zero,v)
        self.source_norm=float(np.linalg.norm(v.FV().NumPy()[self.free]));records={};vecs={}
        for name,a in [('original',self.original),('split',self.split)]:
            samples=[]
            for k in range(3):
                with self.timed(name+'_residual'):
                    t=time.perf_counter();a.Apply(self.phi.vec,v);samples.append(time.perf_counter()-t)
            vecs[name]=v.FV().NumPy().copy()
            records[name]={'samples_s':samples,'median_s':float(np.median(samples)),'relative_nonlinear_residual':float(np.linalg.norm(vecs[name][self.free])/self.source_norm)}
        records['difference_scaled_by_source_norm']=float(np.linalg.norm((vecs['original']-vecs['split'])[self.free])/self.source_norm)
        assert records['difference_scaled_by_source_norm']<1e-11
        if self.args.mode=='small':
            plain=self.form('original',False);t=time.perf_counter();plain.Apply(self.phi.vec,v)
            records['uncompiled_once_s']=time.perf_counter()-t
            records['uncompiled_difference_scaled_by_source']=float(np.linalg.norm((vecs['original']-v.FV().NumPy())[self.free])/self.source_norm)
        self.residual_info=records;dump(self.out/'residual_comparison.json',records)
        self.emit('residual_comparison',original_s=records['original']['median_s'],split_s=records['split']['median_s'],difference=records['difference_scaled_by_source_norm'])
    def assembly(self):
        records={};mats={};d=self.phi.vec.CreateVector();d.FV().NumPy()[:]=self.direction
        for name,a in [('original',self.original),('split',self.split)]:
            samples=[]
            for k in range(2):
                with self.timed(name+'_matrix_only_assembly'):
                    t=time.perf_counter();a.AssembleLinearization(self.phi.vec);samples.append(time.perf_counter()-t)
            kd=d.CreateVector();kd.data=a.mat*d;mats[name]=kd.FV().NumPy().copy()
            records[name]={'first_s':samples[0],'reuse_structure_s':samples[1]}
            self.emit('matrix_assembly_done',variant=name,seconds=samples)
        diff=float(np.linalg.norm((mats['original']-mats['split'])[self.free])/np.linalg.norm(mats['original'][self.free]))
        assert diff<1e-11;records['Kd_relative_difference']=diff
        # Separate form: BDDC is assembled from element matrices during AssembleLinearization.
        self.ap=self.form('split');self.pre=ng.Preconditioner(self.ap,'bddc')
        with self.timed('split_assembly_with_BDDC_first'):
            t=time.perf_counter();self.ap.AssembleLinearization(self.phi.vec);total=time.perf_counter()-t
        with self.timed('split_assembly_with_BDDC_repeat'):
            t=time.perf_counter();self.ap.AssembleLinearization(self.phi.vec);repeat=time.perf_counter()-t
        records['BDDC_combined']={'first_s':total,'repeat_s':repeat,'increment_over_matrix_only_repeat_s':repeat-records['split']['reuse_structure_s'],
            'note':'Difference of separate wall-time measurements; estimated BDDC incremental cost, not an independently instrumented exclusive phase. Internal NGSolve timers were invalid in the small probe.'}
        self.assembly_info=records;dump(self.out/'assembly_comparison.json',records)
        self.emit('BDDC_assembled',seconds=repeat,matrix_only=records['split']['reuse_structure_s'],estimated_BDDC_increment=records['BDDC_combined']['increment_over_matrix_only_repeat_s'])
    def adjoint(self):
        records=[];strict=None
        for tol in [1e-12,1e-8]:
            with self.timed('state_adjoint_linear_'+str(tol)):
                t=time.perf_counter();cg=CGSolver(self.ap.mat,pre=self.pre.mat,tol=tol,maxiter=900,printrates=False)
                lam=cg.Solve(self.rhs);secs=time.perf_counter()-t
            r=self.phi.vec.CreateVector();r.data=self.ap.mat*lam-self.rhs
            lrel=float(np.linalg.norm(r.FV().NumPy()[self.free])/np.linalg.norm(self.rhs.FV().NumPy()[self.free]))
            if strict is None:strict=lam.FV().NumPy().copy()
            direction=self.phi.vec.CreateVector();direction.FV().NumPy()[:]=self.direction
            kd=self.phi.vec.CreateVector();kd.data=self.ap.mat*direction
            rhs_dot=float(self.rhs.FV().NumPy()@self.direction);adj_dot=float(lam.FV().NumPy()@kd.FV().NumPy())
            rec={'tolerance':tol,'seconds':secs,'iterations':cg.iterations,'unpreconditioned_relative_residual':lrel,
                 'adjoint_relative_difference_vs_strict':float(np.linalg.norm(lam.FV().NumPy()-strict)/np.linalg.norm(strict)),
                 'state_pairing_relative_error':abs(adj_dot-rhs_dot)/abs(rhs_dot),'rhs_dot_direction':rhs_dot,'adjoint_dot_Kdirection':adj_dot}
            records.append(rec);self.emit('state_adjoint_done',**rec)
            if tol==1e-12:assert lrel<1e-8 and rec['state_pairing_relative_error']<1e-7
        self.adjoint_info=records;dump(self.out/'state_adjoint.json',records)
        np.save(self.out/'state_adjoint_strict.npy',strict)
    def finish(self):
        self.stop.set();self.watchthread.join();m=self.proc.memory_info();host=psutil.cpu_times();cpu=self.proc.cpu_times()
        total=time.perf_counter()-ENTRY;own=cpu.user+cpu.system-self.cpu0.user-self.cpu0.system
        result={'utc':utc(),'complete':True,'arguments':vars(self.args),'DOF':self.fes.ndof,'elements':self.mesh.ne,'NGSolve_version':ng.__version__,
            'timing_s':dict(self.times),'Python_entry_total_s':total,'unattributed_s':total-sum(self.times.values()),
            'mean_other_busy_logical_cores':max(0,(host.user+host.system-self.host0.user-self.host0.system-own)/total),
            'memory':{'peak_RSS_bytes':m.peak_wset,'peak_private_bytes':m.peak_pagefile},
            'ROI':self.roi,'residual':self.residual_info,'assembly':self.assembly_info,'adjoint':self.adjoint_info,
            'scope':'Saved converged state, same mesh. No nonlinear solve or mesh generation. Timed operator/adjoint kernels are not a cold forward evaluation. Total includes imports, loads, cache construction, validation and outputs before final JSON.',
            'optimization_iterations':0,'GPU':False,'MPI':False,'BLAS_threads':1,'priority':'BELOW_NORMAL'}
        dump(self.out/'result.json',result);self.emit('complete',wall_s=total,DOF=self.fes.ndof)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--model',required=True);ap.add_argument('--tag',required=True);ap.add_argument('--threads',type=int,default=8);ap.add_argument('--mode',choices=['small','production'],default='production');args=ap.parse_args()
    ng.SetNumThreads(args.threads);b=Benchmark(args)
    try:
        with ng.TaskManager():b.setup();b.make_roi();b.residuals();b.assembly();b.adjoint();b.finish()
    except BaseException as e:
        b.stop.set();b.watchthread.join();dump(b.out/'failure.json',{'utc':utc(),'stage':b.stage,'error':repr(e),'timing_s':dict(b.times)});(b.out/'failure.log').write_text(traceback.format_exc());b.emit('failed',error=repr(e));raise
if __name__=='__main__':main()
