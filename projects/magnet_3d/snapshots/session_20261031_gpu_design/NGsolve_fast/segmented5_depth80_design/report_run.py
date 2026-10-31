"""Read-only numerical audit plus concise outputs; run on Windows for host timing."""
import argparse, csv, hashlib, json, math, os
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--name',required=True);args=p.parse_args()
assert os.name=='nt', 'Use Windows Python: NTFS host timestamps are authoritative'
PROJECT=Path(__file__).resolve().parents[1];R=PROJECT/'runs'/args.name
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

issues=[];manifest=read(R/'validation/code_manifest.json')
for name,expected in manifest.items():
    if sha(R/name)!=expected:issues.append('changed_code:'+name)
old=PROJECT/'runs/opt_reuse_gpu_20261030_v1'
oldmanifest=read(old/'validation/code_manifest.json')
for name,expected in oldmanifest.items():
    if sha(old/name)!=expected:issues.append('changed_previous_code:'+name)
sources=read(R/'validation/setup_source_manifest.json')['copied_sources']
for name,item in sources.items():
    if sha(Path(item['source']))!=item['sha256']:issues.append('changed_acceleration_source:'+name)
refs=read(R/'validation/reference_before.json')
if isinstance(refs,list):refs={q['path']:q['sha256'] for q in refs}
for name,expected in refs.items():
    if sha(PROJECT/name)!=expected:issues.append('changed_reference:'+name)
previous_files=read(R/'validation/previous_designs_before.json')
for name,expected in previous_files.items():
    if sha(PROJECT/name)!=expected:issues.append('changed_previous_design:'+name)
fields=[];gradients=[];workerfiles=0;excluded_failed=[]
disposition=read(R/'validation/optimization_failure_disposition.json') if (R/'validation/optimization_failure_disposition.json').exists() else dict(excluded_candidates=[])
expected_failed=set(disposition['excluded_candidates'])
for folder in [R/'baseline',*sorted((R/'evaluations').glob('*'))]:
    if not (folder/'fit_result.json').exists():
        if folder.name in expected_failed and (folder/'results/field/failure.json').exists():
            failure=read(folder/'results/field/failure.json')
            assert 'cuDSS requires numerically symmetric values' in failure['error']
            excluded_failed.append(folder.name)
            for name,expected in read(folder/'worker_code_manifest.json')['files'].items():
                workerfiles+=1
                if sha(folder/'code'/name)!=expected or sha(R/'code'/name)!=expected:
                    issues.append('failed_worker_code_mismatch:'+str(folder/name))
            continue
        issues.append('incomplete_candidate:'+str(folder));continue
    row=read(folder/'fit_result.json');fields.append(row)
    if row['nonlinear_residual']>=1e-12:issues.append('unconverged:'+str(folder))
    for name,expected in read(folder/'worker_code_manifest.json')['files'].items():
        workerfiles+=1
        if sha(folder/'code'/name)!=expected or sha(R/'code'/name)!=expected:
            issues.append('worker_code_mismatch:'+str(folder/name))
    if (folder/'gradient.json').exists():
        g=read(folder/'gradient.json');gradients.append(g)
        if not g['complete'] or len(g['gradients_per_radian']['J'])!=28:issues.append('bad_gradient:'+str(folder))
        if max(v['actual_relative_residual'] for v in g['linear'].values())>=1e-9:issues.append('adjoint_residual:'+str(folder))
    for fatal in folder.glob('ipc/*/fatal.json'):issues.append('worker_failure:'+str(fatal))
timing={}
for stage in ('initial','baseline','gradient','optimize'):
    a=R/'validation'/('stage_'+stage+'.begin');b=a.with_suffix('.end')
    timing[stage+'_s']=b.stat().st_mtime-a.stat().st_mtime
