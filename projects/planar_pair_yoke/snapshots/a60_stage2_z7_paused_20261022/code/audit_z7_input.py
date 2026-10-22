"""Read-only source comparison; records the new input contract without solving."""
import hashlib,json,datetime
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def load(p):return json.loads((R/p).read_text(encoding='utf-8'))
a=load('reference/previous_case.json');b=load('config/case.json')
old=load('reference/previous_stage2_cold.json')
assert a['geometry_mm']['inner_center_z']==5 and b['geometry_mm']['inner_center_z']==7
diff={k:[a['geometry_mm'].get(k),v] for k,v in b['geometry_mm'].items() if a['geometry_mm'].get(k)!=v}
assert set(diff)=={'inner_center_z','position_update'}
equal={k:a[k]==b[k] for k in ('ROI','steel','magnet','numerics','strengths')}
assert all(equal.values())
assert b['angles']['initial_deg_left_to_right']==old['shape_angles_deg']==old['magnetization_angles_deg']
assert b['geometry_mm']['inner_centers_x_mm']==[-46/3,-43/6,43/6,46/3]
assert b['geometry_mm']['inner_sizes_mm']==[5,3,3,5]
assert b['ROI']['width_mm']==10 and b['ROI']['thickness_mm']==2 and b['ROI']['center_mm']==[0,18]
originals=load('reference/source_copy_manifest.json')['original_files']
for q in originals:assert hashlib.sha256(Path(q['source']).read_bytes()).hexdigest()==q['sha256']
result=dict(passed=True,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    geometry_diff=diff,unchanged_input_sections=equal,
    inherited_exact_angles_deg=old['shape_angles_deg'],source_files_verified_unchanged=len(originals),
    no_stage1_input=True,no_repo_or_source_writes=True,
    historical_metadata_note='removed_center_region_mm and initial_five_magnet_gap_mm are inherited history only; layout creates four squares at configured x and z=7, no center solid.')
(R/'validation/input_and_provenance_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))

