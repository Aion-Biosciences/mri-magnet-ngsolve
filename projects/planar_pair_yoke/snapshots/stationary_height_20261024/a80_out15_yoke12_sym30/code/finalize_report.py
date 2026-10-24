"""Finalize the fixed15degree main/wedge experiment from saved records only."""
from pathlib import Path
import ast,csv,json,hashlib,datetime
import numpy as np
R=Path(__file__).resolve().parents[1]
def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def save(p,v):(R/p).write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def csvwrite(path,rows):
    with (R/path).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main():
    c=read('config/case.json');t=read('config/trial.json');opt=read('results/optimizer_result.json')
    prev=read('inputs/previous_results_summary.json');best=read('checkpoints/best.json')
    init=read('results/initial_objective.json');diag=read('results/initial_diagnosis.json')
    initial_extra=read('results/initial_reference_diagnostics.json');deriv=read('results/gradient_validation.json')
    val={n:read(f'results/final_validation_{n}.json') for n in ['base','mesh_refined','boundary_expanded']}
    tol=np.array(t['provisional_physical_gradient_tolerance_T_per_mm'])
    projection=read('results/final_bound_projection.json') if (R/'results/final_bound_projection.json').exists() else None
    roundoff=dict(applied=bool(best.get('roundoff_projection_applied',False)),
        original_maximum_strength=max(best.get('preprojection_strengths',best['strengths'])),
        final_maximum_strength=max(best['strengths']),
        maximum_strength_reduction=max(np.array(best.get('preprojection_strengths',best['strengths']))-np.array(best['strengths'])),
        angle_and_height_unchanged=True,additional_optimizer_iterations=0,
        extra_state_solve_included_in_optimizer_total=True)
    assert max(best['strengths'])<=3 and opt['total_accepted_callbacks']<=30 and deriv['passed']
    assert read('results/execution_sessions.json')['active_owned_sessions']==0
    checks=[]
    for n,v in val.items():
        g=np.array(v['native_central_differences'][0]['gradient_T_per_mm']);cold=v['cold']
        root=v['recovery_checks'][0]['local_2d_stationary_xz_mm']
        checks.append(dict(case=n,DOF=cold['source_state_record']['ndof'],center_mT=1000*cold['B_native_T'],
            native_gx_uT_mm=g[0]*1e6,native_gz_uT_mm=g[1]*1e6,native_h025_pass=bool(np.all(abs(g)<=tol)),
            recovered_root_xz_mm=root,center_delta_uT=(cold['B_native_T']-val['base']['cold']['B_native_T'])*1e6,
            root_dz_mm=root[1]-val['base']['recovery_checks'][0]['local_2d_stationary_xz_mm'][1],
            final_relative_residual=cold['source_state_record']['state_solve']['final_relative_residual'],
            Newton_updates=cold['source_state_record']['state_solve']['Newton_updates'],
            recovery_variation_pass=bool(all(np.all(abs(np.array(q['gradient_T_per_mm']))<=tol) for q in v['recovery_checks']))))
    comparison=[]
    for label,rec,roi in [('previous_fourlayer_yoke12',prev['final'],prev['final_reference_ROI']),
        ('five_layer_same_magnetization_at_previous_height',read('results/geometry_only_previous_height.json'),initial_extra['records'][0]['ROI']),
        ('five_layer_same_magnetization_stationary_root',init,initial_extra['records'][1]['ROI'])]+[(n,v['cold'],v['ROI_metrics'][1]) for n,v in val.items()]:
        comparison.append(dict(case=label,z_mm=rec['z_mm'],center_mT=rec['B_native_T']*1000,ROI_mean_mT=roi['ROI_mean_Bmag_T']*1000,ROI_CV_ppm=roi['ROI_RMS_mean_ppm']))
    csvwrite('results/comparison.csv',comparison)
    rows=[dict(index=i,x_mm=xz[0],z_mm=xz[1],size_mm=3,body_angle_deg=0,magnetization_angle_deg=a,strength_N40_ratio=s) for i,(xz,a,s) in enumerate(zip(c['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1)]
    csvwrite('results/optimal_magnets.csv',rows)
    pairs=[dict(pair=p['pair_index_1based'],left_ID=p['left_index_1based'],right_ID=p['right_index_1based'],abs_x_mm=p['abs_x_mm'],z_mm=p['z_mm'],right_angle_deg=a,left_angle_deg=-a,strength=s) for p,a,s in zip(c['symmetry']['pairs'],best['pair_angles_deg'],best['pair_strengths'])]
    csvwrite('results/optimal_pairs.csv',pairs)
    events=[json.loads(x) for x in (R/'logs/events.jsonl').read_text().splitlines() if x.strip()]
    start=opt['initial']['source_state_record']['utc'];end=next(e['utc'] for e in reversed(events) if e['event']=='trial_optimizer_complete')
    states=[e for e in events if e['event']=='height_state_ready' and start<=e['utc']<=end]
    times={'initial_mesh_cold_diagnosis_s':diag['total_s'],'initial_saved_state_ROI_steel_s':initial_extra['elapsed_s'],
        'gradient_validation_calibration_s':deriv['elapsed_s'],'optimizer_total_s':opt['elapsed_s'],
        'post_optimizer_projection_s':projection['elapsed_s'] if projection else 0}
    for n,v in val.items():times[n+'_cold_checks_s']=v['total_s']
    for n in ['mesh_refined','boundary_expanded']:times[n+'_mesh_s']=read(f'meshes/{n}/mesh_metadata.json')['mesh_s']
    times['main_figures_PDF_s']=sum(json.loads(x)['elapsed_s'] for x in (R/'results/render_history.jsonl').read_text().splitlines() if x.strip())
    for name,file in [('local_plot_s','local_plot_timing.json'),('comparison_plot_s','comparison_plot_timing.json'),('layout_plot_s','geometry_label_plot_timing.json'),('PDF_independent_render_s','pdf_rendering.json')]:times[name]=read('results/'+file)['elapsed_s']
    optimizer_parts=dict(nonlinear_s=sum(e['nonlinear_s'] for e in states),sensitivity_s=sum(e['sensitivity_s'] for e in states))
    optimizer_parts['other_s']=opt['elapsed_s']-sum(optimizer_parts.values())
    figuredata=read('results/summary.json')
    assert abs(figuredata['initial_reference_ROI']['ROI_RMS_mean_ppm']-initial_extra['records'][1]['ROI']['ROI_RMS_mean_ppm'])<1e-6
    opt['independent_final_validation_pending']=False
    summary=dict(final=best,initial=init,previous_fourlayer_final=prev['final'],optimizer=opt,comparison=comparison,
        final_reference_ROI=val['base']['ROI_metrics'][1],initial_reference_ROI=initial_extra['records'][1]['ROI'],
        independent_validations=checks,native_h025_all_passed=all(q['native_h025_pass'] for q in checks),
        recovery_variations_all_passed=all(q['recovery_variation_pass'] for q in checks),
        native_FD_step_checks={n:v['native_central_differences'] for n,v in val.items()},
        steel_checks={n:v['steel'] for n,v in val.items()},initial_steel=initial_extra['steel'],previous_steel=prev['steel_checks'],
        ROI_integration_checks={n:v['ROI_metrics'] for n,v in val.items()},derivative_validation=deriv,
        geometry=c['geometry_mm'],main_magnetization_angles_deg=[105,255],final_pair_angles_deg=best['pair_angles_deg'],
        final_pair_strengths=best['pair_strengths'],timing_s=times,optimizer_timing_parts_s=optimizer_parts,
        nonoverlapping_measured_sections_s=sum(times.values()),post_optimizer_projection=projection,
        roundoff_strength_correction=roundoff,
        final_checks_completed=True,upper_window_censored=best['z_mm']>=70-1e-6,global_maximum_proven=False,
        physical_gradient_tolerance_T_per_mm=tol.tolist(),only_physical_change='Only fifth row of six3mm magnets at z21mm is added; main15degree, wedges and yoke12 unchanged.',
        field_symmetry={n:v['field_symmetry'] for n,v in val.items()},branch_audit=read('results/branch_history_audit.json'),
        warm_vs_cold_center_delta_T=best['B_native_T']-val['base']['cold']['B_native_T'],
        raw_mesh_regenerated_flag_note='Final checks load freshly prepared meshes; old four-layer mesh was never reused.',
        final_selection_note=best.get('final_selection','Saved optimizer best; any internal roundoff correction retained in checkpoint.'),
        new_push=False,external_transfer=False)
    save('results/summary.json',summary)
    opt['independent_final_validation_pending']=False;save('results/optimizer_result.json',opt)
    def table(records,fields):return '\n'.join('|'+ '|'.join(str(row[f]) for f in fields)+'|' for row in records)
    stop=opt['height_optimizer']['message'] if opt.get('height_optimizer') else (opt.get('failure') or {}).get('message','Unknown stop')
    success=bool(opt.get('height_optimizer') and opt['height_optimizer']['success'])
    steelrows=[dict(case='previous_fourlayer_fine',**prev['steel_checks']['mesh_refined']),dict(case='five_layer_initial',**initial_extra['steel'])]+[dict(case=n,**v['steel']) for n,v in val.items()]
    steeltext='\n'.join(f"|{v['case']}|{v['samples_above_table_endpoint']}/{v['samples']}|{v['fraction_samples_above_table_endpoint']*100:.7f}%|{v['max_sampled_B_T']:.9f}|" for v in steelrows)
    pairtable=table(pairs,['pair','left_ID','right_ID','abs_x_mm','z_mm','right_angle_deg','left_angle_deg','strength'])
    readonly=['comparison.csv','optimal_magnets.csv','optimal_pairs.csv','summary.json','branch_history_audit.json']
    links='\n'.join('- ['+p+'](results/'+p+')' for p in readonly)
    text=f"""# Fixed main-magnet outward15degree /same-steel wedges /A80 yoke12 /30 inner /15 LR pairs /5 layers

Selected final candidate z={best['z_mm']:.9f}mm, independent base-cold center |B|={val['base']['cold']['B_native_T']*1000:.9f}mT.
Stop: {stop}; optimizer success={success}. Iteration cap is not convergence and local convergence is not global optimality.
Total optimizer callbacks={opt['total_accepted_callbacks']} (phases={opt['accepted_callbacks']}), state evaluations={opt['state_evaluations']}, sensitivity evaluations={opt['tangent_evaluations']}.
Each sensitivity evaluation uses30 reduced tangent RHS with one consistent Jacobian factorization.
Additional post-optimizer projection: {json.dumps(projection and {k:projection[k] for k in ['performed','accepted','additional_optimizer_iterations','original_maximum_strength','maximum_strength_reduction','elapsed_s']})}.
Internal roundoff-only bound correction: {json.dumps(roundoff)}. It retains all angles and height, shortens only over-bound source vectors, and checks a new nonlinear state under unchanged tolerances.
Any over-bound intermediate candidate is not certified. Bounds and physical tolerances were not relaxed.

## Comparison

The lower24 retain saved final magnetization; the additional upper6 copy the fourth row. This initialized five-layer configuration is first evaluated at the old height, then its high stationary root is located. These are distinct from re-optimization.
ROI is a reference10x2mm ellipse centered at each listed height, uniform physical-area weights, mean-normalized CV, no linear-trend removal; ROI uniformity was not optimized.

|case|z mm|center mT|ROI mean mT|ROI CV ppm|
|---|---:|---:|---:|---:|
{table(comparison,['case','z_mm','center_mT','ROI_mean_mT','ROI_CV_ppm'])}

## Exact physical configuration

Main20x20mm left rectangle rotates+15deg about(-40,0); right rotates-15deg about(40,0). Main sources rotate with bodies:105deg and255deg, strength1.
Coordinates, wedges and single connected steel polygon are authoritative in config/case.json and config/layout.json.
Original upright outlines are reference metadata only; exactly two main magnets are meshed.
Yoke base x=-40..40,z=-12..0mm. Steel wedges each50mm2; total steel1060mm2.
Main edges share exact vertices with steel; no gap/overlap or duplicated wedge material. Main extents reach x=+-45.1763809021,zmax24.4948974278mm.
Inner30 bodies remain axis-parallel3x3mm, x=+-49/3,+-11.75,+-43/6mm in rows z=3,7.5,12,16.5,21mm. Minimum inner clearance1.5mm.
Geometry and connected-interface tests are in results/geometry_parameter_tests.json.
The previously displayed10-degree user image is byte-preserved as pivot/wedge context only. There is no new image; explicit15-degree numerical instructions define this run.
Source run: {t['source']}. Exact saved components from its validated final candidate initialize the lower24. New upper6 copy the fourth-row values at matching x. No previous solution vector was loaded.

Only fifth row of six3mm magnets at z21mm was added. Lower24, main15degree, wedges and yoke12 unchanged. N40 Hc969969A/m, recoil mur1.05, unchanged ma2015 nonlinear steel PCHIP and vacuum_c1 extension above1.91T/H15000A/m.
Tail transition0.05T; no new material identification or measured-lot validation. Strength0 retains mur1.05; strength3 is a virtual source multiplier, not a manufacturability claim.
Planar2D Ay infinite depth; depth60mm metadata does not make this a finite-length3D model.

## Variables and objective

Full-domain FEM. Exactly15 independent LR pair angles/strengths and point height at x=0; s0..3, z10..70mm. No mean-field lower bound.
Angle0=+x, positive toward+z; theta_left=-theta_right, equal pair strength. Mx even, Mz odd. No coupling between rows or different|x|.
Internal source variables qx,qz are30 Cartesian pair components; source disks qx^2+qz^2<=9 avoid zero-strength angle degeneracy.
Expansion matrix60x30 and chain-rule tests are stored. This source reduction is not a half-domain FEM or guaranteed2x runtime gain.
Maximize the high, nonzero smooth stationary branch height. Recovered gz is the equality; recovered gx monitored. Native FEM gx/gz independently checked.
Fixed main15degree rotation is not an optimization variable; all inner bodies stay fixed.
No gradient norm equality or |B|^2 surrogate is used, and low-field cusps are not counted as smooth stationary points.

|pair|leftID|rightID|absx mm|z mm|right angle deg|left angle deg|strength|
|---|---|---|---:|---:|---:|---:|---:|
{pairtable}

## Numerical validation

Unchanged p3, base boundary+-960mm; hfactor.65/local air.143mm, fine.50/.110mm; independent expanded+-1920mm uses base hfactor.
All final checks start from zero on current new meshes. Expanded-domain differences include remeshing error.
Implicit converged-residual derivatives use the nonlinear BH consistent tangent. No differentiation through Newton history.
Maximum directional relative error={max(q['relative_error'] for q in deriv['checks']):.10g}; Taylor orders={[q['Taylor_order'] for q in deriv['Taylor']]}.
Native point tolerances gx={tol[0]*1e6:.9f},gz={tol[1]*1e6:.9f}microT/mm, unchanged.
Recovery x radius.8mm/degree4 and quintic z spline knots.5mm, sampling.05mm. Other radii/degrees/knots and native FD half-widths.025/.05/.1/.2/.4/.8mm are retained.
Point acceptance uses preregistered h=.025mm, not every finite-span derivative; larger widths have truncation error.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|h.025 passed|local root dz mm|
|---|---:|---:|---:|---:|---|---:|
{table(checks,['case','DOF','center_mT','native_gx_uT_mm','native_gz_uT_mm','native_h025_pass','root_dz_mm'])}

Native h.025 all passed={summary['native_h025_all_passed']}; recovery variations all passed={summary['recovery_variations_all_passed']}.
Raw FEM is not symmetrized. Native neighbors and Hessian eigenvalues distinguish a local saddle from simply small far-field gradients.
Numerical pass does not prove exact continuum-zero gradient or global maximum. Height70mm was not extended.
ROI quadrature50x200,100x400,160x640 is recorded. Mean-normalized CV and sampled p2p differ; ppm figure is center-normalized.

|steel case|above1.91T /samples|sample fraction|maximum sampled T|
|---|---:|---:|---:|
{steeltext}

Seven interior barycentric points per steel triangle; sample ratio is NOT area fraction. Corner maximum is mesh dependent.
The same vacuum_c1 extension remains a material-model caveat.

## Measured time and execution

Sequential heavy solves,1 NGSolve/BLAS thread, BELOW_NORMAL, following the repository AGENTS resource policy. No thread-count benchmark or mid-run resource change was introduced. New run no GPU/MPI/external resource.
|nonoverlapping timed scope|seconds|
|---|---:|
{table([dict(name=k,value=v) for k,v in times.items()],['name','value'])}

Total measured sections={sum(times.values()):.3f}s; editing, startup not captured by timers, transfer waits and orchestration excluded.
Optimizer breakdown (included in optimizer total, do not add twice): {optimizer_parts}.
Cold versus warm is preserved in each state log. Final cold checks include ROI/steel/gradient diagnostics; mesh creation is separately listed for fine/expanded cases.
All owned execution sessions have exited. No further search was started after the limit.

## Deliverables and reproduction

{links}
- [Initial/final geometry](figures/configuration_initial_final.png)
- [30 magnet identifiers](figures/configuration_magnets_detail.png)
- [Absolute field](figures/Bnorm_initial_final.png)
- [Spatial gradient](figures/spatial_gradient_initial_final.png)
- [Centerline](figures/central_line_comparison.png)
- [Local branch](figures/stationary_local_profiles.png)
- [ROI center ppm](figures/final_ROI_center_ppm.png)
- [History](figures/optimization_history.png)
- [Four-layer final versus five-layer initial/final](figures/previous_four_vs_five_layers.png)
- [Figure report](stationary_height_trial_report.pdf)

Create a new unique case for reproduction; never rerun into a completed/frozen case.
Copy code/config/input provenance; update optimization.json mesh_file and set initial_solution null before new mesh creation.
Run verify_contract.py, prepare_initial.py, diagnose_saved_initial.py, validate_extended_height31.py, optimize_height.py.
Inspect optimizer stop/best/bounds before any explicitly recorded small feasibility correction. This run stopped at the inherited2700s guard after29 callbacks and31 states, before the30-callback cap. A single fixed-angle/fixed-height strength-bound restoration is recorded by project_final_candidate_five_layer.py; it does not restart optimization. Its case-specific guards must not be reused blindly. The unmodified optimizer output remains saved.
Then run_final_pipeline.py, render_saved_outputs.py, actual visual QA, finalize_report.py, check_artifacts.py.
All material/source/ROI conventions and numerical tolerances must remain together. Heavy meshes/solutions are local, not backed up by Git here.
Source bytes and user image are preserved by SHA256; artifact_manifest.json indexes current outputs. No repo edit, push, external transfer, environment/security change or paid resources.
"""
    (R/'README.md').write_text(text,encoding='utf-8')
    preservation=read('config/source_preservation_manifest.json');S=Path(preservation['source'])
    bad=[q['path'] for q in preservation['files'] if not (S/q['path']).is_file() or hashlib.sha256((S/q['path']).read_bytes()).hexdigest()!=q['sha256']]
    save('results/source_preservation_audit.json',dict(files_checked=len(preservation['files']),changed=bad,passed=not bad));assert not bad
    frozen=read('config/optimizer_code_hashes.json');changed=[q['path'] for q in frozen if hashlib.sha256((R/q['path']).read_bytes()).hexdigest()!=q['sha256']]
    save('results/numerical_code_preservation_audit.json',dict(files_checked=len(frozen),changed=changed,passed=not changed));assert not changed
    copies=read('config/copied_source_manifest.json')
    for q in copies:
        q['current_destination_sha256']=hashlib.sha256(Path(q['destination']).read_bytes()).hexdigest()
        q['adapted_after_copy']=q['current_destination_sha256']!=q['sha256'];q['hash_stage']='Original byte-identical copy before scoped adaptation.'
    save('config/copied_source_manifest.json',copies)
    image=read('results/input_image_review.json');assert hashlib.sha256(Path(image['source']).read_bytes()).hexdigest()==image['sha256']==hashlib.sha256((R/image['local_copy']).read_bytes()).hexdigest()
    counts=dict(json=0,jsonl=0,python=0)
    for p in R.rglob('*'):
        if not p.is_file() or any(s in p.parts for s in ['.mplconfig','__pycache__']):continue
        if p.suffix=='.json':json.loads(p.read_text(encoding='utf-8'));counts['json']+=1
        elif p.suffix=='.jsonl':
            for line in p.read_text().splitlines():
                if line.strip():json.loads(line)
            counts['jsonl']+=1
        elif p.suffix=='.py':ast.parse(p.read_text(encoding='utf-8'));counts['python']+=1
    save('results/final_static_checks.json',dict(counts=counts,passed=True,iteration_cap_passed=True,strength_bounds_passed=True,source_image_preserved=True))
    status=read('results/status.json');status.update(stage='complete',complete=True,updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),best_z_mm=best['z_mm'],final_z_mm=best['z_mm'],final_center_mT=val['base']['cold']['B_native_T']*1000,final_checks_pending=False,active_numerical_sessions=0);save('results/status.json',status)
    manifest=[]
    for p in sorted(R.rglob('*')):
        if p.is_file() and not any(s in p.parts for s in ['.mplconfig','__pycache__']) and p.name!='artifact_manifest.json':
            b=p.read_bytes();manifest.append(dict(path=p.relative_to(R).as_posix(),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    save('artifact_manifest.json',dict(files=manifest,created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    print(json.dumps(dict(event='report_complete',z_mm=best['z_mm'],files=len(manifest),bytes=sum(v['bytes'] for v in manifest),source_preserved=True,native_all_passed=summary['native_h025_all_passed'],measured_sections_s=sum(times.values()))))
if __name__=='__main__':main()
