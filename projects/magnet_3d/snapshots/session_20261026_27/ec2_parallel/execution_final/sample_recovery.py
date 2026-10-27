"""Read a converged p4 field and diagnose unsymmetrized 3D recovery; no PDE."""
import argparse, hashlib, json, os, sys, time
from pathlib import Path
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[key]='1'
import numpy as np
import ngsolve as ng
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'case/code'))
from forward3d_portable import field,evaluate,dump
from material_inverse import InverseSteel
from recovery3d import sample_recover

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source-tag',default='cold_lf_t1_r1')
    ap.add_argument('--tag',required=True);a=ap.parse_args();started=time.perf_counter()
    source=BASE/'case/runs'/a.source_tag;r=json.loads((source/'result.json').read_text())
    if not r['complete'] or r['order']!=4:raise RuntimeError('Need converged p4 field')
    settings=json.loads((source/'settings.json').read_text())
    cp=Path(settings['arguments'].get('config') or str(BASE/'case/config/case3d.json'))
    if hashlib.sha256(cp.read_bytes()).hexdigest()!=settings['config_sha256']:raise RuntimeError('Configuration changed')
    cfg=json.loads(cp.read_text());ng.SetNumThreads(1);os.nice(10)
    out=BASE/'results'/a.tag
    if out.exists():raise FileExistsError(out)
    with ng.TaskManager():
        mesh=ng.Mesh(str(source/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
        if fes.ndof!=r['DOF']:raise RuntimeError('Saved-state DOF mismatch')
        phi=ng.GridFunction(fes);phi.Load(str(source/'potential.sol'))
        B=field(mesh,phi,cfg,InverseSteel());value=lambda p:evaluate(B,mesh,p)
        variants=[]
        for radius,degree,n in [(1.,3,7),(2.,4,9),(3.,4,9)]:
            center=sample_recover(value,(0.,0.,90.),radius,degree,n);steps=[]
            for hq in [1e-3,3e-4,1e-4]:
                dz=10*hq
                prior=[sample_recover(value,(0.,0.,90.-s*dz),radius,degree,n) for s in (1,2)]
                g=np.array(center['gradient_fit_uT_per_mm'])
                g1,g2=[np.array(t['gradient_fit_uT_per_mm']) for t in prior]
                steps.append({'height_coordinate_step':hq,'height_step_mm':dz,
                    'Jacobian_uT_per_mm_per_height_coordinate':((1.5*g-2*g1+.5*g2)/hq).tolist()})
            variants.append({'baseline':center,'height_derivatives':steps})
    result={'complete':True,'PDE_solves':0,'source_tag':a.source_tag,
        'potential_sha256':hashlib.sha256((source/'potential.sol').read_bytes()).hexdigest(),
        'height_variable':'z_mm/10','height_bounds_mm':[10.,90.],
        'symmetry_enforced':False,'variants':variants,'elapsed_s':time.perf_counter()-started,
        'interpretation':'Diagnostic only. Recovery definitions are not approved optimization constraints. No gradient-zero certification.'}
    dump(out,result);print(json.dumps(result),flush=True)

if __name__=='__main__':main()
