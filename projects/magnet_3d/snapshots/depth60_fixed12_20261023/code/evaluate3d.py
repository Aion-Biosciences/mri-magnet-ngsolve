"""3D finite-depth scalar-potential forward evaluation. No optimization."""
import time
ENTRY=time.perf_counter()
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import json,argparse,sys,traceback,threading,hashlib,math
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime,timezone
import psutil
import numpy as np
import ngsolve as ng
from geometry3d import make_geometry
from material_inverse import InverseSteel,MU0
ROOT=Path(__file__).resolve().parents[1]
IMPORT_S=time.perf_counter()-ENTRY
def utc():return datetime.now(timezone.utc).isoformat()
def dump(path,obj):
    temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf-8');os.replace(temp,path)
class Run:
    def __init__(self,args):
        self.args=args;self.out=ROOT/'runs'/args.tag;self.out.mkdir(exist_ok=False)
        self.timing=defaultdict(float,imports=IMPORT_S);self.stage='start';self.started=time.perf_counter();self.stop=threading.Event()
        self.proc=psutil.Process();self.proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        self.maxrss=0;self.maxprivate=0;self.ng_threads=args.threads
        self.host0=psutil.cpu_times();self.cpu0=self.proc.cpu_times()
        self.config=json.loads((ROOT/'config/case3d.json').read_text())
        self.log=self.out/'progress.jsonl';self.monitor=threading.Thread(target=self.watch,daemon=True);self.monitor.start()
        dump(self.out/'request.json',{'arguments':vars(args),'code_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'code').glob('*.py')}});self.emit('start',pid=os.getpid())
    def watch(self):
        while not self.stop.wait(2):
            m=self.proc.memory_info();self.maxrss=max(self.maxrss,m.rss);self.maxprivate=max(self.maxprivate,m.private)
            available=psutil.virtual_memory().available
            dump(self.out/'live.json',{'utc':utc(),'pid':os.getpid(),'stage':self.stage,'elapsed_s':time.perf_counter()-ENTRY,'rss_bytes':m.rss,'private_bytes':m.private,'available_RAM_bytes':available})
            if available<4*1024**3 or m.private>20*1024**3:
                dump(self.out/'memory_guard.json',{'utc':utc(),'reason':'Memory guard: available<4GiB or own private>20GiB','available':available,'private':m.private})
                os._exit(86)
    @contextmanager
    def timed(self,key):
        old=self.stage;self.stage=key;t=time.perf_counter()
        try:yield
        finally:self.timing[key]+=time.perf_counter()-t;self.stage=old
    def emit(self,event,**kw):
        t=time.perf_counter();r={'utc':utc(),'event':event,'tag':self.args.tag,**kw}
        with self.log.open('a',encoding='utf-8') as f:f.write(json.dumps(r)+'\n');f.flush()
        dump(ROOT/'status.json',r);print(json.dumps(r),flush=True);self.timing['status_output']+=time.perf_counter()-t
    def save(self):
        with self.timed('solution_save'):
            self.mesh.ngmesh.Save(str(self.out/'mesh.vol'));self.phi.Save(str(self.out/'potential.sol'))
    def setup(self):
        args=self.args
        if args.mesh_from:
            with self.timed('mesh_load'):
                prior=ROOT/'runs'/args.mesh_from
                self.geo=json.loads((prior/'model.json').read_text())['geometry']
                assert self.geo['extent_mm']==args.extent and self.geo['scale']==args.scale and self.geo['unit_validation_only']==args.unit
                assert self.geo['depth_mm']==(self.config['depth_mm'] if args.depth is None else args.depth)
                self.mesh=ng.Mesh(str(prior/'mesh.vol'))
        else:
            self.mesh,self.geo=make_geometry(self.config,args.extent,args.scale,args.unit,args.depth)
            self.timing.update(self.geo['timing_s'])
        self.emit('mesh_ready',elements=self.mesh.ne,vertices=self.mesh.nv,seconds=self.timing.get('mesh_generation',self.timing.get('mesh_load')),active_NGSolve_threads=ng.GetNumThreads())
        with self.timed('FES'):
            self.fes=ng.H1(self.mesh,order=args.order,dirichlet='outer');self.phi=ng.GridFunction(self.fes)
            self.res=self.phi.vec.CreateVector();self.tmp=self.phi.vec.CreateVector();self.free=np.array(self.fes.FreeDofs(),bool)
        self.emit('fes_ready',ndof=self.fes.ndof,free_dof=int(self.free.sum()),available_RAM_GiB=psutil.virtual_memory().available/1024**3)
        if self.fes.ndof>args.max_dof:raise RuntimeError('DOF guard exceeded before factorization')
        with self.timed('material_and_forms'):
            self.invsteel=InverseSteel()
            u,v=self.fes.TnT();h=ng.sqrt(ng.grad(u)*ng.grad(u)+1e-16)
            mur=1. if args.unit else self.config['source_config']['magnet']['mur']
            self.mu=self.mesh.MaterialCF({'steel':self.invsteel.cf(h)/h,**{n:MU0*mur for n in self.geo['directions_xyz']}},default=MU0)
            self.br=self.mesh.MaterialCF({n:ng.CF(tuple(self.config['Br_T']*np.array(d))) for n,d in self.geo['directions_xyz'].items()},default=ng.CF((0,0,0)))
            expr=((self.mu/MU0)*ng.grad(u)*ng.grad(v)-(self.br/MU0)*ng.grad(v)).Compile()
            self.a=ng.BilinearForm(self.fes,symmetric=True);self.a+=expr*ng.dx(bonus_intorder=2)
            self.pre=ng.Preconditioner(self.a,'bddc') if args.linear=='bddc' else None
            hh=ng.sqrt(ng.grad(self.phi)*ng.grad(self.phi)+1e-16)
            self.mu_field=self.mesh.MaterialCF({'steel':self.invsteel.cf(hh)/hh,**{n:MU0*mur for n in self.geo['directions_xyz']}},default=MU0)
            self.B=(-self.mu_field*ng.grad(self.phi)+self.br).Compile()
        self.phi.vec[:]=0
        with self.timed('nonlinear_residual'):self.a.Apply(self.phi.vec,self.res)
        self.source_norm=float(np.linalg.norm(self.res.FV().NumPy()[self.free]))
        assert self.source_norm>0
        dump(self.out/'model.json',{'geometry':self.geo,'ndof':self.fes.ndof,'order':args.order,'source_norm':self.source_norm,'inverse_material':self.invsteel.metadata,'cold_start':'zero potential; no 2D potential imported','equation':'R=integral(mu(H)/mu0 grad(phi).grad(v)-Br/mu0.grad(v))=0, H=-grad(phi)','Dirichlet':'phi=0 on outer cube faces','GPU':False,'MPI':False})
    def solve(self):
        self.history=[];accepted=False
        for it in range(35):
            with self.timed('nonlinear_residual'):self.a.Apply(self.phi.vec,self.res)
            norm=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));rel=norm/self.source_norm
            self.history.append({'iteration':it,'relative_residual':rel})
            self.emit('Newton',iteration=it,relative_residual=rel,elapsed_s=time.perf_counter()-ENTRY)
            if rel<self.args.tolerance:accepted=True;break
            with self.timed('tangent_assembly_and_BDDC_setup' if self.pre is not None else 'tangent_assembly'):self.a.AssembleLinearization(self.phi.vec)
            if psutil.virtual_memory().available<8*1024**3:raise RuntimeError('Insufficient available RAM before factorization')
            if self.pre is None:
                with self.timed('factorization'):
                    inverse=self.a.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky')
                with self.timed('linear_solve'):
                    delta=self.phi.vec.CreateVector();delta.data=inverse*self.res
                del inverse
            else:
                from ngsolve.krylovspace import CGSolver
                with self.timed('linear_solve'):
                    cg=CGSolver(self.a.mat,pre=self.pre.mat,tol=1e-12,maxiter=700,printrates=False)
                    delta=cg.Solve(self.res)
                    lr=self.res.CreateVector();lr.data=self.a.mat*delta-self.res
                    lrel=float(np.linalg.norm(lr.FV().NumPy()[self.free])/norm)
                self.history[-1].update(Krylov_iterations=cg.iterations,linear_relative_residual=lrel)
                self.emit('CG',Newton_iteration=it,iterations=cg.iterations,relative_residual=lrel)
                if lrel>1e-8:raise RuntimeError('CG residual check failed')
            before=self.phi.vec.FV().NumPy().copy();alpha=1.
            for j in range(18):
                self.phi.vec.FV().NumPy()[:]=before-alpha*delta.FV().NumPy()
                with self.timed('nonlinear_residual'):self.a.Apply(self.phi.vec,self.tmp)
                newnorm=float(np.linalg.norm(self.tmp.FV().NumPy()[self.free]))
                if newnorm<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('Newton backtracking failed')
            self.history[-1].update(alpha=alpha,line_search_trials=j+1)
            del delta
            with self.timed('checkpoint_save'):
                self.phi.Save(str(self.out/'checkpoint.sol'));dump(self.out/'Newton_history.json',self.history)
        if not accepted:raise RuntimeError('Newton iteration limit; no converged result')
        self.finalres=rel
    def values(self,xyz):
        xyz=np.asarray(xyz,float).reshape(-1,3);out=[]
        for lo in range(0,len(xyz),25000):
            p=xyz[lo:lo+25000]*.001
            mp=self.mesh(p[:,0],p[:,1],p[:,2])
            if np.any(mp['nr']<0):raise ValueError('Evaluation outside computational domain')
            out.append(np.asarray(self.B(mp)).reshape(-1,3))
        return np.concatenate(out)
    def check_tangent(self):
        with self.timed('tangent_validation'):
            self.a.AssembleLinearization(self.phi.vec);direction=self.phi.vec.CreateVector();direction.data=.01*self.phi.vec
            kd=self.phi.vec.CreateVector();kd.data=self.a.mat*direction
            base=self.phi.vec.FV().NumPy().copy();plus=self.res.CreateVector();minus=self.res.CreateVector();checks=[]
            for eps in [.01,.003,.001]:
                self.phi.vec.FV().NumPy()[:]=base+eps*direction.FV().NumPy();self.a.Apply(self.phi.vec,plus)
                self.phi.vec.FV().NumPy()[:]=base-eps*direction.FV().NumPy();self.a.Apply(self.phi.vec,minus)
                fd=(plus.FV().NumPy()-minus.FV().NumPy())/(2*eps)
                err=float(np.linalg.norm((fd-kd.FV().NumPy())[self.free])/np.linalg.norm(kd.FV().NumPy()[self.free]))
                checks.append({'epsilon':eps,'relative_residual_direction_error':err})
            self.phi.vec.FV().NumPy()[:]=base
            dump(self.out/'tangent_check.json',checks)
        assert checks[-1]['relative_residual_direction_error']<2e-4
    def finish(self,metrics):
        self.stop.set();self.monitor.join();m=self.proc.memory_info();cpu=self.proc.cpu_times();host=psutil.cpu_times()
        total=time.perf_counter()-ENTRY;owncpu=cpu.user+cpu.system-self.cpu0.user-self.cpu0.system
        known=sum(self.timing.values());self.timing['unattributed_python_bookkeeping']=total-known
        result={'utc':utc(),'tag':self.args.tag,'complete':True,'settings':vars(self.args),'DOF':self.fes.ndof,'elements':self.mesh.ne,'Newton_updates':len(self.history)-1,
          'Krylov_iterations':sum(h.get('Krylov_iterations',0) for h in self.history),'linear_solver':'BDDC-preconditioned CG' if self.pre is not None else 'direct sparsecholesky','nonlinear_residual':self.finalres,'history':self.history,'timing_s':dict(self.timing),'total_Python_entry_wall_s':total,
          'preconditioner_timing_note':'BDDC updates within AssembleLinearization; recorded combined with tangent assembly.' if self.pre is not None else None,
          'timing_scope':'Starts at first Python statement, includes imports; excludes interpreter launch before that point. Categories exclusive. Final result JSON write occurs after total capture.',
          'mean_other_busy_logical_cores_estimate':max(0,host.user+host.system-self.host0.user-self.host0.system-owncpu)/max(1,time.perf_counter()-self.started),
          'memory':{'peak_working_set_bytes':m.peak_wset,'peak_private_commit_bytes':m.peak_pagefile,'sampled_peak_RSS_bytes':self.maxrss,'sampled_peak_private_bytes':self.maxprivate},
          'metrics':metrics,'optimization_iterations':0,'source_design_fixed':True,'GPU_used':False,'MPI_used':False}
        dump(self.out/'result.json',result)
        self.emit('complete',DOF=self.fes.ndof,center_mT=metrics['center_Bmag_T']*1000,**({} if self.args.unit else {'central_RMS_ppm':metrics['central_section']['CV_ppm'],'central_mean_mT':metrics['central_section']['mean_T']*1000}),wall_s=total)
        return result
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',required=True);ap.add_argument('--scale',type=float,default=1.5);ap.add_argument('--order',type=int,default=2);ap.add_argument('--extent',type=float,default=160);ap.add_argument('--depth',type=float,default=None);ap.add_argument('--threads',type=int,default=8);ap.add_argument('--unit',action='store_true');ap.add_argument('--tolerance',type=float,default=1e-11);ap.add_argument('--max-dof',type=int,default=220000);ap.add_argument('--tangent-check',action='store_true')
    ap.add_argument('--mesh-from',default=None)
    ap.add_argument('--linear',choices=['direct','bddc'],default='direct')
    args=ap.parse_args();ng.SetNumThreads(args.threads)
    import netgen.meshing as meshing
    if hasattr(meshing,'SetMessageImportance'):meshing.SetMessageImportance(0)
    run=Run(args)
    try:
        with ng.TaskManager():
            run.setup();run.solve()
            if args.tangent_check:run.check_tangent()
            run.save()
            from postprocess3d import evaluate
            t=time.perf_counter();io_before=run.timing['diagnostic_output'];metrics=evaluate(run)
            run.timing['ROI_and_diagnostics']+=time.perf_counter()-t-(run.timing['diagnostic_output']-io_before)
            run.finish(metrics)
    except BaseException as e:
        run.stop.set();run.monitor.join()
        dump(run.out/'failure.json',{'utc':utc(),'error':repr(e),'stage':run.stage,'timing_s':dict(run.timing)})
        (run.out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8');run.emit('failed',error=repr(e));raise
if __name__=='__main__':main()

