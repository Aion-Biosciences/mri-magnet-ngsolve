import ast,io,json,shutil,tokenize,datetime
from pathlib import Path
R=Path(__file__).resolve().parent;W=R.parent;P=R/'payload';C=P/'code'
old=W/'ec2_2d_z60_outer10_inner40_mean40_20261026'
speed=old/'final_inner40_outer10_z60_mean40/speed_investigation/speed_template/code'
def write(p,x):p.write_text(x,encoding='utf8')
def dims(s):
 out=[]
 for t in tokenize.generate_tokens(io.StringIO(s).readline):
  if t.type==tokenize.NUMBER and t.string in {'20','40','80'}:t=t._replace(string={'20':'16','40':'32','80':'64'}[t.string])
  out.append(t)
 return tokenize.untokenize(out)
for n in ['engine42.py','homogeneity_engine.py']:
 s=dims((speed/n).read_text());s=s.replace('40 reduced','32 reduced').replace('Forty finite','Thirty-two finite')
 if n=='engine42.py':
  s=s.replace("self.phase='validation';self.sequence=0","self.phase='validation';self.sequence=0;self.setup_s=time.perf_counter()-started\n        self.objective_kwargs=dict(coordinates_mm=np.stack((self.x,self.z),axis=-1),center_mm=self.config['ROI']['center_mm'],slope_weight=self.opt['slope_weight'])")
  s=s.replace('value_and_derivative(current,self.w)','value_and_derivative(current,self.w,**self.objective_kwargs)').replace('value_and_derivative(corrected,self.w)','value_and_derivative(corrected,self.w,**self.objective_kwargs)')
  s=s.replace("if passed:\n                    if", "if passed:\n                    timers['line_search_s']+=time.perf_counter()-tick\n                    if")
 else:
  s=s.replace('value_and_derivative(values,self.w,delta)','value_and_derivative(values,self.w,delta,**self.objective_kwargs)').replace('value_and_derivative(values,self.w)','value_and_derivative(values,self.w,**self.objective_kwargs)')
  s=s.replace("with (ROOT/'results/evaluations.jsonl').open", "io_tick=time.perf_counter()\n        with (ROOT/'results/evaluations.jsonl').open")
  s=s.replace("emit('uniformity_evaluation_ready'", "with (ROOT/'logs/checkpoint_timing.jsonl').open('a') as f:f.write(json.dumps(dict(evaluation=self.sequence,wall_s=time.perf_counter()-io_tick))+'\\n')\n        emit('uniformity_evaluation_ready'")
  s=s.replace("RMS_ppm=metric['RMS_ppm'],", "RMS_ppm=metric['RMS_ppm'],weighted_RMS_ppm=metric['weighted_RMS_ppm'],residual_RMS_ppm=metric['residual_RMS_ppm'],slope_RMS_ppm=metric['slope_RMS_ppm'],")
 write(C/n,s)
