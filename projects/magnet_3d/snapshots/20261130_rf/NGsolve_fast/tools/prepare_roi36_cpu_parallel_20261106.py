"""Isolate ROI36 continuation; CPU thread policy is the sole acceleration change."""
from pathlib import Path
import ast,datetime,hashlib,json,shutil
R=Path(__file__).resolve().parents[1]
B=R/'runs/opt_rect5seg3_arc_outward45_depth70_roi40_deer_20261106_v1'
N=R/'runs/opt_rect5seg3_arc_outward45_depth70_roi36_cpupar_20261106_v1'
assert (N/'prepared.json').is_file() and not (N/'source/provenance.json').exists()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,d:p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(N/'source').mkdir(exist_ok=True)
for folder in ['code','inputs_2d']:shutil.copytree(B/folder,N/folder,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy2(B/'linux_python.sh',N/'linux_python.sh')
for name,dest in [('validation/initial_field.json','previous_initial_field.json'),('output/FINAL_SUMMARY.json','previous_roi40_summary.json'),
                  ('validation/preparation.json','previous_preparation.json'),('config/case3d.json','previous_initial_case3d.json')]:shutil.copy2(B/name,N/'source'/dest)
spec=read(B/'config/experiment.json')
for k in ['initial_J','initial_mean_mT']:spec.pop(k,None)
spec.update(provenance_source_run=str(B),run_id=N.name,status='CPU_thread_benchmark_preparation',worker_threads=1,
    max_accepted_iterations=30,numerical_validation_pending=True,shape_gradient_validation_pending=True,
    CPU_thread_candidates=[1,2,4],CPU_thread_selection_pending=True,ROI_center_z_mm=36.,
    acceleration_scope='NGSolve shared-memory CPU threads only; one worker and BLAS1. No new GPU residual/shape kernels, warm start, or reduced accuracy.')
write(N/'config/experiment.json',spec)
def edit(name,old,new):
 p=N/'code'/name;s=p.read_text(encoding='utf8');assert old in s,(name,old);p.write_text(s.replace(old,new),encoding='utf8')
edit('rect_design.py','z=40. if roi_z is None','z=36. if roi_z is None')
for name in ['candidate_api.py','optimize_outer6.py','validate_rect.py','validate_final.py','export_final_fields.py']:
 edit(name,'ng.SetNumThreads(1)',"__import__('runtime_threads').configure_ngsolve()")
edit('prepare_validate.py',"'max_accepted_iterations')","'max_accepted_iterations','CPU_thread_candidates','CPU_thread_selection_pending','ROI_center_z_mm','acceleration_scope')")
edit('prepare_validate.py',"model='rect5seg3_arc_outward45_depth70_ROI40'","model='rect5seg3_arc_outward45_depth70_ROI36_cpupar'")
edit('prepare_validate.py',"human_authorization='User approved outward4.5mm each side, start optimization and produce PDF;", "human_authorization='User requested ROI36 and CPU parallelism only; initial angles unchanged from prior all-left run;")
write(N/'source/provenance.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),base_run=str(B),
    change='ROI center40 to36mm only; no geometry/material/objective/constraints changes. CPU parallelism only.',
    initial='Original all-zero13 angles; all inner -x, outer alpha0deg. Previous final is not silently used as an optimizer warm start.',
    performance_benchmark='Same saved ROI40 selected mesh/case, cold FP64 field and all13 gradients at1/2/4 NGSolve threads sequentially; oneworker BLAS1.',
    validation='New ROI36 field, CPU/GPU tangent and mixed two-step Taylor. Prior independent CAD-remesh sensitivity evidence may be reused because geometric mapping is unchanged.',
    source_code_SHA256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (B/'code').glob('*') if p.is_file()},
    optimization_limit=30,Git_or_cloud=False))
for p in (N/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print(N)
