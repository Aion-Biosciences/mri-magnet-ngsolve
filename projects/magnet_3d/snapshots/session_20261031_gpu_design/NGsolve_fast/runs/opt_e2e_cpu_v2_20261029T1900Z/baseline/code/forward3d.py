"""Cold full-domain scalar-potential solve. No optimizer; no MPI/GPU."""
import time
ENTRY=time.perf_counter()
import os
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
import argparse,json,sys,traceback,threading,contextlib,collections,datetime
from pathlib import Path
import numpy as np
import psutil
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
from geometry3d import make_geometry
from material_inverse import InverseSteel,MU0
ROOT=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def dump(path,data):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8');os.replace(tmp,path)
def field(mesh,phi,cfg,inv):
    H=-ng.grad(phi);h=ng.sqrt(H*H+1e-16)
    permeability=mesh.MaterialCF({'steel':inv.cf(h)/h,**{n:MU0*cfg['mur'] for n in cfg['magnets']}},default=MU0)
    br=mesh.MaterialCF({n:ng.CF(tuple(d['Br_xyz_T'])) for n,d in cfg['magnets'].items()},default=ng.CF((0,0,0)))
    return permeability*H+br
def form(mesh,fes,cfg,inv):
    u,v=fes.TnT();gu,gv=ng.grad(u),ng.grad(v)
    br=mesh.MaterialCF({n:ng.CF(tuple(d['Br_xyz_T'])) for n,d in cfg['magnets'].items()},default=ng.CF((0,0,0)))
    mr=mesh.MaterialCF({n:cfg['mur'] for n in cfg['magnets']},default=1.)
    a=ng.BilinearForm(fes,symmetric=True)
    linear='|'.join(n for n in mesh.GetMaterials() if n!='steel')
    a+=(mr*(gu*gv)-(br/MU0)*gv).Compile()*ng.dx(definedon=mesh.Materials(linear),bonus_intorder=2)
    h=ng.sqrt(gu*gu+1e-16)
    a+=((inv.cf(h)/(MU0*h))*(gu*gv)).Compile()*ng.dx(definedon=mesh.Materials('steel'),bonus_intorder=2)
    return a
def rings(nr=100,na=400,z=25.):
    t,w=np.polynomial.legendre.leggauss(nr);rr=np.sqrt((t+1)/2)[:,None];a=2*np.pi*np.arange(na)[None,:]/na
    points=np.column_stack([(7.5*rr*np.cos(a)).ravel(),np.zeros(nr*na),(z+1.5*rr*np.sin(a)).ravel()])
    weights=np.broadcast_to((w/2/na)[:,None],(nr,na)).ravel()
    return points,weights
def evaluate(B,mesh,points_mm,chunk=100000):
    pts=np.asarray(points_mm)*.001;out=[]
    for i in range(0,len(pts),chunk):
        p=pts[i:i+chunk];out.append(np.asarray(B(mesh(p[:,0],p[:,1],p[:,2]))).reshape(-1,3))
    return np.concatenate(out)
def metrics(B,w,reference):
    mag=np.linalg.norm(B,axis=1);w=np.asarray(w)/np.sum(w);mean=float(w@mag);ref=float(np.linalg.norm(reference))
    if not mean>0 or not ref>0:raise ValueError('Zero field: norm-based statistic undefined')
    var=float(w@((mag-mean)**2));ppm=(mag/ref-1)*1e6
    directions=B/mag[:,None];ang=np.arccos(np.clip(directions@(reference/ref),-1,1))*180/np.pi
    return {'mean_mT':mean*1000,'CV_ppm':var**.5/mean*1e6,'min_mT':float(mag.min()*1000),'max_mT':float(mag.max()*1000),
      'p2p_mean_ppm':float(np.ptp(mag)/mean*1e6),'center_reference_mT':ref*1000,
      'max_abs_center_deviation_ppm':float(abs(ppm).max()),'RMS_center_ppm':float(np.sqrt(w@(ppm**2))),
      'mean_center_drift_ppm':(mean/ref-1)*1e6,'max_abs_By_mT':float(abs(B[:,1]).max()*1000),'max_direction_angle_deg':float(ang.max()),
      'proton_pm5kHz_weight_fraction':float(w@(abs(mag-ref)<=5000/42.57747892e6))}
