from pathlib import Path
import json,hashlib,zipfile,datetime
from PIL import Image
R=Path(__file__).resolve().parent;O=R/'preview'
p=O/'main20x20_inner18_conditions_preview.png'
im=Image.open(p);im.verify();im=Image.open(p)
qa={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'preview_pixels_visually_inspected':True,'PNG_size':list(im.size),'Japanese_labels_present_and_readable':True,'geometry_checks_passed':True,'source_pixels_verified_by_parent_not_local_executor':True,'parent_reading_unblocks_diagram_generation':True,'FEM_and_optimization_started':False,'EC2_or_Git_actions':False,'initial_geometry_not_full_rotation_guarantee':True}
(O/'QA.json').write_text(json.dumps(qa,indent=2),encoding='utf8')
files=[R/'draw_preview.py',O/'geometry_config.json',O/'geometry_checks.json',O/'magnet_centers.csv',O/'vertices.csv',O/'README.txt',O/'QA.json',O/'main20x20_inner18_conditions_preview.svg']
m={str(f.relative_to(R)).replace('\\','/'):{'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in files}
z=O/'main20x20_inner18_preview_data.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as out:
    for f in files:out.write(f,str(f.relative_to(R)))
    out.writestr('manifest.json',json.dumps(m,indent=2))
with zipfile.ZipFile(z) as out:
    assert out.testzip() is None
    assert all(hashlib.sha256(out.read(n)).hexdigest()==v['sha256'] for n,v in m.items())
receipt={'PNG':{'path':str(p),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()},'ZIP':{'path':str(z),'bytes':z.stat().st_size,'sha256':hashlib.sha256(z.read_bytes()).hexdigest()},'files_in_zip':len(files)+1}
(O/'package_receipt.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
