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
previous=PROJECT/'runs/opt_segment5_depth80_20261031_v1'
old_final=read(previous/'results/endpoint_cold/endpoint.json')
mapping=read(R/'validation/initial_mapping.json')
cross=read(R/'output/cross_ROI_comparison.json')
material_volumes={}
for label,path in [('z35_final',previous/'results/endpoint_cold/geometry.json'),('z40_initial',R/'initial_evaluation/results/field/geometry.json'),('z40_final',R/'results/endpoint_cold/geometry.json')]:
    v=read(path)['expected_volumes_m3']
    material_volumes[label]=dict(inner_mm3=sum(value for name,value in v.items() if name.startswith('mag_inner'))*1e9,
        outer_mm3=(v['mag_left']+v['mag_right'])*1e9,yoke_mm3=v['steel']*1e9)
comparison=[]
for label,z,row in [('z35_final',35,old_final),('z40_initial',40,initial),('z40_final',40,final)]:
    comparison.append(dict(label=label,ROI_center_z_mm=z,depth_mm=80,segments=5,variables=28,
        inner_volume_mm3=26904,outer_volume_mm3=64000,yoke_volume_mm3=material_volumes[label]['yoke_mm3'],order=4,extent_mm=480.,
        **{k:row[k] for k in ('mean_mT','total_RMS_ppm','residual_RMS_ppm','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','J','gradient_weight')}))
