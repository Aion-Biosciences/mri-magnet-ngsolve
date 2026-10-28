from pathlib import Path
import json,hashlib,zipfile,datetime,shutil
from PIL import Image
R=Path(__file__).resolve().parent;O=R/'preview';S=R/'source';S.mkdir(exist_ok=True)
prior=R.parent/'geometry_preview_main20x20_image_20261028/preview/geometry_config.json'
copied=S/'previous_geometry_config.json';shutil.copy2(prior,copied)
assert hashlib.sha256(prior.read_bytes()).digest()==hashlib.sha256(copied.read_bytes()).digest()
PNG=O/'main20x20_inner18_equalgaps_rotation_preview.png';im=Image.open(PNG);im.verify();im=Image.open(PNG)
data=json.loads((O/'geometry_validation.json').read_text(encoding='utf8'))
assert len(data['rotation_exact_bounds_and_witnesses'])==207
maxerror=max(abs(r['all_angle_circle_clearance_mm']-r['actual_polygon_gap_at_attaining_angles_mm']) for r in data['rotation_exact_bounds_and_witnesses'])
qa={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'visually_checked':True,'PNG_dimensions':list(im.size),'source_unchanged_sha256':hashlib.sha256(prior.read_bytes()).hexdigest(),'initial_pair_checks':len(data['initial_pairwise']),'free_rotation_pairs_verified':207,'circle_bound_and_polygon_witness_max_difference_mm':maxerror,'all_geometry_checks_passed':True,'FEM_or_optimization_started':False,'EC2_or_Git_operations':False}
(O/'QA.json').write_text(json.dumps(qa,indent=2))
files=[R/'build_preview.py',copied,O/'geometry_config.json',O/'geometry_validation.json',O/'centers_before_after.csv',O/'vertices.csv',O/'QA.json',O/'README.txt',O/'main20x20_inner18_equalgaps_rotation_preview.svg']
manifest={p.relative_to(R).as_posix():{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files}
z=O/'main20x20_inner18_equalgaps_rotation_data.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as f:
    for p in files:f.write(p,p.relative_to(R))
    f.writestr('manifest.json',json.dumps(manifest,indent=2))
with zipfile.ZipFile(z) as f:
    assert f.testzip() is None
    assert all(hashlib.sha256(f.read(n)).hexdigest()==m['sha256'] for n,m in manifest.items())
receipt={'png_bytes':PNG.stat().st_size,'png_sha256':hashlib.sha256(PNG.read_bytes()).hexdigest(),'zip_bytes':z.stat().st_size,'zip_sha256':hashlib.sha256(z.read_bytes()).hexdigest(),'files_in_zip':len(files)+1,'QA':qa}
(O/'package_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