a=R/'independent_checks/validation.begin';b=a.with_suffix('.end')
timing['independent_checks_s']=b.stat().st_mtime-a.stat().st_mtime
result=read(R/'results/optimization_result.json');initial=read(R/'output/initial_evaluation_fixed_weight.json')['initial_metrics']
endpoint=read(R/'independent_checks/results.json');final=endpoint['checks']['cold'];p5=endpoint['checks']['p5']
validation=read(R/'validation/segmented_gradient_validation.json')
previous=PROJECT/'runs/opt_segment5_ellipsoid_20261031_v1'
old_initial=read(previous/'output/initial_evaluation_fixed_weight.json')['initial_metrics']
old_final=read(previous/'results/endpoint_cold/endpoint.json')
mapping=read(R/'validation/initial_mapping.json')
material_volumes={}
for label,path in [('60_initial',previous/'initial_evaluation/results/field/geometry.json'),('60_final',previous/'results/endpoint_cold/geometry.json'),('80_initial',R/'initial_evaluation/results/field/geometry.json'),('80_final',R/'results/endpoint_cold/geometry.json')]:
    v=read(path)['expected_volumes_m3']
    material_volumes[label]=dict(inner_mm3=sum(value for name,value in v.items() if name.startswith('mag_inner'))*1e9,
        outer_mm3=(v['mag_left']+v['mag_right'])*1e9,yoke_mm3=v['steel']*1e9)
comparison=[]
for label,segments,variables,volume,row in [('60_initial',5,28,19824,old_initial),('60_final',5,28,19824,old_final),('80_initial',5,28,26904,initial),('80_final',5,28,26904,final)]:
    comparison.append(dict(label=label,depth_mm=int(label.split('_')[0]),segments=segments,variables=variables,inner_volume_mm3=volume,outer_volume_mm3=48000 if label.startswith('60_') else 64000,yoke_volume_mm3=material_volumes[label]['yoke_mm3'],order=4,extent_mm=480.,
                          **{k:row[k] for k in ('mean_mT','total_RMS_ppm','residual_RMS_ppm','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','J','gradient_weight')}))
