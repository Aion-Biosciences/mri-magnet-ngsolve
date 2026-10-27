"""Measure height-coordinate derivatives from a saved field; no PDE solves."""
import argparse,json,os,sys,time
from pathlib import Path
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'
import numpy as np
import ngsolve as ng
BASE=Path(__file__).resolve().parent;sys.path.insert(0,str(BASE/'case/code'))
from forward3d_portable import field,evaluate,dump
from material_inverse import InverseSteel

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source-tag',default='cold_lf_t1_r1')
    ap.add_argument('--tag',required=True);a=ap.parse_args();started=time.perf_counter()
    source=BASE/'case/runs'/a.source_tag;r=json.loads((source/'result.json').read_text())
    if not r['complete']:raise RuntimeError('Need converged source field')
    settings=json.loads((source/'settings.json').read_text())
    cp=settings['arguments'].get('config') or str(BASE/'case/config/case3d.json')
    cfg=json.loads(Path(cp).read_text());ng.SetNumThreads(1)
    with ng.TaskManager():
        mesh=ng.Mesh(str(source/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
        if fes.ndof!=r['DOF']:raise RuntimeError('Saved-state DOF mismatch')
        phi=ng.GridFunction(fes);phi.Load(str(source/'potential.sol'));B=field(mesh,phi,cfg,InverseSteel())
        def g(z):
            grads=[]
            for h in [.025,.05,.1,.2]:
                points=np.vstack([np.array([0.,0.,z])+s*h*np.eye(3)[j] for j in range(3) for s in [-1,1]])
                b=np.linalg.norm(evaluate(B,mesh,points),axis=1).reshape(3,2)
                grads.append((b[:,1]-b[:,0])/(2*h)*1e6)
            return np.array(grads)
        center=g(90.);rows=[]
        for hq in [1e-3,3e-4,1e-4]:
            dz=10*hq
            # Feasible inward second-order derivative at the upper height bound.
            derivative=(1.5*center-2*g(90-dz)+.5*g(90-2*dz))/hq
            rows.append({'height_coordinate_step':hq,'height_step_mm':dz,'stencil_z_mm':[90.,90-dz,90-2*dz],
                         'Jacobian_uT_per_mm_per_height_coordinate':derivative.tolist()})
    result={'complete':True,'PDE_solves':0,'source_tag':a.source_tag,'height_variable':'z_mm/10',
            'height_bounds_mm':[10.,90.],'sampling':'second-order inward height differences; 4 spatial half steps',
            'spatial_half_steps_mm':[.025,.05,.1,.2],'baseline_point_gradient_uT_per_mm':center.tolist(),
            'steps':rows,'elapsed_s':time.perf_counter()-started,'interpretation':'Sampling/noise diagnostic, not a chosen 3D optimization constraint'}
    out=BASE/'results'/a.tag
    if out.exists():raise FileExistsError(out)
    dump(out,result);print(json.dumps(result),flush=True)

if __name__=='__main__':main()
