import json,sys,time
from pathlib import Path
import numpy as np
import ngsolve as ng
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'case/code'))
from forward3d_portable import form
from material_inverse import InverseSteel
ng.SetNumThreads(1)
cfg=json.loads((BASE/'case/config/case3d.json').read_text())
with ng.TaskManager():
    original=(BASE/'case/runs/reference_mesh/mesh.vol').read_bytes()
    normalized=original.replace(b'\r\n',b'\n')
    assert b'\r' not in normalized
    mesh_path=BASE/'tmp/diagnostic_mesh_lf.vol';mesh_path.write_bytes(normalized)
    mesh=ng.Mesh(str(mesh_path))
    fes=ng.H1(mesh,order=4,dirichlet='outer')
    g=ng.GridFunction(fes);g.vec[:]=0
    free=np.array(fes.FreeDofs(),dtype=bool)
    result={'materials':mesh.GetMaterials(),'boundaries':sorted(set(mesh.GetBoundaries())),'DOF':fes.ndof,'free_DOF':int(free.sum()),
        'CRLF_count':original.count(b'\r\n'),'normalization':'CRLF to LF only',
        'reference_Br':cfg['magnets']['mag_left']['Br_xyz_T']}
    br=mesh.MaterialCF({n:ng.CF(tuple(d['Br_xyz_T'])) for n,d in cfg['magnets'].items()},default=ng.CF((0,0,0)))
    result['integrated_br_squared']=ng.Integrate(br*br,mesh)
    v=fes.TestFunction();f=ng.LinearForm(fes);f+=br*ng.grad(v)*ng.dx
    f.Assemble();result['linear_source_norm']=float(np.linalg.norm(f.vec.FV().NumPy()[free]))
    a=form(mesh,fes,cfg,InverseSteel());r=g.vec.CreateVector();a.Apply(g.vec,r)
    result['nonlinear_source_norm']=float(np.linalg.norm(r.FV().NumPy()[free]))
    result['nonlinear_source_full_norm']=float(np.linalg.norm(r.FV().NumPy()))
    print(json.dumps(result,indent=2),flush=True)
    assert result['nonlinear_source_norm']>0 and result['free_DOF']<fes.ndof
    (BASE/'results/source_diagnostic_lf.json').write_text(json.dumps(result,indent=2)+'\n')
