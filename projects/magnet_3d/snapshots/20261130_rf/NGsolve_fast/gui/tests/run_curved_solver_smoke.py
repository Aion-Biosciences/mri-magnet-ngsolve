"""Explicit bounded GPU/CPU comparison on one small curved synthetic mesh.

Not collected by pytest. Run on Windows with --execute. The App creates a fresh
managed GPU run; a separate WSL CPU process only writes that new run's validation
directory. Runtime code snapshots and prior evidence are never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[key]="1"
ROOT=Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path,value):
    Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cpu_check(run):
    run=Path(run).resolve()
    if run.parent!=(ROOT/"runs").resolve() or not (run/"prepared.json").is_file():
        raise ValueError("Expected this workspace's newly prepared run.")
    source=read(run/"project_input.json")
    if not source.get("metadata",{}).get("synthetic_curved_validation") or len(source["bodies"])!=3:
        raise ValueError("Only the labelled small curved synthetic fixture may be solved here.")
    n=source["numerics"]
    if (n["order"],n["curve_order"],n["scale"],n["extent_mm"])!=(2,7,8.,120.):
        raise ValueError("Unexpected numerical settings for the bounded check.")
    sys.path[:0]=[str(run/"code"),str(run/"gui")]
    import numpy as np
    import ngsolve as ng
    import accelerated_solver as solver
    from forward3d import field,evaluate
    from material_inverse import InverseSteel
    from phase_markers import NoMarkers
    from magnet_gui.solver_adapter import roi_points,analyze_roi
    ng.SetNumThreads(1)
    solver.roi_points=roi_points
    solver.analyze=analyze_roi
    selected=run/"output/field_state"
    cfg=read(selected/"case3d.json")
    gpu_result=read(selected/"result.json")
    mesh_path=selected/"mesh.vol"
    original_hash=digest(mesh_path)
    mesh=ng.Mesh(str(mesh_path))
    assert mesh.GetCurveOrder()==7
    fes=ng.H1(mesh,order=2,dirichlet="outer")
    assert fes.ndof==gpu_result["DOF"] and fes.ndof<=25000
    gpu_phi=ng.GridFunction(fes)
    gpu_phi.Load(str(selected/"potential.sol"))
    evidence=run/"validation/cpu_stock"
    evidence.mkdir(exist_ok=False)
    class Events:
        def __init__(self):
            self.folder=evidence
            self.markers=NoMarkers()
        def emit(self,stage,**values):
            print(json.dumps(dict(stage=stage,**values)),flush=True)
    started=time.perf_counter()
    write(evidence/"started.json",dict(cold_start=True,ndof=fes.ndof,backend="cpu",setup_backend="stock"))
    with ng.TaskManager():
        cpu_phi,cpu_result=solver.solve(mesh,fes,cfg,backend="cpu",initial=None,events=Events(),save=False,setup_backend="stock")
    cpu_elapsed=time.perf_counter()-started
    assert cpu_result["complete"] and cpu_result["nonlinear_relative_residual"]<1e-12
    assert gpu_result["complete"] and gpu_result["nonlinear_relative_residual"]<1e-12
    cpu_phi.Save(str(evidence/"potential.sol"))
    write(evidence/"result.json",cpu_result)
    roi,_=roi_points(cfg)
    axis=np.column_stack([np.zeros(61),np.zeros(61),np.linspace(1.,45.,61)])
    materials=np.array([[-4.,0.,4.],[4.,0.,4.],[0.,0.,-1.5],[10.,3.,10.],[-10.,-3.,10.]])
    points=np.vstack([roi,axis,materials])
    inverse=InverseSteel()
    gpu_B=evaluate(field(mesh,gpu_phi,cfg,inverse),mesh,points)
    cpu_B=evaluate(field(mesh,cpu_phi,cfg,inverse),mesh,points)
    assert np.isfinite(gpu_B).all() and np.isfinite(cpu_B).all()
    gpu_coeff=np.asarray(gpu_phi.vec.FV().NumPy())
    cpu_coeff=np.asarray(cpu_phi.vec.FV().NumPy())
    diff=cpu_coeff-gpu_coeff
    bdiff=np.linalg.norm(cpu_B-gpu_B,axis=1)
    comparisons=dict(samples=len(points),max_B_vector_difference_T=float(bdiff.max()),
        max_B_component_difference_T=float(np.max(np.abs(cpu_B-gpu_B))),
        relative_B_l2=float(np.linalg.norm(cpu_B-gpu_B)/np.linalg.norm(gpu_B)),
        phi_relative_l2=float(np.linalg.norm(diff)/np.linalg.norm(gpu_coeff)),
        phi_max_absolute_difference=float(np.abs(diff).max()),
        J_absolute_difference=abs(cpu_result["metrics"]["J"]-gpu_result["metrics"]["J"]),
        mean_mT_absolute_difference=abs(cpu_result["metrics"]["mean_mT"]-gpu_result["metrics"]["mean_mT"]))
    limits=dict(max_B_vector_difference_T=5e-10,phi_relative_l2=1e-8,J_absolute_difference=1e-9,mean_mT_absolute_difference=1e-7)
    passed=all(comparisons[key]<=limit for key,limit in limits.items())
    assert digest(mesh_path)==original_hash
    np.savez_compressed(evidence/"comparison_samples.npz",points_mm=points,gpu_B_T=gpu_B,cpu_B_T=cpu_B,
                        gpu_phi=gpu_coeff,cpu_phi=cpu_coeff)
    result=dict(status="passed" if passed else "failed",same_native_mesh=True,mesh_sha256=original_hash,
        cold_cpu_start=True,cpu_backend="cpu",cpu_setup_backend="stock",gpu_backend=gpu_result["backend"],
        gpu_setup=gpu_result.get("setup"),device=gpu_result.get("device"),curve_order=mesh.GetCurveOrder(),order=2,ndof=fes.ndof,
        nonlinear_relative_residual=dict(gpu=gpu_result["nonlinear_relative_residual"],cpu=cpu_result["nonlinear_relative_residual"]),
        CG_iterations=dict(gpu=gpu_result["CG_iterations"],cpu=cpu_result["CG_iterations"]),
        Newton_updates=dict(gpu=gpu_result["Newton_updates"],cpu=cpu_result["Newton_updates"]),
        solver_wall_s=dict(gpu=gpu_result["solver_wall_s"],cpu=cpu_result["solver_wall_s"]),cpu_call_elapsed_s=cpu_elapsed,
        comparisons=comparisons,acceptance_limits=limits,
        note="Tiny synthetic correctness check, not a production speed benchmark; identical mesh/materials/ROI/objective/tolerances.")
    write(evidence/"comparison.json",result)
    print(json.dumps(result),flush=True)
    return 0 if passed else 1


def execute(report):
    report=Path(report).resolve()
    if report.parent!=(ROOT/"gui/validation").resolve() or report.exists():
        raise ValueError("Choose a new report in gui/validation; existing evidence is retained.")
    sys.path.insert(0,str(ROOT/"gui"))
    from magnet_gui.server import App
    from magnet_gui.jobs import DISTRO,GPU_ENV,linux_path
    from solver_smoke_project import curved_smoke_project
    app=App(ROOT)
    availability=app.jobs.availability()
    if not availability["single"]["available"] or availability["single"]["backend"]!="gpu":
        raise RuntimeError("This validation requires an actual CUDA GPU, not fallback CPU.")
    job=app.jobs.start(curved_smoke_project(ROOT),"single",{"max_iterations":1})
    print(json.dumps({"started":job["id"],"backend":job["backend"]}),flush=True)
    started=time.monotonic()
    last=None
    while True:
        state=app.jobs.get(job["id"])
        marker=(state["status"],state.get("stage"),state.get("progress",{}).get("nonlinear_residual"))
        if marker!=last:
            print(json.dumps({"id":job["id"],"status":state["status"],"stage":state.get("stage"),"progress":state.get("progress")}),flush=True)
            last=marker
        if state["status"] in ("completed","failed","cancelled"):
            break
        if time.monotonic()-started>120:
            app.jobs.cancel(job["id"])
            raise TimeoutError("Small GPU smoke job exceeded 120 seconds; cancellation requested.")
        time.sleep(1)
    evidence=dict(job=state,fixture="two_curved_cylinders_p2_curve7",new_GPU_solves=1,new_CPU_solves=0,
                  original_cases_solved=False,validation_script_sha256=digest(Path(__file__)))
    run=ROOT/"runs"/job["id"]
    if state["status"]!="completed":
        write(report,evidence)
        print((run/"logs/solver.log").read_text(encoding="utf-8")[-8000:],flush=True)
        return 1
    command=["wsl.exe","-d",DISTRO,"--","timeout","60s","env","NGSOLVE_FAST_ENV="+GPU_ENV,
             "bash",linux_path(run/"linux_python.sh"),linux_path(Path(__file__)),"--cpu-check",linux_path(run)]
    with (run/"validation/cpu_stock.log").open("w",encoding="utf-8") as log:
        done=subprocess.run(command,cwd=run,stdout=log,stderr=subprocess.STDOUT,timeout=90,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    evidence["new_CPU_solves"]=int((run/"validation/cpu_stock/started.json").exists())
    evidence["comparison"]=read(run/"validation/cpu_stock/comparison.json") if (run/"validation/cpu_stock/comparison.json").exists() else {"status":"failed","returncode":done.returncode}
    evidence["status"]="passed" if done.returncode==0 and evidence["comparison"]["status"]=="passed" else "failed"
    evidence["evidence_run"]=run.relative_to(ROOT).as_posix()
    write(report,evidence)
    print(json.dumps(evidence,ensure_ascii=True),flush=True)
    return 0 if evidence["status"]=="passed" else 1


def diagnose_loaded_mesh(run):
    """One extra bounded GPU solve, only for the same synthetic saved mesh."""
    run=Path(run).resolve()
    source=read(run/"project_input.json")
    if run.parent!=(ROOT/"runs").resolve() or not source.get("metadata",{}).get("synthetic_curved_validation"):
        raise ValueError("Diagnosis is restricted to this synthetic managed run.")
    sys.path[:0]=[str(run/"code"),str(run/"gui")]
    import numpy as np
    import ngsolve as ng
    import accelerated_solver as solver
    from material_inverse import InverseSteel
    from forward3d import field,evaluate
    from magnet_gui.solver_adapter import roi_points,analyze_roi
    ng.SetNumThreads(1)
    solver.roi_points=roi_points;solver.analyze=analyze_roi
    native=run/"output/field_state"
    cfg=read(native/"case3d.json")
    mesh=ng.Mesh(str(native/"mesh.vol"));fes=ng.H1(mesh,order=2,dirichlet="outer")
    assert mesh.GetCurveOrder()==7 and fes.ndof<=25000
    old=ng.GridFunction(fes);old.Load(str(native/"potential.sol"))
    cpu=ng.GridFunction(fes);cpu.Load(str(run/"validation/cpu_stock/potential.sol"))
    inv=InverseSteel();a=solver.form(mesh,fes,cfg,inv)
    residual=old.vec.CreateVector();zero=old.vec.CreateVector();zero[:]=0
    free=np.asarray(fes.FreeDofs(),dtype=bool)
    a.Apply(zero,residual);source_norm=np.linalg.norm(residual.FV().NumPy()[free])
    def relative(phi):
        a.Apply(phi.vec,residual)
        return float(np.linalg.norm(residual.FV().NumPy()[free])/source_norm)
    evidence=run/"validation/gpu_loaded_mesh"
    evidence.mkdir(exist_ok=False)
    prior=dict(original_gpu_after_load=relative(old),cpu_on_saved_mesh=relative(cpu))
    print(json.dumps(prior),flush=True)
    with ng.TaskManager():
        gpu,result=solver.solve(mesh,fes,cfg,backend="gpu",initial=None,save=False,setup_backend="gpu-assembly")
    gpu.Save(str(evidence/"potential.sol"));write(evidence/"result.json",result)
    prior["gpu_on_saved_mesh"]=relative(gpu)
    points=np.load(run/"validation/cpu_stock/comparison_samples.npz")["points_mm"]
    gb=evaluate(field(mesh,gpu,cfg,inv),mesh,points);cb=evaluate(field(mesh,cpu,cfg,inv),mesh,points)
    diff=gpu.vec.FV().NumPy()-cpu.vec.FV().NumPy()
    mesh.ngmesh.Save(str(evidence/"second_save.vol"))
    second=ng.Mesh(str(evidence/"second_save.vol"));second_fes=ng.H1(second,order=2,dirichlet="outer")
    second_phi=ng.GridFunction(second_fes);second_phi.Load(str(evidence/"potential.sol"))
    second_a=solver.form(second,second_fes,cfg,inv)
    sr=second_phi.vec.CreateVector();sz=second_phi.vec.CreateVector();sz[:]=0
    sf=np.asarray(second_fes.FreeDofs(),dtype=bool)
    second_a.Apply(sz,sr);snorm=np.linalg.norm(sr.FV().NumPy()[sf])
    second_a.Apply(second_phi.vec,sr)
    prior["gpu_after_second_save_load"]=float(np.linalg.norm(sr.FV().NumPy()[sf])/snorm)
    volumes={name:float(ng.Integrate(1,mesh,definedon=mesh.Materials(name),order=22)) for name in mesh.GetMaterials()}
    original_info=read(run/"results/eval_0001/mesh_info.json")
    original_volumes=original_info.get("measured_volumes_m3",{})
    result=dict(native_residuals=prior,ndof=fes.ndof,curve_order=mesh.GetCurveOrder(),
        max_B_difference_T=float(np.max(np.linalg.norm(gb-cb,axis=1))),
        phi_relative_l2=float(np.linalg.norm(diff)/np.linalg.norm(cpu.vec.FV().NumPy())),
        original_volumes_m3=original_volumes,loaded_volumes_m3=volumes,
        original_mesh_info=original_info,
        GPU_solver_wall_s=result["solver_wall_s"],new_GPU_solves=1)
    write(evidence/"diagnosis.json",result)
    print(json.dumps(result),flush=True)
    return 0


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute",action="store_true")
    parser.add_argument("--cpu-check",type=Path)
    parser.add_argument("--diagnose-loaded-mesh",type=Path)
    parser.add_argument("--report",type=Path,default=ROOT/"gui/validation/gpu_curved_smoke_20261112.json")
    args=parser.parse_args()
    if args.cpu_check:
        raise SystemExit(cpu_check(args.cpu_check))
    if args.diagnose_loaded_mesh:
        raise SystemExit(diagnose_loaded_mesh(args.diagnose_loaded_mesh))
    if not args.execute:
        parser.error("Pass --execute explicitly to create a new bounded GPU/CPU validation.")
    raise SystemExit(execute(args.report))
