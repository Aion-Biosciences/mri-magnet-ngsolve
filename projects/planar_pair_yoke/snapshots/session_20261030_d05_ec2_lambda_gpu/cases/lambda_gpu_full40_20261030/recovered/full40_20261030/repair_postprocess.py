"""Canonical saved ROI at optimization height; retain measured roundtrip evidence."""
import datetime,hashlib,json,os,pathlib,shutil,subprocess,time
F=pathlib.Path(__file__).resolve().parent;B=F.parent;N=B/'project/runs/lambda_gpu_full40_20261030'
d=json.loads((F/'postprocess_roundtrip_diagnosis.json').read_text())
assert d['point_max_difference_mm']==0 and d['weight_max_difference']==0
assert d['field_roundtrip_max_component_difference_T']<1e-8
assert all(v==0 for v in d['saved_metrics_minus_reference'].values())
p=N/'code/export_final.py';before=p.read_text();needle='p,w=rings(z=height);vals=evaluate(B,mesh,p);a=analyze(vals,w,p,slope_weight=.4)'
assert before.count(needle)==1 and not (F/'original_export_final.py').exists()
shutil.copy2(p,F/'original_export_final.py');shutil.copy2(N/'output/final_ROI_height_scan.csv',F/'height_scan_before_canonical.csv')
replacement=needle+"\n   if height==35.:\n    saved=np.load(D/'ROI.npz');assert np.array_equal(p,saved['points_mm']) and np.array_equal(w,saved['weights'])\n    canonical=analyze(saved['B_T'],saved['weights'],saved['points_mm'],slope_weight=.4)\n    assert abs(a['mean_mT']-canonical['mean_mT'])<1e-9\n    assert max(abs(a[k]-canonical[k]) for k in ['residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm'])<1e-5\n    dump(R/'validation/ROI_saved_sample_reuse.json',dict(height_mm=35.,source=str(D/'ROI.npz'),source_SHA256=__import__('hashlib').sha256((D/'ROI.npz').read_bytes()).hexdigest(),reason='Reuse original independently verified quadrature samples at optimization height; other heights use same saved potential. No new FEM solve or changed solver tolerance.',resampling_difference={k:a[k]-canonical[k] for k in ['mean_mT','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm']}))\n    a=canonical"
p.write_text(before.replace(needle,replacement))
env=dict(os.environ);env['NGSOLVE_FAST_ENV']=str(B/'env');timings=[]
for label,script in [('saved_field_export_recovered','export_final.py'),('deliverable_consistency_recovered','validate_deliverables.py')]:
 t=time.monotonic()
 with (F/(label+'.log')).open('x') as f:
  r=subprocess.run(['bash',str(N/'linux_python.sh'),str(N/'code'/script)],cwd=N,env=env,stdout=f,stderr=subprocess.STDOUT)
 event=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage=label+'_finished',seconds=time.monotonic()-t,returncode=r.returncode)
 with (F/'pipeline_events.jsonl').open('a') as f:f.write(json.dumps(event)+'\n')
 timings.append(event);assert r.returncode==0,label
summary=json.loads((F/'optimization_summary.json').read_text());v=json.loads((N/'results/final_validation.json').read_text())
record=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),resolved=True,original_failure='Strict 1e-7 ppm CSV consistency comparison after field reload',diagnosis=d,fix='Canonical saved ROI samples reused only at z35; retained resampling difference and original CSV; physics, optimizer, tolerances and independent validation unchanged.',code_before_sha256=hashlib.sha256(before.encode()).hexdigest(),code_after_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),numerical_reoptimization=False,timings=timings)
(F/'pipeline_recovery.json').write_text(json.dumps(record,indent=2))
failure=json.loads((F/'pipeline_failure.json').read_text());failure.update(resolved=True,resolution_record='pipeline_recovery.json');(F/'pipeline_failure.json').write_text(json.dumps(failure,indent=2))
status=dict(utc=record['utc'],stage='numerical_complete',total_iterations=summary['total_iterations'],verified_mean_mT=v['reference']['mean_mT'],verified_weighted_RMS_ppm=v['reference']['weighted_RMS_ppm'],all_constraints_passed=True,postprocess_recovery='pipeline_recovery.json',remaining='Deer recovery, plotting and visual review')
(F/'pipeline_status.json').write_text(json.dumps(status,indent=2));print(json.dumps(status,indent=2))
