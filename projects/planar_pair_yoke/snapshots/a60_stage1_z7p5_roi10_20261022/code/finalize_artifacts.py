"""Finalize result metadata only after the rendered figures were actually reviewed."""
from pathlib import Path
import argparse,datetime,json,csv,ast
R=Path(__file__).resolve().parents[1]
def read(name):return json.loads((R/name).read_text(encoding='utf-8'))
def save(name,q):(R/name).write_text(json.dumps(q,indent=2,ensure_ascii=False),encoding='utf-8')
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--visual-confirmed',action='store_true');args=parser.parse_args()
    assert args.visual_confirmed,'View rendered PDF pages before confirming the visual review.'
    summary=read('results/summary.json');accuracy=read('results/accuracy_validation.json');review=read('results/artifact_review.json')
    config=read('config/optimization.json');cold=read('results/cold_verification.json')['cold']
    assert accuracy['complete'] and summary['additional_iterations']<=30 and summary['cumulative_iterations']<=30
    assert summary['ROI']['width_mm']==10. and summary['ROI']['thickness_mm']==2.
    assert summary['ROI']['center_mm']==[0.,18.] and not summary['same_objective_continuation']
    assert read('results/ROI_definition_tests.json')['passed']
    assert read('results/geometry_validation.json')['passed'] and summary['new_mesh_created']
    assert read('results/gradient_validation.json')['passed']
    assert summary['centers_x_mm']==[-49/3,-43/6,43/6,49/3]
    plot=read('results/plot_metadata.json')
    assert plot['ROI_width_mm']==10. and plot['ROI_thickness_mm']==2.
    assert plot['theta_deg']==cold['theta_deg'] and plot['strengths']==cold['strengths']
    assert not plot['field_re_solved'] and plot['shape_angles_deg']==[0]*4
    assert len(review['PDF_pages'])==6 and len(review['PNG_files'])==6
    assert not read('results/library_delivery_status.json')['attempted_this_run']
    assert summary['cumulative_iterations']==config['previous_completed_iterations']+summary['additional_iterations']
    assert summary['strength_bounds']==[0.,3.] and not cold['linear_trend_removed'] and not cold['denominator_clipped']
    assert cold['physical_mean_field_lower_bound'] is None and cold['state_solve']['final_relative_residual']<2e-14
    for name in ['evaluations','iterations']:
        n=len((R/f'results/{name}.jsonl').read_text().splitlines())
        with (R/f'results/{name}.csv').open(encoding='utf-8-sig',newline='') as f:assert len(list(csv.DictReader(f)))==n
    assert read('results/source_integrity.json')['all_unchanged']
    for q in summary['steel_diagnostics'].values():
        assert q['samples']==7*q['steel_triangles']
        assert abs(q['fraction_samples_above_table_endpoint']-q['samples_above_table_endpoint']/q['samples'])<1e-15
        assert not q['sample_fraction_is_area_fraction']
    for path in (R/'code').glob('*.py'):ast.parse(path.read_text(encoding='utf-8'))
    text=(R/'README.md').read_text(encoding='utf-8');assert '\ufffd' not in text and f"{summary['final_RMS_ppm']:.6f}" in text
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    review.update(visual_inspection_pending=False,visual_inspection_passed=True,visual_inspection_utc=now,
        visual_inspection_method='Viewed all six rendered PDF pages and the original whole-device and ROI10 absolute-field PNGs. All six PNGs decoded successfully. Checked geometry, scales, labels, history and validation text for clipping and legibility.')
    save('results/artifact_review.json',review)
    status=read('results/status.json')
    status.update(stage='numerics_and_report_complete',substage='delivery_integrity_record_follows',updated_utc=now,
        validation_pending=False,accuracy_validation_pending=False,gradient_validation_pending=False,
        mesh_rebuild_required=False,artifact_visual_review_complete=True,
        optimizer_success=summary['optimizer_success'],optimizer_stationarity_tolerance_met=summary['stationarity_tolerance_met'],
        raw_projected_gradient_inf=summary['raw_projected_gradient_inf'],raw_gradient_tolerance=summary['raw_gradient_tolerance'],
        blocking_error=None,delivery_integrity_file='delivery_integrity.json',
        limitations=['Virtual remanence up to 3.0 times base N40; manufacturability not established.',
            'Planar infinite-depth approximation and unchanged provisional B-H curve with its high-field tail.',
            'Steel diagnostics are interior sample counts, not an area fraction or certified pointwise maximum.'])
    if not summary['stationarity_tolerance_met']:status['limitations'].insert(0,'Optimizer stationarity tolerance not met; inspect the recorded termination reason.')
    status['elapsed_run_s']=(datetime.datetime.fromisoformat(now)-datetime.datetime.fromisoformat(config['created_utc'])).total_seconds()
    save('results/status.json',status)
    print(json.dumps(dict(visual_review_passed=True,updated_utc=now,prior_files_unchanged=read('results/source_integrity.json')['previous_indexed_files'],
        iterations=summary['additional_iterations'],cumulative_iterations=summary['cumulative_iterations'],
        termination=summary['termination'],stationarity_tolerance_met=summary['stationarity_tolerance_met'])))
if __name__=='__main__':main()
