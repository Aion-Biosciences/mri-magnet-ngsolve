import time
START=time.perf_counter()
import os,sys,json,pathlib,math,traceback,importlib.metadata
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','NGS_NUM_THREADS']:os.environ[key]='1'
os.environ['MKL_THREADING_LAYER']='SEQUENTIAL'
import numpy as np
import ngsolve as ng
import psutil
from netgen.occ import Box,Pnt,Axis,Dir,OCCGeometry
from radia import vim
import radia.vim._coupled as coupled
from material_adapter import Adapter,MU0
ROOT=pathlib.Path(__file__).resolve().parents[1]
MODE=sys.argv[1];H=float(sys.argv[2]);OUT=pathlib.Path(sys.argv[3]);CONFIG=json.loads((ROOT/'inputs/case3d.json').read_text())
PM_H=float(os.getenv('RADIA_PM_MAXH_MM','3'))
NONLINEAR=os.getenv('RADIA_NONLINEAR','energy-newton')
ng.SetNumThreads(8);psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
def default(x):
    if isinstance(x,np.ndarray):return x.tolist()
    if isinstance(x,np.generic):return x.item()
    if isinstance(x,pathlib.Path):return str(x)
    raise TypeError(type(x).__name__)
def save(name,obj): (OUT/name).write_text(json.dumps(obj,indent=2,default=default),encoding='utf-8')
def phase(name,**kw):
    row={'phase':name,'worker_s':time.perf_counter()-START,**kw};save('phase.json',row);print(json.dumps(row,default=default),flush=True)
def getthreads():
    return ng.GetNumThreads()
def shapes():
    half=.03
    def box(bounds):return Box(Pnt(*np.array(bounds[:3])*.001),Pnt(*np.array(bounds[3:])*.001))
    out=[('steel',box([-30,-30,-5,30,30,0]),None,18000e-9),('mag_left',box([-30,-30,0,-20,30,10]),[0,0,1],6000e-9),('mag_right',box([20,-30,0,30,30,10]),[0,0,-1],6000e-9)]
    for i,(x,z,s,t) in enumerate(zip(CONFIG['centers_x_mm'],CONFIG['centers_z_mm'],CONFIG['sizes_mm'],CONFIG['angles_deg'])):
        solid=box([x-s/2,-30,z-s/2,x+s/2,30,z+s/2]).Rotate(Axis(Pnt(x*.001,0,z*.001),Dir(0,-1,0)),t)
        out.append((f'mag_inner_{i}',solid,[math.cos(math.radians(t)),0,math.sin(math.radians(t))],s*s*60e-9))
    return out
def meshes(h):
    rows=[];objects=[]
    for name,shape,direction,volume in shapes():
        phase('meshing',body=name,h_mm=h)
        hh=h if name=='steel' else PM_H
        shape.mat(name);shape.faces.name='surface';shape.maxh=hh*.001
        t=time.perf_counter();mesh=ng.Mesh(OCCGeometry(shape).GenerateMesh(maxh=hh*.001,grading=.3));elapsed=time.perf_counter()-t
        mesh.ngmesh.Save(str(OUT/(name+'.vol')))
        measured=float(ng.Integrate(1,mesh));assert abs(measured/volume-1)<1e-9
        fes=ng.HDiv(mesh,order=1);nt=mesh.ne;nb=mesh.GetNE(ng.BND);nc=nt+3*nb
        row={'name':name,'maxh_mm':hh,'elements':nt,'boundary_triangles':nb,'BDM1_DOF':fes.ndof,'estimated_charge_modes':nc,'dense_charge_GiB':nc*nc*8/2**30,'dense_DOF_GiB':fes.ndof**2*8/2**30,'mesh_generation_s':elapsed,'volume_m3':measured,'expected_volume_m3':volume,'direction':direction}
        rows.append(row);objects.append((name,mesh,direction));save('mesh_counts.json',rows)
    return objects,rows
def metrics(B,w):
    mag=np.linalg.norm(B,axis=1);w=w/w.sum();mean=float(w@mag)
    return {'mean_T':mean,'CV_ppm':float(np.sqrt(w@((mag-mean)**2))/mean*1e6)}
def clean_result(r):
    out={}
    for k,v in r.items():
        if k.startswith('_') or k in ('gfM','M'):continue
        try:json.dumps(v,default=default);out[k]=v
        except (TypeError,ValueError):pass
    return out
