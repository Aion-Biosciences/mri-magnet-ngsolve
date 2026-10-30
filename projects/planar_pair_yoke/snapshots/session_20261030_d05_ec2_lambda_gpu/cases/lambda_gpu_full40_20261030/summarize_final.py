"""Report measured stages and same-ROI numerical comparison after recovery."""
import csv,datetime,hashlib,json,pathlib,zipfile
L=pathlib.Path(__file__).resolve().parent;D=L/'recovered';N=D/'project/runs/lambda_gpu_full40_20261030';F=D/'full40_20261030'
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
v=read(N/'results/final_validation.json');opt=read(N/'results/optimization_result.json');summary=read(F/'optimization_summary.json')
assert read(L/'recovery_verification.json')['all_hashes_matched']
rows=[]
sources=[('original_start',read(N/'baseline/fit_result.json')),('after_first_3',read(N/'phase_archive/benchmark3/results/selected_candidate.json')),('raw_optimizer_endpoint',v['raw_optimizer_endpoint'])]+list(v['independent_checks'].items())
keys=['mean_mT','center_mT','gx_T_m','gz_T_m','residual_RMS_ppm','residual_RMS_mT','slope_RMS_ppm','slope_RMS_mT','total_RMS_ppm','total_RMS_mT','weighted_RMS_ppm','J','minimum_gap_mm','nonlinear_residual','DOF']
for label,row in sources:
 r=dict(label=label,**{k:row.get(k) for k in keys});r['weighted_RMS_mT']=row['weighted_RMS_ppm']*row['mean_mT']/1e6;r['outer_angle_deg']=row['angles10_deg'][-1];rows.append(r)
with (L/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
checks=v['independent_checks'];ref=checks['p5']
spread={k:max(float(x[k]) for x in checks.values())-min(float(x[k]) for x in checks.values()) for k in ['mean_mT','weighted_RMS_ppm','residual_RMS_ppm','total_RMS_ppm','gz_T_m']}
events=[json.loads(x) for x in (F/'pipeline_events.jsonl').read_text().splitlines() if x.strip()]
timings=[dict(stage=e['stage'].removesuffix('_finished'),seconds=e['seconds'],returncode=e['returncode']) for e in events if e['stage'].endswith('_finished')]
samples=[json.loads(x) for x in (F/'resource_samples.jsonl').read_text().splitlines() if x.strip()]
out=dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),physical_case='D05: main20x20mm, inner18, yoke12mm, depth60mm, central-plane ellipse15x3mm at z35mm, mean>=28mT, lambda=.4, strengths1',iterations=summary['total_iterations'],prior_iterations=3,continuation_iterations=opt['iterations'],accepted_callback_points=len(read(N/'results/history.json')),accepted_feasible_callback_points=sum(bool(r['mean_feasible']) for r in read(N/'results/history.json')),termination=opt['termination'],cold_p5_outer=checks,reference_for_maps='p5',validation_spread=spread,angle_change_from_optimizer_deg=v['angle_change_from_raw_deg'],restoration=v['validation_margin_restoration'],comparisons=rows,timings=timings,peak_RSS_GiB=max(x['peak_RSS_bytes'] for x in samples)/2**30,measured_peak_GPU_MiB=max(int(x['GPU_memory_MiB_util_percent'].split(',')[0]) for x in samples if x['GPU_memory_MiB_util_percent']),constraints_passed=v['all_mean_constraints_passed'],strict_KKT_certified=False,global_optimum_certified=False,instance_power_unchanged=True)
(L/'final_summary.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
with (L/'timing.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['stage','seconds','returncode']);w.writeheader();w.writerows(timings)
print(json.dumps({k:out[k] for k in ['iterations','continuation_iterations','accepted_feasible_callback_points','termination','validation_spread','angle_change_from_optimizer_deg','timings','peak_RSS_GiB','measured_peak_GPU_MiB']},indent=2))
