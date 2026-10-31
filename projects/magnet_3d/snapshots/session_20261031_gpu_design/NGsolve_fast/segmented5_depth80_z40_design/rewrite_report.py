"""One-time adaptation of local audit/report to the ROI-shift experiment."""
from pathlib import Path
p=Path(__file__).with_name('report_run.py');s=p.read_text()
start=s.index("previous=PROJECT/'runs/opt_segment5_ellipsoid")
end=s.index('\naudit=dict(',start)
s=s[:start]+'''previous=PROJECT/'runs/opt_segment5_depth80_20261031_v1'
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
''' +s[end:]
start=s.index('\nsummary=dict(')+1
s=s[:start]+'''summary=dict(run=args.name,complete=not issues and endpoint['accepted'] and validation['passed'],
    completion_scope='Local result and independent checks completed; see termination for search status',
    optimization_ended_with_error=result['termination'].get('optimization_ended_with_error',False),
    optimizer_success=result['termination']['optimizer_success'],
    initial=initial,selected_p4=result['selected'],validated_cold_p4=final,validated_p5=p5,validated_outer=endpoint['checks']['outer'],termination=result['termination'],
    failure_diagnosis=read(R/'validation/failure_diagnosis.json') if (R/'validation/failure_diagnosis.json').exists() else None,
    iterations=result['iterations'],gradient_evaluations=result['gradient_evaluations'],native_ROI_comparison=comparison,cross_ROI_comparison=cross,
    initial_mapping=mapping,material_volumes_mm3=material_volumes,coarse_symmetry_diagnostics=diag_summary,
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
    text += f"{row['label']},ROI z={row['ROI_center_z_mm']}: mean={row['mean_mT']:.6f}mT; rawRMS={row['total_RMS_ppm']:.3f}ppm; detrendedRMS={row['residual_RMS_ppm']:.3f}ppm; gradient={row['gradient_norm_T_m']:.6f}T/m; J={row['J']:.12g}\\n"
text += f"""
Final minimum gap{final['minimum_gap_mm']:.9f}mm; yoke remaining thickness{final['geometry_guard']['outer_remaining_thickness_mm']:.9f}mm.
Iterations{result['iterations']}; termination: {result['termination']['reason']}.
Optimizer success{result['termination']['optimizer_success']}; global optimum and strict KKT not certified.
Independent cold/p5/outer/refined ROI accepted{endpoint['accepted']}; provenance audit{audit['passed']}.
Inner26904mm3 and outer64000mm3 unchanged. Yoke final shape follows optimized outer angle.
Both final designs evaluated at both z35/z40 ROIs from saved p4/p5 fields, no extra solves.
Cross-ROI accuracy checks passed{cross['cross_evaluation_accuracy_passed']}.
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
'''
p.write_text(s)
