from pathlib import Path
import json,hashlib,zipfile,datetime
R=Path(__file__).resolve().parent;F=R/'final_inner32_z50_leftinit'
files=sorted(p for p in F.rglob('*') if p.is_file() and p.name!='FINAL_FILES_SHA256.json')
m={p.relative_to(F).as_posix():dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size) for p in files}
(F/'FINAL_FILES_SHA256.json').write_text(json.dumps(m,indent=2)+'\n')
z=R/'final_inner32_z50_leftinit_verified.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as out:
 for p in files+[F/'FINAL_FILES_SHA256.json']:out.write(p,p.relative_to(F).as_posix())
r=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),archive=str(z),sha256=hashlib.sha256(z.read_bytes()).hexdigest(),bytes=z.stat().st_size,member_count=len(m)+1)
(R/'FINAL_PACKAGE_RECEIPT.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