with (R/'output/comparison_60_vs_80.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(comparison[0]));w.writeheader();w.writerows(comparison)
write(R/'output/comparison_60_vs_80.json',dict(rows=comparison,physical_change=mapping,
      depth80_vs_depth60_final_J_reduction_percent=100*(1-final['J']/old_final['J']),
      caveat='Different magnet volume and initial geometry; this is not a pure degrees-of-freedom comparison.'))
audit=dict(passed=not issues,issues=issues,reference_files=len(refs),previous_code_files=len(oldmanifest),
           current_code_files=len(manifest),preserved_source_files=len(sources),preserved_previous_design_files=len(previous_files),worker_source_hashes_checked=workerfiles,
           stored_fields=len(fields),stored_gradients=len(gradients),excluded_unconverged_candidates=excluded_failed,
           numerical_failure_was_not_accepted=True,run_had_numerical_failure=bool(excluded_failed),
           maximum_nonlinear_residual=max(q['nonlinear_residual'] for q in fields),
           maximum_adjoint_true_residual=max(v['actual_relative_residual'] for g in gradients for v in g['linear'].values()),
           endpoint_accepted=endpoint['accepted'],new_gradient_checks_passed=validation['passed'])
write(R/'validation/final_audit.json',audit)
summary=dict(run=args.name,complete=not issues and endpoint['accepted'] and validation['passed'],
    completion_scope='Local result and independent checks completed; see termination for search status',
    optimization_ended_with_error=result['termination'].get('optimization_ended_with_error',False),
    optimizer_success=result['termination']['optimizer_success'],
    initial=initial,selected_p4=result['selected'],validated_cold_p4=final,validated_p5=p5,validated_outer=endpoint['checks']['outer'],termination=result['termination'],
    failure_diagnosis=read(R/'validation/failure_diagnosis.json') if (R/'validation/failure_diagnosis.json').exists() else None,
    iterations=result['iterations'],gradient_evaluations=result['gradient_evaluations'],depth60_vs_depth80=comparison,initial_mapping=mapping,material_volumes_mm3=material_volumes,
    comparison_conditions=dict(ROI='same uniform-volume ellipsoid 15x10x3 mm',order=4,scale=1.3,extent_mm=480.,
                              quadrature=[24,32,64],objective_weight_fixed=initial['gradient_weight']),
    timing_windows_host=timing,initial_to_final_p4=dict(
        composite_objective_reduction_percent=100*(1-final['J']/initial['J']),
        raw_RMS_reduction_percent=100*(1-final['total_RMS_ppm']/initial['total_RMS_ppm']),
        detrended_RMS_reduction_percent=100*(1-final['residual_RMS_ppm']/initial['residual_RMS_ppm'])),audit=audit,
    limitations=['Search stopped at trial28 by cuDSS symmetry guard; best27 independently validated. Root numerical cause not established; no tolerance/backend changes.',
                 'All solid depths increased: inner volume +35.7143%, outer and yoke +33.3333% at same angle; not a segmentation-count comparison',
                 'Local SLSQP result; global optimality and strict KKT not certified',
                 'Gradient magnitude 1 T/m is a soft preference, never a hard rejection',
                 'SLSQP gradients are local fixed-topology ALE derivatives; remesher is not differentiated',
                 'Elapsed times apply to this configuration and run, not a controlled CPU/GPU speed comparison'])
write(R/'output/FINAL_SUMMARY.json',summary)
text=f"""Five-segment depth80 magnet optimization: {args.name}
92 magnets, 28 angles. Inner15.2mm x5 +1mm x4 gaps; outer/yoke depth80mm.
Initial angles transferred exactly from 5-segment60mm best feasible.
Same ellipsoid full dimensions15x10x3mm, center(0,0,35)mm.
J = volume_mean(detrended_magnitude_residual**2)/mean_B**2 + lambda*norm(g)**2/(1T/m)**2.
lambda={initial['gradient_weight']:.16g}, fixed. Gradient1T/m is soft only.

Same p4/scale1.3/outer+-480mm/49152 volume points comparison:
"""
for row in comparison:
    text += f"{row['label']}: mean={row['mean_mT']:.6f}mT; rawRMS={row['total_RMS_ppm']:.3f}ppm; detrendedRMS={row['residual_RMS_ppm']:.3f}ppm; gradient={row['gradient_norm_T_m']:.6f}T/m; J={row['J']:.12g}\n"
text += f"""
Final minimum gap {final['minimum_gap_mm']:.9f}mm; yoke thickness {final['geometry_guard']['outer_remaining_thickness_mm']:.9f}mm.
Iterations {result['iterations']}; termination {result['termination']['reason']}.
Optimizer success {result['termination']['optimizer_success']}; global optimum and strict KKT not certified.
Independent cold/p5/outer/refined ROI accepted {endpoint['accepted']}; provenance audit {audit['passed']}.
Inner magnetic volume19824 to26904mm3 (+35.7143%); outer48000 to64000mm3 (+33.3333%).
Yoke volume increases33.3333% at same angle; its final shape also follows optimized main angle.
This is a depth/volume change, not a segment-count comparison.
Windows wall times: initial{timing['initial_s']:.2f}s; gradient checks{timing['gradient_s']/60:.2f}min; optimization{timing['optimize_s']/60:.2f}min; independent checks{timing['independent_checks_s']/60:.2f}min.
See FINAL_SUMMARY.json,comparison_60_vs_80.csv,angles.csv,metrics.csv,slice_*.npz.
Figures: field_sections.png,residual_sections.png,field_final_60_vs_80.png,residual_final_60_vs_80.png,geometry_3d.png.
Reproduction: ../../../segmented5_depth80_design/README.txt.
"""
(R/'output/RESULTS.txt').write_text(text,encoding='utf8')
print(json.dumps(dict(complete=summary['complete'],iterations=result['iterations'],timing=timing,
                     final_mean_mT=final['mean_mT'],final_gradient_T_m=final['gradient_norm_T_m'],audit=audit)))
assert summary['complete']
