"""Cold full-domain scalar-potential solve. No optimizer; no MPI/GPU."""
import time
ENTRY=time.perf_counter()
import os
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
import argparse,json,sys,traceback,threading,contextlib,collections,datetime,shutil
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
def rings(nr=100,na=400,z=90.):
    t,w=np.polynomial.legendre.leggauss(nr);rr=np.sqrt((t+1)/2)[:,None];a=2*np.pi*np.arange(na)[None,:]/na
    points=np.column_stack([(5*rr*np.cos(a)).ravel(),np.zeros(nr*na),(z+rr*np.sin(a)).ravel()])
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
        self.proc=psutil.Process();self.proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else 10)
        self.peak_rss=0;self.peak_private=0;self.monitor_error=None
        if shutil.disk_usage(self.out).free<args.min_free_disk_gib*2**30:raise RuntimeError('Insufficient persistent output space')
        self.cpu0=self.proc.cpu_times();self.host0=psutil.cpu_times();self.stop=threading.Event();self.stage='imports_and_setup'
        self.times=collections.defaultdict(float);self.native_blocks=[];self.started=time.perf_counter();self.watch=threading.Thread(target=self.monitor,daemon=True);self.watch.start()
    def native_snapshot(self):
        return {r['name']:{'time_s':float(r['time']),'counts':int(r['counts'])} for r in ng.Timers() if np.isfinite(r['time'])}
    @contextlib.contextmanager
    def timed(self,key):
        before=self.native_snapshot() if key.startswith('tangent') else None
        t=time.perf_counter()
        try:yield
        finally:
            self.times[key]+=time.perf_counter()-t
            if before is not None:
                after=self.native_snapshot();changes={}
                for name,record in after.items():
                    old=before.get(name,{'time_s':0.,'counts':0})
                    delta=record['time_s']-old['time_s'];count=record['counts']-old['counts']
                    if delta>0 or count:changes[name]={'time_s':delta,'counts':count}
                self.native_blocks.append({'parent_wall_block':key,'timers':changes,'semantics':'Native nested timers; do not add to wall blocks or assume parallel-thread sums are exclusive wall time.'})
    def emit(self,stage,**kw):
        self.stage=stage;row={'utc':utc(),'pid':self.proc.pid,'stage':stage,'elapsed_s':time.perf_counter()-ENTRY,**kw}
        with (self.out/'progress.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n');f.flush()
        dump(self.out/'status.json',row);print(json.dumps(row),flush=True)
    def memory_snapshot(self):
        m=self.proc.memory_info()
        self.peak_rss=max(self.peak_rss,m.rss,getattr(m,'peak_wset',0))
        self.peak_private=max(self.peak_private,getattr(m,'peak_pagefile',0))
        return m
    def monitor(self):
        while not self.stop.wait(.5):
            try:
                m=self.memory_snapshot();av=psutil.virtual_memory().available
                elapsed=time.perf_counter()-ENTRY
                dump(self.out/'live.json',{'utc':utc(),'pid':self.proc.pid,'stage':self.stage,
                    'RSS_bytes':m.rss,'peak_RSS_bytes':self.peak_rss,'available_bytes':av,'elapsed_s':elapsed})
                reason=None
                if elapsed>self.args.timeout_s:reason='walltime limit'
                elif max(self.peak_rss,self.peak_private)>self.args.max_memory_gib*2**30:reason='per-task memory limit'
                elif av<self.args.reserve_memory_gib*2**30:reason='host available memory reserve'
                elif shutil.disk_usage(self.out).free<self.args.min_free_disk_gib*2**30:reason='disk reserve'
                if reason:
                    dump(self.out/'guard_failure.json',{'utc':utc(),'reason':reason,'elapsed_s':elapsed,'memory':m._asdict(),'available_bytes':av})
                    os._exit(3)
            except Exception as e:
                self.monitor_error=repr(e)
                try:dump(self.out/'guard_failure.json',{'utc':utc(),'reason':'monitor failure','error':repr(e)})
                finally:os._exit(4)
    def run(self):
        args=self.args;config_path=Path(args.config) if args.config else ROOT/'config/case3d.json'
        cfg=json.loads(config_path.read_text(encoding='utf-8-sig'))
        from importlib import metadata
        versions={}
        for package in ('ngsolve','netgen-mesher','numpy','scipy','psutil','threadpoolctl'):
            try:versions[package]=metadata.version(package)
            except metadata.PackageNotFoundError:versions[package]=None
        environment={'versions':versions,'python':sys.version,'platform':sys.platform,
                     'NGSolve_threads':ng.GetNumThreads(),'requested_threads':args.threads,
                     'thread_environment':{k:os.environ.get(k) for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS')}}
        try:
            from threadpoolctl import threadpool_info
            environment['threadpools']=threadpool_info()
        except ImportError:environment['threadpools']='threadpoolctl unavailable'
        dump(self.out/'environment.json',environment)
        if ng.__version__!='6.2.2608':raise RuntimeError('Baseline requires NGSolve 6.2.2608; compare other versions in a separately labeled experiment')
        dump(self.out/'settings.json',{'arguments':vars(args),'config_sha256':__import__('hashlib').sha256(config_path.read_bytes()).hexdigest(),
             'initial_state':args.warm_from or 'all scalar potential coefficients exactly zero','threads':args.threads,'BLAS_threads':1,'priority':'BELOW_NORMAL' if os.name=='nt' else 'nice+10'})
        self.emit('geometry')
        if args.mesh_from:
            with self.timed('mesh_load'):
                src=ROOT/'runs'/args.mesh_from;mesh_path=src/'mesh.vol'
                original_bytes=mesh_path.read_bytes();portable_bytes=original_bytes.replace(b'\r\n',b'\n')
                if b'\r' in portable_bytes:raise RuntimeError('Unexpected standalone CR in the text mesh')
                if original_bytes!=portable_bytes:
                    mesh_path=self.out/'mesh_input_lf.vol';mesh_path.write_bytes(portable_bytes)
                digest=__import__('hashlib').sha256
                dump(self.out/'mesh_transport.json',{'original_sha256':digest(original_bytes).hexdigest(),
                    'loaded_sha256':digest(portable_bytes).hexdigest(),'CRLF_to_LF_count':original_bytes.count(b'\r\n'),
                    'change':'Only CRLF line endings normalized in a per-run copy; original bytes, numeric text and connectivity preserved'})
                mesh=ng.Mesh(str(mesh_path));geom=json.loads((src/'geometry.json').read_text())
                if tuple(mesh.GetMaterials())!=tuple(geom['materials']):raise RuntimeError('Reference material names changed')
                if tuple(mesh.GetBoundaries())!=tuple(geom['boundaries']):raise RuntimeError('Reference boundary names changed')
            geom={**geom,'mesh_reused_from':args.mesh_from,'timing_s':{}}
        else:
            mesh,geom=make_geometry(cfg,args.extent,args.scale,self.emit)
            self.times.update(geom['timing_s'])
        self.mesh=mesh
        with self.timed('mesh_and_geometry_save'):
            mesh.ngmesh.Save(str(self.out/'mesh.vol'));dump(self.out/'geometry.json',geom)
        with self.timed('FES_preparation'):
            fes=ng.H1(mesh,order=args.order,dirichlet='outer');phi=ng.GridFunction(fes);phi.vec[:]=0;free=np.array(fes.FreeDofs(),dtype=bool)
            if free.sum()==fes.ndof:raise RuntimeError('Outer Dirichlet boundary was not selected')
        self.emit('FES_ready',DOF=fes.ndof,elements=mesh.ne,order=args.order)
        if fes.ndof>args.max_dof:raise RuntimeError('DOF guard: exceeds planned maximum '+str(args.max_dof))
        with self.timed('material_and_forms'):
            inv=InverseSteel();a=form(mesh,fes,cfg,inv);pre=ng.Preconditioner(a,'bddc');other=form(mesh,fes,cfg,inv)
        r=phi.vec.CreateVector();tmp=r.CreateVector();history=[];refresh_count=0;CGtotal=0;need_refresh=False
        solve_start=time.perf_counter()
        with self.timed('initial_source_residual'):a.Apply(phi.vec,r)
        source=float(np.linalg.norm(r.FV().NumPy()[free]))
        if source<=0:raise RuntimeError('Missing magnetic source')
        if args.warm_from:
            with self.timed('warm_state_load'):
                warm_path=Path(args.warm_from);warm_result=json.loads((warm_path.parent/'result.json').read_text())
                if not warm_result.get('complete') or warm_result['DOF']!=fes.ndof or warm_result['order']!=args.order:
                    raise RuntimeError('Warm source is not a compatible converged state')
                digest=__import__('hashlib').sha256
                if digest((warm_path.parent/'mesh.vol').read_bytes()).hexdigest()!=digest((self.out/'mesh.vol').read_bytes()).hexdigest():
                    raise RuntimeError('Warm state mesh hash mismatch')
                phi.Load(str(warm_path))
                dump(self.out/'warm_source.json',{'state_path':str(warm_path),'state_sha256':digest(warm_path.read_bytes()).hexdigest(),
                     'source_config_sha256':json.loads((warm_path.parent/'settings.json').read_text())['config_sha256'],
                     'mesh_verified_identical':True,'source_normalization':'zero-state source residual of the current candidate'})
        # Source normalization is measured at zero even for a warm initial state.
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
            if lrel>max(1e-8,10*tol):raise RuntimeError('CG actual residual failed '+str(lrel))
            need_refresh=cg.iterations>160
            before=phi.vec.FV().NumPy().copy();alpha=1.
            for ls in range(18):
                phi.vec.FV().NumPy()[:]=before-alpha*delta.FV().NumPy()
                with self.timed('line_search_residual'):a.Apply(phi.vec,tmp)
                new=float(np.linalg.norm(tmp.FV().NumPy()[free]))
                if new<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('Newton line search failed')
            row.update(CG_iterations=cg.iterations,linear_relative_residual=lrel,linear_tolerance=tol,BDDC_refreshed=refresh,alpha=alpha,line_search_trials=ls+1)
            with self.timed('checkpoints_and_history'):
                phi.Save(str(self.out/'checkpoint.sol'));dump(self.out/'Newton_history.json',history)
            self.emit('Newton_accepted',**row)
            if (ROOT/'stop_after_update.request').exists():
                dump(self.out/'controlled_stop.json',{'utc':utc(),'after_Newton_update':it,'checkpoint':'checkpoint.sol','timing_s':dict(self.times),'reason':'Explicit stop request file at evaluation boundary; not a converged solution'})
                self.emit('stopped_at_saved_update',iteration=it);self.stop.set();self.watch.join();return
        else:raise RuntimeError('Newton iteration limit; not converged')
        solve_wall=time.perf_counter()-solve_start
        B=field(mesh,phi,cfg,inv)
        with self.timed('basic_ROI_and_axis'):
            center=np.asarray(B(mesh(0,0,.09))).reshape(3);pts,w=rings();values=evaluate(B,mesh,pts);stats=metrics(values,w,center)
            zs=np.linspace(10,140,521);axispts=np.column_stack([zs*0,zs*0,zs]);axisB=evaluate(B,mesh,axispts)
            derivatives=[]
            for h in (.025,.05,.1,.2):
                sample=np.vstack([np.array([0,0,90])+sign*h*np.eye(3)[j] for j in range(3) for sign in (-1,1)])
                bv=np.linalg.norm(evaluate(B,mesh,sample),axis=1).reshape(3,2)
                derivatives.append({'half_step_mm':h,'gradient_uT_per_mm':((bv[:,1]-bv[:,0])/(2*h)*1e6).tolist()})
        with self.timed('final_state_output'):
            phi.Save(str(self.out/'potential.sol'));dump(self.out/'Newton_history.json',history)
            np.savez_compressed(self.out/'ROI90.npz',points_mm=pts,B_T=values,weights=w)
            np.savetxt(self.out/'axis.csv',np.column_stack([zs,axisB*1000,np.linalg.norm(axisB,axis=1)*1000]),delimiter=',',header='z_mm,Bx_mT,By_mT,Bz_mT,Bnorm_mT',comments='')
        self.stop.set();self.watch.join();mem=self.memory_snapshot();elapsed=time.perf_counter()-ENTRY
        result={'complete':True,'utc':utc(),'tag':args.tag,'arguments':vars(args),'DOF':fes.ndof,'elements':mesh.ne,'order':args.order,
            'depth_mm':cfg['depth_mm'],'extent_mm':geom['extent_mm'],'mesh_scale':geom['scale'],'threads':args.threads,'BLAS_threads':1,'priority':'BELOW_NORMAL' if os.name=='nt' else 'nice+10','GPU':False,'MPI':False,
            'Newton_updates':len(history)-1,'CG_iterations_total':CGtotal,'BDDC_refreshes':refresh_count,'nonlinear_relative_residual':rel,
            'center_Bxyz_mT':(center*1000).tolist(),'center_Bnorm_mT':float(np.linalg.norm(center)*1000),'ROI90':stats,
            'point_gradient90':derivatives,'initial_state':args.warm_from or 'all scalar potential coefficients zero; no saved 2D state loaded',
            'timing_s':dict(self.times),'solver_loop_wall_s':solve_wall,'Python_entry_total_s':elapsed,'unattributed_s':elapsed-sum(self.times.values()),
            'scope':'Python imports, new mesh or documented mesh load, FES/forms, zero or explicitly named compatible warm initial state, solve incl checkpoints, 40000-point ellipse+axis and state output. Full postprocessing and plots excluded.',
            'memory':{'peak_RSS_bytes':self.peak_rss,'peak_private_bytes':self.peak_private if os.name=='nt' else None,'measurement':'Windows OS high-water marks; Linux 0.5 second RSS sampling'},'ngsolve_version':ng.__version__,'Python':sys.version,
            'material_inverse':inv.metadata,'native_tangent_blocks':self.native_blocks,'native_timers_final':self.native_snapshot()}
        dump(self.out/'result.json',result);self.emit('complete',center_mT=result['center_Bnorm_mT'],CV_ppm=stats['CV_ppm'],total_s=elapsed)
def main():
    p=argparse.ArgumentParser();p.add_argument('--tag',required=True);p.add_argument('--order',type=int,default=4);p.add_argument('--scale',type=float,default=1.6)
    p.add_argument('--extent',type=float,default=480.);p.add_argument('--mesh-from',default='reference_mesh');p.add_argument('--max-dof',type=int,default=2000000)
    p.add_argument('--threads',type=int,default=1);p.add_argument('--config');p.add_argument('--warm-from')
    p.add_argument('--timeout-s',type=float,default=7200);p.add_argument('--max-memory-gib',type=float,default=24)
    p.add_argument('--reserve-memory-gib',type=float,default=64);p.add_argument('--min-free-disk-gib',type=float,default=2)
    args=p.parse_args()
    if args.threads<1 or args.threads>8:p.error('Initial sweep supports 1..8 threads only')
    if args.order!=4:p.error('This comparison draft is locked to p4; pass --order 4')
    ng.SetNumThreads(args.threads);run=Runner(args)
    try:
        with ng.TaskManager():run.run()
    except BaseException as e:
        run.stop.set();run.watch.join();dump(run.out/'failure.json',{'utc':utc(),'error':repr(e),'timing_s':dict(run.times)})
        (run.out/'failure.log').write_text(traceback.format_exc(),encoding='utf8');run.emit('failed',error=repr(e));raise
if __name__=='__main__':main()

