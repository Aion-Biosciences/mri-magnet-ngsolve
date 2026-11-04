"""Exact saved failed mesh, first zero-state GPU tangent; no optimization."""
import os,sys,json,time,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
R=Path(__file__).resolve().parents[1];O=R.with_name('opt_outer5_lower1_depth104_z40_a100_20261103_v1')
mode=sys.argv[1];assert mode in ('legacy','stable')
os.environ['NGSOLVE_BDDC_LOCAL_ALGEBRA']=mode
os.environ['NGSOLVE_BDDC_TRACE_PREFIX']=str(R/'validation'/('exact_'+mode))
from setup_runtime import TangentSetup
from material_inverse import InverseSteel
E=O/'evaluations/eval_0034_78b5bd1303176566_boundary_fd28_0.5'
cfg=json.loads((E/'config/case3d.json').read_text());start=time.monotonic();ng.SetNumThreads(1)
result=dict(mode=mode,failed_mesh=str(E/'results/field/mesh.vol'),zero_state=True,threshold=1e-12)
try:
 with ng.TaskManager():
  mesh=ng.Mesh(str(E/'results/field/mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');phi=ng.GridFunction(fes)
  setup=TangentSetup(mesh,fes,cfg,InverseSteel(),kind='gpu-assembly')
  setup.assemble(phi.vec,True)
  result.update(passed=True,setup=setup.info(),DOF=fes.ndof)
except BaseException:
 result.update(passed=False,error=traceback.format_exc())
result['wall_s']=time.monotonic()-start
(R/'validation'/('failed_mesh_'+mode+'.json')).write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
assert result['passed']==(mode=='stable'), 'Unexpected replay outcome'
