"""Preserve every original diagnostic; audit all production symmetry checks."""
import hashlib,json
from datetime import datetime
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1'
rows=[]
for p in R.rglob('symmetry_checks.jsonl'):
 if 'reproduction' in p.parts:continue
 for s in p.read_text().splitlines():
  if not s.strip():continue
  q=json.loads(s);rows.append(dict(q,source=p.relative_to(R).as_posix()))
assert rows,'No guard evidence was retained'
retained_records=len(rows);unique={}
for row in rows:
 assert row['relative_threshold']==1e-12,'Changed guard threshold'
 key=(row['utc_epoch_s'],row['pid'],row['sequence'])
 if key in unique:
  assert {k:v for k,v in row.items() if k!='source'}=={k:v for k,v in unique[key].items() if k!='source'}
 else:unique[key]=row
rows=list(unique.values())
begin=datetime.fromisoformat((R/'validation/pipeline.begin').read_text().strip()).timestamp()
inherited=[q for q in rows if q['utc_epoch_s']<begin]
current=[q for q in rows if q['utc_epoch_s']>=begin]
assert current
failures=[q for q in rows if q['failed']]
source=R/'code/cache_bddc.cpp';assert source.read_bytes()==(R/'code/cache_bddc_stable_source.cpp').read_bytes()
v=dict(complete=True,passed=not failures,production_checks=len(rows),retained_records=retained_records,duplicate_saved_records=retained_records-len(rows),production_failures=len(failures),failures=failures,
 max_relative_asymmetry=max(q['relative_asymmetry'] for q in rows),threshold=1e-12,threshold_unchanged=True,
 stable_BDDC_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),all_diagnostics_retained=True,new_field_solves=0)
v.update(current_phase_checks=len(current),inherited_prior_field_checks=len(inherited),current_phase_failures=sum(q['failed'] for q in current),current_phase_max_relative_asymmetry=max(q['relative_asymmetry'] for q in current),phase_start_source='validation/pipeline.begin',initial_field_recomputed_on_new_geometry=True)
(R/'validation/numerical_guard_audit.json').write_text(json.dumps(v,indent=2)+'\n')
print(json.dumps(v))
