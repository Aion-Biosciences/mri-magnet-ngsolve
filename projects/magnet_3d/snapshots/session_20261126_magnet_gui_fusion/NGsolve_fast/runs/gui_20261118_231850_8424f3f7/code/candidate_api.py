"""Explicitly gated GPU evaluator. Never reuses a mesh across outer geometry changes."""
from pathlib import Path
import json,time,gc,re
import numpy as np
import ngsolve as ng
from cylinder_design import build,INITIAL,geometry_key,stencil
from geometry3d import make_geometry
from accelerated_solver import solve,Events
from shape_adjoint import gradient
from forward3d import dump
ROOT=Path(__file__).resolve().parents[1]

class EvaluationBudget(RuntimeError):pass

class Evaluator:
    def __init__(self,order=4,extent=480.,backend='gpu',setup='gpu-assembly'):
        spec=json.loads((ROOT/'config/experiment.json').read_text())
        if not spec.get('solve_authorized'):raise RuntimeError('Preparation only: no field solve enabled')
        if spec.get('configuration_confirmation_pending'):raise RuntimeError('Physical configuration still pending')
        build();__import__('runtime_threads').configure_ngsolve()
        self.order=order;self.extent=extent;self.scale=spec['scale'];self.backend=backend;self.setup=setup
        self.context=None;self.mesh=None;self.fes=None;self.key=None
        self.evaluations=0;self.maximum_evaluations=spec['max_field_evaluations']

    def evaluate(self,q,label,with_inner_gradient=False,cold=False):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',label):raise ValueError('Simple new label required')
        out=ROOT/'results'/label
        if out.exists():raise FileExistsError('Evaluation label already exists: '+label)
        if self.evaluations>=self.maximum_evaluations:raise EvaluationBudget('Field evaluation budget exhausted')
        self.evaluations+=1
        cfg=build(q);key=(geometry_key(cfg),self.order,self.extent,self.scale)
        reuse=(key==self.key and self.context is not None and not cold and self.setup=='gpu-assembly')
        started=time.perf_counter();mesh_time=0.
        if key!=self.key:
            self.context=None;self.mesh=None;self.fes=None;gc.collect()
            print(json.dumps(dict(stage='geometry_start',label=label)),flush=True)
            t=time.perf_counter();self.mesh,info=make_geometry(cfg,self.extent,self.scale,curve_order=7,emit=lambda stage,**k:print(json.dumps(dict(stage=stage,label=label,**k)),flush=True))
            self.fes=ng.H1(self.mesh,order=self.order,dirichlet='outer');self.key=key;mesh_time=time.perf_counter()-t
        else:info=None
        ev=Events(out);ctx={}
        try:
            dump(out/'case3d.json',cfg)
            if info is not None:dump(out/'geometry_checks.json',info)
            self.mesh.ngmesh.Save(str(out/'mesh.vol'));self.mesh.ngmesh.GetGeometry().shape.WriteBrep(str(out/'geometry.brep'))
            initial=self.context['phi'].vec if reuse else None
            _,result=solve(self.mesh,self.fes,cfg,backend=self.backend,setup_backend=self.setup,initial=initial,
                           reuse_context=self.context if reuse else None,context_out=ctx,events=ev,save=True)
            if not result['complete'] or result['nonlinear_relative_residual']>=1e-12:raise RuntimeError('Unconverged field rejected')
            if self.backend=='gpu' and result['backend']!='gpu':raise RuntimeError('GPU backend required; no fallback')
            self.context=ctx
            result.update(mesh_preparation_s=mesh_time,host_elapsed_s=time.perf_counter()-started,geometry_key=key[0])
            if with_inner_gradient:result['inner_adjoint']=gradient(ctx)
            dump(out/'result.json',result)
            return result
        finally:ev.close()

def outer_fd(*args,**kwargs):
    raise RuntimeError('Legacy six-cylinder outer FD route disabled: all outer magnets fixed in24-inner-variable run')
