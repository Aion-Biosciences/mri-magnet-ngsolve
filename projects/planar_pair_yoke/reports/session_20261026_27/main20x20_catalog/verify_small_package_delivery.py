from pathlib import Path
import json,hashlib,zipfile,csv
root=Path(__file__).resolve().parent
out=root/'packages_under10MB'
archives=[]
for group in ['figures','data']:
    index=json.loads((out/f'{group}_index.json').read_text(encoding='utf-8'))
    records=json.loads((out/f'{group}_library_records.json').read_text(encoding='utf-8'))
    by_name={r['file_name']:r for r in records}
    for a in index['archives']:
        r=by_name[a['file']]
        assert r['status']=='succeeded'
        assert a['bytes']==r['file_size_bytes']<10_000_000
        assert hashlib.sha256(Path(a['path']).read_bytes()).hexdigest()==a['sha256']
        a.update(library_file_id=r['library_file_id'],file_id=r['file_id'])
        archives.append(a)
with zipfile.ZipFile(root/'main20x20_reusable_figures_and_data.zip') as original:
    expected=set(original.namelist())-{'DELIVERABLE_SHA256.json','main20x20_optimization_catalog_A4.pdf'}
    members=[n for a in archives for n in a['source_members']]
    assert len(members)==len(set(members))
    assert set(members)==expected
    original_sha=hashlib.sha256((root/'main20x20_reusable_figures_and_data.zip').read_bytes()).hexdigest()
    assert original_sha=='99f19d6be33307b4a2e2684d8924b90b050a349874f2b418f2192fa6ca42e7db'
    with (out/'all_contents.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['archive','library_file_id','member','bytes','sha256'])
        for a in archives:
            for n in a['source_members']:
                b=original.read(n)
                w.writerow([a['file'],a['library_file_id'],n,len(b),hashlib.sha256(b).hexdigest()])
summary={'all_library_saves_succeeded':True,'all_below_10000000_bytes':True,'original_archive_unchanged':True,'original_member_files':len(members),'no_duplicate_original_members':True,'coverage':'All original entries except separately delivered PDF and replaced archive-wide hash manifest','metadata_warning':'Windows os.setxattr unsupported; Library saves succeeded. IDs/version are recorded in local JSON.','archives':archives}
(out/'delivery_manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in summary.items() if k!='archives'},ensure_ascii=False))
print('data01 common files: '+', '.join(n for n in archives[2]['source_members'] if '/' not in n))