class Runner:
    def __init__(self,args):
        self.args=args;self.out=ROOT/'runs'/args.tag;self.out.mkdir(exist_ok=False)
        self.proc=psutil.Process();self.proc.nice(psutil.NORMAL_PRIORITY_CLASS if os.name=='nt' else 0)
        self.cpu0=self.proc.cpu_times();self.host0=psutil.cpu_times();self.stop=threading.Event();self.stage='imports_and_setup'
        self.times=collections.defaultdict(float);self.started=time.perf_counter();self.watch=threading.Thread(target=self.monitor,daemon=True);self.watch.start()
    @contextlib.contextmanager
    def timed(self,key):
        t=time.perf_counter()
        try:yield
        finally:self.times[key]+=time.perf_counter()-t
    def emit(self,stage,**kw):
        self.stage=stage;row={'utc':utc(),'pid':self.proc.pid,'stage':stage,'elapsed_s':time.perf_counter()-ENTRY,**kw}
        with (self.out/'progress.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n');f.flush()
        dump(self.out/'status.json',row);dump(ROOT/'status.json',{'run':self.args.tag,**row});print(json.dumps(row),flush=True)
    def monitor(self):
        while not self.stop.wait(5):
            m=self.proc.memory_info();av=psutil.virtual_memory().available
            try:dump(self.out/'live.json',{'utc':utc(),'pid':self.proc.pid,'stage':self.stage,'RSS_bytes':m.rss,'peak_RSS_bytes':getattr(m,'peak_wset',m.rss),'peak_private_bytes':getattr(m,'peak_pagefile',m.rss),'available_bytes':av,'elapsed_s':time.perf_counter()-ENTRY})
            except OSError:pass
            if getattr(m,'peak_pagefile',m.rss)>float(os.environ.get('D05_FEM_MEMORY_LIMIT_GIB','64'))*2**30 or av<float(os.environ.get('D05_MEMORY_RESERVE_GIB','32'))*2**30:
                try:dump(self.out/'memory_guard.json',{'utc':utc(),'memory':m._asdict(),'available_bytes':av})
                finally:os._exit(3)
    def run(self):
        cfg=json.loads((ROOT/'config/case3d.json').read_text(encoding='utf-8-sig'));args=self.args
        dump(self.out/'settings.json',{'arguments':vars(args),'config_sha256':__import__('hashlib').sha256((ROOT/'config/case3d.json').read_bytes()).hexdigest(),
             'cold_initial_state':'all scalar potential coefficients exactly zero','threads':args.threads,'BLAS_threads':1,'priority':'nice0 on Linux (paired benchmark)'})
        self.emit('geometry')
        if args.mesh_from:
            with self.timed('mesh_load'):
                src=ROOT/'runs'/args.mesh_from;mesh=ng.Mesh(str(src/'mesh.vol'));geom=json.loads((src/'geometry.json').read_text(encoding='utf8'))
            geom={**geom,'mesh_reused_from':args.mesh_from,'timing_s':{}}
        else:
            mesh,geom=make_geometry(cfg,args.extent,args.scale,self.emit)
            self.times.update(geom['timing_s'])
        self.mesh=mesh
        with self.timed('mesh_and_geometry_save'):
            mesh.ngmesh.Save(str(self.out/'mesh.vol'));dump(self.out/'geometry.json',geom)
        with self.timed('FES_preparation'):
            fes=ng.H1(mesh,order=args.order,dirichlet='outer');phi=ng.GridFunction(fes);phi.vec[:]=0;free=np.array(fes.FreeDofs(),dtype=bool)
        self.emit('FES_ready',DOF=fes.ndof,elements=mesh.ne,order=args.order)
        if fes.ndof>args.max_dof:raise RuntimeError('DOF guard: exceeds planned maximum '+str(args.max_dof))
        with self.timed('material_and_forms'):
            inv=InverseSteel();a=form(mesh,fes,cfg,inv);pre=ng.Preconditioner(a,'bddc');other=form(mesh,fes,cfg,inv)
        r=phi.vec.CreateVector();tmp=r.CreateVector();history=[];refresh_count=0;CGtotal=0;need_refresh=False
        solve_start=time.perf_counter()
        with self.timed('initial_source_residual'):a.Apply(phi.vec,r)
        source=float(np.linalg.norm(r.FV().NumPy()[free]))
        if source<=0:raise RuntimeError('Missing magnetic source')
        for it in range(35):
            with self.timed('nonlinear_residual'):a.Apply(phi.vec,r)
            norm=float(np.linalg.norm(r.FV().NumPy()[free]));rel=norm/source;row={'iteration':it,'relative_residual':rel};history.append(row)
            self.emit('Newton',iteration=it,relative_residual=rel)
            if rel<1e-12:break
            refresh=it%2==0 or need_refresh
            if refresh:
                with self.timed('tangent_and_BDDC_refresh'):a.AssembleLinearization(phi.vec)
                mat=a.mat;refresh_count+=1
            else:
                with self.timed('tangent_only_reusing_BDDC'):other.AssembleLinearization(phi.vec)
                mat=other.mat
            tol=min(1e-4,max(1e-12,.1*rel))
            with self.timed('linear_CG'):
                cg=CGSolver(mat,pre=pre.mat,tol=tol,maxiter=900,printrates=False);delta=cg.Solve(r);CGtotal+=cg.iterations
                tmp.data=mat*delta-r;lrel=float(np.linalg.norm(tmp.FV().NumPy()[free])/norm)
            linear_steps=cg.iterations;retry_records=[]
            # Keep exactly the same tangent, preconditioner, RHS and residual target.
            # A difficult mesh may exhaust 900 steps. Resume its current delta,
            # at most twice, instead of accepting an inaccurate linear result.
            for retry in range(2):
                if lrel<=max(1e-8,10*tol):break
                self.emit('CG_resume',Newton_iteration=it,attempt=retry+1,actual_relative_residual=lrel)
                with self.timed('linear_CG'):
                    cg=CGSolver(mat,pre=pre.mat,tol=tol,maxiter=900,printrates=False)
                    cg.Solve(r,sol=delta,initialize=False);CGtotal+=cg.iterations;linear_steps+=cg.iterations
                    tmp.data=mat*delta-r;lrel=float(np.linalg.norm(tmp.FV().NumPy()[free])/norm)
                retry_records.append({'iterations':cg.iterations,'actual_relative_residual':lrel})
            if lrel>max(1e-8,10*tol):raise RuntimeError('CG actual residual failed '+str(lrel))
            need_refresh=linear_steps>160
            before=phi.vec.FV().NumPy().copy();alpha=1.
            for ls in range(18):
                phi.vec.FV().NumPy()[:]=before-alpha*delta.FV().NumPy()
                with self.timed('line_search_residual'):a.Apply(phi.vec,tmp)
                new=float(np.linalg.norm(tmp.FV().NumPy()[free]))
                if new<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('Newton line search failed')
            row.update(CG_iterations=linear_steps,CG_continuations=retry_records,linear_relative_residual=lrel,linear_tolerance=tol,BDDC_refreshed=refresh,alpha=alpha,line_search_trials=ls+1)
            with self.timed('checkpoints_and_history'):
                phi.Save(str(self.out/'checkpoint.sol'));dump(self.out/'Newton_history.json',history)
            self.emit('Newton_accepted',**row)
            if (ROOT/'stop_after_update.request').exists():
                dump(self.out/'controlled_stop.json',{'utc':utc(),'after_Newton_update':it,'checkpoint':'checkpoint.sol','timing_s':dict(self.times),'reason':'Explicit stop request file at evaluation boundary; not a converged solution'})
                self.emit('stopped_at_saved_update',iteration=it);self.stop.set();self.watch.join();return
        else:raise RuntimeError('Newton iteration limit; not converged')
        solve_wall=time.perf_counter()-solve_start
        self.phi=phi;self.inv=inv
        B=field(mesh,phi,cfg,inv)
        with self.timed('basic_ROI_and_axis'):
            roi_z=float(cfg['ROI']['center_mm'][1]);center=np.asarray(B(mesh(0,0,roi_z*.001))).reshape(3);pts,w=rings(z=roi_z);values=evaluate(B,mesh,pts);stats=metrics(values,w,center)
            zs=np.linspace(roi_z-15,roi_z+15,301);axispts=np.column_stack([zs*0,zs*0,zs]);axisB=evaluate(B,mesh,axispts)
            derivatives=[]
            for h in (.025,.05,.1):
                sample=np.vstack([np.array([0,0,roi_z])+sign*h*np.eye(3)[j] for j in range(3) for sign in (-1,1)])
                bv=np.linalg.norm(evaluate(B,mesh,sample),axis=1).reshape(3,2)
                derivatives.append({'half_step_mm':h,'gradient_uT_per_mm':((bv[:,1]-bv[:,0])/(2*h)*1e6).tolist()})
        with self.timed('final_state_output'):
            phi.Save(str(self.out/'potential.sol'));dump(self.out/'Newton_history.json',history)
            np.savez_compressed(self.out/'ROI.npz',points_mm=pts,B_T=values,weights=w)
            np.savetxt(self.out/'axis.csv',np.column_stack([zs,axisB*1000,np.linalg.norm(axisB,axis=1)*1000]),delimiter=',',header='z_mm,Bx_mT,By_mT,Bz_mT,Bnorm_mT',comments='')
        self.stop.set();self.watch.join();mem=self.proc.memory_info();elapsed=time.perf_counter()-ENTRY
        result={'complete':True,'utc':utc(),'tag':args.tag,'arguments':vars(args),'DOF':fes.ndof,'elements':mesh.ne,'order':args.order,
            'depth_mm':cfg['depth_mm'],'extent_mm':geom['extent_mm'],'mesh_scale':geom['scale'],'threads':args.threads,'BLAS_threads':1,'priority':'nice0 on Linux (paired benchmark)','GPU':False,'MPI':False,
            'Newton_updates':len(history)-1,'CG_iterations_total':CGtotal,'BDDC_refreshes':refresh_count,'nonlinear_relative_residual':rel,
            'center_Bxyz_mT':(center*1000).tolist(),'center_Bnorm_mT':float(np.linalg.norm(center)*1000),'central_plane_ROI':stats,'ROI_center_z_mm':roi_z,
            'center_point_gradient':derivatives,'cold_initial_state':'all scalar potential coefficients zero; no saved 2D state loaded',
            'timing_s':dict(self.times),'solver_loop_wall_s':solve_wall,'Python_entry_total_s':elapsed,'unattributed_s':elapsed-sum(self.times.values()),
            'scope':'Python imports, new mesh or documented mesh load, FES/forms, cold solve incl checkpoints, 40000-point ellipse+axis and state output. Full postprocessing and plots excluded.',
            'memory':{'peak_RSS_bytes':getattr(mem,'peak_wset',mem.rss),'peak_private_bytes':getattr(mem,'peak_pagefile',mem.rss)},'ngsolve_version':ng.__version__,'Python':sys.version,
            'material_inverse':inv.metadata}
        dump(self.out/'result.json',result);self.emit('complete',center_mT=result['center_Bnorm_mT'],CV_ppm=stats['CV_ppm'],total_s=elapsed)
def main():
    p=argparse.ArgumentParser();p.add_argument('--tag',required=True);p.add_argument('--order',type=int,default=2);p.add_argument('--scale',type=float,default=1.6)
    p.add_argument('--extent',type=float,default=480.);p.add_argument('--mesh-from');p.add_argument('--max-dof',type=int,default=2000000)
    p.add_argument('--threads',type=int,default=8);args=p.parse_args();ng.SetNumThreads(args.threads);run=Runner(args)
    try:
        with ng.TaskManager():run.run()
    except BaseException as e:
        run.stop.set();run.watch.join();dump(run.out/'failure.json',{'utc':utc(),'error':repr(e),'timing_s':dict(run.times)})
        (run.out/'failure.log').write_text(traceback.format_exc(),encoding='utf8');run.emit('failed',error=repr(e));raise
if __name__=='__main__':main()