CALLS=[];SOLVERS={}
class TimedSolver(vim.HDivSolver):
    def Solve(self,*a,**kw):
        phase('body_solve',body=self.label,call=len(CALLS),reuse=self.operator_build_count>0)
        t=time.perf_counter()
        try:r=super().Solve(*a,**kw)
        except Exception as e:
            save('failed_body.json',{'name':self.label,'wall_s':time.perf_counter()-t,'error':repr(e),'stats':getattr(e,'nonlinear_stats',{})});raise
        row={'body':self.label,'wall_s':time.perf_counter()-t,'result':clean_result(r)};CALLS.append(row);save('body_calls.json',CALLS)
        return r
def timed_factory(body):
    opts=dict(body.solve_options);geo={k:opts.pop(k) for k in tuple(opts) if k in coupled._GEOMETRY_OPTIONS}
    if body.name not in SOLVERS:
        s=TimedSolver(body.mesh,order=body.order,**geo);s.label=body.name;SOLVERS[body.name]=s
    return SOLVERS[body.name],opts
def evaluate(result,label):
    ref=np.load(ROOT/'inputs/FEM_ROI_data.npz');P=np.c_[ref['x_mm'],np.zeros_like(ref['x_mm']),ref['z_mm']]*.001;w=ref['weights']
    phase('ROI_field',label=label,points=len(P));t=time.perf_counter()
    with ng.TaskManager():B=MU0*vim.FieldFromCoupledSolution(result,P,algorithm='direct')
    roi_s=time.perf_counter()-t
    y=np.array([-40,-30,-20,-10,0,10,20,30,40.]);Q=np.c_[np.zeros_like(y),y,np.full_like(y,18.)]*.001
    phase('axis_field',label=label);t=time.perf_counter()
    with ng.TaskManager():axis=MU0*vim.FieldFromCoupledSolution(result,Q,algorithm='direct')
    axis_s=time.perf_counter()-t;ind=np.array([int(np.argmin(abs(ref['y_profile_mm']-yy))) for yy in y]);faxis=ref['axis_B'][ind];fb=ref['B_y0']
    m=metrics(B,w);fm=metrics(fb,w);diff=B-fb
    m.update(center_Bxyz_T=axis[4],center_Bmag_T=float(np.linalg.norm(axis[4])),ROI_points=len(P),ROI_s=roi_s,axis_s=axis_s,reference_FEM=fm,
        mean_relative_difference=float(m['mean_T']/fm['mean_T']-1),CV_difference_ppm=m['CV_ppm']-fm['CV_ppm'],
        vector_RMS_difference_T=float(np.sqrt(w@np.sum(diff*diff,axis=1))),vector_relative_L2=float(np.sqrt(w@np.sum(diff*diff,axis=1))/np.sqrt(w@np.sum(fb*fb,axis=1))),
        normalized_magnitude_RMS_difference_ppm=float(np.sqrt(w@((np.linalg.norm(B,axis=1)/m['mean_T']-np.linalg.norm(fb,axis=1)/fm['mean_T'])**2))*1e6),
        axis_y_mm=y,axis_B_T=axis,axis_FEM_B_T=faxis,axis_vector_difference_T=np.linalg.norm(axis-faxis,axis=1))
    np.savez_compressed(OUT/(label+'_fields.npz'),points_m=P,weights=w,B_T=B,FEM_B_T=fb,axis_points_m=Q,axis_B_T=axis,axis_FEM_B_T=faxis)
    save(label+'_metrics.json',m);return m