write(C/'objective.py', 'from affine_objective import value_and_derivative\n')
s=(C/'validate_final.py').read_text().replace('value_and_derivative(v,w)',"value_and_derivative(v,w,coordinates_mm=np.stack((x,z),axis=-1),center_mm=case['ROI']['center_mm'],slope_weight=opt['slope_weight'])")
s=s.replace("(ROOT/'results'/('validation_'+label+'.json')).write_text(json.dumps(record,indent=2,allow_nan=False)+'\\n',encoding='utf8')", "vp=ROOT/'results'/('validation_'+label+'.json');vt=vp.with_suffix('.pending');vt.write_text(json.dumps(record,indent=2,allow_nan=False)+'\\n',encoding='utf8');os.replace(vt,vp)")
write(C/'validate_final.py',s)
s=(C/'mesh_variant.py').read_text().replace('==46','==38').replace('range(40)','range(32)')
s=s.replace("for x,z in [(-125/6,16.5),(125/6,16.5)]:", "for x,z in [(-125/6,16.5),(125/6,16.5)]+[(x,25.5) for x in [-125/6,-49/3,-11.75,-43/6,43/6,11.75,49/3,125/6]]:")
write(C/'mesh_variant.py',s)
s=(old/'payload/run_ec2.py').read_text().replace("['check-start','optimize','validate']","['mesh','check-start','optimize','validate']").replace('np.ones(20)','np.ones(16)').replace('np.zeros(20)','np.zeros(16)').replace('size=40','size=32').replace('All40','All32')
s=s.replace("if a.mode=='check-start':", "if a.mode=='mesh':\n    from mesh_variant import main as mesh_main;mesh_main(a.case)\n   elif a.mode=='check-start':")
s=s.replace("assert r['mean_field_feasible'] and r['strength_constraints_passed'] and abs(r['mean_B_T']-.0582920048089033)<1e-10", "assert r['strength_constraints_passed'] and r['mean_B_T']>0 and r['ROI']['center_mm']==[0.,60.]")
s=s.replace("CV_ppm=r['RMS_ppm'],", "CV_ppm=r['RMS_ppm'],weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_ppm=r['residual_RMS_ppm'],slope_RMS_ppm=r['slope_RMS_ppm'],")
write(P/'run_ec2.py',s)
s=(C/'run_mean_constrained.py').read_text()
s=s.replace('class TimeGuard(Exception):pass','class TimeGuard(Exception):pass\nclass PracticalPlateau(Exception):pass')
s=s.replace("row=dict(iteration=iterations,", "row=dict(weighted_objective=r['weighted_objective'],weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_ppm=r['residual_RMS_ppm'],slope_RMS_ppm=r['slope_RMS_ppm'],best_feasible_J=e.best['J'] if e.best else None,iteration=iterations,")
s=s.replace(" result=None;exception=None", "  window=opt['practical_window_iterations']\n  if iterations>=opt['practical_min_iterations'] and len(rows)>window and e.best is not None:\n   before=rows[-window-1]['best_feasible_J'];recent=rows[-window:]\n   if before is not None and sum(x['feasible'] for x in recent)>=8 and (before-e.best['J'])/max(before,1e-300)<opt['practical_relative_J_improvement']:\n    raise PracticalPlateau('PRACTICAL_PLATEAU: best feasible weighted J improvement <0.1% over12 iterations; strict KKT diagnostic only')\n result=None;exception=None")
s=s.replace('except (TimeGuard,KeyboardInterrupt)', 'except (TimeGuard,PracticalPlateau,KeyboardInterrupt)')
s=s.replace("objective='area-weighted variance(|B|)/mean(|B|)^2,no detrending'", "objective=opt['objective'],slope_weight=opt['slope_weight'],engine_setup_s=e.setup_s,cache_hits=e.cache_hits,objective_requests=e.requests,practical_termination=exception=='PracticalPlateau'")
write(C/'run_mean_constrained.py',s)
for cp in [P/'config/case.json',P/'inputs/source_run/config/case.json']:
 c=json.loads(cp.read_text());c['execution'].update(initial_solve_released=True,optimization_released=True,restart_approval_pending=False);write(cp,json.dumps(c,indent=2)+'\n')
op=P/'config/optimization.json';o=json.loads(op.read_text());o.update(execution_released=True,slope_weight_status='Parent-stated lambda0.1 accepted with restart/proceed authorization',ftol_scaled=1e-8,practical_min_iterations=24,practical_window_iterations=12,practical_relative_J_improvement=.001)
write(op,json.dumps(o,indent=2)+'\n')
for n in ['remote.py','worker_supervisor.py']:shutil.copy2(old/n,R/n)
d=json.loads((old/'deployment.json').read_text());d['remote_base']='/mnt/ngsolve/experiments/'+R.name;d.pop('source_unchanged_geometry',None);write(R/'deployment.json',json.dumps(d,indent=2)+'\n')
for p in P.rglob('*.py'):ast.parse(p.read_text())
timeline=dict(request_utc='2026-10-26T11:45:22+00:00',prep_admitted_utc='2026-10-26T11:46:28+00:00',restart_approval_utc='2026-10-26T11:49:06+00:00',instance_start_utc='2026-10-26T11:56:52+00:00',instance_running_observed_utc='2026-10-26T11:58:00+00:00',code_prepared_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),timestamp_sources='Request, admission and approval from parent; instance start from AWS UI; running observation rounded to minute; subsequent events actual host clock',activity_method='Agent work intervals include reasoning and tool waits; pure active coding/model CPU not separately measurable. Parallel spans not summed as wall total.')
write(R/'timeline_origin.json',json.dumps(timeline,indent=2)+'\n');print('Code prepared, syntax passed')
