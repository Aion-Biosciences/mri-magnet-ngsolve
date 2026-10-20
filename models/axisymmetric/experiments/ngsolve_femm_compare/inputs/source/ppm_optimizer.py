"""Candidate-center ppm objective, exact-shape guards and safe managed stops."""
from pathlib import Path
from time import perf_counter
import math,json,shutil
import numpy as np
from femm_pole_opt.one_sided import shape_safety,build_one_sided_plan,evaluate_one_sided,NONCONTACT_TOL_MM,rendered_face
from femm_pole_opt.one_sided_objective import affine_objective
from femm_pole_opt.slsqp_tracked import tracked_slsqp,SOURCE_SHA

class ManagedStop(Exception):
    def __init__(self,reason,details=None):self.reason=reason;self.details=details or {};super().__init__(reason)

def relative_ppm_objective(z,w,br,bz,H,center,direction_scale,target_ppm=100):
    # No physical field floor and no epsilon substitution in the denominator.
    if not math.isfinite(center) or center<=0:raise ValueError('Undefined candidate-center relative metric')
    # Fit normalized fields first: no Bcenter**2 underflow or false zero-field win.
    nr=np.asarray(br,dtype=float)/center;nz=np.asarray(bz,dtype=float)/center
    if not np.isfinite(nr).all() or not np.isfinite(nz).all():raise ValueError('Unresolved relative fields')
    q=affine_objective(z,w,nr,nz,H,1.,0)
    relative_rms=q['residual_rms_T'];relative_max=q['residual_max_abs_T'];normalized_g=q['g_T_per_mm']
    for name in ['b_T','g_T_per_mm','g_T_per_m','residual_rms_T','residual_max_abs_T']:q[name]*=center
    q['direction_satisfied']=q['g_T_per_mm']<=1e-13
    ppm=relative_rms*1e6;objective=(ppm/target_ppm)**2
    if not math.isfinite(objective):raise ValueError('Nonfinite candidate-center relative metric')
    q.update(objective=objective,RMS_ppm=ppm,max_abs_ppm=relative_max*1e6,normalization_T=center,normalization='candidate_center_dynamic',target_ppm=target_ppm,direction_constraint_value=-normalized_g*(center/direction_scale)*math.sqrt(q['Var_z_mm2']),field_scale_T=center,field_lower_bound_T=None)
    return q

