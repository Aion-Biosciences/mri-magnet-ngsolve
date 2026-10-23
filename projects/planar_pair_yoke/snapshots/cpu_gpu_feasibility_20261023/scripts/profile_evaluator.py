"""Instrumented subclass; physical form, mesh, BH law and tolerances unchanged."""
import time
from contextlib import contextmanager
from collections import defaultdict
import numpy as np
import ngsolve as ng
from shape_adjoint import ShapeEvaluator
from stop_control import check_stop
from telemetry import status


class ProfiledEvaluator(ShapeEvaluator):
    def __init__(self,*args,**kwargs):
        self.seconds=defaultdict(float);self.calls=defaultdict(int)
        with self.measure('evaluator_setup_total_s'):super().__init__(*args,**kwargs)

    @contextmanager
    def measure(self,key):
        start=time.perf_counter()
        try:yield
        finally:
            self.seconds[key]+=time.perf_counter()-start;self.calls[key]+=1

    def _build_map(self):
        with self.measure('map_setup_total_s'):return super()._build_map()

    def _build_form(self):
        with self.measure('form_setup_total_s'):return super()._build_form()

    def set_theta(self,theta,check=True):
        with self.measure('geometry_and_mesh_quality_s'):return super().set_theta(theta,check)

    def solve_state(self,theta,label='',cold=False):
        check_stop();quality=self.set_theta(theta);self.inverse=None;t=time.perf_counter()
        if cold:self.u.vec[:]=0
        predictor_used=False
        if not cold and self.predictor is not None:
            with self.measure('warm_predictor_total_s'):
                origin,coeff,tangent=self.predictor;before=self.u.vec.FV().NumPy().copy()
                self.form.Apply(self.u.vec,self.res);oldnorm=np.linalg.norm(self.res.FV().NumPy()[self.free])
                self.u.vec.FV().NumPy()[:]=coeff+(np.asarray(theta)-origin)@tangent
                self.form.Apply(self.u.vec,self.res);newnorm=np.linalg.norm(self.res.FV().NumPy()[self.free])
                if np.isfinite(newnorm) and newnorm<oldnorm:predictor_used=True
                else:self.u.vec.FV().NumPy()[:]=before
        hist=[]
        for it in range(self.config['numerics']['max_iterations']):
            check_stop()
            with self.measure('state_residual_apply_s'):self.form.Apply(self.u.vec,self.res)
            with self.measure('state_norm_s'):norm=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));rel=norm/self.res_scale
            hist.append({'iteration':it,'relative_residual':rel})
            with self.measure('state_status_output_s'):
                status(stage='state_solve',label=label,Newton_iteration=it,relative_residual=rel,angles_deg=np.rad2deg(theta[:4]).tolist(),heights_mm=(theta[4:8]*1000).tolist(),xs_mm=(theta[8:]*1000).tolist())
            if rel<self.config['numerics']['nonlinear_relative_residual']:break
            with self.measure('state_tangent_assembly_s'):self.form.AssembleLinearization(self.u.vec)
            with self.measure('state_factorization_s'):inv=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky')
            with self.measure('state_linear_correction_s'):step=self.u.vec.CreateVector();step.data=inv*self.res
            before=self.u.vec.FV().NumPy().copy();alpha=1.
            for j in range(20):
                with self.measure('state_update_s'):self.u.vec.FV().NumPy()[:]=before-alpha*step.FV().NumPy()
                with self.measure('state_backtrack_residual_s'):self.form.Apply(self.u.vec,self.tmp)
                with self.measure('state_backtrack_norm_s'):trialnorm=np.linalg.norm(self.tmp.FV().NumPy()[self.free])
                if trialnorm<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:
                self.u.vec.FV().NumPy()[:]=before;raise RuntimeError('Nonlinear backtracking failed; no objective accepted')
            hist[-1]['step']=alpha
        else:raise RuntimeError('Nonlinear solve failed iteration limit')
        return {'nonlinear_solve_s':time.perf_counter()-t,'Newton_updates':len(hist)-1,'history':hist,'final_relative_residual':rel,'cold_start':cold,'tangent_warm_predictor_used':predictor_used,'mesh_quality':quality}

    def gradient(self,vectors=None,tangents=False):
        if vectors is None:_,_,vectors=self.metrics()
        t=time.perf_counter()
        with self.measure('gradient_tangent_assembly_s'):self.form.AssembleLinearization(self.u.vec)
        with self.measure('gradient_factorization_s'):self.inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky')
        factor_s=time.perf_counter()-t;t=time.perf_counter()
        with self.measure('objective_rhs_s'):rhs=self.objective_rhs(vectors)
        with self.measure('adjoint_linear_solve_s'):adj=self.u.vec.CreateVector();adj.data=self.inverse*rhs
        adjoint_s=time.perf_counter()-t;grad=[];tgrad=[];partial_vectors=[];tangent_states=[];t=time.perf_counter()
        for f in self.partial:
            with self.measure('parameter_residual_derivatives_s'):rp=self.u.vec.CreateVector();f.Apply(self.u.vec,rp)
            partial_vectors.append(rp)
            with self.measure('adjoint_contractions_s'):grad.append(-float(ng.InnerProduct(adj,rp)))
            with self.measure('predictor_tangent_solves_s'):du=self.u.vec.CreateVector();du.data=-self.inverse*rp
            with self.measure('predictor_tangent_copies_s'):tangent_states.append(du.FV().NumPy().copy())
            if tangents:
                with self.measure('tangent_adjoint_check_s'):tgrad.append(float(ng.InnerProduct(rhs,du)))
        result=np.asarray(grad);assert np.all(np.isfinite(result))
        with self.measure('predictor_pack_s'):self.predictor=(self.theta.copy(),self.u.vec.FV().NumPy().copy(),np.asarray(tangent_states))
        return result,dict(factor_s=factor_s,adjoint_s=adjoint_s,shape_partial_and_contraction_s=time.perf_counter()-t,tangent_grad=tgrad,adjoint_and_tangent_max_abs=float(np.max(abs(result-tgrad))) if tangents else None),partial_vectors
