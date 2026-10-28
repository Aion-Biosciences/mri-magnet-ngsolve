"""Fixed-shape18magnet nonlinear state kernel; nine symmetric source pairs."""
import os
from progress_events import notice as progress_notice
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import json,time,hashlib,datetime,traceback
from pathlib import Path
from collections import OrderedDict
from roundoff_gate import accepted as accept_roundoff,CEILING,LIMITS
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
from material_law import SteelLaw,MU0
from case_spec import read_case,layout
from solve_initial import B,magnetic_source
from roi_evaluation import quadrature
from native_backend import PointLocationCache
from objective import value_and_derivative
from symmetry import pairs, magnetization_record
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
    if theta.shape!=(18,) or not np.all(np.isfinite(theta)):raise ValueError('Eighteen finite components required')
    return theta
def angular_distance(a,b):
    difference=np.asarray(a)-b
    return float(np.linalg.norm(difference))

class Engine42:
    def __init__(self,mesh_file=None,initial_solution=None):
        started=time.perf_counter();self.config=read_case()
        self.opt=json.loads((ROOT/'config/optimization.json').read_text())
        if mesh_file is not None:self.opt['mesh_file']=str(mesh_file)
        if initial_solution is not None:self.opt['initial_solution']=str(initial_solution) if initial_solution else None
        assert self.config['angles']['mode']=='magnetization_only'
        assert self.opt['stage2_authorized'] is False
        assert self.opt['mean_constraint_is_per_case'] is True
        assert self.opt['mean_field_lower_bound_T'] is None or self.opt['mean_field_lower_bound_T']>0
        self.source=Path(self.opt['mesh_file']).parent
        nm=NGMesh(dim=2);nm.Load(str(self.source/'mesh.vol'));self.mesh=ng.Mesh(nm)
        self.fes=ng.H1(self.mesh,order=3,dirichlet='outer');u,v=self.fes.TnT()
        self.g=ng.GridFunction(self.fes)
        if self.opt.get('initial_solution'):self.g.Load(self.opt['initial_solution'])
        else:self.g.vec[:]=0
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
        sx={'mag_left':hc*self.config['magnet']['main_left_direction_xz'][0],'mag_right':hc*self.config['magnet']['main_right_direction_xz'][0]};sz={'mag_left':hc*self.config['magnet']['main_left_direction_xz'][1],'mag_right':hc*self.config['magnet']['main_right_direction_xz'][1]}
        for j,pair in enumerate(pairs()):
            left,right=pair['left_index_0based'],pair['right_index_0based']
            sx[f'mag_inner_{left}']=hc*self.parameters[j];sx[f'mag_inner_{right}']=hc*self.parameters[j]
            sz[f'mag_inner_{left}']=-hc*self.parameters[9+j];sz[f'mag_inner_{right}']=hc*self.parameters[9+j]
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
        self.phase='validation';self.sequence=0;self.setup_s=time.perf_counter()-started
        self.objective_kwargs=dict(coordinates_mm=np.stack((self.x,self.z),axis=-1),center_mm=self.config['ROI']['center_mm'],slope_weight=self.opt['slope_weight'])
        emit('engine_ready',ndof=self.fes.ndof,outer_half_width_mm=float(np.max(np.abs(np.asarray([v.point for v in self.mesh.vertices]))))*1000,quadrature_points=self.w.size,
             setup_s=time.perf_counter()-started,threads=ng.GetNumThreads(),
             gradient_method='18 reduced pair tangent solves with one consistent Jacobian factorization; each RHS includes both mirror magnets',
             nonlinear_relative_residual_tolerance=self.opt['nonlinear_relative_residual'])
    def set_angles(self,theta):
        theta=canonical(theta)
        if np.max(np.hypot(theta[:9],theta[9:]))>4.25:raise ValueError('Candidate beyond temporary numerical trust guard')
        for p,value in zip(self.parameters,theta):p.Set(float(value))
        return theta
    def state_solve(self,theta,cold=False):
        self.state_solve_calls+=1;theta=self.set_angles(theta);started=time.perf_counter();timers=dict(residual_assembly_norm_s=0.,Jacobian_assembly_s=0.,factorization_s=0.,linear_solve_s=0.,line_search_s=0.)
        if cold:self.g.vec[:]=0;origin='cold'
        elif self.states:
            nearest=min(self.states.values(),key=lambda q:angular_distance(theta,q['theta']))
            self.g.vec.FV().NumPy()[:]=nearest['vector'];origin=nearest['record']['evaluation']
        else:self.g.vec.FV().NumPy()[:]=self.initial_vector;origin='initial_vector_on_new_mesh'
        tick=time.perf_counter();self.form.Apply(self.zero,self.res);scale=float(np.linalg.norm(self.res.FV().NumPy()[self.free]))
        if scale<=0 or not np.isfinite(scale):raise FloatingPointError('Invalid reference residual scale')
        timers['residual_assembly_norm_s']+=time.perf_counter()-tick
        history=[]
        for iteration in range(self.config['numerics']['max_iterations']):
            tick=time.perf_counter();self.form.Apply(self.g.vec,self.res)
            norm=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));relative=norm/scale
            timers['residual_assembly_norm_s']+=time.perf_counter()-tick
            history.append(dict(iteration=iteration,relative_residual=relative,absolute_scaled_residual=norm))
            progress_notice('solver_iteration',phase=self.phase,evaluation=self.objective_evaluations,Newton_iteration=iteration,relative_residual=relative)
            update_status(stage='line_search' if self.phase=='optimizer' else self.phase,
                substage='nonlinear_solve',candidate_pair_right_theta_deg=np.rad2deg(np.arctan2(theta[9:],theta[:9])).tolist(),candidate_pair_strengths=np.hypot(theta[:9],theta[9:]).tolist(),
                Newton_iteration=iteration,relative_residual=relative,
                objective_evaluations=self.objective_evaluations,gradient_evaluations=self.gradient_evaluations)
            if relative<self.opt['nonlinear_relative_residual']:break
            progress_notice('solver_stage',phase=self.phase,evaluation=self.objective_evaluations,Newton_iteration=iteration,substage='Jacobian_assembly')
            tick=time.perf_counter();self.form.AssembleLinearization(self.g.vec);timers['Jacobian_assembly_s']+=time.perf_counter()-tick
            progress_notice('solver_stage',phase=self.phase,evaluation=self.objective_evaluations,Newton_iteration=iteration,substage='factorization')
            tick=time.perf_counter();inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');timers['factorization_s']+=time.perf_counter()-tick
            progress_notice('solver_stage',phase=self.phase,evaluation=self.objective_evaluations,Newton_iteration=iteration,substage='linear_solve')
            tick=time.perf_counter();self.delta.data=inverse*self.res;timers['linear_solve_s']+=time.perf_counter()-tick
            progress_notice('solver_stage',phase=self.phase,evaluation=self.objective_evaluations,Newton_iteration=iteration,substage='line_search')
            tick=time.perf_counter();old=self.g.vec.FV().NumPy().copy();alpha=1.
            # Preserve strict2e-14 target. Only verified roundoff-limited states
            # may terminate above it; no physical/optimizer constraints change.
            if relative<=CEILING:
                current=self.locations.evaluate_prepared(self.b,self.prepared,self.mesh,self.revision)
                J0,m0=value_and_derivative(current,self.w,**self.objective_kwargs)
                correction_relative=float(np.linalg.norm(self.delta.FV().NumPy()[self.free])/max(np.linalg.norm(old[self.free]),1e-300))
                repeats=[]
                for unused in range(2):
                    self.form.Apply(self.g.vec,self.trial)
                    repeats.append(float(np.linalg.norm(self.trial.FV().NumPy()[self.free]))/scale)
                self.g.vec.FV().NumPy()[:]=old-self.delta.FV().NumPy()
                self.form.Apply(self.g.vec,self.trial)
                corrected_relative=float(np.linalg.norm(self.trial.FV().NumPy()[self.free]))/scale
                corrected=self.locations.evaluate_prepared(self.b,self.prepared,self.mesh,self.revision)
                J1,m1=value_and_derivative(corrected,self.w,**self.objective_kwargs)
                field_change_relative=float(np.max(np.linalg.norm(corrected-current,axis=-1))/max(m0['mean_B_T'],1e-300))
                cv_change_ppm=abs(m1['RMS_ppm']-m0['RMS_ppm'])
                objective_change_relative=abs(J1-J0)/max(abs(J0),1e-300)
                roundoff=dict(strict_target=self.opt['nonlinear_relative_residual'],residual_cap=CEILING,
                    before_relative_residual=relative,corrected_relative_residual=corrected_relative,
                    recomputed_relative_residuals=repeats,correction_relative=correction_relative,
                    ROI_vector_change_relative=field_change_relative,CV_change_ppm=cv_change_ppm,
                    objective_change_relative=objective_change_relative,
                    limits=LIMITS)
                passed=accept_roundoff(roundoff)
                roundoff['stagnation_confirmed']=bool(corrected_relative>=.9*relative and max(repeats)-min(repeats)<=.01*max(relative,1e-300))
                if passed:
                    timers['line_search_s']+=time.perf_counter()-tick
                    if corrected_relative<relative:relative=corrected_relative
                    else:self.g.vec.FV().NumPy()[:]=old
                    roundoff['passed']=True
                    emit('roundoff_termination',**roundoff)
                    return dict(wall_s=time.perf_counter()-started,start_from=origin,history=history,phase_timers=timers,final_relative_residual=relative,
                        Newton_updates=len(history)-1,strict_residual_target_met=relative<self.opt['nonlinear_relative_residual'],
                        roundoff_limited_accepted=relative>=self.opt['nonlinear_relative_residual'],roundoff_evidence=roundoff,
                        termination=('roundoff-limited acceptance, original2e-14 not met' if relative>=self.opt['nonlinear_relative_residual'] else 'strict residual target met after correction'))
                self.g.vec.FV().NumPy()[:]=old

            for backtrack in range(16):
                self.g.vec.FV().NumPy()[:]=old-alpha*self.delta.FV().NumPy()
                self.form.Apply(self.g.vec,self.trial)
                trialnorm=float(np.linalg.norm(self.trial.FV().NumPy()[self.free]))
                if trialnorm<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('Nonlinear backtracking failed')
            timers['line_search_s']+=time.perf_counter()-tick
            history[-1]['step']=alpha;self.newton_updates+=1
        else:raise RuntimeError('Nonlinear solve failed to converge')
        return dict(wall_s=time.perf_counter()-started,start_from=origin,history=history,phase_timers=timers,
                    final_relative_residual=relative,Newton_updates=len(history)-1)
