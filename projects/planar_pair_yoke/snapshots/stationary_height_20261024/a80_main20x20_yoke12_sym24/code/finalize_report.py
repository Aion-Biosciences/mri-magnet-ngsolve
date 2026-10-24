"""Summarize saved results and hash artifacts. No FEM solve or optimization."""
from pathlib import Path
import json,csv,hashlib,datetime,ast
import numpy as np
R=Path(__file__).resolve().parents[1]
def read(s):return json.loads((R/s).read_text(encoding='utf-8'))
def save(s,o):(R/s).write_text(json.dumps(o,indent=2,ensure_ascii=False),encoding='utf-8')
def main():
    trial=read('config/trial.json');case=read('config/case.json');opt=read('results/optimizer_result.json')
    best=read('checkpoints/best.json');init=read('results/initial_objective.json');diag=read('results/initial_diagnosis.json');deriv=read('results/gradient_validation.json');cal=read('results/preoptimization_calibration.json')
    projection=read('results/final_bound_projection.json')
    initial_extra=read('results/initial_reference_diagnostics.json')
    prev=read('inputs/previous_results_summary.json');val={n:read(f'results/final_validation_{n}.json') for n in ['base','mesh_refined','boundary_expanded']}
    tol=np.array(trial['provisional_physical_gradient_tolerance_T_per_mm'])
    native_pass=all(np.all(abs(np.array(v['native_central_differences'][0]['gradient_T_per_mm']))<=tol) for v in val.values())
    recovered_pass=all(np.all(abs(np.array(c['gradient_T_per_mm']))<=tol) for v in val.values() for c in v['recovery_checks'])
    tests=[]
    for name,v in val.items():
        rec=v['cold'];g=np.array(v['native_central_differences'][0]['gradient_T_per_mm']);h=np.array(rec['hessian_T_per_mm2']);root=v['recovery_checks'][0]['local_2d_stationary_xz_mm']
        tests.append(dict(name=name,ndof=rec['source_state_record']['ndof'],center_mT=rec['B_native_T']*1000,gradient_h025_uT_per_mm=(g*1e6).tolist(),recovered_gradient_uT_per_mm=(np.array(rec['gradient_T_per_mm'])*1e6).tolist(),local_root_xz_mm=root,
            center_delta_uT=(rec['B_native_T']-val['base']['cold']['B_native_T'])*1e6,local_root_dz_mm=root[1]-val['base']['recovery_checks'][0]['local_2d_stationary_xz_mm'][1],
            hessian_T_per_mm2=h.tolist(),native_passed=bool(np.all(abs(g)<=tol)),Newton_updates=rec['source_state_record']['state_solve']['Newton_updates'],residual=rec['source_state_record']['state_solve']['final_relative_residual'],total_s=v['total_s']))
    events=[json.loads(x) for x in (R/'logs/events.jsonl').read_text().splitlines() if x.strip()]
    begin=opt['initial']['source_state_record']['utc'];end=next(x['utc'] for x in reversed(events) if x['event']=='trial_optimizer_complete')
    measured=[x for x in events if x['event']=='height_state_ready' and begin<=x['utc']<=end]
    timing=dict(initial_total_s=diag['total_s'],initial_mesh_s=diag['mesh_s'],initial_nonlinear_s=diag['initial']['source_state_record']['state_solve']['wall_s'],gradient_validation_and_calibration_s=deriv['elapsed_s'],optimizer_total_s=opt['elapsed_s'],optimizer_nonlinear_s=sum(x['nonlinear_s'] for x in measured),optimizer_sensitivity_s=sum(x['sensitivity_s'] for x in measured))
    timing['post_optimizer_bound_projection_s']=projection['elapsed_s']
    timing['initial_saved_state_ROI_and_steel_s']=initial_extra['elapsed_s']
    timing['optimizer_other_s']=timing['optimizer_total_s']-timing['optimizer_nonlinear_s']-timing['optimizer_sensitivity_s']
    for name,v in val.items():timing[f'final_{name}_checks_s']=v['total_s']
    for name in ['mesh_refined','boundary_expanded']:timing[f'{name}_generation_s']=read(f'meshes/{name}/mesh_metadata.json')['mesh_s']
    figures=read('results/summary.json');timing['figures_and_PDF_s']=sum(json.loads(line)['elapsed_s'] for line in (R/'results/render_history.jsonl').read_text().splitlines() if line.strip());timing['final_figure_pass_s']=json.loads((R/'results/render_history.jsonl').read_text().splitlines()[-1])['elapsed_s'];timing['local_profile_PNG_from_CSV_s']=read('results/local_plot_timing.json')['elapsed_s']
    timing['geometry_label_plot_s']=read('results/geometry_label_plot_timing.json')['elapsed_s']
    timing['previous_comparison_PNG_s']=read('results/comparison_plot_timing.json')['elapsed_s']
    timing['independent_PDF_render_s']=sum(json.loads(line)['elapsed_s'] for line in (R/'results/pdf_rendering_history.jsonl').read_text().splitlines() if line.strip())
    top_level_time_keys=['post_optimizer_bound_projection_s','initial_total_s','initial_saved_state_ROI_and_steel_s','gradient_validation_and_calibration_s','optimizer_total_s','final_base_checks_s','final_mesh_refined_checks_s','final_boundary_expanded_checks_s','mesh_refined_generation_s','boundary_expanded_generation_s','figures_and_PDF_s','local_profile_PNG_from_CSV_s','independent_PDF_render_s','previous_comparison_PNG_s','geometry_label_plot_s']
    accounted_time=sum(timing[k] for k in top_level_time_keys)
    opt['independent_final_validation_pending']=False;save('results/optimizer_result.json',opt)
    summary=dict(previous_A80_yoke8_upper70=prev['final'],initial=init,final=best,optimizer=opt,total_SLSQP_iterations=opt['total_accepted_callbacks'],independent_validations=tests,
        native_h025_all_passed=native_pass,recovery_variations_all_passed=recovered_pass,physical_gradient_tolerance_T_per_mm=tol.tolist(),final_reference_ROI=val['base']['ROI_metrics'][1],refined_reference_ROI=val['mesh_refined']['ROI_metrics'][1],expanded_boundary_reference_ROI=val['boundary_expanded']['ROI_metrics'][1],initial_reference_ROI=figures['initial_reference_ROI'],timing_s=timing,
        upper_window_censored=best['z_mm']>=70-1e-6,search_bounds_mm=[10,70],global_maximum_proven=False,continuum_exact_point_constraint_proven=False,new_push=False,external_transfer=False,final_checks_completed=True,derivative_validation=deriv,geometry_fixed_during_optimization=True,geometry_changed_from_yoke8=True,figure_and_report_s=timing['figures_and_PDF_s'])
    summary['post_optimizer_bound_projection']=projection
    summary['projection_execution_note']=read('results/projection_execution_note.json')
    summary['optimizer_and_projection_state_evaluations']=opt['state_evaluations']+projection['additional_state_evaluations']
    summary['initial_reference_diagnostics']=initial_extra
    summary['previous_yoke8_timing_s']=prev['timing_s']
    summary['only_physical_change']='Yoke thickness8->12mm; top fixed atz0. All magnets, pairing, material, numerical tolerances and objective unchanged.'
    summary['warm_vs_cold_center_delta_T']=best['B_native_T']-val['base']['cold']['B_native_T']
    initial_metric_deltas={key:figures['initial_reference_ROI'][key]-initial_extra['records'][1]['ROI'][key] for key in ['center_Bmag_T','ROI_mean_Bmag_T','ROI_RMS_mean_ppm']}
    assert abs(initial_metric_deltas['ROI_RMS_mean_ppm'])<1e-6 and abs(initial_metric_deltas['ROI_mean_Bmag_T'])<1e-12
    summary['initial_saved_state_metric_crosscheck']=initial_metric_deltas
    summary['pair_map']=case['symmetry']['pairs']
    summary['final_pair_angles_deg']=best['pair_angles_deg'];summary['final_pair_strengths']=best['pair_strengths']
    summary['full_domain_FEM']=True;summary['only_vertical_gradient_constrained']=True
    summary['FEM_field_symmetrized']=False
    summary['field_symmetry']={n:v['field_symmetry'] for n,v in val.items()}
    summary['height_gain_over_previous_mm']=best['z_mm']-prev['final']['z_mm']
    summary['strengths_at_upper_bound_indices_1based']=[i+1 for i,s in enumerate(best['strengths']) if abs(s-3)<1e-6]
    summary['strengths_at_lower_bound_indices_1based']=[i+1 for i,s in enumerate(best['strengths']) if abs(s)<1e-6]
    summary['steel_checks']={name:v['steel'] for name,v in val.items()}
    summary['initial_branch_diagnosis']=diag
    summary['previous_A80_yoke8_steel_checks']=prev['steel_checks']
    summary['native_FD_step_checks']={name:[dict(step_mm=c['step_mm'],gradient_uT_per_mm=(np.array(c['gradient_T_per_mm'])*1e6).tolist(),within_point_tolerance=bool(np.all(abs(np.array(c['gradient_T_per_mm']))<=tol))) for c in v['native_central_differences']] for name,v in val.items()}
    summary['native_FD_interpretation']='Point acceptance uses the preregistered h=0.025 mm diagnostic and independent meshes. Finite-span differences at large h include truncation error; not all widths are asserted to satisfy the point tolerance.'
    summary['ROI_integration_comparison']={name:[dict(nradius=c['nradius'],nangle=c['nangle'],mean_mT=c['ROI_mean_Bmag_T']*1000,CV_ppm=c['ROI_RMS_mean_ppm'],delta_CV_from_100x400_ppm=c['ROI_RMS_mean_ppm']-v['ROI_metrics'][1]['ROI_RMS_mean_ppm']) for c in v['ROI_metrics']] for name,v in val.items()}
    summary['A80_yoke12_at_previous_yoke8_height']=read('results/geometry_only_previous_height.json')
    summary['A80_yoke12_at_previous_yoke8_height_ROI']=read('results/geometry_only_previous_height_ROI.json')
    summary['material_caveat']='The unchanged vacuum_c1 tail is used above 1.91 T. Sample counts are not area fractions or error bounds; this trial does not validate the tail or the purchased steel lot.'
    summary['validation_mesh_provenance']={name:dict(metadata=f'meshes/{name}/mesh_metadata.json',mesh=f'meshes/{name}/mesh.vol',fresh_mesh_prepared_in_this_run=True,geometry_changed_from_previous_yoke8=True) for name in val}
    summary['raw_mesh_regenerated_flag_note']='The raw final_checks mesh_regenerated=false flag means that final_checks loaded an already prepared mesh. New base/fine/expanded meshes were generated sequentially by prepare_initial.py in this run before the corresponding independent cold check; it does not mean that the previous yoke8 mesh was reused.'
    summary['timing_totals']=dict(nonoverlapping_measured_sections_s=accounted_time,included_sections=top_level_time_keys,preparation_orchestration_and_unmeasured_startup_included=False,created_to_summary_wall_s=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(trial['created_utc'])).total_seconds())
    save('results/summary.json',summary)
    with (R/'results/optimal_magnets.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['index','x_mm','z_mm','size_mm','body_deg','magnetization_deg','strength_N40_ratio'])
        for i,(xz,a,s) in enumerate(zip(case['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1):w.writerow([i,*xz,3,0,a,s])
    compare=[]
    for label,rec,roi in [('previous_A80_yoke8_upper70',prev['final'],prev['final_reference_ROI']),('A80_24_initial_at_previous_height',read('results/geometry_only_previous_height.json'),read('results/geometry_only_previous_height_ROI.json')),('A80_24_initial_stationary_root',init,figures['initial_reference_ROI']),('final_base_cold',val['base']['cold'],val['base']['ROI_metrics'][1]),('final_mesh_refined',val['mesh_refined']['cold'],val['mesh_refined']['ROI_metrics'][1]),('final_boundary_expanded',val['boundary_expanded']['cold'],val['boundary_expanded']['ROI_metrics'][1])]:
        compare.append(dict(label=label,z_mm=rec['z_mm'],center_mT=rec['B_native_T']*1000,ROI_mean_mT=roi['ROI_mean_Bmag_T']*1000,ROI_RMS_mean_ppm=roi['ROI_RMS_mean_ppm']))
    with (R/'results/comparison.csv').open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(compare[0]));w.writeheader();w.writerows(compare)
    comparison_table='\n'.join(f"|{v['label']}|{v['z_mm']:.7f}|{v['center_mT']:.7f}|{v['ROI_mean_mT']:.7f}|{v['ROI_RMS_mean_ppm']:.3f}|" for v in compare)
    rows='\n'.join(f"|{i}|{xz[0]:.8f}|{xz[1]:.2f}|{a:.8f}|{s:.9f}|" for i,(xz,a,s) in enumerate(zip(case['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1))
    table='\n'.join(f"|{v['name']}|{v['ndof']:,}|{v['center_mT']:.8f}|{v['gradient_h025_uT_per_mm'][0]:.6f}|{v['gradient_h025_uT_per_mm'][1]:.6f}|{v['local_root_xz_mm'][1]:.8f}|" for v in tests)
    fd='\n'.join(f"|{name}|{c['step_mm']:.3f}|{c['gradient_T_per_mm'][0]*1e6:.6f}|{c['gradient_T_per_mm'][1]*1e6:.6f}|" for name,v in val.items() for c in v['native_central_differences'])
    times='\n'.join(f'|{k}|{v:.3f}|' for k,v in timing.items())
    steel_rows=f"|yoke12 initial base|{initial_extra['steel']['max_sampled_B_T']:.7f}|{initial_extra['steel']['samples_above_table_endpoint']}/{initial_extra['steel']['samples']}|{initial_extra['steel']['fraction_samples_above_table_endpoint']*100:.6f}%|\n"+'\n'.join(f"|{n}|{v['steel']['max_sampled_B_T']:.7f}|{round(v['steel']['samples']*v['steel']['fraction_samples_above_table_endpoint'])}/{v['steel']['samples']}|{v['steel']['fraction_samples_above_table_endpoint']*100:.6f}%|" for n,v in val.items())
    signs_rows='\n'.join(f"|{n}|{c['x_mm']:.3f}|{c['z_mm']:.6f}|{c['gradient_T_per_mm'][0]*1e6:.6f}|{c['gradient_T_per_mm'][1]*1e6:.6f}|" for n,v in val.items() for c in v['native_neighborhood'])
    stop=opt['height_optimizer']['message'] if opt['height_optimizer'] else str(opt['failure'])
    pairrows=[]
    with (R/'results/optimal_pairs.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f);writer.writerow(['pair_index','left_magnet_index','right_magnet_index','abs_x_mm','center_z_mm','right_angle_deg','left_angle_deg','strength_N40_ratio'])
        for q,a,ss in zip(case['symmetry']['pairs'],best['pair_angles_deg'],best['pair_strengths']):
            row=[q['pair_index_1based'],q['left_index_1based'],q['right_index_1based'],q['abs_x_mm'],q['z_mm'],a,-a,ss];writer.writerow(row)
            pairrows.append('|'+ '|'.join(str(v) for v in row)+'|')
    pair_table='\n'.join(pairrows)
    text=f"""# A80 main20x20 / yoke12 /24 inner magnets /12 left-right pairs

Final local candidate: **z={best['z_mm']:.9f} mm**, cold center |B| **{val['base']['cold']['B_native_T']*1000:.8f} mT**.
Stop: {stop}. Total SLSQP callbacks={opt['total_accepted_callbacks']}; state evaluations={opt['state_evaluations']}.
Optimizer success={bool(opt['height_optimizer'] and opt['height_optimizer']['success'])}; reaching the iteration cap is not convergence.
The total includes {opt['accepted_callbacks'].get('feasibility',0)} initial-feasibility callbacks and {opt['accepted_callbacks'].get('height_optimizer',0)} height-optimization callbacks.
Sensitivity evaluations={opt['tangent_evaluations']}, each containing24 reduced tangent right-hand sides. The final selection is a separately recorded one-shot bound projection after maxiter; see below. No additional optimizer iterations were run.
Upper70mm bound reached={summary['upper_window_censored']}. No global maximum or absence of a better nonsymmetric design is claimed.
Native h=0.025mm checks all passed={native_pass}. Recovery-variation checks passed={recovered_pass}.

## Final bound correction, separate from optimizer convergence

The raw30-iteration result ended with maximum strength={projection['original_maximum_strength']:.12f}, exceeding3 by {projection['maximum_strength_reduction']:.9g}. The optimizer's strictly feasible stored best was still the initial point; the unmodified optimizer_result is retained separately.
The last candidate's12 source vectors were radially shortened to s<=3, preserving angles and target height. This is an explicit feasibility correction, not a tolerance relaxation or a claim of machine-roundoff-only error. One new warm state evaluation, zero additional optimizer iterations, took {projection['elapsed_s']:.3f}s and passed unchanged recovered-gradient and bound tests.
The projected candidate was then independently cold-validated on base/fine/expanded-boundary meshes. Original latest and feasible-best checkpoints are retained. Original SLSQP status remains iteration-limit, not convergence.
The correction helper confirmed NGSolve1thread, but imported NumPy before setting its thread environment; its actual BLAS thread count was not measured. The exact executed source is preserved in inputs/executed_project_final_candidate.py and the reproduction helper now sets the environment first. This correction timing is not a controlled thread benchmark. Main optimization/validations use1thread as specified.

## Exact geometry and initialization

Source retained unchanged: `{trial['source']}`. Its final candidate was z={prev['final']['z_mm']:.9f}mm.
Main left x[-40,-20],z[0,20]mm,+z; main right x[20,40],z[0,20]mm,-z. Fixed main strength1.
Yoke x[-40,40],z[-12,0]mm. Inner bodies are24 fixed axis-parallel3x3mm squares.
Rows z=3,7.5,12,16.5mm; each has x=[-49/3,-11.75,-43/6,43/6,11.75,49/3]mm.
Minimum inner-to-solid gap1.5mm. Full-domain FEM at +/-960mm, no half-domain boundary condition.
The previous configuration has the same24magnets, main20x20mm, positions, pairing and materials. Only yoke thickness8->12mm changed, with its upper face fixed at z=0.

All24 initial magnetizations use the exact saved feasible yoke8 best components. No new angular averaging, row copying, source rescaling or position change is performed. The unchanged pair map ties only left/right counterparts.
No previous mesh/solution vector was loaded. New base/fine/expanded meshes and states belong only to this case.
All initialization sources, pair membership and raw previous values are saved in config/initialization.json and config/pair_mapping.csv.

## Yoke-thickness comparison

|state|targetzmm|center mT|ROI mean mT|ROI CV ppm|
|---|---:|---:|---:|---:|
{comparison_table}

At the old yoke8 target height, the unchanged magnetization on yoke12 has native gx/gz={[(v*1e6) for v in initial_extra['records'][0]['native_gradient_h025_T_per_mm']]} microT/mm; it is not a stationary point there.
The same field's high stationary root is diagnosed separately before magnetization is optimized. Initial steel diagnostics are a saved-state read, not an additional solve.
Previous yoke8 optimizer time={prev['timing_s']['optimizer_total_s']:.3f}s; current yoke12 optimizer time={timing['optimizer_total_s']:.3f}s. Both use one CPU thread, but independent meshes/workload differ, so this is not a controlled hardware speedup comparison.

## Material, source convention and reduced variables

2D Ay, infinite-depth approximation; physical_depth60mm is metadata, not a finite-length3D calculation.
N40 Hc=969969 A/m, recoil mur=1.05; strength s multiplies the original magnetic source and remains0..3.
At s=0, the magnet material region remains mur1.05. Strength3 is a virtual source multiplier, not a claim about manufacturable N40.
Steel uses unchanged ma2015 PCHIP H(B), table endpoint1.91T/H15000A/m, vacuum_c1 extension with0.05T transition.

Angle0=+x, positive toward+z. For each row and |x|, theta_left=-theta_right modulo360deg and strength_left=strength_right.
The reduced vector contains12 right-pair Mx/Hc values qx,12 right-pair Mz/Hc values qz and height/10.
Reconstruction: Mx_left=Mx_right=Hc*qx; Mz_left=-Hc*qz, Mz_right=Hc*qz.
The48x24 expansion matrix E is in config/full_source_expansion_matrix.csv; each column has two signed material supports.
Chain rule: dR/dq=(dR/dfull)E. One consistent converged Jacobian factorization is shared by24 reduced tangent solves.
Both mirror contributions are assembled into each RHS; this is not48 independent state tangents or one scalar adjoint solve.
Cartesian disks qx^2+qz^2<=9 avoid undefined angle sensitivity at zero strength. No field lower bound or denominator clipping is added.
Pair metadata is separate from the24 full magnet values in every checkpoint and iteration record.

|pair|left ID|right ID|abs x mm|z mm|right angle deg|left angle deg|strength|
|---|---|---|---|---|---|---|---|
{pair_table}

## Objective, branch, numerical validation

Maximize the nonzero smooth stationary-point height at x=0 within10..70mm. Only recovered gz=0 is constrained.
Recovered gx is monitored in every candidate. Native FEM gx/gz are independently checked in the initial diagnosis and final cold/fine/boundary validation; native gradients are not evaluated at every optimizer candidate. FEM values are never reflected or averaged.
Geometry/material/outer box/refinement regions are symmetric; unstructured mesh connectivity need not be mirrored.
Raw Bx even and Bz odd defects are reported under field_symmetry, including center Bz.
The initial central-line scan identified all sign-change candidates. The native-checked nonzero negative-curvature root closest to the previous yoke8 high branch was selected; all roots are retained.
A low-field cusp is not a smooth stationary solution. Branch logs retain vertical curvature and both-side signs.
No existence/uniqueness proof outside this local branch or symmetric design subspace is made.

Gradient recovery: x radius0.8mm,9 samples,degree4; z samples9..71mm at0.05mm; quintic B-spline knots0.5mm.
The70..71mm margin is diagnostic only. No candidate above70mm was optimized.
Reduced Cartesian and pair-angle/strength mixed directions were checked at the initial root and69mm.
Maximum directional relative error={max(x['relative_error'] for x in deriv['checks']):.9g}; Taylor orders={[x['Taylor_order'] for x in deriv['Taylor']]}.
No AD through Newton history: implicit converged residual sensitivities plus analytic recovery/height derivatives.
Internal recovered gz target1e-9T/mm, SLSQP ftol1e-10, nonlinear relative residual2e-14, maximum55Newton updates.
Physical native acceptance tolerances stay gx={tol[0]*1e6:.9f},gz={tol[1]*1e6:.9f} microT/mm.
The new pre-optimization calibration never changes these tolerances to fit a result.

Base p3 mesh hfactor0.65/localh0.143mm; fine hfactor0.50/localh0.110mm; separate expanded boundary+/-1920mm uses base hfactor0.65.
All final states are independently cold-started from zero. A new mesh is generated before each fine/boundary check; the raw mesh_regenerated=false flag means final_checks itself loads the prepared mesh.
Expanded-boundary differences also include independent-remeshing error; they are not pure boundary-error bounds.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|recovered2D root z mm|
|---|---:|---:|---:|---:|---:|
{table}

Boundary-expanded center change={tests[2]['center_delta_uT']:.6f} microT; recovered root dz={tests[2]['local_root_dz_mm']:.9f}mm.

|case|FD halfwidth mm|gx microT/mm|gz microT/mm|
|---|---:|---:|---:|
{fd}

Large finite-span differences have truncation error. Point acceptance uses preregistered h=0.025mm, with independent meshes and multiple fit settings.
Recovery radii0.4/0.8/1.2mm, knot0.25/0.5mm, x degree4/6 and z step0.025/0.05mm are recorded.
Numerical pass does not certify exactly zero continuum gradients or eliminate material uncertainty.

|case|sample maximum T|samples above1.91T /total|sample fraction|
|---|---:|---:|---:|
{steel_rows}

Previous yoke8 fine result:32082/141099 samples(22.7372%),maximum2.6059407666T.
Seven interior barycentric samples per steel triangle; sample fraction is NOT area fraction, and corner sample maximum is mesh dependent.
The unchanged vacuum_c1 tail preserves endpoint value/slope and approaches vacuum differential reluctivity. No alternate-tail optimization or measured-lot validation was performed.

## Reference ROI and timing

The10x2mm ellipse is centered at this candidate height; it is a reference diagnostic, not the active objective.
Uniform physical-area weights, no linear-trend subtraction. Mean={val['base']['ROI_metrics'][1]['ROI_mean_Bmag_T']*1000:.8f}mT,
mean-normalized RMS/CV={val['base']['ROI_metrics'][1]['ROI_RMS_mean_ppm']:.5f}ppm; sampled p2p={val['base']['ROI_metrics'][1]['p2p_mean_ppm']:.5f}ppm.
50x200,100x400 and160x640 area quadrature convergence is recorded. Plot ppm is center-normalized, unlike mean-normalized CV.

One NGSolve/BLAS CPU thread, BELOW_NORMAL, sequential heavy solves follows the repository resource policy.
The full domain remains solved; halving source variables is not asserted to halve runtime.

|timed scope|seconds|
|---|---:|
{times}

Measured nonoverlapping sections total={accounted_time:.3f}s. initial_total includes its mesh/cold/diagnosis;
optimizer_total includes nonlinear/sensitivity/other and must not be summed again with them. Startup, editing, connection waits and orchestration are excluded.

## Saved outputs and reproduction

- [Comparison table](results/comparison.csv)
- [Yoke8/yoke12 comparison](figures/previous_yoke8_vs12.png)
- [All24 final magnets](results/optimal_magnets.csv)
- [Twelve final pairs](results/optimal_pairs.csv)
- [Initial/final layout](figures/configuration_initial_final.png)
- [Numbered four-row detail](figures/configuration_magnets_detail.png)
- [Absolute |B|](figures/Bnorm_initial_final.png)
- [Spatial gradient](figures/spatial_gradient_initial_final.png)
- [Central line](figures/central_line_comparison.png)
- [Local branch profile](figures/stationary_local_profiles.png)
- [Reference ROI ppm](figures/final_ROI_center_ppm.png)
- [Iteration history](figures/optimization_history.png)
- [Figure PDF](stationary_height_trial_report.pdf)

Source preservation hashes are checked before/after; outputs are indexed by artifact_manifest.json. No source deletion, repo edit, new push, external transfer, GPU or installation.
Local raw meshes/solutions are retained and are not backed up by Git in this task.
To reproduce, create another unique case, copy code/config, update config/optimization.json mesh_file and initial_solution (null before creating its initial mesh).
Run verify_contract.py before the initial mesh; prepare_initial.py; diagnose_saved_initial.py (read-only saved-state metrics); validate_extended_height25.py; optimize_height.py (max30total); if the same tiny final violation is reproduced, project_final_candidate.py once (no optimizer); run_final_pipeline.py; render_saved_outputs.py; finalization/QA.
Do not rerun an optimizer into this completed folder. Do not load old solutions on a new mesh. Final workflow sessions and visual QA are recorded in results/.
"""
    (R/'README.md').write_text(text,encoding='utf-8')
    copies=read('config/copied_source_manifest.json')
    for item in copies:
        item['hash_stage']='sha256 records the byte-identical initial copy, before adaptation'
        item['current_destination_sha256']=hashlib.sha256(Path(item['destination']).read_bytes()).hexdigest()
        item['adapted_after_copy']=item['current_destination_sha256']!=item['sha256']
    save('config/copied_source_manifest.json',copies)
    preservation=read('config/source_preservation_manifest.json');source=Path(preservation['source']);fail=[]
    for x in preservation['files']:
        p=source/x['path']
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=x['sha256']:fail.append(x['path'])
    save('results/source_preservation_audit.json',dict(files_checked=len(preservation['files']),changed=fail,passed=not fail));assert not fail
    frozen=read('config/optimizer_code_hashes.json');changed_numerical=[x['path'] for x in frozen if hashlib.sha256((R/x['path']).read_bytes()).hexdigest()!=x['sha256']]
    save('results/numerical_code_preservation_audit.json',dict(files_checked=len(frozen),changed=changed_numerical,passed=not changed_numerical));assert not changed_numerical
    issues=[];counts=dict(json=0,jsonl=0,python=0)
    for p in R.rglob('*'):
        if not p.is_file() or any(t in p.parts for t in ['.mplconfig','__pycache__']):continue
        try:
            if p.suffix=='.json':json.loads(p.read_text(encoding='utf-8'));counts['json']+=1
            elif p.suffix=='.jsonl':
                for line in p.read_text(encoding='utf-8').splitlines():
                    if line.strip():json.loads(line)
                counts['jsonl']+=1
            elif p.suffix=='.py':ast.parse(p.read_text(encoding='utf-8'));counts['python']+=1
        except Exception as ex:issues.append(dict(path=str(p),error=str(ex)))
    assert opt['total_accepted_callbacks']<=30 and max(best['strengths'])<=3.
    save('results/final_static_checks.json',dict(counts=counts,issues=issues,passed=not issues,iteration_cap_passed=True,strength_bounds_passed=True));assert not issues
    status=read('results/status.json');status.update(stage='complete',complete=True,updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),final_z_mm=best['z_mm'],best_z_mm=best['z_mm'],final_center_mT=val['base']['cold']['B_native_T']*1000,iteration=opt['total_accepted_callbacks'],state_evaluations=opt['state_evaluations'],total_iterations=opt['total_accepted_callbacks'],optimizer_state_evaluations=opt['state_evaluations'],final_checks_pending=False,active_numerical_sessions=0,native_h025_all_passed=native_pass);save('results/status.json',status)
    manifest=[]
    for p in sorted(R.rglob('*')):
        if p.is_file() and not any(t in p.parts for t in ['.mplconfig','__pycache__']) and p.name!='artifact_manifest.json':
            b=p.read_bytes();manifest.append(dict(path=p.relative_to(R).as_posix(),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    save('artifact_manifest.json',dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),files=manifest))
    print(json.dumps(dict(event='report_complete',z_mm=best['z_mm'],native_all_passed=native_pass,recovery_all_passed=recovered_pass,files=len(manifest),bytes=sum(v['bytes'] for v in manifest),source_unchanged=not fail)))
if __name__=='__main__':main()
