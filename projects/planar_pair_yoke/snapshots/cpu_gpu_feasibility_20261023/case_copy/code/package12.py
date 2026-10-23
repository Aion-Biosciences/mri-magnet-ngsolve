"""Local report and archive. Never writes to the source run or repository."""
import csv,datetime,hashlib,json,zipfile
from pathlib import Path
from telemetry import ROOT,atomic_json,emit,status,utc
from stop_control import check_stop
def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()
def read(rel):return json.loads((ROOT/rel).read_text(encoding='utf-8'))
def write_csv(rel,rows):
    with (ROOT/rel).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main():
    check_stop();s=read('results/final_summary.json');f=s['final_cold'];i=s['initial'];o=s['optimizer'];v=read('validation/gradient12.json');cfg=read('config/case.json')
    assert read('validation/visual_review.json')['passed'] and s['final_validation_complete'] and v['passed']
    for row in read('reference/provenance.json')['files']:
        assert digest(row['source'])==row['sha256'] and digest(row['copy'])==row['sha256']
    evaluations=[json.loads(q) for q in (ROOT/'results/shape_evaluations.jsonl').read_text().splitlines() if q.strip()]
    fd=[r for r in evaluations if not r['label'].startswith(('optimizer_','initial12_'))]
    progress=[json.loads(q) for q in (ROOT/'logs/progress.jsonl').read_text().splitlines() if q.strip()]
    gt=[sum(r['timing'][k] for k in ('factor_s','adjoint_s','shape_partial_and_contraction_s')) for r in progress if r.get('event') in ('FD_tangent_predictor_ready','initial_adjoint12_complete')]
    times=dict(initial_reproduction_s=read('results/initial12.json')['timing_s']['total_s'],
        validation_forward_evaluation_count=len(fd),validation_forward_measured_total_s=sum(r['timing_s']['total_s'] for r in fd),
        recorded_initial_and_validation_gradient_setup_s=sum(gt),successful_validation_elapsed_s=v['elapsed_s'],
        optimization_elapsed_including_remeshing_s=o['elapsed_s'],final_verification_elapsed_s=s['verification_elapsed_s'],
        plotting_s=read('results/figure_metadata.json')['plotting_s'],
        warning='Stage elapsed overlaps child evaluations; do not add. Successful validation elapsed may exclude reused evaluations if resumed. Preparation/editing and connection delays are not solver times.')
    atomic_json(ROOT/'results/timing_summary.json',times)
    rows=[]
    for j,(x,z,a,side) in enumerate(zip(f['xs_mm'],f['heights_mm'],f['shape_angles_deg'],cfg['geometry_mm']['inner_sizes_mm'])):
        lower,upper=cfg['geometry_mm']['horizontal_bounds_mm'][j]
        rows.append(dict(magnet=j+1,x_mm=x,x_shift_mm=x-cfg['geometry_mm']['initial_centers_x_mm'][j],
            z_mm=z,side_mm=side,angle_deg=a,N40_multiplier=1,yoke_gap_mm=f['actual_yoke_gaps_mm'][j],
            x_lower_margin_mm=x-lower,x_upper_margin_mm=upper-x,z_lower_margin_mm=z-3,z_upper_margin_mm=7-z))
    write_csv('results/final_parameters.csv',rows)
    write_csv('results/comparison.csv',[dict(case=label,RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,p2p_mean_ppm=r['sampled_p2p_mean_ppm'])
        for label,r in [('saved_angle_height8_final_cold',i),('angle_x_height12_final_cold',f)]])
    horiz=[t for t in v['physical_direction_tests'] if t['name'].startswith('horizontal_')]
    mixed=next(t for t in v['physical_direction_tests'] if t['name']=='mixed12')
    s.update(figures_pending=False,visual_review_passed=True);atomic_json(ROOT/'results/final_summary.json',s)
    summary=f"""# Twelve-variable result

Saved eight-variable RMS **{i['RMS_ppm']:.6f} ppm** to final cold **{f['RMS_ppm']:.6f} ppm** ({s['improvement_RMS_percent']:.4f}% reduction).
Mean |B| **{f['mean_B_T']*1000:.7f} mT**; fixed-center |B| **{f['center_Bmag_T']*1000:.7f} mT**.
Center Bx/Bz **{f['center_Bx_Bz_T'][0]*1000:.7f} / {f['center_Bx_Bz_T'][1]*1000:.7f} mT**.
Sampled p2p/mean **{i['sampled_p2p_mean_ppm']:.5f} -> {f['sampled_p2p_mean_ppm']:.5f} ppm**.
RMS is area-weighted; p2p is a sampled range, not the optimized objective or a certified continuum range. RMS improvement need not improve p2p.

Left-to-right angles [deg]: {f['shape_angles_deg']}

Heights [mm]: {f['heights_mm']}

Horizontal centers [mm]: {f['xs_mm']}

Sizes [5,3,3,5] mm and N40 factors all 1. Minimum solid distance **{f['minimum_clearance_mm']:.7f} mm**; required numerical clearance 0.020 mm. All pair distances and bound margins are saved.

Stop **{o['stop_reason']}**; optimizer success flag {o['converged']}.
Accepted iterations **{o['accepted_iterations']}/30**; objective-gradient evaluations **{o['objective_and_gradient_evaluations']}**; mesh epochs **{o['epochs']}**.
Remeshing restarts L-BFGS memory, not the global cap. The cold result uses the best saved observed candidate; it may differ from the last accepted point. No extra optimizer steps were used for final validation.

## Measured timing

Initial reproduction {times['initial_reproduction_s']:.3f} s.
Validation: {len(fd)} saved forward evaluations, {times['validation_forward_measured_total_s']:.3f} s total; successful validation stage {v['elapsed_s']:.3f} s.
Optimization including remeshing {o['elapsed_s']:.3f} s ({o['elapsed_s']/60:.2f} min).
Final checks {s['verification_elapsed_s']:.3f} s; drawing {times['plotting_s']:.3f} s.
Stages overlap child timings; do not add. Detailed non-additive measurements are in results/timing_summary.json. One thread and BELOW_NORMAL priority were used.

## Validation

All 12 fixed-state residual AD derivatives: maximum relative L2 error {max(q['relative_L2_error'] for q in v['residual_AD']):.6g}.
Four NEW horizontal objective-gradient directions: maximum final central-FD relative error {max(t['rows'][-1]['relative_error'] for t in horiz):.6g}.
Mixed12 physical error {mixed['rows'][-1]['relative_error']:.6g}; scaled-coordinate mixed error {v['scaled_chain_tests'][-1]['relative_error']:.6g}.
Final Taylor orders: {[t['Taylor_orders'][-1] for t in v['physical_direction_tests']]}.
Independent remeshed perturbation RMS difference {v['independent_mesh_delta_RMS_ppm']:+.6f} ppm.
Existing angle/height tests are explicitly reused from reference/prior_gradient8.json; the new residual/horizontal/mixed tests were run here.

The exact 45-degree face switch has unequal one-sided derivatives. A symmetric conservative smooth support minimum is used for coordinates; its derivative is not claimed to equal the exact kink derivative. Its one-sided extrapolation and Taylor tests passed, and every physical candidate still passes exact polygon-distance checks before FEM. The smoothing sampled conservatism was below 0.001 mm over 150 comparisons (sample maximum, not a proven global bound). 2,024 corner/random layouts and deliberate collisions were checked. All early failure logs remain available.

Final cold nonlinear residual {f['state_solve']['final_relative_residual']:.6g}.
Cold vs optimizer RMS {read('results/final_cold_comparison.json')['delta_RMS_ppm']:+.6f} ppm.
ROI 40k -> 160k RMS {s['ROI_high_quadrature']['delta_RMS_ppm']:+.6f} ppm.
Mesh h 0.65 -> 0.5 RMS {s['sensitivity']['fine_mesh']['delta_RMS_ppm']:+.6f} ppm.
Boundary +/-960->+/-1920mm RMS {s['sensitivity']['expanded_boundary']['delta_RMS_ppm']:+.6f} ppm.

Spatial mean-normalized ppm-residual difference RMS: mesh {s['sensitivity']['fine_mesh']['mean_normalized_ppm_residual_difference_RMS']:.6f} ppm; boundary {s['sensitivity']['expanded_boundary']['mean_normalized_ppm_residual_difference_RMS']:.6f} ppm.
Maximum absolute spatial differences: {s['sensitivity']['fine_mesh']['mean_normalized_ppm_residual_difference_max_abs']:.6f} / {s['sensitivity']['expanded_boundary']['mean_normalized_ppm_residual_difference_max_abs']:.6f} ppm.
Full Bx/Bz and center-component differences are saved; boundary mean change {s['sensitivity']['expanded_boundary']['delta_mean_mT']:+.7f} mT. These are sensitivity measurements, not rigorous error bounds. Reference boundary remains +/-960mm.

Steel sample maximum {s['steel']['max_sampled_B_T']:.7f} T; table endpoint {s['steel']['table_endpoint_B_T']:.3f} T; {s['steel']['samples_above_table_endpoint']}/{s['steel']['samples']} samples above it (sample count, not area fraction; corner values vary with mesh). The provisional law is unchanged. The planar infinite-depth model excludes 60 mm depth end effects. No global optimum or 3D performance is claimed.

## Saved outputs

figures/angle_x_height12_report.pdf contains actual geometry, absolute |B|, fixed-ROI ppm and history. Whole-field color clips above 250 mT explicitly. Ppm maps normalize to fixed center; the objective uses area mean and retains linear slope.

Final native mesh/solution: evaluations/final_cold/. Best/accepted checkpoints: checkpoints/. Code/config/reports/figures/logs: angle_x_height12_light.zip. Raw meshes/solutions/dense arrays remain local, indexed by file_manifest.json. The light ZIP is not a full raw-data backup. Source originals and copies were SHA-256 checked. No original run, repository snapshot, commit/push, Library or external destination was modified.
"""
    (ROOT/'RESULTS.md').write_text(summary,encoding='utf-8')
    p=ROOT/'README.md';p.write_text(p.read_text(encoding='utf-8').replace('Preparation and validation are in progress.','Optimization and final validation are complete; see RESULTS.md.'),encoding='utf-8')
    excluded={'file_manifest.json','angle_x_height12_light.zip','status.json','progress.jsonl','package_verification.json'}
    index=[]
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file() or p.name in excluded or p.suffix in ('.tmp','.lock') or '__pycache__' in p.parts:continue
        index.append(dict(path=p.relative_to(ROOT).as_posix(),bytes=p.stat().st_size,sha256=digest(p),modified_utc=datetime.datetime.fromtimestamp(p.stat().st_mtime,datetime.timezone.utc).isoformat()))
    atomic_json(ROOT/'file_manifest.json',dict(utc=utc(),files=index,source_hashes_rechecked=True,raw_data_not_in_light_zip=True,excluded_volatile_or_self=sorted(excluded)+['*.lock','*.tmp','__pycache__']))
    archive=ROOT/'angle_x_height12_light.zip'
    if archive.exists():raise RuntimeError('Package exists: inspect; no implicit overwrite')
    selected=[]
    for p in ROOT.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(ROOT);parts=rel.parts
        if p.suffix in ('.sol','.vol','.npz','.zip','.tmp','.lock') or p.name in ('status.json','package_verification.json') or '__pycache__' in parts:continue
        if parts[0] in ('code','config','validation','logs') or len(parts)==1 or (parts[0]=='reference' and p.suffix=='.json') or (parts[0]=='figures' and (p.suffix=='.png' or p.name=='angle_x_height12_report.pdf')) or parts[0]=='results':selected.append(p)
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(selected):z.write(p,p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for p in selected:assert hashlib.sha256(z.read(p.relative_to(ROOT).as_posix())).hexdigest()==digest(p)
        members=len(z.namelist())
    for row in index:assert digest(ROOT/row['path'])==row['sha256']
    atomic_json(ROOT/'results/package_verification.json',dict(utc=utc(),zip_path=str(archive),bytes=archive.stat().st_size,sha256=digest(archive),members=members,CRC_passed=True,all_member_hashes_match=True,all_manifest_hashes_match=True,source_hashes_rechecked=True,visual_review_passed=True))
    status(stage='complete',active=False,optimization_started=False,figures_pending=False,final_RMS_ppm=f['RMS_ppm'],final_mean_mT=f['mean_B_T']*1000,final_xs_mm=f['xs_mm'],final_heights_mm=f['heights_mm'],final_angles_deg=f['shape_angles_deg'],stop_reason=o['stop_reason'])
    # Completion is recorded by status/verification and stdout. Do not append
    # to progress.jsonl after archiving it and checking all member hashes.
    print(json.dumps(dict(utc=utc(),event='package12_complete',bytes=archive.stat().st_size,members=members,manifest_files=len(index),RMS_ppm=f['RMS_ppm'])),flush=True)
if __name__=='__main__':main()
