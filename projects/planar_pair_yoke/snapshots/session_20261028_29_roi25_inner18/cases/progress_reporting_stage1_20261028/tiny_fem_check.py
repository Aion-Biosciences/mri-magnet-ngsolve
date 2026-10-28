"""Tiny same-mesh FEM transparency check, not a full optimization or FD test."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
import ngsolve as ng
from netgen.geom2d import unit_square
from netgen.meshing import Mesh as NGMesh
import progress_events
H=Path(__file__).resolve().parent;D=H/'tiny_fem';D.mkdir(exist_ok=True);ng.SetNumThreads(1)
if not (D/'mesh.vol').exists():unit_square.GenerateMesh(maxh=.2).Save(str(D/'mesh.vol'))
nm=NGMesh(dim=2);nm.Load(str(D/'mesh.vol'));mesh=ng.Mesh(nm);fes=ng.H1(mesh,order=2,dirichlet='.*');u,v=fes.TnT();a=ng.BilinearForm(fes,symmetric=True);a+=ng.grad(u)*ng.grad(v)*ng.dx;f=ng.LinearForm(fes);f+=v*ng.dx
enabled=sys.argv[1]=='on'
with ng.TaskManager():
 if enabled:progress_events.notice('solver_stage',substage='assembly')
 a.Assemble();f.Assemble();g=ng.GridFunction(fes)
 if enabled:progress_events.notice('solver_stage',substage='factorization')
 g.vec.data=a.mat.Inverse(fes.FreeDofs(),inverse='sparsecholesky')*f.vec
 if enabled:progress_events.notice('solver_iteration',Newton_iteration=0,relative_residual=0.)
vec=g.vec.FV().NumPy().copy();np.save(D/(sys.argv[1]+'.npy'),vec)
print(json.dumps(dict(ndof=fes.ndof,center=float(g(mesh(.5,.5))),solution_sha256=hashlib.sha256(vec.tobytes()).hexdigest(),telemetry=enabled)))