class PpmModel:
    def __init__(self,problem,execution,roi,run_dir,max_femm=2000,time_limit_s=14400,verification_reserve_s=1800,evaluator=evaluate_one_sided):
        self.problem=problem;self.execution=execution;self.roi=roi;self.run=Path(run_dir);self.run.mkdir(parents=True,exist_ok=False)
        self.max_femm=max_femm;self.time_limit_s=time_limit_s;self.reserve_s=verification_reserve_s;self.evaluator=evaluator;self.start=perf_counter();self.solve_count=0;self.completed_solves=0;self.trial_count=0;self.cache={};self.best=None;self.initial=None;self.direction_scale=None;self.phase='initial';self.step=.01;self.target_ppm=100.;self.screen_ppm=100.;self.accepted_count=0;self.accepted=[];self.noise_ppm=0.;self.gradient_cache={};self.last_accepted_x=None;self.last_state=None
    def write(self,name,value):
        (self.run/name).write_text(json.dumps(value,indent=2))
    def append(self,name,value):
        with (self.run/name).open('a') as f:f.write(json.dumps(value)+'\n')
    def elapsed(self):return perf_counter()-self.start
    def safety(self,x):return shape_safety(self.problem,x,self.roi,0.)
    def clipped(self,x):return np.clip(np.asarray(x,dtype=float),-5.,5.)
    def cached_only(self,x):
        key=self.clipped(x).tobytes()
        if key not in self.cache:raise ManagedStop('uncached_solver_point',{'x':np.asarray(x).tolist()})
        return self.cache[key]
    def check_before_solve(self):
        if self.best and self.best['data']['RMS_ppm']<=self.screen_ppm:raise ManagedStop('target_candidate',{'screen_ppm':self.screen_ppm})
        if self.solve_count>=self.max_femm-1:raise ManagedStop('FEMM_budget')
        if self.elapsed()>=self.time_limit_s-self.reserve_s:raise ManagedStop('wall_budget')
    def feasible(self,d):return d['valid'] and d.get('direction_satisfied',False)
    def evaluate(self,x,force_repeat=False):
        x=np.asarray(x,dtype=float);key=x.tobytes()
        if key in self.cache and not force_repeat:return self.cache[key]
        self.trial_count+=1;s=self.safety(x)
        if np.any(abs(x)>5) or not s['valid']:
            violation=max(0.,NONCONTACT_TOL_MM-s['clearance_mm'])+max(0.,-s['minimum_pole_thickness_mm'])+float(np.sum(np.maximum(abs(x)-5,0)))
            d={'valid':False,'status':'invalid_geometry_no_solve','objective':1e12+1e6*violation**2,'direction_constraint_value':-max(violation,1e-8),'safety':s,'g_T_per_m':None,'center_Bmag_T':None}
        else:
            self.check_before_solve();build_one_sided_plan(self.problem,tuple(x),self.roi,0.)
            self.solve_count+=1;work=self.run/'workers'/f'eval_{self.solve_count:06d}'
            self.write('current_evaluation.json',{'phase':self.phase,'solve_attempt':self.solve_count,'x':x.tolist(),'elapsed_s':self.elapsed()})
            r=self.evaluator(self.problem,self.execution,tuple(x),self.roi,work,minimum_pole_thickness_mm=0.)
            self.completed_solves+=r['solve_count'];center=r['center_Bmag_T']
            if self.direction_scale is None:
                if not np.isfinite(center) or center<=0:raise ManagedStop('invalid_initial_center')
                self.direction_scale=float(center)
            try:
                q=relative_ppm_objective(r['z_mm'],r['weight_mm3'],r['Br_T'],r['Bz_T'],self.roi.center_z_mm,center,self.direction_scale,self.target_ppm)
                d={**q,'valid':True,'status':'evaluated','safety':s,'center_Bmag_T':center,'num_elements':r['num_elements'],'result_files':{'fem':r['fem'],'ans':r['ans']}}
            except ValueError:
                d={'valid':False,'status':'invalid_relative_metric','objective':1e12,'direction_constraint_value':-1e3,'safety':s,'center_Bmag_T':center,'g_T_per_m':None,'result_files':{'fem':r['fem'],'ans':r['ans']}}
            if self.feasible(d) and (self.best is None or d['RMS_ppm']<self.best['data']['RMS_ppm']):
                self.best={'x':x.tolist(),'data':d,'phase':self.phase}
                for ext in ['fem','ans']:
                    src=Path(d['result_files'][ext])
                    if src.exists():shutil.copy2(src,self.run/f'best_model.{ext}')
                self.write('best_so_far.json',self.best)
        rec={'elapsed_s':self.elapsed(),'trial_count':self.trial_count,'solve_count':self.solve_count,'phase':self.phase,'force_repeat':force_repeat,'x':x.tolist(),**d};self.append('live_progress.jsonl',rec)
        if not force_repeat:self.cache[key]=d
        if self.initial is None and d['valid']:self.initial={'x':x.tolist(),'data':d};self.write('initial.json',self.initial);print(json.dumps({'initial':rec}),flush=True)
        return d
    def derivatives(self,x,h=None):
        x=np.asarray(x,dtype=float);h=self.step if h is None else h;key=(x.tobytes(),float(h))
        if key in self.gradient_cache:return self.gradient_cache[key]
        base=self.evaluate(x)
        if not base['valid']:
            def barrier(v):
                s=self.safety(v);a=max(0.,NONCONTACT_TOL_MM-s['clearance_mm'])+max(0.,-s['minimum_pole_thickness_mm']);return np.array([1e12+1e6*a*a,-max(a,1e-8)])
            out=np.zeros((2,len(x)))
            for i in range(len(x)):
                plus=x.copy();minus=x.copy();plus[i]=min(5.,x[i]+h);minus[i]=max(-5.,x[i]-h);out[:,i]=(barrier(plus)-barrier(minus))/(plus[i]-minus[i])
            return out
        vector=lambda d:np.array([d['objective'],d['direction_constraint_value']]);out=np.zeros((2,len(x)));details=[];old_phase=self.phase;self.phase='finite_difference'
        try:
            for i in range(len(x)):
                step=h
                for _ in range(13):
                    plus=x.copy();minus=x.copy();plus[i]+=step;minus[i]-=step
                    vp=plus[i]<=5 and self.safety(plus)['valid'];vm=minus[i]>=-5 and self.safety(minus)['valid']
                    dp=self.evaluate(plus) if vp else None;dm=self.evaluate(minus) if vm else None
                    vp=vp and dp['valid'];vm=vm and dm['valid']
                    if vp and vm:out[:,i]=(vector(dp)-vector(dm))/(2*step);scheme='central';break
                    if vp:out[:,i]=(vector(dp)-vector(base))/step;scheme='forward';break
                    if vm:out[:,i]=(vector(base)-vector(dm))/step;scheme='backward';break
                    step/=2
                else:raise ManagedStop('invalid_finite_difference')
                details.append({'coefficient_index':i,'h_mm':step,'scheme':scheme,'objective_derivative_per_mm':out[0,i],'ppm_plus':dp.get('RMS_ppm') if dp else None,'ppm_minus':dm.get('RMS_ppm') if dm else None})
        finally:self.phase=old_phase
        self.gradient_cache[key]=out;self.append('gradient_history.jsonl',{'x':x.tolist(),'h_mm':h,'elapsed_s':self.elapsed(),'J_gradient':out[0].tolist(),'gradient_norm_J_per_mm':float(np.linalg.norm(out[0])),'coefficient_details':details});return out
    def geometry_constraints(self,x):
        s=self.safety(x);return np.array([s['clearance_mm']-NONCONTACT_TOL_MM,s['minimum_pole_thickness_mm']])
    def local_sensitivity(self,x,indices=(0,2,5)):
        old=self.phase;self.phase='sensitivity_check';x=np.asarray(x,dtype=float);base=self.evaluate(x);table={}
        try:
            for h in [.005,.01,.02]:
                slopes=[]
                for i in indices:
                    plus=x.copy();minus=x.copy();plus[i]+=h;minus[i]-=h
                    if max(abs(plus))>5 or max(abs(minus))>5 or not self.safety(plus)['valid'] or not self.safety(minus)['valid']:slopes.append(None);continue
                    dp=self.evaluate(plus);dm=self.evaluate(minus)
                    slopes.append((dp['RMS_ppm']-dm['RMS_ppm'])/(2*h) if dp['valid'] and dm['valid'] else None)
                table[str(h)]=slopes
            near=[base['RMS_ppm']]
            for delta in [-1e-8,1e-8]:
                y=x.copy();y[0]+=delta
                if max(abs(y))<=5 and self.safety(y)['valid']:
                    q=self.evaluate(y)
                    if q['valid']:near.append(q['RMS_ppm'])
            noise=.5*(max(near)-min(near));self.noise_ppm=max(self.noise_ppm,noise)
            a=np.array([v if v is not None else np.nan for v in table['0.01']]);b=np.array([v if v is not None else np.nan for v in table['0.02']]);mask=np.isfinite(a)&np.isfinite(b)
            cosine=float(np.dot(a[mask],b[mask])/(np.linalg.norm(a[mask])*np.linalg.norm(b[mask]))) if np.linalg.norm(a[mask])*np.linalg.norm(b[mask])>0 else None
            report={'x':x.tolist(),'indices':list(indices),'ppm_derivatives_per_mm':table,'near_identical_ppm_values':near,'estimated_noise_halfspan_ppm':noise,'cosine_h01_h02':cosine,'h01_h02_sign_agreement':int(np.sum(np.sign(a[mask])==np.sign(b[mask]))),'valid_comparisons':int(np.sum(mask))};self.append('sensitivity_history.jsonl',report);return report
        finally:self.phase=old
    def accepted_hook(self,x,fun,state,event):
        self.last_state=state;d=self.cached_only(x);x=self.clipped(x);changed=self.last_accepted_x is None or not np.array_equal(x,self.last_accepted_x)
        if event=='accepted' or changed:
            previous=self.last_accepted_x
            coeff_step=float(np.linalg.norm(x-previous)) if previous is not None else None
            face_step=float(np.max(abs(rendered_face(self.problem,x,0.)-rendered_face(self.problem,previous,0.)))) if previous is not None else None
            self.accepted_count+=1;self.last_accepted_x=x.copy()
            record={'accepted_index':self.accepted_count,'stage_iteration':state['iter'],'event':event,'elapsed_s':self.elapsed(),'solve_count':self.solve_count,'coefficient_step_L2_mm':coeff_step,'physical_face_step_max_mm':face_step,'x':x.tolist(),'data':d,'best_ppm':self.best['data']['RMS_ppm'] if self.best else None};self.accepted.append(record);self.append('true_accepted_history.jsonl',record);print(json.dumps(record),flush=True)
        else:self.append('solver_final_points.jsonl',{'event':event,'x':x.tolist(),'data':d,'state':state})
        if self.best and self.best['data']['RMS_ppm']<=self.screen_ppm:raise ManagedStop('target_candidate')
        if self.elapsed()>=self.time_limit_s-self.reserve_s:raise ManagedStop('wall_budget')
        if event=='accepted' and len(self.accepted)>=6:
            tail=self.accepted[-6:];improvement=tail[0]['best_ppm']-tail[-1]['best_ppm'];threshold=max(1.,.002*tail[-1]['best_ppm'])
            if improvement<threshold:
                before=self.best['data']['RMS_ppm'];sensitivity=self.local_sensitivity(x)
                if before-self.best['data']['RMS_ppm']>=threshold:return
                reason='numerical_resolution_limit' if sensitivity['estimated_noise_halfspan_ppm']>=threshold/3 or sensitivity['cosine_h01_h02'] is None or sensitivity['cosine_h01_h02']<.8 else 'stagnation'
                raise ManagedStop(reason,{'window_true_accepted_iterations':5,'best_improvement_ppm':improvement,'threshold_ppm':threshold,'sensitivity':sensitivity})
    def state_hook(self,x,fun,g,d,multipliers,state):
        # g is current only at mode -1; otherwise it belongs to the preceding base.
        self.append('solver_state_history.jsonl',{'elapsed_s':self.elapsed(),'x':x.tolist(),'fun':fun,'gradient':g.tolist(),'gradient_at_current_x':state['mode']==-1,'constraints':d.tolist(),'QP_multipliers':multipliers.tolist(),'state':state})
    def run_stage(self,x0,ftol=1e-6,maxiter=100):
        self.accepted=[];self.last_accepted_x=np.asarray(x0).copy();self.phase='SLSQP';start_count=self.solve_count;start_time=self.elapsed()
        def cb(x):
            self.append('callback_trial_history.jsonl',{'x':np.asarray(x).tolist(),'elapsed_s':self.elapsed(),'kind':'callback_not_accepted_point','data':self.cached_only(x)})
        try:
            result=tracked_slsqp(lambda x:self.evaluate(x)['objective'],x0,jac=lambda x:self.derivatives(x)[0],bounds=[(-5.,5.)]*len(x0),constraints=[{'type':'ineq','fun':self.geometry_constraints},{'type':'ineq','fun':lambda x:self.evaluate(x)['direction_constraint_value'],'jac':lambda x:self.derivatives(x)[1]}],accepted_hook=self.accepted_hook,state_hook=self.state_hook,callback=cb,maxiter=maxiter,ftol=ftol,disp=True)
            reason='numerical_convergence_target_unmet' if result.success else 'solver_limit_or_error'
            report={'reason':reason,'scipy_success':bool(result.success),'scipy_status':int(result.status),'message':result.message,'x':result.x.tolist(),'fun':float(result.fun),'jac':result.jac.tolist(),'multipliers':result.multipliers.tolist(),'nit':int(result.nit),'nfev':int(result.nfev),'njev':int(result.njev),'endpoint_cached':self.cached_only(result.x),'algorithm_source_sha256':SOURCE_SHA}
        except ManagedStop as stop:
            report={'reason':stop.reason,'details':stop.details,'scipy_success':False,'nit':self.last_state['iter'] if self.last_state else len(self.accepted),'managed_stop':True,'algorithm_source_sha256':SOURCE_SHA}
        report.update(step_mm=self.step,ftol=ftol,stage_solves=self.solve_count-start_count,stage_elapsed_s=self.elapsed()-start_time,best=self.best)
        self.append('stages.jsonl',report);return report
