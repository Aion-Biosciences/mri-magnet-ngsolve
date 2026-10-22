"""Small report/index/ZIP; preserve all raw local results and source runs."""
import json,hashlib,csv,zipfile,datetime
from pathlib import Path
from telemetry import ROOT,atomic_json,emit,status,utc
from stop_control import check_stop
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    check_stop();s=json.loads((ROOT/'results/final_summary.json').read_text());f=s['final_cold'];i=s['initial'];o=s['optimizer'];v=json.loads((ROOT/'validation/gradient8.json').read_text());cfg=json.loads((ROOT/'config/case.json').read_text())
    for row in json.loads((ROOT/'reference/provenance.json').read_text())['files']:
        assert digest(Path(row['source']))==row['sha256'] and digest(Path(row['copy']))==row['sha256']
    evaluations=[json.loads(line) for line in (ROOT/'results/shape_evaluations.jsonl').read_text().splitlines() if line.strip()]
    fd=[r for r in evaluations if not r['label'].startswith(('optimizer_','initial8_'))]
    progress=[json.loads(line) for line in (ROOT/'logs/progress.jsonl').read_text().splitlines() if line.strip()]
    predictor_times=[sum(r['timing'][k] for k in ('factor_s','adjoint_s','shape_partial_and_contraction_s')) for r in progress if r.get('event')=='FD_tangent_predictor_ready']
    times=dict(initial_reproduction_s=json.loads((ROOT/'results/initial8.json').read_text())['timing_s']['total_s'],validation_forward_evaluation_count=len(fd),validation_forward_measured_total_s=sum(r['timing_s']['total_s'] for r in fd),validation_predictor_setup_measured_total_s=sum(predictor_times),final_successful_validation_resume_elapsed_s=v['elapsed_s'],optimization_elapsed_including_remeshing_s=o['elapsed_s'],final_verification_elapsed_s=s['verification_elapsed_s'],plotting_s=json.loads((ROOT/'results/figure_metadata.json').read_text())['plotting_s'],warning='Do not add overlapping stage elapsed and child evaluation times. Successful validation-resume elapsed excludes earlier saved/reused evaluations; their measured totals are listed separately.')
    atomic_json(ROOT/'results/timing_summary.json',times)
    rows=[]
    for j,(x,z,a,side) in enumerate(zip(cfg['geometry_mm']['inner_centers_x_mm'],f['heights_mm'],f['shape_angles_deg'],cfg['geometry_mm']['inner_sizes_mm'])):
        rows.append(dict(magnet=j+1,x_mm=x,z_mm=z,side_mm=side,angle_deg=a,N40_multiplier=1,yoke_gap_mm=f['actual_yoke_gaps_mm'][j]))
    with (ROOT/'results/final_parameters.csv').open('w',newline='',encoding='utf-8') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    z7=json.loads((ROOT/'reference/z7_cold_comparison.json').read_text());comparison=[]
    for label,r in [('saved_z5_initial',i),('saved_z7_comparison',z7),('angle_height8_final_cold',f)]:comparison.append(dict(case=label,RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,p2p_mean_ppm=r['sampled_p2p_mean_ppm']))
    with (ROOT/'results/comparison.csv').open('w',newline='',encoding='utf-8') as fp:w=csv.DictWriter(fp,fieldnames=list(comparison[0]));w.writeheader();w.writerows(comparison)
    summary=f'''# Final result — angles and heights

Initial z5 RMS **{i['RMS_ppm']:.6f} ppm** → final cold **{f['RMS_ppm']:.6f} ppm** ({s['improvement_RMS_percent']:.4f}% reduction).
Mean |B| **{f['mean_B_T']*1000:.7f} mT**, center |B| **{f['center_Bmag_T']*1000:.7f} mT**.
Center Bx/Bz **{f['center_Bx_Bz_T'][0]*1000:.7f} / {f['center_Bx_Bz_T'][1]*1000:.7f} mT**.
Sampled p2p/mean **{f['sampled_p2p_mean_ppm']:.5f} ppm**; quadrature-sampled extrema, not a certified continuum range.

Angles [deg], left to right: {f['shape_angles_deg']}

Heights [mm], left to right: {f['heights_mm']}

Sizes remain [5,3,3,5] mm; source factors remain 1. Actual yoke gaps [mm]: {f['actual_yoke_gaps_mm']}.

Stop: **{o['stop_reason']}**. Reported optimizer success: {o['converged']}. Accepted iterations **{o['accepted_iterations']}/30**, objective-and-gradient evaluations **{o['objective_and_gradient_evaluations']}**, reference-mesh epochs **{o['epochs']}**. Reinitialization after remeshing discards L-BFGS memory but does not reset the global iteration cap. The final cold evaluation uses the lowest saved observed candidate; it may differ from the last accepted point. No additional optimization was run during validation.

Optimization elapsed {o['elapsed_s']:.3f} s; final accuracy checks elapsed {s['verification_elapsed_s']:.3f} s. Gradient checks used {len(fd)} completed forward evaluations totaling {times['validation_forward_measured_total_s']:.3f} s, plus {times['validation_predictor_setup_measured_total_s']:.3f} s of recorded predictor construction. The last successful validation resume alone elapsed {v['elapsed_s']:.3f} s and reused earlier saved evaluations; it is not the total preparation time. Detailed non-additive stage timings are in `results/timing_summary.json`. Numerical runs use one thread and BELOW_NORMAL priority.

## Gradient evidence

Maximum final-step central-FD relative error among the four height components: {max(t['rows'][-1]['relative_error'] for t in v['physical_direction_tests'] if t['name'].startswith('height_'))*100:.6f}%. Angle-direction error: {next(t['rows'][-1]['relative_error'] for t in v['physical_direction_tests'] if t['name']=='angle_fine_0')*100:.6f}%. Eight-variable physical mixed-direction error: {next(t['rows'][-1]['relative_error'] for t in v['physical_direction_tests'] if t['name']=='mixed8')*100:.6f}%. Scaled-coordinate mixed-direction error: {v['scaled_chain_tests'][-1]['relative_error']*100:.6f}%. Final Taylor orders: {min(t['Taylor_orders'][-1] for t in v['physical_direction_tests']):.6f} to {max(t['Taylor_orders'][-1] for t in v['physical_direction_tests']):.6f}. Full steps, units and retained coarse-step failures are in `validation/gradient8.json` and the raw logs.

All eight fixed-state residual derivatives were checked. Four physical height directions, an angle direction and mixed eight-variable directions were checked with converged forward solves. The first 0.04/0.02 mm pilot failed the strict small-step accuracy gate; its error fell by a factor of four, consistent with central-difference truncation. These records and raw failure logs were retained. Smaller steps passed before optimization was released. Tangent prediction only chooses an initial iterate; all solves retain the same residual tolerance. AD differentiates rotation, translation, source rotation and mean normalization. Height translation does not rotate or scale the source.

## Accuracy and limits

Final nonlinear relative residual: {f['state_solve']['final_relative_residual']:.6g}.
ROI 40,000 → 160,000 points: RMS change {s['ROI_high_quadrature']['delta_RMS_ppm']:+.6f} ppm.
Mesh h-factor 0.65 → 0.5: RMS change {s['sensitivity']['fine_mesh']['delta_RMS_ppm']:+.6f} ppm.
Outer boundary ±960 → ±1920 mm: RMS change {s['sensitivity']['expanded_boundary']['delta_RMS_ppm']:+.6f} ppm.
Full component-field and mean-normalized ppm residual differences are recorded in `results/final_summary.json`; center values alone were not used to assess sensitivity.

The spatial ppm-residual difference RMS is {s['sensitivity']['fine_mesh']['mean_normalized_ppm_residual_difference_RMS']:.5f} ppm for mesh refinement and {s['sensitivity']['expanded_boundary']['mean_normalized_ppm_residual_difference_RMS']:.5f} ppm for boundary expansion (maximum absolute differences {s['sensitivity']['fine_mesh']['mean_normalized_ppm_residual_difference_max_abs']:.5f} / {s['sensitivity']['expanded_boundary']['mean_normalized_ppm_residual_difference_max_abs']:.5f} ppm). Boundary expansion changes the ROI mean by {s['sensitivity']['expanded_boundary']['delta_mean_mT']:+.7f} mT and center magnitude by {s['sensitivity']['expanded_boundary']['delta_center_mT']:+.7f} mT. These are measured sensitivity differences, not rigorous error bounds; the reported reference model remains at +/-960 mm.

Steel sampled maximum {s['steel']['max_sampled_B_T']:.7f} T; B-H table endpoint {s['steel']['table_endpoint_B_T']:.3f} T; {s['steel']['samples_above_table_endpoint']}/{s['steel']['samples']} samples above the endpoint. This is a sample count, not an area fraction. Corner maxima may vary with mesh. The provisional steel law was not altered. Planar infinite-depth results exclude real 60 mm depth end effects. No global optimum or 3D performance is claimed.

## Saved files

`figures/angle_height8_report.pdf`, `field_norm_whole.png`, `field_norm_ROI.png`, `ROI_center_normalized_ppm_final.png`, and `optimization_history.png` contain geometry, absolute |B|, ppm and progress. Whole-field colors clip above 250 mT explicitly. The ppm maps normalize to the fixed ROI center; the objective remains normalized to the ROI area mean and retains the first-order slope.

Code and config are included. Native final physical mesh/solution remain in `evaluations/final_cold/`; reference-map best checkpoints remain in `checkpoints/`. The light ZIP excludes raw meshes, solutions, dense arrays and duplicate individual PDFs. `file_manifest.json` indexes stable local files; volatile status/progress and the package's own verification are explicitly excluded. Source runs remain unchanged. No repository import, commit, push, Library upload or external transfer occurred.
'''
    (ROOT/'RESULTS.md').write_text(summary,encoding='utf-8')
    readme=(ROOT/'README.md').read_text(encoding='utf-8');readme=readme.replace('Preparation and gradient validation are in progress; consult','Optimization and final numerical checks are complete; see `RESULTS.md` and consult');(ROOT/'README.md').write_text(readme,encoding='utf-8')
    index=[]
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file() or p.name in ('file_manifest.json','angle_height8_light.zip','status.json','progress.jsonl','package_verification.json') or p.suffix in ('.tmp','.lock'):continue
        index.append(dict(path=p.relative_to(ROOT).as_posix(),bytes=p.stat().st_size,sha256=digest(p),modified_utc=datetime.datetime.fromtimestamp(p.stat().st_mtime,datetime.timezone.utc).isoformat()))
    atomic_json(ROOT/'file_manifest.json',dict(utc=utc(),files=index,source_hashes_rechecked=True,raw_data_not_in_light_zip=True,excluded_volatile_or_self=['status.json','logs/progress.jsonl','results/package_verification.json','*.lock','*.tmp','file_manifest.json','angle_height8_light.zip']))
    archive=ROOT/'angle_height8_light.zip'
    if archive.exists():raise RuntimeError('Package already exists; do not overwrite')
    selected=[]
    for p in ROOT.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(ROOT);parts=rel.parts
        if p.suffix in ('.sol','.vol','.npz','.zip','.tmp','.lock') or p.name=='status.json' or '__pycache__' in parts:continue
        if parts[0] in ('code','config','validation','logs') or len(parts)==1 or (parts[0]=='reference' and p.suffix=='.json') or (parts[0]=='figures' and (p.suffix=='.png' or p.name=='angle_height8_report.pdf')) or (parts[0]=='results' and not p.name.startswith('evaluation_record_')):selected.append(p)
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in selected:z.write(p,p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None;members=len(z.namelist())
    atomic_json(ROOT/'results/package_verification.json',dict(utc=utc(),zip_path=str(archive),bytes=archive.stat().st_size,sha256=digest(archive),members=members,CRC_passed=True,visual_review_separate=True))
    status(stage='packaged_pending_visual_review',active=False);emit('package_complete',bytes=archive.stat().st_size,members=members)
if __name__=='__main__':main()
