"""Twenty-four fixed-geometry implicit Cartesian FEM tangents plus analytic height derivative."""
import json,time,os
from collections import OrderedDict
from pathlib import Path
import numpy as np
import ngsolve as ng
from engine24 import Engine24,canonical,emit,update_status,utc
from solve_initial import B
from material_law import MU0
from symmetry import pairs, magnetization_record
from stationary_fit import StationaryFit
R=Path(__file__).resolve().parents[1]


class HeightEngine(Engine24):
    def __init__(self,**kwargs):
        super().__init__(**kwargs)
        self.trial_config=json.loads((R/'config/trial.json').read_text());self.fit=StationaryFit(knot_step=self.trial_config['active_knot_step_mm'],z_bounds=self.trial_config['recovery']['z_samples_mm'])
        self.sample_plan=self.locations.prepare(self.mesh,(self.fit.xx,self.fit.zz),self.revision,.001)
        self.height_cache=OrderedDict();self.total_start=time.perf_counter()
        self.evaluation_records=[];self.height_requests=0

    def tangent_coefficients(self,theta,values,mag):
        started=time.perf_counter();t=time.perf_counter()
        self.form.AssembleLinearization(self.g.vec);assembly=time.perf_counter()-t
        t=time.perf_counter();inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');factor=time.perf_counter()-t
        tangent=ng.GridFunction(self.fes);db=B(tangent);hc=self.config['magnet']['Hc_A_m']
        coeffs=[];defects=[];timings=[]
        for i in range(24):
            t=time.perf_counter();index=i%12
            pair=pairs()[index];left,right=pair['left_index_0based'],pair['right_index_0based']
            indicator=self.mesh.MaterialCF({f'mag_inner_{left}':1 if i<12 else -1,f'mag_inner_{right}':1},default=0)
            direction=self.bv[0] if i<12 else self.bv[1]
            rhs=ng.LinearForm(self.fes);rhs+=(MU0*hc*indicator*direction)*ng.dx(bonus_intorder=6);rhs.Assemble()
            norm=float(np.linalg.norm(rhs.vec.FV().NumPy()[self.free]))
            if norm==0:tangent.vec[:]=0;error=0.
            else:
                tangent.vec.data=inverse*rhs.vec
                defect=rhs.vec.CreateVector();defect.data=self.form.mat*tangent.vec-rhs.vec
                error=float(np.linalg.norm(defect.FV().NumPy()[self.free]))/norm
                if error>=1e-8:raise RuntimeError('Inconsistent tangent solve')
            delta=self.locations.evaluate_prepared(db,self.sample_plan,self.mesh,self.revision)
            dmag=np.sum(values*delta,axis=-1)/mag
            coeffs.append(self.fit.coefficients(dmag));defects.append(error);timings.append(time.perf_counter()-t)
        self.gradient_evaluations+=1
        return coeffs,dict(total_s=time.perf_counter()-started,Jacobian_assembly_s=assembly,factorization_s=factor,
                           tangent_rhs_solve_fit_s=timings,max_relative_linear_defect=max(defects))

    def state(self,p,need_gradient=True,cold=False):
        p=canonical(p);key=p.tobytes()
        if not cold and key in self.height_cache:
            q=self.height_cache[key];self.g.vec.FV().NumPy()[:]=q['vector'];self.set_angles(p)
            if not need_gradient or q['tangents'] is not None:return q
        started=time.perf_counter();self.objective_evaluations+=1;self.sequence+=1
        try:state=self.state_solve(p,cold=cold)
        except Exception as exc:
            emit('candidate_solve_failure',error=str(exc),cold=cold)
            raise
        t=time.perf_counter();values=self.locations.evaluate_prepared(self.b,self.sample_plan,self.mesh,self.revision)
        coeff,mag=self.fit.field_coefficients(values);recovery_s=time.perf_counter()-t
        tangents=None;sensitivity=None
        if need_gradient:tangents,sensitivity=self.tangent_coefficients(p,values,mag)
        record=dict(evaluation=self.sequence,utc=utc(),parameters=p.tolist(),state_solve=state,
                    sample_recovery_s=recovery_s,sensitivity=sensitivity,total_s=time.perf_counter()-started,
                    cold_start=cold,ndof=self.fes.ndof,threads=ng.GetNumThreads())
        q=dict(theta=p.copy(),vector=self.g.vec.FV().NumPy().copy(),record=record,coeff=coeff,
               tangents=tangents,values=values)
        self.states[key]=q;self.height_cache[key]=q
        self.states.move_to_end(key);self.height_cache.move_to_end(key)
        while len(self.states)>8:self.states.popitem(last=False)
        while len(self.height_cache)>8:self.height_cache.popitem(last=False)
        self.evaluation_records.append(record)
        with (R/'results/state_evaluations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record)+'\n');f.flush()
        emit('height_state_ready',evaluation=self.sequence,phase=self.phase,nonlinear_s=state['wall_s'],
             sensitivity_s=sensitivity['total_s'] if sensitivity else 0,Newton_updates=state['Newton_updates'],
             residual=state['final_relative_residual'],total_s=record['total_s'])
        return q

    def evaluate25(self,y,gradient=True,cold=False):
        self.height_requests+=1;y=np.asarray(y,dtype=float);z=float(y[24]*10.)
        if not self.trial_config['height_bounds_mm'][0]-1e-9<=z<=self.trial_config['height_bounds_mm'][1]+1e-9:raise ValueError('Height outside diagnostic window')
        q=self.state(y[:24],gradient,cold);out=self.fit.evaluate(q['coeff'],z)
        g=out['gradient_T_per_mm'];jac=None
        if gradient:
            jac=np.column_stack([self.fit.evaluate(c,z)['gradient_T_per_mm'] for c in q['tangents']]+[out['hessian_T_per_mm2'][:,1]*10.])
        native=np.asarray(self.b(self.mesh(0,z*.001)))
        record=dict(evaluation=q['record']['evaluation'],utc=utc(),phase=self.phase,z_mm=z,
            **magnetization_record(y[:24]),components_xz=y[:24].tolist(),gradient_T_per_mm=g.tolist(),
            gradient_norm_T_per_mm=float(np.linalg.norm(g)),B_native_T=float(np.linalg.norm(native)),B_native_xz_T=native.tolist(),
            B_recovered_T=out['B_fit_T'],hessian_T_per_mm2=out['hessian_T_per_mm2'].tolist(),
            stationary_roots_z_mm=self.fit.roots(q['coeff']),elapsed_s=time.perf_counter()-self.total_start,
            state_evaluations=self.objective_evaluations,gradient_evaluations=self.gradient_evaluations,
            fitted_constraint_feasible=bool(abs(g[1])<1e-9),horizontal_monitor_passed=bool(abs(g[0])<=self.trial_config['provisional_physical_gradient_tolerance_T_per_mm'][0]),source_state_record=q['record'])
        return g,jac,record

    def save_candidate(self,record,stem):
        self.g.Save(str(R/'checkpoints'/f'{stem}.sol'))
        (R/'checkpoints'/f'{stem}.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
