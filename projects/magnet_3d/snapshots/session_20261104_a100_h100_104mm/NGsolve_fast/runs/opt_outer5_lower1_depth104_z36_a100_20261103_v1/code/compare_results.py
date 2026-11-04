"""Read-only verification of saved states/reference; writes only this run."""
import argparse,hashlib,json,statistics
import numpy as np
import ngsolve as ng
from accelerated_solver import ROOT, PROJECT, load_case
from forward3d import dump,field,evaluate,rings
from material_inverse import InverseSteel

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cpu-p4',default='p4_cpu_t8_v2');parser.add_argument('--gpu-p4',default='p4_gpu_t8')
    parser.add_argument('--cpu-p5',default='p5_cpu_t8');parser.add_argument('--gpu-p5',default='p5_gpu_t8')
    args=parser.parse_args()
    ng.SetNumThreads(1);rows=[]
    for case,cpulabel,gpulabel in [('cold',args.cpu_p4,args.gpu_p4),('p5',args.cpu_p5,args.gpu_p5)]:
        cpu_dir=ROOT/'results'/cpulabel;gpu_dir=ROOT/'results'/gpulabel
        cpu=json.loads((cpu_dir/'result.json').read_text());gpu=json.loads((gpu_dir/'result.json').read_text())
        with ng.TaskManager():
            mesh,fes,cfg,_,_=load_case(case)
            p=ng.GridFunction(fes);q=ng.GridFunction(fes);r=ng.GridFunction(fes)
            p.Load(str(cpu_dir/'potential.sol'));q.Load(str(gpu_dir/'potential.sol'))
            r.Load(str(PROJECT/'reference/fields'/case/'runs/state/potential.sol'))
            phierr=float(np.linalg.norm(p.vec.FV().NumPy()-q.vec.FV().NumPy())/ng.Norm(p.vec))
            referr=float(np.linalg.norm(p.vec.FV().NumPy()-r.vec.FV().NumPy())/ng.Norm(r.vec))
            points,_=rings(z=cfg['ROI']['center_mm'][1])
            cpu_field=evaluate(field(mesh,p,cfg,InverseSteel()),mesh,points)
            frozen_field=evaluate(field(mesh,r,cfg,InverseSteel()),mesh,points)
            ref_field_err=float(np.max(np.abs(cpu_field-frozen_field)))
        c=np.load(cpu_dir/'ROI.npz');g=np.load(gpu_dir/'ROI.npz')
        old=np.load(PROJECT/'reference/fields'/case/'runs/state/ROI.npz')
        d=c['B_T']-g['B_T']
        assert np.array_equal(c['points_mm'],g['points_mm']) and np.array_equal(c['weights'],g['weights'])
        cs=json.loads((cpu_dir/'settings.json').read_text());gs=json.loads((gpu_dir/'settings.json').read_text())
        assert cs['mesh_sha256']==gs['mesh_sha256'] and cs['threads']==gs['threads']
        assert cpu['nonlinear_relative_residual']<1e-12 and gpu['nonlinear_relative_residual']<1e-12
        assert phierr<1e-9 and np.max(np.abs(d))<1e-10
        rows.append(dict(case=case,order=cpu['order'],DOF=cpu['DOF'],CPU_seconds=cpu['solver_wall_s'],GPU_seconds=gpu['solver_wall_s'],
            speedup=cpu['solver_wall_s']/gpu['solver_wall_s'],CG_speedup=cpu['timing_s']['cg_s']/gpu['timing_s']['cg_s'],
            CPU_timing_s=cpu['timing_s'],GPU_timing_s=gpu['timing_s'],CPU_CG_iterations=cpu['CG_iterations'],GPU_CG_iterations=gpu['CG_iterations'],
            potential_relative_difference=phierr,ROI_vector_relative_difference=float(np.linalg.norm(d)/np.linalg.norm(c['B_T'])),
            ROI_max_component_difference_T=float(np.max(np.abs(d))),mean_absolute_difference_mT=abs(cpu['metrics']['mean_mT']-gpu['metrics']['mean_mT']),
            J_absolute_difference=abs(cpu['metrics']['J']-gpu['metrics']['J']),CPU_vs_frozen_reference_potential_relative_difference=referr,
            CPU_vs_frozen_reference_reevaluated_ROI_max_component_difference_T=ref_field_err,
            CPU_vs_frozen_reference_ROI_max_component_difference_T=float(np.max(np.abs(c['B_T']-old['B_T']))),
            CPU_nonlinear_residual=cpu['nonlinear_relative_residual'],GPU_nonlinear_residual=gpu['nonlinear_relative_residual'],mesh_sha256=cs['mesh_sha256']))
    original=json.loads((ROOT/'validation/reference_before.json').read_text(encoding='utf-8-sig'))
    # The original PowerShell snapshot accidentally truncated the leading 're'.
    before={('re'+x['path'] if x['path'].startswith('ference/') else x['path']):x['sha256'] for x in original}
    after={p.relative_to(PROJECT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (PROJECT/'reference').rglob('*') if p.is_file()}
    assert before==after,'Frozen reference changed'
    result=dict(complete=True,comparisons=rows,reference_integrity=dict(unchanged=True,files=len(after),
        manifest_path_normalization="Original pre-run paths 'ference/' normalized to 'reference/'; original hashes retained."),
        scope='One cold nonlinear solve per backend/order, same saved mesh, CPU 8 NGSolve threads/BLAS1, CUDA FP64. Solver timing includes form preparation, residuals, assembly, device transfer, CG and convergence checks; excludes mesh load/generation, imports, ROI and final state output. No FEM jobs ran concurrently.',
        limitations='Desktop background load and WSL scheduling can vary. This is not an EC2/A100 measurement or end-to-end optimization speedup.')
    dump(ROOT/'validation/CPU_GPU_comparison.json',result)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
