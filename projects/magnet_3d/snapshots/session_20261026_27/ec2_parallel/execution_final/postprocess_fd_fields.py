"""Recover 3D gradient diagnostics from completed FD fields, without new PDE solves."""
import argparse,hashlib,json,os,sys,time
from pathlib import Path
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import numpy as np
import ngsolve as ng
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'case/code'))
from forward3d_portable import field,evaluate,dump
from material_inverse import InverseSteel
from recovery3d import sample_recover
def load(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('--fd-tag',required=True);a=p.parse_args()
    directory=BASE/'results/fd'/a.fd_tag
    result=load(directory/'result.json')
    if not result['completed']:raise RuntimeError('Complete FD batch required')
    out=directory/'recovery_diagnostics.json'
    if out.exists():raise FileExistsError(out)
    jobs=load(directory/'completed_jobs.json');contract=load(directory/'plan.json')['tasks']
    started=time.perf_counter();base=BASE/'case/runs/cold_lf_t1_r1'
    records={};ng.SetNumThreads(1);os.nice(10)
    mesh_hash=sha(base/'mesh.vol')
    with ng.TaskManager():
        mesh=ng.Mesh(str(base/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
        phi=ng.GridFunction(fes);inv=InverseSteel()
        sources={'base':load(base/'result.json'),**{j:r['result'] for j,r in jobs.items()}}
        for job,r in sources.items():
            source=BASE/'case/runs'/r['tag'];settings=load(source/'settings.json')
            cp=Path(settings['arguments'].get('config') or str(BASE/'case/config/case3d.json'))
            if sha(cp)!=settings['config_sha256'] or sha(source/'mesh.vol')!=mesh_hash:raise RuntimeError('Input changed')
            if not r['complete'] or r['order']!=4 or r['DOF']!=fes.ndof:raise RuntimeError('Incompatible field')
            phi.Load(str(source/'potential.sol'));B=field(mesh,phi,load(cp),inv)
            variants=[sample_recover(lambda pts:evaluate(B,mesh,pts),(0.,0.,90.),radius,degree,n)
                      for radius,degree,n in [(1.,3,7),(2.,4,9),(3.,4,9)]]
            records[job]={'run_tag':r['tag'],'potential_sha256':sha(source/'potential.sol'),'variants':variants}
            dump(directory/'recovery_partial.json',records)
    gradients={j:np.array([v['gradient_fit_uT_per_mm'] for v in r['variants']]) for j,r in records.items()}
    jac={str(d['variable']):sum(w*gradients[j] for j,w in zip(d['job_ids'],d['weights'])).tolist()
         for d in contract['derivatives']}
    output={'complete':True,'PDE_solves':0,'FD_batch':a.fd_tag,'FD_task_fingerprint':result['task_fingerprint'],
        'record_order':['radius1_degree3_n7','radius2_degree4_n9','radius3_degree4_n9'],
        'records':records,'recovered_gradient_Jacobian_uT_per_mm_per_q':jac,
        'elapsed_s':time.perf_counter()-started,'excluded_from_PDE_batch_timing':True,
        'symmetry_enforced':False,'numeric_quality_certified':False,
        'interpretation':'Independent recovery diagnostics. Constraint definition and full-gradient zero are not certified.'}
    dump(out,output);print(json.dumps({'path':str(out),'PDE_solves':0,'fields':len(records),'elapsed_s':output['elapsed_s']}))
if __name__=='__main__':main()
