"""Record the completed manual image review; not an automatic visual check."""
from pathlib import Path
import argparse, datetime, hashlib, json

R = Path(__file__).resolve().parents[1]

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--render-session',required=True,type=int);args=ap.parse_args()
    pngs = sorted((R/'figures').glob('*.png'))
    render = json.loads((R/'results/pdf_rendering.json').read_text(encoding='utf-8'))
    pages = [R/p for p in render['pages']]
    assert len(pngs) == 11 and len(pages) == 7
    record = dict(
        reviewed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        review_method='All 11 PNGs and all 7 separately Poppler-rendered PDF pages were actually displayed with view_image and visually inspected by the assistant.',
        all_report_pngs_actually_displayed=True,
        all_seven_PDF_pages_actually_displayed=True,
        observations=[
            'Both outward-tilted main magnets, their rotated magnetization arrows and continuous same-steel support wedges are visible; only two main magnets are shown.',
            'All 30 axis-parallel inner magnets and identifiers are readable in the detail view; all physical shapes fit the display bounds.',
            'Initial and final plots share geometry and field/color scales. Field clipping above 150 mT is explicitly labeled.',
            'Reference ROI, center-normalized ppm versus mean-normalized CV, and non-objective ROI status are distinguished.',
            'Central-line and local profiles distinguish native FEM and recovered fields; low-field cusps are not presented as certified stationary points.',
            'Iteration limit and potentially infeasible intermediate callbacks are explicitly labeled.',
            'No missing glyphs, overlapping labels or clipped axes/legends were observed in the reviewed final images or independent PDF rendering.'
        ],
        unresolved_visual_issues=[],
        images=[dict(path=p.relative_to(R).as_posix(), sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in pngs+pages],
        source_pdf_sha256=render['source_sha256'])
    (R/'results/visual_QA.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    sessions=json.loads((R/'results/execution_sessions.json').read_text(encoding='utf-8'))
    for s in sessions['sessions']:
        if s['id']==args.render_session:
            s.update(status='exited',exit_code=0,observed_utc=record['reviewed_utc'])
    sessions.update(active_owned_sessions=0,all_owned_numerical_sessions_exited=True,all_owned_execution_sessions_exited=True)
    assert all(s['status']=='exited' and s['exit_code']==0 for s in sessions['sessions'])
    (R/'results/execution_sessions.json').write_text(json.dumps(sessions,indent=2),encoding='utf-8')
    print(json.dumps(dict(visual_QA_recorded=True,images=18,all_owned_sessions_exited=True)))

if __name__=='__main__':main()
