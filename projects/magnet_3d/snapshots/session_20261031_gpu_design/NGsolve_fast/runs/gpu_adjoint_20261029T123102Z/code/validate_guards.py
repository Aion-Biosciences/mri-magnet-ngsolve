"""One-thread numerical acceptance/path guards; no new linear/nonlinear solves."""
import ast,json,hashlib
from pathlib import Path
import numpy as np
import ngsolve as ng
from adjoint import require_converged_state
from accelerated_solver import ROOT,PROJECT,Events,load_case
from forward3d import form,dump
from material_inverse import InverseSteel

ng.SetNumThreads(1)
with ng.TaskManager():
    mesh,fes,cfg,_,_=load_case('cold');phi=ng.GridFunction(fes)
    phi.Load(str(ROOT/'results/p4_cpu_t8_v2/potential.sol'))
    a=form(mesh,fes,cfg,InverseSteel());free=np.asarray(fes.FreeDofs(),bool)
    residual=require_converged_state(a,phi,free)
    phi.vec.data*=.9
    try:require_converged_state(a,phi,free)
    except RuntimeError as exc:reject=str(exc)
    else:raise AssertionError('Unconverged field was accepted')
outside=PROJECT/'reference/forbidden_acceleration_test_output'
assert not outside.exists()
try:Events(outside)
except ValueError as exc:path_reject=str(exc)
else:raise AssertionError('Output outside run/results was accepted')
assert not outside.exists()
files=list((ROOT/'code').glob('*.py'))+list((PROJECT/'acceleration/code').glob('*.py'))+[PROJECT/'tools/prepare_acceleration.py']
for p in files:ast.parse(p.read_text(encoding='utf-8-sig'))
dump(ROOT/'validation/guards.json',dict(complete=True,new_solves=0,threads=1,
    saved_converged_relative_residual=residual,unconverged_rejected=reject,
    outside_run_output_rejected=path_reject,syntax_files=len(files)))
print('Converged state accepted; unconverged state and forbidden output rejected; syntax valid.')
