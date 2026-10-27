import hashlib,zipfile,datetime,psutil
r=json.loads((B/'FINAL_PACKAGE_RECEIPT.json').read_text());z=B/'final_inner32_z50_leftinit_verified.zip';assert hashlib.sha256(z.read_bytes()).hexdigest()==r['sha256']
F=B/'deliverables_final';F.mkdir(exist_ok=False)
with zipfile.ZipFile(z) as archive:
 assert all(not n.startswith('/') and '..' not in Path(n).parts for n in archive.namelist());archive.extractall(F)
m=json.loads((F/'FINAL_FILES_SHA256.json').read_text())
for n,v in m.items():
 p=F/n;assert p.stat().st_size==v['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==v['sha256'],n
r.update(remote_archive=str(z),remote_deliverables=str(F),remote_members_hash_verified=len(m),UTC_remote_verified=datetime.datetime.now(datetime.timezone.utc).isoformat())
(B/'FINAL_BACKUP_VERIFIED.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
