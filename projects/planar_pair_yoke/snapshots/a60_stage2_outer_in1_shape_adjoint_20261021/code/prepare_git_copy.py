"""Prepare a verified lightweight copy in task-3; does not write to the repo.

Run only after package_results.py. A separate scoped copy approval/action is
needed for the destination outside the writable task folder. No Git commands.
"""
import hashlib,json,re,shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PAYLOAD=ROOT.parent/'stage2_shape_adjoint_git_payload_20261021'
REPO=Path(r'C:\dev\ngsolve-magnet-design')
SNAPSHOT=Path('projects/planar_pair_yoke/snapshots/a60_stage2_outer_in1_shape_adjoint_20261021')
CATALOG=Path('projects/planar_pair_yoke/catalog/stage2_outer_in1_shape_adjoint_20261021.json')

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for data in iter(lambda:f.read(1024*1024),b''):h.update(data)
    return h.hexdigest()

def main():
    completion=json.loads((ROOT/'results/completion_summary.json').read_text())
    integrity=json.loads((ROOT/'package_integrity.json').read_text())
    pipeline=json.loads((ROOT/'pipeline.json').read_text())
    assert completion['complete'] and integrity['all_manifest_hashes_verified'] and integrity['zip_integrity_passed']
    assert pipeline['stage']=='complete',pipeline
    assert not (ROOT/'pipeline.lock').exists() and not (ROOT/'optimization.lock').exists()
    assert not PAYLOAD.exists(),'Do not overwrite an existing payload'
    manifest=json.loads((ROOT/'checksums_manifest.json').read_text())
    recorded={row['path']:row for row in manifest}
    allowed={'.py','.json','.jsonl','.csv','.md','.png','.pdf','.log'}
    excluded={'checkpoints','evaluations','meshes','__pycache__'}
    selected=[]
    patterns=[r'gh[pousr]_[A-Za-z0-9]{30,}',r'github_pat_[A-Za-z0-9_]{30,}',r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',r'AKIA[A-Z0-9]{16}',r'https?://[^\s/]+:[^\s/@]+@']
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(ROOT)
        if p.suffix.lower() not in allowed or any(part in excluded for part in rel.parts):continue
        assert p.stat().st_size<10*1024**2,f'Unexpected large curated file: {rel}'
        digest=sha(p)
        if str(rel) in recorded:assert digest==recorded[str(rel)]['sha256'],str(rel)
        if p.suffix.lower() not in {'.png','.pdf'}:
            text=p.read_text(encoding='utf-8-sig',errors='replace')
            assert not any(re.search(pat,text) for pat in patterns),f'Credential-pattern review required: {rel}'
        selected.append((p,rel,digest))
    PAYLOAD.mkdir()
    rows=[]
    for source,rel,digest in selected:
        dest=PAYLOAD/SNAPSHOT/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
        assert sha(dest)==digest
        rows.append(dict(source=str(source),payload_relative_path=str(SNAPSHOT/rel),repository_relative_path=str(SNAPSHOT/rel),bytes=dest.stat().st_size,sha256=digest))
    entry={
        'id':ROOT.name,'formulation':'separately authorized planar 2D Ay, infinite depth',
        'snapshot':str(SNAPSHOT),'raw_run_path':str(ROOT),
        'condition':'A60; outer squares 5 mm at x=+-46/3 mm; inner squares 3 mm at x=+-43/6 mm; z=5 mm; all N40 multiplier 1; body and magnetization rotate together; fixed ellipse 10x2 mm at (0,18) mm; no slope removal; boundary +-960 mm',
        'completion':completion,'raw_index':str(SNAPSHOT/'checksums_manifest.json'),
        'lightweight_files':len(selected),'lightweight_bytes':sum(row['bytes'] for row in rows),
        'frozen':True,'run_writers_inside_snapshot':False,'raw_mesh_solution_arrays_and_zip_copied':False,
        'original_sources_preserved':True,'commit_or_push_performed':False,
        'reproduction':'Read snapshot README and METHOD. Create a unique writable run and recover indexed raw reference mesh/solution before running. Do not execute output writers inside the snapshot.'
    }
    cp=PAYLOAD/CATALOG;cp.parent.mkdir(parents=True,exist_ok=True);cp.write_text(json.dumps(entry,indent=2,ensure_ascii=False),encoding='utf-8')
    rows.append(dict(source='generated catalog entry',payload_relative_path=str(CATALOG),repository_relative_path=str(CATALOG),bytes=cp.stat().st_size,sha256=sha(cp)))
    plan={'repository':str(REPO),'snapshot':str(SNAPSHOT),'catalog':str(CATALOG),'files':rows,'credential_pattern_scan_passed':True,'selected_files_verified':True,'source_run_unmodified':True,'no_overwrite':True,'no_git_mutation':True,'commit_push_authorized':False}
    (PAYLOAD/'copy_plan.json').write_text(json.dumps(plan,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'payload':str(PAYLOAD),'files':len(rows),'bytes':sum(r['bytes'] for r in rows),'destination_snapshot':str(REPO/SNAPSHOT),'repository_write_performed':False}),flush=True)

if __name__=='__main__':main()
