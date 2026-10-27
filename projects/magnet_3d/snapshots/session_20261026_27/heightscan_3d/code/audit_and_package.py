import json,pathlib,hashlib,ast,csv,zipfile,datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def main():
    inspection=json.loads((ROOT/'config/inspection.json').read_text());source=pathlib.Path(inspection['source'])
    preserved=[]
    for r in inspection['source_hashes']:
        p=source/r['path'];now=sha(p);assert now==r['sha256']
        preserved.append({**r,'verified_sha256':now,'unchanged':True})
    dump(ROOT/'validation/source_preservation.json',{'source':str(source),'all_10_unchanged':True,'files':preserved})
    syntax=[]
    for p in (ROOT/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'));syntax.append(p.name)
    parsed=[]
    for p in ROOT.rglob('*.json'):
        json.loads(p.read_text(encoding='utf-8-sig'));parsed.append(str(p.relative_to(ROOT)))
    rows=list(csv.DictReader((ROOT/'resonance_volume_22points.csv').open(encoding='utf-8-sig')))
    assert len(rows)==22
    files=[]
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file() or p.suffix=='.zip' or p.name in ('deliverable_manifest.json','final_audit.json'):continue
        # Keep heavy numeric caches local; hash but do not include them in the bundle.
        files.append({'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p),'included_in_light_bundle':p.suffix.lower() not in ('.npy','.npz') and not p.name.startswith('library_')})
    dump(ROOT/'deliverable_manifest.json',{'files':files,'large_arrays_remain_local':True,'source_mesh_solution_not_in_bundle':True})
    zip_path=ROOT/'reproducible_postprocessing.zip'
    with zipfile.ZipFile(zip_path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for r in files:
            if r['included_in_light_bundle']:z.write(ROOT/r['path'],r['path'])
        z.write(ROOT/'deliverable_manifest.json','deliverable_manifest.json')
    with zipfile.ZipFile(zip_path) as z:assert z.testzip() is None;count=len(z.namelist())
    dump(ROOT/'validation/final_audit.json',{'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'syntax_checked':syntax,'JSON_files_parsed':len(parsed),'CSV_rows':len(rows),'source_files_unchanged':len(preserved),'zip_entries':count,'zip_bytes':zip_path.stat().st_size,'zip_sha256':sha(zip_path),'zip_test_pass':True})
    print(json.dumps({'source_unchanged':len(preserved),'syntax_files':len(syntax),'json_files':len(parsed),'zip_entries':count,'zip_bytes':zip_path.stat().st_size}),flush=True)
if __name__=='__main__':main()
