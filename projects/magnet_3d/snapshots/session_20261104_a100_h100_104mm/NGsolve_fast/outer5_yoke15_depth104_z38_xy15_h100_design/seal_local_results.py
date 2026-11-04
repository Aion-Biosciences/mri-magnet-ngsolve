"""Seal verified local evidence only after explicit visual review is recorded."""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

P = Path(__file__).resolve().parents[1]
R = P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1'
A = P/'artifacts/h100_yoke15_roi38_20261104'
read = lambda p: json.loads(p.read_text(encoding='utf8'))
def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(8*1024**2), b''):
            h.update(block)
    return h.hexdigest()
def save(p, obj):
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf8')

start = time.monotonic()
assert not (R/'completion.json').exists()
qa = read(R/'validation/visual_QA.json')
assert qa['passed']
for q in qa['images']:
    assert sha(R/q['path']) == q['sha256']
checks = read(R/'independent_checks/results.json')
assert checks['accepted']
assert read(R/'validation/final_slit_geometry.json')['passed']
assert read(R/'validation/gpu_all_execution_metadata.json')['passed']
assert read(R/'validation/numerical_guard_audit.json')['passed']
recovery = read(A/'retrieval_receipt.json')
assert recovery['verified']
previous = read(R/'source/protected_previous_files.json')
for rel, h in previous['files'].items():
    assert sha(P/'runs'/previous['source_run']/rel) == h
result = read(R/'results/optimization_result.json')
assert result['iterations'] <= 30
gpu = read(R/'output/gpu_usage_analysis.json')
assert gpu['coverage']['sequence_contiguous'] and gpu['coverage']['passed']
pipeline = read(R/'validation/remote_pipeline_complete.json')
local_timing = read(R/'local_finalization_timing.json')
assert all(q['returncode'] == 0 for q in local_timing)
files = []
for p in R.rglob('*'):
    rel = p.relative_to(R)
    if not p.is_file() or any(q in ('cache', 'tmp', '__pycache__') for q in rel.parts):
        continue
    if rel.as_posix() in ('final_delivery_manifest.json', 'completion.json'):
        continue
    assert not p.is_symlink()
    files.append({'path': rel.as_posix(), 'bytes': p.stat().st_size, 'sha256': sha(p)})
save(R/'final_delivery_manifest.json', {'files': files, 'count': len(files), 'bytes': sum(q['bytes'] for q in files)})
now = datetime.now(timezone.utc)
begin = datetime.fromisoformat(read(R/'prepared.json')['utc'])
seal = dict(complete=True, utc=now.isoformat(), iterations=result['iterations'],
            selected_evaluation=Path(result['selected']['source_folder']).name,
            termination=result['termination'], strict_KKT_certified=False,
            independent_checks_passed=True, full_GPU_logging_verified=True,
            visual_QA=True, previous_key_evidence_hashes_unchanged=True,
            recovered_remote_file_count=recovery['files'],
            local_manifest_count=len(files), local_manifest_bytes=sum(q['bytes'] for q in files),
            manifest_sha256=sha(R/'final_delivery_manifest.json'), seal_wall_s=time.monotonic()-start,
            instance_lifecycle_changed=False,
            timing=dict(recorded_preparation_utc=begin.isoformat(), local_completion_utc=now.isoformat(),
                        total_wall_s_from_run_preparation=(now-begin).total_seconds(),
                        earlier_read_only_inspection_not_included=True,
                        remote_pipeline_wall_s=pipeline['wall_s'], recovery_wall_s=recovery['wall_s'],
                        local_postprocessing=local_timing))
save(R/'completion.json', seal)
print(json.dumps(seal), flush=True)
