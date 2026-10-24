"""Fixed-shape nonlinear solves and eight verified implicit tangent sensitivities."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import json,time,hashlib,datetime,traceback
from pathlib import Path
from collections import OrderedDict
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
from material_law import SteelLaw,MU0
from case_spec import read_case,layout
from solve_initial import B,magnetic_source
from roi_evaluation import quadrature
from native_backend import PointLocationCache
from objective import value_and_derivative
from live_csv import append_record
ROOT=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def update_status(**data):
    path=ROOT/'results/status.json'
    temporary=ROOT/'results/status_pending.json'
    # A Windows reader may briefly deny atomic replacement. Telemetry must
    # never turn a converged numerical state into a failed solve or cold retry.
    for delay in (0.,.02,.1,.3):
        if delay:time.sleep(delay)
        try:
            previous=json.loads(path.read_text()) if path.exists() else {}
            previous.update(data);previous['updated_utc']=utc()
            created=json.loads((ROOT/'config/optimization.json').read_text())['created_utc']
            previous['elapsed_run_s']=(datetime.datetime.fromisoformat(previous['updated_utc'])-datetime.datetime.fromisoformat(created)).total_seconds()
            temporary.write_text(json.dumps(previous,indent=2,default=lambda x:x.item()),encoding='utf-8')
            os.replace(temporary,path)
            return True
        except PermissionError as exc:last_error=str(exc)
    warning=json.dumps(dict(utc=utc(),event='status_write_deferred',error=last_error,stage=data.get('stage')))
    print(warning,flush=True)
    try:
        with (ROOT/'logs/status_warnings.jsonl').open('a',encoding='utf-8') as f:f.write(warning+'\n')
    except OSError:pass
    return False
def emit(event,**data):
    row={'utc':utc(),'event':event}
    row.update(data)
    line=json.dumps(row,allow_nan=False);print(line,flush=True)
    with (ROOT/'logs/events.jsonl').open('a',encoding='utf-8') as f:f.write(line+'\n')
def canonical(theta):
    theta=np.asarray(theta,dtype=float).copy()
    if theta.shape!=(8,) or not np.all(np.isfinite(theta)):raise ValueError('Eight finite parameters required')
    theta[:4]=(theta[:4]+np.pi)%(2*np.pi)-np.pi
    return theta
def angular_distance(a,b):
    difference=np.asarray(a)-b
    difference[:4]=(difference[:4]+np.pi)%(2*np.pi)-np.pi
    return float(np.linalg.norm(difference))

class Engine8:
    def __init__(self,mesh_file=None,initial_solution=None):
        started=time.perf_counter();self.config=read_case()
        self.opt=json.loads((ROOT/'config/optimization.json').read_text())
        if mesh_file is not None:self.opt['mesh_file']=str(mesh_file)
        if initial_solution is not None:self.opt['initial_solution']=str(initial_solution)
        assert self.config['angles']['mode']=='magnetization_only'
        assert self.opt['stage2_authorized'] is False and self.opt['mean_field_lower_bound_T'] is None
        self.source=Path(self.opt['mesh_file']).parent
        nm=NGMesh(dim=2);nm.Load(str(self.source/'mesh.vol'));self.mesh=ng.Mesh(nm)
        self.fes=ng.H1(self.mesh,order=3,dirichlet='outer');u,v=self.fes.TnT()
        self.g=ng.GridFunction(self.fes);self.g.Load(self.opt['initial_solution'])
        self.initial_vector=self.g.vec.FV().NumPy().copy()
        self.revision=hashlib.sha256((self.source/'mesh.vol').read_bytes()).hexdigest()
        self.law=SteelLaw(self.config['steel']['selected'],self.config['steel']['tail'],
                          self.config['steel']['tail_transition_T'])
        bu,bv=B(u),B(v);magnitude=ng.sqrt(bu*bu+1e-24)
        solids=layout(self.config)['solids'];mur=self.config['magnet']['mur']
        nu=self.mesh.MaterialCF({'steel':self.law.cf(magnitude)/magnitude,
            **{q['name']:1/(MU0*mur) for q in solids if q['name'].startswith('mag_')}},default=1/MU0)
        self.parameters=[ng.Parameter(float(a)) for a in self.opt['initial_parameters']]
        hc=self.config['magnet']['Hc_A_m']
        sx={f'mag_inner_{i}':hc*self.parameters[4+i]*ng.cos(self.parameters[i]) for i in range(4)}
        sz={'mag_left':hc,'mag_right':-hc,**{f'mag_inner_{i}':hc*self.parameters[4+i]*ng.sin(self.parameters[i]) for i in range(4)}}
        sx=self.mesh.MaterialCF(sx,default=0);sz=self.mesh.MaterialCF(sz,default=0)
        self.source_x=sx;self.source_z=sz
        self.mur_cf=self.mesh.MaterialCF({q['name']:mur for q in solids if q['name'].startswith('mag_')},default=1.)
        self.form=ng.BilinearForm(self.fes,symmetric=True)
        self.form+=(MU0*(nu*bu*bv-sx*bv[0]-sz*bv[1]))*ng.dx(bonus_intorder=6)
        self.bv=bv;self.free=np.array(self.fes.FreeDofs(),dtype=bool)
        self.res=self.g.vec.CreateVector();self.delta=self.g.vec.CreateVector();self.trial=self.g.vec.CreateVector()
        self.zero=self.g.vec.CreateVector();self.zero[:]=0
        self.locations=PointLocationCache(max_bytes=128*1024**2)
        self.x,self.z,self.w=quadrature(self.config['ROI'],nradius=100,nangle=400)
        self.prepared=self.locations.prepare(self.mesh,(self.x,self.z),self.revision,.001)
        self.b=B(self.g);self.states=OrderedDict();self.best=None
        self.requests=0;self.objective_evaluations=0;self.gradient_evaluations=0
        self.state_solve_calls=0;self.cache_hits=0;self.newton_updates=0
        self.phase='validation';self.sequence=0
        emit('engine_ready',ndof=self.fes.ndof,outer_half_width_mm=960,quadrature_points=self.w.size,
             setup_s=time.perf_counter()-started,threads=ng.GetNumThreads(),
             gradient_method='eight implicit tangent solves with one consistent Jacobian factorization',
             nonlinear_relative_residual_tolerance=self.opt['nonlinear_relative_residual'])
    def set_angles(self,theta):
        theta=canonical(theta)
        if np.any(theta[4:]<0.-1e-13) or np.any(theta[4:]>self.opt['strength_bounds'][1]+1e-13):raise ValueError('Inner strength bound violated')
        for p,value in zip(self.parameters,theta):p.Set(float(value))
        return theta
    def state_solve(self,theta,cold=False):
        self.state_solve_calls+=1;theta=self.set_angles(theta);started=time.perf_counter()
        if cold:self.g.vec[:]=0;origin='cold'
        elif self.states:
            nearest=min(self.states.values(),key=lambda q:angular_distance(theta,q['theta']))
            self.g.vec.FV().NumPy()[:]=nearest['vector'];origin=nearest['record']['evaluation']
        else:self.g.vec.FV().NumPy()[:]=self.initial_vector;origin='initial_vector_on_new_mesh'
        self.form.Apply(self.zero,self.res);scale=float(np.linalg.norm(self.res.FV().NumPy()[self.free]))
        if scale<=0 or not np.isfinite(scale):raise FloatingPointError('Invalid reference residual scale')
        history=[]
        for iteration in range(self.config['numerics']['max_iterations']):
            self.form.Apply(self.g.vec,self.res)
            norm=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));relative=norm/scale
            history.append(dict(iteration=iteration,relative_residual=relative,absolute_scaled_residual=norm))
            update_status(stage='line_search' if self.phase=='optimizer' else self.phase,
                substage='nonlinear_solve',candidate_theta_deg=np.rad2deg(theta[:4]).tolist(),candidate_strengths=theta[4:].tolist(),
                Newton_iteration=iteration,relative_residual=relative,
                objective_evaluations=self.objective_evaluations,gradient_evaluations=self.gradient_evaluations)
            if relative<self.opt['nonlinear_relative_residual']:break
            self.form.AssembleLinearization(self.g.vec)
            inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky')
            self.delta.data=inverse*self.res
            old=self.g.vec.FV().NumPy().copy();alpha=1.
            for backtrack in range(20):
                self.g.vec.FV().NumPy()[:]=old-alpha*self.delta.FV().NumPy()
                self.form.Apply(self.g.vec,self.trial)
                trialnorm=float(np.linalg.norm(self.trial.FV().NumPy()[self.free]))
                if trialnorm<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('Nonlinear backtracking failed')
            history[-1]['step']=alpha;self.newton_updates+=1
        else:raise RuntimeError('Nonlinear solve failed to converge')
        return dict(wall_s=time.perf_counter()-started,start_from=origin,history=history,
                    final_relative_residual=relative,Newton_updates=len(history)-1)
    def sensitivities(self,theta,base_values):
        started=time.perf_counter();self.gradient_evaluations+=1
        t=time.perf_counter();self.form.AssembleLinearization(self.g.vec);assembly=time.perf_counter()-t
        t=time.perf_counter();inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky')
        factor=time.perf_counter()-t;gradient=[];checks=[];steps=[]
        tangent=ng.GridFunction(self.fes);db=B(tangent);hc=self.config['magnet']['Hc_A_m']
        for i in range(8):
            index=i%4;angle=theta[index];strength=theta[4+index]
            t=time.perf_counter()
            indicator=self.mesh.MaterialCF({f'mag_inner_{index}':1},default=0)
            rhs=ng.LinearForm(self.fes)
            derivative=strength*(-np.sin(angle)*self.bv[0]+np.cos(angle)*self.bv[1]) if i<4 else np.cos(angle)*self.bv[0]+np.sin(angle)*self.bv[1]
            rhs+=(MU0*hc*indicator*derivative)*ng.dx(bonus_intorder=6)
            rhs.Assemble()
            norm=float(np.linalg.norm(rhs.vec.FV().NumPy()[self.free]))
            if norm==0.:
                # At s=0 the angle is physically irrelevant. Its exact tangent
                # and linear defect are zero; do not divide a zero norm by zero.
                tangent.vec[:]=0;error=0.
            else:
                tangent.vec.data=inverse*rhs.vec
                defect=rhs.vec.CreateVector();defect.data=self.form.mat*tangent.vec-rhs.vec
                error=float(np.linalg.norm(defect.FV().NumPy()[self.free]))/norm
                assert error<1e-8,('linear tangent defect',i,error)
            perturbation=self.locations.evaluate_prepared(db,self.prepared,self.mesh,self.revision)
            _,_,derivative=value_and_derivative(base_values,self.w,perturbation)
            gradient.append(derivative);checks.append(error);steps.append(time.perf_counter()-t)
        return np.array(gradient),dict(wall_s=time.perf_counter()-started,Jacobian_assembly_s=assembly,
            factorization_s=factor,eight_tangent_solves_and_ROI_s=steps,max_relative_linear_defect=max(checks))
    def evaluate(self,theta,gradient=True,cold=False):
        self.requests+=1;theta=canonical(theta);key=theta.tobytes();started=time.perf_counter()
        if not cold and key in self.states and (not gradient or self.states[key]['gradient'] is not None):
            self.cache_hits+=1;q=self.states[key];self.states.move_to_end(key)
            self.g.vec.FV().NumPy()[:]=q['vector'];self.set_angles(theta)
            emit('evaluation_cache_hit',phase=self.phase,reference_evaluation=q['record']['evaluation'])
            return q['J'],q['gradient'],q['record']
        self.objective_evaluations+=1;self.sequence+=1
        try:state=self.state_solve(theta,cold=cold)
        except Exception as exc:
            emit('state_solve_failure',phase=self.phase,theta_deg=np.rad2deg(theta[:4]).tolist(),
                 error=str(exc),cold=cold,strengths=theta[4:].tolist())
            if cold:raise
            try:state=self.state_solve(theta,cold=True)
            except Exception as cold_exc:
                emit('candidate_rejected_unconverged',parameters=theta.tolist(),error=str(cold_exc))
                update_status(stage='blocked_nonconvergent_candidate',candidate_rejected=True,blocking_error=str(cold_exc))
                raise
        values=self.locations.evaluate_prepared(self.b,self.prepared,self.mesh,self.revision)
        J,metric=value_and_derivative(values,self.w);sens=None;grad=None
        if gradient:grad,sens=self.sensitivities(theta,values)
        center=np.asarray(self.b(self.mesh(0,.018)),dtype=float)
        record=dict(evaluation=self.sequence,utc=utc(),phase=self.phase,parameters=theta.tolist(),theta_rad=theta[:4].tolist(),strengths=theta[4:].tolist(),
            theta_deg=np.rad2deg(theta[:4]).tolist(),shape_angles_deg=[0]*4,**metric,
            center_Bx_Bz_T=center.tolist(),center_Bmag_T=float(np.linalg.norm(center)),
            gradient=grad.tolist() if grad is not None else None,
            state_solve=state,sensitivity=sens,total_s=time.perf_counter()-started,
            outer_half_width_mm=960,geometry_fixed_within_run=True,central_magnet_removed=True,cold_start=cold)
        with (ROOT/'results/evaluations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record)+'\n')
        append_record(ROOT/'results/evaluations.csv',record,['evaluation','phase','utc','theta_deg','strengths','mean_B_T','RMS_ppm','relative_variance','total_s','cold_start'])
        q=dict(theta=theta.copy(),vector=self.g.vec.FV().NumPy().copy(),J=J,gradient=grad,record=record)
        self.states[key]=q;self.states.move_to_end(key)
        while len(self.states)>12:self.states.popitem(last=False)
        if self.best is None or J<self.best['J']:
            self.best=dict(theta=theta.copy(),vector=q['vector'].copy(),J=J,record=record)
            temporary=ROOT/'checkpoints/best_pending.sol';self.g.Save(str(temporary))
            os.replace(temporary,ROOT/'checkpoints/best.sol')
            (ROOT/'checkpoints/best.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
        emit('evaluation_complete',evaluation=self.sequence,phase=self.phase,theta_deg=record['theta_deg'],
             strengths=record['strengths'],mean_mT=metric['mean_B_T']*1000,RMS_ppm=metric['RMS_ppm'],J=J,
             final_residual=state['final_relative_residual'],Newton_updates=state['Newton_updates'],
             state_s=state['wall_s'],sensitivity_s=sens['wall_s'] if sens else None,total_s=record['total_s'])
        update_status(stage='line_search' if self.phase=='optimizer' else self.phase,
            substage='evaluation_complete',last_completed_evaluation=self.sequence,
            theta_deg=record['theta_deg'],strengths=record['strengths'],RMS_ppm=metric['RMS_ppm'],mean_B_T=metric['mean_B_T'],
            objective_evaluations=self.objective_evaluations,gradient_evaluations=self.gradient_evaluations,
            best=dict(theta_deg=self.best['record']['theta_deg'],strengths=self.best['record']['strengths'],RMS_ppm=self.best['record']['RMS_ppm'],
                      mean_B_T=self.best['record']['mean_B_T']))
        return J,grad,record
    def counts(self):
        return dict(requests=self.requests,objective_evaluations=self.objective_evaluations,
            gradient_evaluations=self.gradient_evaluations,nonlinear_state_solve_calls=self.state_solve_calls,
            cache_hits=self.cache_hits,total_Newton_updates=self.newton_updates)
