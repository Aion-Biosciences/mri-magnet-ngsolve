import datetime,shutil
cases=['base','refined','expanded'];results={};states={}
for c in cases:
 state=json.loads((B/'job_states'/('validation_restored_'+c+'.json')).read_text());assert state['stage']=='complete',state
 states[c]=state;results[c]=json.loads((B/'runs'/('validation_restored_'+c)/'results'/('validation_'+c+'.json')).read_text())
assert all(r['mean_B_T']>=.040 and r['strength_constraints_passed'] for r in results.values())
summary=json.loads((B/'COMPUTATION_SUMMARY.json').read_text());shutil.copy2(B/'COMPUTATION_SUMMARY.json',B/'COMPUTATION_SUMMARY_BEFORE_RESTORATION.json')
ends=[datetime.datetime.fromisoformat(x['UTC']) for x in states.values()];starts=[e-datetime.timedelta(seconds=x['external_s']) for e,x in zip(ends,states.values())]
end=max(ends);summary.update(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage='restored_validation_complete_review_pending',mean_constraints_all_pass=True,optimization_validation_end_UTC=end.isoformat(),optimization_validation_criticalpath_s=(end-datetime.datetime.fromisoformat(summary['optimization_validation_start_UTC'])).total_seconds(),restoration_applied=True,validation_source_prefix='validation_restored_',results={c:{k:r[k] for k in ['mean_B_T','RMS_ppm','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','gx_T_per_m','gz_T_per_m','validation_wall_s']} for c,r in results.items()})
(B/'COMPUTATION_SUMMARY.json').write_text(json.dumps(summary,indent=2)+'\n')
timing=json.loads((B/'timing_stages.json').read_text());timing.append(dict(stage='feasibility_restoration_and_three_parallel_revalidation',start_UTC=json.loads((B/'FEASIBILITY_RESTORATION.json').read_text())['UTC'],end_UTC=end.isoformat(),elapsed_s=(end-datetime.datetime.fromisoformat(json.loads((B/'FEASIBILITY_RESTORATION.json').read_text())['UTC'])).total_seconds(),concurrency=3,threads_per_job=8))
(B/'timing_stages.json').write_text(json.dumps(timing,indent=2)+'\n');print(json.dumps(summary,indent=2))
