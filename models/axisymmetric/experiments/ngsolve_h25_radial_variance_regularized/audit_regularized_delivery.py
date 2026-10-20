"""Record completed visual inspection and verify embedded report image bytes."""
from pathlib import Path
from datetime import datetime, timezone
import base64, hashlib, json, re, sys
from PIL import Image

root = Path(sys.argv[1]).resolve()
out = root / 'deliverables'
report = out / 'H25_radial_variance_regularization_report.html'
text = report.read_text(encoding='utf-8')
assert '\ufffd' not in text
assert '厚み分散正則化' in text
embedded = dict(re.findall(r'<img alt="([^"]+)" src="data:image/png;base64,([^"]+)">', text))
notes = {
    '01_profiles_and_thickness.png': 'Actual 48-segment profiles, fixed back and magnet, ROI and radial thickness are visible. Units and legend readable.',
    '02_ROI_fields_common_mesh.png': 'All nine Br/Bz/magnitude maps visible. Shared per-component scales, physical ROI coordinates and colorbar units readable.',
    '03_residual_ppm_comparison.png': 'All six candidate/material residual maps visible with one symmetric signed ppm scale and readable RMS values.',
    '04_optimization_history.png': 'Both fixed-lambda histories and total-change insets visible. Legend moved away from inset; final pixels inspected again.',
    '05_tradeoff_and_convergence.png': 'RMS versus radial thickness SD, objective components, independent remesh errors and thickness moments visible. Local-solution and per-lambda labels present.',
    '06_meridional_field_comparison.png': 'Three full physical-mesh field plots visible with common log scale, streamlines, pole faces, magnet and fixed ROI. Axis aspect is equal.'
}
assert set(embedded) == set(notes)
rows = []
for name, note in notes.items():
    path = out / name
    raw = path.read_bytes()
    assert base64.b64decode(embedded[name]) == raw
    with Image.open(path) as im:
        im.load()
        size = list(im.size)
        assert min(size) > 500 and im.format == 'PNG'
    rows.append({'file':name,'size_bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                 'dimensions_px':size,'actual_pixels_inspected':True,'visual_result':'accepted',
                 'inspection_note':note,'html_embeds_exact_bytes':True})
for name in ['radial_regularization.py','run_regularized.py','common_precision.py','finalize_regularized.py','report_regularized.py','reproduce_regularized.py']:
    compile((root/name).read_text(encoding='utf-8'),str(root/name),'exec')
result = {'utc':datetime.now(timezone.utc).isoformat(),
          'inspection_method':'Assistant inspected actual PNG pixels with view_image. Automated decoding and hashes supplement that visual inspection.',
          'images':rows,'html_utf8_valid':True,'html_sha256':hashlib.sha256(report.read_bytes()).hexdigest(),
          'python_sources_syntax_valid':True,
          'reproduction_full_second_run_performed':False,
          'reproduction_note':'The completed sequential run and its tests are recorded. A duplicate optimization was not launched solely to test the reproduction wrapper.'}
(root/'verification/visual_qa.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(result,indent=2,ensure_ascii=True))
