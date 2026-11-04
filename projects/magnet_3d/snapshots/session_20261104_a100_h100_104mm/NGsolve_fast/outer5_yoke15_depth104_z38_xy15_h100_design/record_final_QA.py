"""Record completed visual review and check local artifact consistency; no FEM solve."""
import csv
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

P = Path(__file__).resolve().parents[1]
R = P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1'
O = R/'output'
read = lambda p: json.loads(p.read_text(encoding='utf8'))
assert not (R/'completion.json').exists()
names = ['geometry_3d.png', 'yoke_connection_detail.png', 'field_sections.png',
         'residual_sections.png', 'global_field_streamlines_v2.png',
         'center_axis_field_gradient.png', 'gpu_usage_timeline.png',
         'yoke_thickness_comparison.png', 'geometry_sections.png',
         'lower_row_detail.png', 'optimization_progress.png']
images = []
for name in names:
    p = O/name
    with Image.open(p) as im:
        dimensions = list(im.size)
        im.verify()
    assert min(dimensions) >= 500
    images.append(dict(path=p.relative_to(R).as_posix(), pixels=dimensions,
                       sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                       visual_review='passed: actual rendered image inspected; legible axes/units/labels, no layout defects requiring correction'))
report = (O/'CALCULATION_REPORT.md').read_text(encoding='utf8')
assert '\ufffd' not in report
links = re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', report)
for link in links:
    assert not link.startswith(('http:', 'https:'))
    assert (O/link).resolve().is_file(), link
with (O/'angles.csv').open(encoding='utf8', newline='') as f:
    angles = list(csv.DictReader(f))
assert len(angles) == 30 and len({q['variable'] for q in angles}) == 30
result = read(R/'results/optimization_result.json')
for row, value in zip(angles, result['selected']['angles_deg']):
    assert math.isclose(float(row['final_deg']), value, rel_tol=0, abs_tol=1e-10)
    assert float(row['lower_bound_deg'])-1e-9 <= value <= float(row['upper_bound_deg'])+1e-9
summary = read(O/'FINAL_SUMMARY.json')
assert summary['iterations'] == result['iterations'] == 26
assert summary['termination'] == result['termination']
assert not summary['strict_KKT_certified']
assert read(R/'independent_checks/results.json')['accepted']
qa = dict(passed=True, utc=datetime.now(timezone.utc).isoformat(), images=images,
          report_links_verified=links, angle_rows_verified=30, numerical_solves_executed=0,
          observations=[
              '100 actual magnets and equal spatial scaling; yoke bottom -15 mm, slit floor -12 mm, continuous 3 mm base.',
              'ROI center z38 mm and full 15 x 15 x 3 mm dimensions; field/residual comparisons have common initial/final scales.',
              'Global plot uses actual projected B vectors, finite displayed domain and explicit logarithmic field scale.',
              'Axis plot distinguishes |B| from Bx and local derivative from volume-fit gradient; p4/p5 differences and unverified near-field peaks disclosed.',
              'GPU trace covers numerical work continuously; CPU postprocessing repair excluded explicitly.',
              'Comparison separates thickness-only same-angle initial change from additional optimization and bounds expansion.',
              'Lower-row shift is inherited, not a new change in this run; progress plot counts field candidates rather than major iterations.'
          ])
(R/'validation/visual_QA.json').write_text(json.dumps(qa, indent=2)+'\n', encoding='utf8')
print(json.dumps(dict(passed=True, images=len(images), report_links=len(links), angle_rows=30)))
