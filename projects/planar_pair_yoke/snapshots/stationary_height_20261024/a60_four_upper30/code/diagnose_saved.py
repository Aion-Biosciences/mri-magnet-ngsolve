"""Read saved stage1 solutions only; no meshing, assembly or solve."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,time,datetime
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
from solve_initial import B
from native_backend import PointLocationCache
from stationary_fit import StationaryFit
R=Path(__file__).resolve().parents[1]


def main():
    start=time.perf_counter();trial=json.loads((R/'config/trial.json').read_text());source=Path(trial['source'])
    cases=[('base',R/'inputs/mesh.vol',R/'inputs/initial.sol'),
           ('mesh_refined',source/'results/accuracy/mesh_refined/mesh.vol',source/'results/accuracy/mesh_refined/solution.sol'),
           ('boundary_expanded',source/'results/accuracy/boundary_expanded/mesh.vol',source/'results/accuracy/boundary_expanded/solution.sol')]
    summaries=[]
    for name,meshfile,solfile in cases:
        t=time.perf_counter();raw=NGMesh(dim=2);raw.Load(str(meshfile));mesh=ng.Mesh(raw)
        fes=ng.H1(mesh,order=3,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(solfile));field=B(g);cache=PointLocationCache()
        curve_z=np.linspace(10,30,801);rows=[]
        center=cache.evaluate(field,mesh,(np.zeros_like(curve_z),curve_z),name,.001);mag=np.linalg.norm(center,axis=-1)
        rows=[curve_z,mag]
        for h in [.025,.05,.1,.2,.4]:
            for dx,dz in [(h,0),(0,h)]:
                plus=cache.evaluate(field,mesh,(np.zeros_like(curve_z)+dx,curve_z+dz),name,.001)
                minus=cache.evaluate(field,mesh,(np.zeros_like(curve_z)-dx,curve_z-dz),name,.001)
                rows.append((np.linalg.norm(plus,axis=-1)-np.linalg.norm(minus,axis=-1))/(2*h))
        np.savetxt(R/f'results/initial_line_{name}.csv',np.column_stack(rows),delimiter=',',header='z_mm,B_T,'+','.join(f'g{axis}_T_per_mm_h{h}' for h in [.025,.05,.1,.2,.4] for axis in ['x','z']),comments='')
        fits=[]
        for radius,knot,degree in [(.8,.5,4),(.4,.5,4),(1.2,.5,4),(.8,1.,4),(.8,.5,6)]:
            fit=StationaryFit(radius=radius,knot_step=knot,degree_x=degree,nx=13 if degree==6 else 9)
            values=cache.evaluate(field,mesh,(fit.xx,fit.zz),name,.001);coeff,_=fit.field_coefficients(values)
            roots=[]
            for z in fit.roots(coeff):
                out=fit.evaluate(coeff,z);out={k:(v.tolist() if isinstance(v,np.ndarray) else v) for k,v in out.items()}
                out.update(z_mm=z,B_native_T=float(np.linalg.norm(field(mesh(0,z*.001)))))
                roots.append(out)
            fits.append(dict(radius_mm=radius,knot_step_mm=knot,x_degree=degree,roots=roots))
            if radius==.8 and knot==.5 and degree==4:
                np.savez_compressed(R/f'results/initial_recovery_{name}.npz',x_mm=fit.xx,z_mm=fit.zz,B=values,coeff=coeff)
        record=dict(case=name,ndof=fes.ndof,mesh=str(meshfile),solution=str(solfile),fits=fits,wall_s=time.perf_counter()-t)
        summaries.append(record)
        print(json.dumps({'event':'saved_solution_diagnosed','case':name,'ndof':fes.ndof,'default_fit_roots':fits[0]['roots'],'wall_s':record['wall_s']}),flush=True)
        (R/'results/initial_diagnosis.json').write_text(json.dumps(dict(cases=summaries,no_new_solves=True,elapsed_s=time.perf_counter()-start),indent=2),encoding='utf-8')
    (R/'results/status.json').write_text(json.dumps(dict(stage='initial_diagnosis_complete',updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),elapsed_s=time.perf_counter()-start,numerical_solves=0),indent=2),encoding='utf-8')


if __name__=='__main__':main()
