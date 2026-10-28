"""Fixed-ROI relative variance using existing converged-residual sensitivities.

Fixed geometry and ROI; existing analytic kernels, nine-pair source mapping.
"""
import json,time,os
from progress_events import notice as progress_notice,evaluation as progress_evaluation
from pathlib import Path
import numpy as np
import ngsolve as ng
from engine42 import Engine42,canonical,emit,utc
from fixed_roi_contract import require_resolved_roi,source_disk_values_and_jacobian
from case_spec import read_case
from symmetry import pairs,magnetization_record
from material_law import MU0
from solve_initial import B
from objective import value_and_derivative
ROOT=Path(__file__).resolve().parents[1]

class HomogeneityEngine(Engine42):
    def __init__(self,**kwargs):
        c=read_case();require_resolved_roi(c)
        if not c['execution'].get('initial_solve_released',False):raise RuntimeError('Initial FEM evaluation is not released')
        super().__init__(**kwargs)
        self.source_rhs_cache=None

    def prepare_source_rhs(self):
        if self.source_rhs_cache is not None:return 0.
        started=time.perf_counter();self.source_rhs_cache=[]
        hc=self.config['magnet']['Hc_A_m']
        for i in range(18):
            pair=pairs()[i%9];left,right=pair['left_index_0based'],pair['right_index_0based']
            indicator=self.mesh.MaterialCF({f'mag_inner_{left}':1 if i<9 else -1,f'mag_inner_{right}':1},default=0)
            direction=self.bv[0] if i<9 else self.bv[1]
            rhs=ng.LinearForm(self.fes);rhs+=(MU0*hc*indicator*direction)*ng.dx(bonus_intorder=6);rhs.Assemble()
            vector=rhs.vec.CreateVector();vector.data=rhs.vec
            self.source_rhs_cache.append(vector)
            if (i+1)%7==0:emit('constant_source_rhs_prepared',completed=i+1,total=18,elapsed_s=time.perf_counter()-started)
        return time.perf_counter()-started

    def objective_gradient(self,values):
        started=time.perf_counter();rhs_preparation=self.prepare_source_rhs();t=time.perf_counter()
        self.form.AssembleLinearization(self.g.vec);assembly=time.perf_counter()-t
        t=time.perf_counter();inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');factor=time.perf_counter()-t
        tangent=ng.GridFunction(self.fes);db=B(tangent)
        gradient=[];mean_gradient=[];defects=[];timings=[];solve_times=[];ROI_times=[]
        unit=values/np.linalg.norm(values,axis=-1)[...,None]
        for i in range(18):
            t=time.perf_counter();rhs=self.source_rhs_cache[i]
            norm=float(np.linalg.norm(rhs.FV().NumPy()[self.free]))
            if norm==0:tangent.vec[:]=0;error=0.
            else:
                tangent.vec.data=inverse*rhs
                residual=rhs.CreateVector();residual.data=self.form.mat*tangent.vec-rhs
                error=float(np.linalg.norm(residual.FV().NumPy()[self.free]))/norm
                if error>=1e-8:raise RuntimeError('Inconsistent implicit tangent solve')
            solve_times.append(time.perf_counter()-t);roi_tick=time.perf_counter()
            delta=self.locations.evaluate_prepared(db,self.prepared,self.mesh,self.revision)
            _,_,dJ=value_and_derivative(values,self.w,delta,**self.objective_kwargs)
            ROI_times.append(time.perf_counter()-roi_tick)
            gradient.append(dJ);mean_gradient.append(float(np.sum(self.w*np.sum(unit*delta,axis=-1))));defects.append(error);timings.append(time.perf_counter()-t)
            if (i+1)%14==0:emit('implicit_tangents_ready',completed=i+1,total=18,elapsed_s=time.perf_counter()-started)
        self.gradient_evaluations+=1
        return np.asarray(gradient),dict(total_s=time.perf_counter()-started,constant_RHS_preparation_s=rhs_preparation,Jacobian_assembly_s=assembly,factorization_s=factor,
            tangent_rhs_solve_ROI_s=timings,tangent_solve_defect_s=solve_times,ROI_derivative_s=ROI_times,max_relative_linear_defect=max(defects),mean_source_gradient=mean_gradient,method='one consistent Jacobian factorization and 18 reduced source tangents')

    def evaluate_uniformity(self,q,gradient=True,cold=False):
        q=canonical(q);self.requests+=1;key=q.tobytes();t=time.perf_counter()
        if not cold and key in self.states and (not gradient or self.states[key].get('gradient') is not None):
            cached=self.states[key];self.g.vec.FV().NumPy()[:]=cached['vector'];self.set_angles(q);self.cache_hits+=1
            progress_evaluation(cached['record'],self.best['record'] if self.best else None,self.opt['mean_field_lower_bound_T'],cached=True,evaluation_count=self.objective_evaluations)
            return cached['J'],cached.get('gradient'),cached['record']
        self.sequence+=1;self.objective_evaluations+=1
        progress_notice('evaluation_started',phase=self.phase,evaluation=self.objective_evaluations,cold_start=cold)
        state=self.state_solve(q,cold=cold)
        values=self.locations.evaluate_prepared(self.b,self.prepared,self.mesh,self.revision)
        J,metric=value_and_derivative(values,self.w,**self.objective_kwargs)
        grad,sens=self.objective_gradient(values) if gradient else (None,None)
        center=np.asarray(self.b(self.mesh(*(np.asarray(self.config['ROI']['center_mm'])*.001))))
        gap,_=source_disk_values_and_jacobian(q)
        record=dict(evaluation=self.sequence,utc=utc(),phase=self.phase,parameters=q.tolist(),**magnetization_record(q),**metric,
            center_Bx_Bz_T=center.tolist(),center_Bmag_T=float(np.linalg.norm(center)),ROI=self.config['ROI'],
            state_solve=state,sensitivity=sens,total_s=time.perf_counter()-t,cold_start=cold,
            strength_constraints_passed=bool(np.min(gap)>=-1e-12),minimum_strength_disk_margin=float(np.min(gap)),
            objective_is_height=False,stationarity_constraints_applied=False)
        lower=self.opt['mean_field_lower_bound_T'];record.update(physical_mean_field_lower_bound=lower,mean_field_lower_bound_T=lower,mean_field_margin_T=record['mean_B_T']-lower if lower else None,mean_field_constraint_scaled=record['mean_B_T']/lower-1 if lower else None,mean_field_feasible=bool(lower is not None and record['mean_B_T']>=lower))
        entry=dict(theta=q.copy(),vector=self.g.vec.FV().NumPy().copy(),J=J,gradient=grad,record=record)
        self.states[key]=entry;self.states.move_to_end(key)
        while len(self.states)>8:self.states.popitem(last=False)
        io_tick=time.perf_counter()
        with (ROOT/'results/evaluations.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(record)+'\n');f.flush()
        if record['strength_constraints_passed'] and record['mean_field_feasible'] and (self.best is None or J<self.best['J']):
            self.best=entry;self.g.Save(str(ROOT/'checkpoints/best.pending.sol'));os.replace(ROOT/'checkpoints/best.pending.sol',ROOT/'checkpoints/best.sol')
            (ROOT/'checkpoints/best.pending.json').write_text(json.dumps(record,indent=2),encoding='utf8');os.replace(ROOT/'checkpoints/best.pending.json',ROOT/'checkpoints/best.json')
        with (ROOT/'logs/checkpoint_timing.jsonl').open('a') as f:f.write(json.dumps(dict(evaluation=self.sequence,wall_s=time.perf_counter()-io_tick))+'\n')
        progress_evaluation(record,self.best['record'] if self.best else None,lower,evaluation_count=self.objective_evaluations)
        emit('uniformity_evaluation_ready',evaluation=self.sequence,RMS_ppm=metric['RMS_ppm'],weighted_RMS_ppm=metric['weighted_RMS_ppm'],residual_RMS_ppm=metric['residual_RMS_ppm'],slope_RMS_ppm=metric['slope_RMS_ppm'],mean_mT=metric['mean_B_T']*1000,total_s=record['total_s'])
        return J,grad,record