def main():
    phase('imports_complete')
    report={'import_and_initialization_s':time.perf_counter()-START,'versions':{k:importlib.metadata.version(k) for k in ['radia','ngsolve','netgen-mesher','numpy','scipy']},'ng_workers_requested':8,'BLAS1_environment':{k:os.getenv(k) for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']},'geometry':'all six PMs and steel extruded y+-30mm, original accepted_030','PM_mu_r':1.05,'Br_T':CONFIG['Br_T'],'iron_maxh_mm':H,'PM_maxh_mm':3.,'FES':'tetrahedral HDiv order1 (BDM1)','ROI':'central y=0 ellipse width10 thickness2 center(0,18)mm, same saved FEM 20x96 physical-area quadrature, no depth ROI or detrending'}
    report['PM_maxh_mm']=PM_H;report['ng_threads_outside_TaskManager']=ng.GetNumThreads()
    from threadpoolctl import threadpool_info
    report['BLAS_runtime']=threadpool_info()
    t=time.perf_counter();adapter=Adapter();report['material_adapter_prepare_s']=time.perf_counter()-t;report['material']=adapter.metadata;save('material_adapter.json',adapter.metadata)
    with ng.TaskManager():
        report['TaskManager_workers']=getthreads();objects,counts=meshes(H)
    report['meshes']=counts;report['sum_DOF']=sum(r['BDM1_DOF'] for r in counts);report['sum_dense_charge_GiB']=sum(r['dense_charge_GiB'] for r in counts)
    save('preflight.json',report)
    if MODE=='preflight':
        report['elapsed_worker_s']=time.perf_counter()-START;save('result.json',report);return
    # Conservative full-dense upper bound plus workspaces, before any interaction assembly.
    if report['sum_dense_charge_GiB']*3+2>16:raise RuntimeError('Conservative 16GiB interaction/workspace preflight guard; solve not started')
    adapter.install();coupled._make_solver=timed_factory
    report['nonlinear_method']=NONLINEAR
    if NONLINEAR=='forward-newton':
        from reference_material_inverse import InverseSteel
        import radia.vim._forward_newton as forward
        inv=InverseSteel();report['forward_material_inverse']=inv.metadata
        def forward_funcs(H,B):
            adapter.calls+=1
            return (lambda h:inv.evaluate(abs(h))/MU0-abs(h)),inv.evaluate,(lambda h:inv.evaluate(h,1)),float('inf'),0.
        forward._bh_table_funcs=forward_funcs
    bodies=[]
    for name,mesh,direction in objects:
        opts={'gram_eps':1e-7,'leaf':64,'eta':2.,'tol':1e-9,'maxit':1500,'nl_tol':1e-7,'nl_maxit':60,'preconditioner':'mass-riesz'}
        if name=='steel':
            if NONLINEAR=='forward-newton':opts.update(nonlinear_solver='forward-newton',newton_inner_tol=1e-9)
            else:opts.update(newton_warmstart='none',newton_continuation=4,newton_inner_tol='fixed')
        if name=='steel':b=vim.CoupledBody(mesh,name,bh_table=adapter.table,order=1,solve_options=opts)
        else:b=vim.CoupledBody(mesh,name,mu_r=1.05,B_r=ng.CF(tuple(CONFIG['Br_T']*np.array(direction))),order=1,solve_options=opts)
        bodies.append(b)
    # PM first reduces unnecessary initial iron zero solve, preserving physical system.
    bodies=bodies[1:]+bodies[:1]
    phase('coupled_first');t=time.perf_counter()
    with ng.TaskManager():result=vim.SolveCoupled(bodies,tol=1e-6,maxit=25)
    report['coupled_first_wall_s']=time.perf_counter()-t
    report['coupling']={k:v for k,v in result.items() if k not in ('bodies','_body_specs')};report['first_call_count']=len(CALLS)
    for name,r in zip(result['body_names'],result['bodies']):
        r['gfM'].Save(str(OUT/(name+'_magnetization.sol')))
        np.save(OUT/(name+'_coefficients.npy'),r['_m_coefficients'])
    report['first_metrics']=evaluate(result,'first')
    steel=result['bodies'][-1]
    from ngsolve.comp import IntegrationRuleSpace
    sp=IntegrationRuleSpace(steel['gfM'].space.mesh,order=6);gs=ng.GridFunction(sp)
    with ng.TaskManager():gs.Interpolate(ng.Norm(steel['gfM']))
    maxm=float(gs.vec.FV().NumPy().max());report['material_final_max_M_A_m']=maxm;report['material_final_inside_adapter_domain']=maxm<adapter.cap
    if NONLINEAR=='energy-newton' and maxm>=adapter.cap:raise RuntimeError('Final steel material outside validated adapter domain')
    save('result.json',report)
    if MODE=='reuse':
        # One modest source-strength perturbation, all meshes fixed. Not a moving-body optimization benchmark.
        target=next(b for b in bodies if b.name=='mag_inner_0');target.B_r=1.001*target.B_r
        phase('coupled_reuse');t=time.perf_counter()
        with ng.TaskManager():repeated=vim.SolveCoupled(bodies,tol=1e-6,maxit=25)
        report['coupled_reuse_wall_s']=time.perf_counter()-t;report['reuse_metrics']=evaluate(repeated,'reuse')
        report['reuse_coupling']={k:v for k,v in repeated.items() if k not in ('bodies','_body_specs')}
        report['reuse_scope']='One new cold block iteration with same seven HDivSolver geometry caches; mag_inner_0 Br multiplied 1.001; no shape motion or warm state. Baseline physical result is first.'
    report['adapter_calls']=adapter.calls;report['adapter_trial_max_M_A_m']=adapter.max_observed_M;report['adapter_trial_over_cap_samples']=adapter.over_cap_count
    mi=psutil.Process().memory_info();report['OS_memory_final']={k:v for k,v in mi._asdict().items()};report['elapsed_worker_s']=time.perf_counter()-START
    save('result.json',report);phase('complete')
try:main()
except Exception as e:
    save('error.json',{'error':repr(e),'traceback':traceback.format_exc(),'worker_s':time.perf_counter()-START});raise
