"""No PDE: diagnose a fixed-grid recovery, preserving original 2D axial grid settings."""
import argparse,hashlib,json,os,sys,time
from pathlib import Path
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import numpy as np
import ngsolve as ng
BASE=Path(__file__).resolve().parent;sys.path.insert(0,str(BASE/'case/code'))
from forward3d_portable import field,evaluate,dump
from material_inverse import InverseSteel
from fixed_grid_recovery3d import FixedGridRecovery,fixed_grid_points
def load(p):return json.loads(Path(p).read_text())
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source-tag',default='cold_lf_t1_r1');ap.add_argument('--tag',required=True)
    a=ap.parse_args();source=BASE/'case/runs'/a.source_tag;r=load(source/'result.json');started=time.perf_counter()
    if not r['complete']:raise RuntimeError('Converged field required')
    out=BASE/'results'/a.tag
    if out.exists():raise FileExistsError(out)
    settings=load(source/'settings.json');cp=Path(settings['arguments'].get('config') or str(BASE/'case/config/case3d.json'))
    if hashlib.sha256(cp.read_bytes()).hexdigest()!=settings['config_sha256']:raise RuntimeError('Config changed')
    ng.SetNumThreads(1);os.nice(10)
    with ng.TaskManager():
        mesh=ng.Mesh(str(source/'mesh.vol'));fes=ng.H1(mesh,order=r['order'],dirichlet='outer')
        if fes.ndof!=r['DOF']:raise RuntimeError('DOF mismatch')
        phi=ng.GridFunction(fes);phi.Load(str(source/'potential.sol'));B=field(mesh,phi,load(cp),InverseSteel())
        zs=np.linspace(9.,91.,1641);pts=fixed_grid_points(zs);values=evaluate(B,mesh,pts)
        fit=FixedGridRecovery(values,zs);at=fit.evaluate_axis(90.);rows=[]
        for hq in [1e-3,3e-4,1e-4]:
            g=np.array(at['gradient_uT_per_mm']);g1=np.array(fit.evaluate_axis(90.-10*hq)['gradient_uT_per_mm']);g2=np.array(fit.evaluate_axis(90.-20*hq)['gradient_uT_per_mm'])
            rows.append({'height_coordinate_step':hq,'Jacobian_uT_per_mm_per_q':((1.5*g-2*g1+.5*g2)/hq).tolist()})
    result={'complete':True,'source_tag':a.source_tag,'PDE_solves':0,'elapsed_s':time.perf_counter()-started,
        'definition':{'x_y_halfwidth_mm':.8,'transverse_nodes_each':9,'transverse_total_degree':4,
            'z_range_mm':[9.,91.],'z_sample_mm':.05,'z_spline_degree':5,'z_knot_mm':.5,'samples':len(pts)},
        'symmetry_enforced':False,'world_samples_move_with_height':False,'at_z90':at,'height_fd':rows,
        'transverse_vector_fit_RMS_uT':fit.rms*1e6,
        'approved_optimization_constraint':False,'certified_full_gradient_zero':False,
        'interpretation':'Diagnostic extension of original 2D recovery only; constraint selection and discretization certification remain pending.'}
    dump(out,result);print(json.dumps(result,indent=2))
if __name__=='__main__':main()
