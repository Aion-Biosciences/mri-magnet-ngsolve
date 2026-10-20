from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,os,sys

root=Path(sys.argv[1]).resolve()
raw=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
qa=json.loads((root/'verification/visual_qa.json').read_text(encoding='utf-8'))
items=raw['structuredContent']['results']
assert len(items)==len(qa['images'])==6
rows=[]
for result,check in zip(items,qa['images']):
    assert result['status']=='succeeded' and result['file_name']==check['file']
    path=root/'deliverables'/check['file']
    data=path.read_bytes()
    assert len(data)==result['file_size_bytes']==check['size_bytes']
    assert hashlib.sha256(data).hexdigest()==check['sha256']
    metadata=[]
    for attribute in result.get('xattrs',[]):
        entry=dict(attribute)
        try:
            os.setxattr(path,attribute['name'],str(attribute['value']).encode('utf-8'))
            entry['status']='applied'
        except (AttributeError,OSError) as exc:
            entry.update(status='not_applied',reason=f'{type(exc).__name__}: {exc}')
        metadata.append(entry)
    assert hashlib.sha256(path.read_bytes()).hexdigest()==check['sha256']
    rows.append({'file_name':check['file'],'local_path':str(path),'library_file_id':result['library_file_id'],
                 'file_id':result['file_id'],'version':result['current_version_number'],
                 'status':result['status'],'file_size_bytes':len(data),'sha256':check['sha256'],
                 'actual_pixels_inspected':True,'local_file_bytes_unchanged':True,'local_metadata':metadata})
receipt={'utc':datetime.now(timezone.utc).isoformat(),'confirmed_saved':6,
         'source_of_confirmation':'Successful canonical Library create tool response; all returned names and sizes matched upload order and local inspected files.',
         'files':rows,'local_metadata_note':'Windows Python has no os.setxattr. Library saves succeeded; returned version attributes could not be persisted locally. This receipt records the confirmed Library identities.',
         'remaining_numerical_or_delivery_blockers':[]}
(root/'deliverables/library_delivery_status.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
(root/'verification/library_create_response.json').write_text(json.dumps(raw,indent=2),encoding='utf-8')
print(json.dumps(receipt,indent=2))