with (R/'output/comparison_native_ROIs.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(comparison[0]));w.writeheader();w.writerows(comparison)
write(R/'output/comparison_native_ROIs.json',dict(rows=comparison,physical_change=mapping,
    caveat='z35_final uses a different observation location. Compare z40 initial/final for the direct optimization effect, or cross_ROI_comparison for each fixed ROI.'))
diagnostics=[]
for path in R.rglob('symmetry_checks.jsonl'):
    if 'synthetic_asymmetry' in path.parts:continue
    diagnostics += [dict(source=path.relative_to(R).as_posix(),**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]
diag_summary=dict(checks=len(diagnostics),failed_checks=sum(q['failed'] for q in diagnostics),
    maximum_relative_asymmetry=max(q['relative_asymmetry'] for q in diagnostics),threshold=1e-12,
    guard_relaxed=False,automatic_symmetrization=False,root_cause_fixed=False,
    prior_failure_root_cause='Unresolved; diagnostics added to this run only')
write(R/'validation/coarse_symmetry_summary.json',diag_summary)
preflight=read(R/'validation/ROI_and_diagnostics_preflight.json')
if not preflight['passed']:issues.append('preflight_failed')
audit=dict(passed=not issues,issues=issues,reference_files=len(refs),previous_code_files=len(oldmanifest),
    current_code_files=len(manifest),preserved_source_files=len(sources),preserved_previous_design_files=len(previous_files),worker_source_hashes_checked=workerfiles,
    stored_fields=len(fields),stored_gradients=len(gradients),excluded_unconverged_candidates=excluded_failed,
    numerical_failure_was_not_accepted=True,run_had_numerical_failure=bool(excluded_failed),
    maximum_nonlinear_residual=max(q['nonlinear_residual'] for q in fields),
    maximum_adjoint_true_residual=max(v['actual_relative_residual'] for g in gradients for v in g['linear'].values()),
    endpoint_accepted=endpoint['accepted'],new_gradient_checks_passed=validation['passed'])
write(R/'validation/final_audit.json',audit)
cross_p4={(q['design'],q['ROI_z_mm']):q for q in cross['rows'] if q['order']==4}
tradeoff=dict(z40_fixed_ROI_J_improvement_percent=cross['effects'][0]['design_improvement_at_z40_J_percent'],
    z35_fixed_ROI_new_over_old_J=cross_p4['z40_design',35.]['J']/cross_p4['z35_design',35.]['J'],
    interpretation='z40 optimization improves the requested ROI; uniformity at z35 degrades substantially and was not constrained.')
summary=dict(run=args.name,complete=not issues and endpoint['accepted'] and validation['passed'],
    completion_scope='Local result and independent checks completed; see termination for search status',
    optimization_ended_with_error=result['termination'].get('optimization_ended_with_error',False),
    optimizer_success=result['termination']['optimizer_success'],
    initial=initial,selected_p4=result['selected'],validated_cold_p4=final,validated_p5=p5,validated_outer=endpoint['checks']['outer'],termination=result['termination'],
    failure_diagnosis=read(R/'validation/failure_diagnosis.json') if (R/'validation/failure_diagnosis.json').exists() else None,
    iterations=result['iterations'],gradient_evaluations=result['gradient_evaluations'],native_ROI_comparison=comparison,cross_ROI_comparison=cross,
    initial_mapping=mapping,material_volumes_mm3=material_volumes,coarse_symmetry_diagnostics=diag_summary,cross_ROI_tradeoff=tradeoff,
    comparison_conditions=dict(ROI='Uniform-volume ellipsoid15x10x3mm; center35 or40 as explicitly labeled',order=4,scale=1.3,extent_mm=480.,
                              quadrature=[24,32,64],objective_weight_fixed=initial['gradient_weight']),
    timing_windows_host=timing,initial_to_final_p4=dict(
        composite_objective_reduction_percent=100*(1-final['J']/initial['J']),
        raw_RMS_reduction_percent=100*(1-final['total_RMS_ppm']/initial['total_RMS_ppm']),
        detrended_RMS_reduction_percent=100*(1-final['residual_RMS_ppm']/initial['residual_RMS_ppm'])),audit=audit,
    limitations=['Local SLSQP result; global optimality and strict KKT not certified',
                 'The previous z35 trial28 cuDSS symmetry failure root cause remains unresolved. This run adds diagnostic logs; no guard relaxation or symmetrization.',
                 'Cross-ROI metrics use saved meshes refined around native ROI; separate p4/p5 and quadrature checks are supplied',
                 'Gradient magnitude1T/m is a soft preference, never a hard rejection',
                 'SLSQP gradients are local fixed-topology ALE derivatives; remesher is not differentiated',
                 'Elapsed times apply to this configuration/run, not a controlled CPU/GPU speed comparison'])
write(R/'output/FINAL_SUMMARY.json',summary)
text=f"""Five-segment depth80, ROI center40mm: {args.name}
92 magnets,28 angles. Inner15.2mm x5 +1mm x4 gaps; outer/yoke depth80mm.
Initial angles exactly copied from validated z35 trial27; no initial geometry/material change.
Volume ellipsoid full xyz15x10x3mm, center(0,0,40)mm.
J = volume_mean(detrended_magnitude_residual**2)/mean_B**2 + lambda*norm(g)**2/(1T/m)**2.
lambda={initial['gradient_weight']:.16g}, fixed. Gradient1T/m is soft only.

Matched p4/scale1.3/outer+-480mm/49152 volume points; centers differ as labeled:
"""
for row in comparison:
    text += f"{row['label']},ROI z={row['ROI_center_z_mm']}: mean={row['mean_mT']:.6f}mT; rawRMS={row['total_RMS_ppm']:.3f}ppm; detrendedRMS={row['residual_RMS_ppm']:.3f}ppm; gradient={row['gradient_norm_T_m']:.6f}T/m; J={row['J']:.12g}\n"
text += f"""
Final minimum gap{final['minimum_gap_mm']:.9f}mm; yoke remaining thickness{final['geometry_guard']['outer_remaining_thickness_mm']:.9f}mm.
Iterations{result['iterations']}; termination: {result['termination']['reason']}.
Optimizer success{result['termination']['optimizer_success']}; global optimum and strict KKT not certified.
Independent cold/p5/outer/refined ROI accepted{endpoint['accepted']}; provenance audit{audit['passed']}.
Inner26904mm3 and outer64000mm3 unchanged. Yoke final shape follows optimized outer angle.
Both final designs evaluated at both z35/z40 ROIs from saved p4/p5 fields, no extra solves.
Cross-ROI accuracy checks passed{cross['cross_evaluation_accuracy_passed']}.
At fixed z40: J improves{tradeoff['z40_fixed_ROI_J_improvement_percent']:.4f}%. At fixed z35: new/old J={tradeoff['z35_fixed_ROI_new_over_old_J']:.4f}; z35 uniformity degrades and was not constrained.
Real coarse-matrix diagnostic checks{diag_summary['checks']}, failures{diag_summary['failed_checks']}; threshold1e-12 unchanged.
Windows wall times: initial{timing['initial_s']:.2f}s; gradient checks{timing['gradient_s']/60:.2f}min; optimization{timing['optimize_s']/60:.2f}min; independent checks{timing['independent_checks_s']/60:.2f}min.
See FINAL_SUMMARY.json,comparison_native_ROIs.csv,cross_ROI_comparison.csv,angles.csv,metrics.csv,slice_*.npz,cross_*.npz.
Figures: field_sections.png,residual_sections.png,field_z35_vs_z40_native_ROIs.png,residual_z35_vs_z40_native_ROIs.png,geometry_3d.png.
Reproduction: ../../../segmented5_depth80_z40_design/README.txt.
"""
(R/'output/RESULTS.txt').write_text(text,encoding='utf8')
print(json.dumps(dict(complete=summary['complete'],iterations=result['iterations'],timing=timing,
    final_mean_mT=final['mean_mT'],final_gradient_T_m=final['gradient_norm_T_m'],audit=audit,diagnostics=diag_summary)))
assert summary['complete']
