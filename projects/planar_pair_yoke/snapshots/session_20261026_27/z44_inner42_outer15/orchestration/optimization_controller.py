"""Start authorized feasible continuation only after all benchmark consistency gates."""
import json,os,shutil,subprocess,time
from pathlib import Path
from worker_supervisor import dump,utc
B=Path(__file__).resolve().parent;D=json.loads((B/'deployment.json').read_text());OLD=Path(D['existing_environment'])
def load(p):return json.loads(p.read_text())
def main():
 status=B/'optimization_controller_status.json';assert not status.exists();started=time.monotonic()
 try:
  while True:
   p=B/'benchmark_status.json';bench=load(p) if p.exists() else {}
   if bench.get('stage')=='failed':raise RuntimeError('Benchmark failed; optimizer not started')
   if bench.get('stage')=='complete':break
   if time.monotonic()-started>7500:raise RuntimeError('Benchmark wait watchdog')
   dump(status,{'UTC':utc(),'stage':'waiting_for_verified_thread_selection','PID':os.getpid(),'optimizer_started':False});time.sleep(5)
  T=bench['selected_threads'];assert all(x['numerical_equivalence_passed'] for x in bench['results'])
  job=B/'runs/optimization';shutil.copytree(B/'template',job)
  for row in bench['results']:
   for p in (B/'runs'/('check_t'+str(row['threads']))/'results').glob('start_check_*.json'):shutil.copy2(p,job/'results'/p.name)
  cfg=load(job/'config/optimization.json');before=dict(cfg)
  cfg.update(max_iterations=200,time_guard_seconds=21600,independent_continuation_iteration_cap=200,
   continuation_start='Exact completed Deer checkpoint:31 accepted iterations/33 evaluations; L-BFGS memory reset',
   solver_resource_policy='Measured NGSolve threads '+str(T)+'; BLAS/OMP1; Linux nice5; fixed physical CPU affinity')
  assert cfg['gtol_scaled']==1e-6 and cfg['ftol_scaled']==1e-11 and cfg['nonlinear_relative_residual']==2e-14
  assert cfg['initial_parameters']==before['initial_parameters'] and cfg['mean_field_lower_bound_T'] is None
  dump(job/'config/optimization.json',cfg)
  dump(B/'optimization_run_plan.json',{'UTC':utc(),'threads':T,'max_iterations':200,'evaluation_boundary_time_guard_s':21600,'external_guard_s':25200,
   'initial_parameters_unchanged':True,'objective_material_ROI_bounds_and_tolerances_unchanged':True,
   'stop_interpretation':'A resource/iteration cap is not convergence. Review solver status and independently recomputed projected gradient.',
   'config_before':before,'config_after':cfg})
  with (B/'logs/optimization_supervisor.log').open('xb') as f:
   p=subprocess.Popen([str(OLD/'env/bin/python'),'-B',str(B/'worker_supervisor.py'),'--name','optimization','--mode','optimize','--threads',str(T),'--timeout','25200','--prepared'],cwd=B,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
   while p.poll() is None:
    dump(status,{'UTC':utc(),'stage':'optimization_running','PID':os.getpid(),'supervisor_PID':p.pid,'threads':T,'optimizer_started':True,'elapsed_controller_s':time.monotonic()-started})
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:pass
  if p.returncode:raise RuntimeError('Optimization supervisor failed; retain checkpoint and inspect')
  r=load(job/'results/optimizer_result.json')
  dump(status,{'UTC':utc(),'stage':'optimizer_returned_validation_pending','optimizer_started':True,'solver_success':r['solver_success'],'stop_reason':r['stop_reason'],
   'iterations':r['callback_iterations'],'CV_ppm':r['best_feasible']['RMS_ppm'],'mean_mT':r['best_feasible']['mean_B_T']*1000,
   'projected_gradient':r['projected_polar_gradient_inf_scaled'],'next':'Review stopping status, then independent cold/refined/expanded validation. No shutdown.'})
 except BaseException as e:dump(status,{'UTC':utc(),'stage':'blocked_or_failed','error':repr(e)});raise
if __name__=='__main__':main()
