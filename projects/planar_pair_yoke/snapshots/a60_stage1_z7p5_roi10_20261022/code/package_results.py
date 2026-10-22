"""Index local results and create/verify a lightweight, non-FEM-binary archive."""
from pathlib import Path
import json,hashlib,zipfile,datetime
R=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    excluded_names={'checksums_manifest.json','delivery_integrity.json'}
    files=[p for p in R.rglob('*') if p.is_file() and p.suffix!='.zip'
           and p.name not in excluded_names and not any(q in p.parts for q in ['.mplconfig','__pycache__','review'])]
    manifest={str(p.relative_to(R)).replace('\\','/'):dict(bytes=p.stat().st_size,sha256=digest(p)) for p in sorted(files)}
    (R/'checksums_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    package_files=[p for p in files if p.suffix not in ['.vol','.sol','.npz']]
    package_files.append(R/'checksums_manifest.json')
    archive=R/'A60_inner_return_ROI10_optimization_light.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for p in sorted(package_files):z.write(p,str(p.relative_to(R)).replace('\\','/'))
    with zipfile.ZipFile(archive) as z:
        bad=z.testzip();assert bad is None,bad
        for info in z.infolist():
            local=R/info.filename
            assert hashlib.sha256(z.read(info)).hexdigest()==digest(local),info.filename
        members=len(z.infolist())
    record=dict(verified_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        archive=archive.name,bytes=archive.stat().st_size,sha256=digest(archive),members=members,
        CRC_passed=True,all_archive_member_SHA256_match_local=True,indexed_local_files=len(manifest),
        excluded_heavy_formats=['.vol','.sol','.npz'],excluded_review_renders=True,
        full_FEM_data_remains_local=True)
    (R/'delivery_integrity.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record))
if __name__=='__main__':main()
