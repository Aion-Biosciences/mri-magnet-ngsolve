"""Finalize archive-copy curation and verify report links; never edit originals."""
import json, re
from collections import Counter
from pathlib import Path
import archive_20261104_a100_h100 as a

stage=a.STAGE;cat=stage/a.CAT;payload=[];records=[]
for f in sorted(cat.glob('payload_files_*.json')):payload+=a.read(f)
for f in sorted(cat.glob('source_inventory_*.json')):records+=a.read(f)
assert payload and records
removed=[];kept=[]
for row in payload:
    rel=Path(row['source_relative_path'])
    reason=None
    if any(p.startswith(('render_v','qa_render_')) for p in rel.parts):reason='duplicate PDF rendering retained locally'
    if rel.suffix.lower() in {'.npz','.npy'}:reason='existing project Git policy: arrays retained locally with SHA256'
    if rel.name=='global_field_streamlines_v1.png' and (a.P/rel).with_name('global_field_streamlines_v2.png').exists():reason='superseded plot; final v2 retained'
    if reason:
        target=(stage/row['path']).resolve()
        assert target.is_relative_to(stage.resolve()) and target.is_file()
        target.unlink()
        removed.append(dict(source_relative_path=rel.as_posix(),reason=reason))
    else:kept.append(row)
dispositions={q['source_relative_path']:q['reason'] for q in removed}
for row in records:
    if row['source_relative_path'] in dispositions:row['disposition']=dispositions[row['source_relative_path']]
for name in ['archive_20261104_a100_h100.py','finalize_20261104_archive.py','audit_20261104_staged.py']:
    source=a.P/'tools'/name
    assert source.is_file()
    rel=source.relative_to(a.P).as_posix();target=stage/a.SNAP/rel
    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes());a.check(target)
    kept=[q for q in kept if q['source_relative_path']!=rel]
    kept.append(dict(path=(a.SNAP/rel).as_posix(),source_relative_path=rel,bytes=source.stat().st_size,sha256=a.sha(source),original_sha256=a.sha(source)))
    records=[q for q in records if q['source_relative_path']!=rel]
    records.append(dict(source_relative_path=rel,source_root='C:/dev/NGsolve_fast',bytes=source.stat().st_size,sha256=a.sha(source),disposition='copied unchanged; final archive utility'))
for label,rows in [('payload_files',kept),('source_inventory',records)]:
    # Exact, checked staging files only; originals and repository are untouched.
    for old in cat.glob(label+'_*.json'):
        assert old.resolve().is_relative_to(stage.resolve());old.unlink()
    for i in range(0,len(rows),400):a.write(cat/f'{label}_{i//400:03d}.json',rows[i:i+400])
prep=a.read(cat/'preparation.json')
prep.setdefault('initial_selection_formats',prep['formats'])
prep.update(payload_files=len(kept),payload_bytes=sum(q['bytes'] for q in kept),source_files_hashed=len(records),source_bytes=sum(q['bytes'] for q in records),archive_curation_removed=prep.get('archive_curation_removed',[])+removed,
            formats=dict(Counter(Path(q['path']).suffix for q in kept)),size_policy='2 MiB general; final PNG/PDF up to 10 MiB. All NPZ/NPY remain local according to existing project Git policy.')
a.write(cat/'preparation.json',prep)
(stage/a.SNAP.parent/'README.md').write_text(a.make_readme(),encoding='utf8')
reports=[stage/a.SNAP.parent/'README.md']
for name in a.RUNS:reports+=list((stage/a.SNAP/'runs'/name/'output').glob('*.md'))
missing=[];links=0
for p in reports:
    for link in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',p.read_text(encoding='utf8')):
        if link.startswith(('http:','https:','#','mailto:')):continue
        links+=1
        target=(p.parent/link.split('#')[0]).resolve()
        if not target.is_file():missing.append(dict(report=p.relative_to(stage).as_posix(),link=link))
a.write(cat/'report_link_audit.json',dict(passed=not missing,links_checked=links,missing=missing))
assert not missing,missing
a.verify(stage)
print(json.dumps(dict(removed_duplicate_assets=len(removed),report_links=links,payload_files=len(kept),payload_bytes=sum(q['bytes'] for q in kept))))
