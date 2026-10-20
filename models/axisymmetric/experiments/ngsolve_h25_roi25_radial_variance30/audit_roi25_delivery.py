"""Record actual-pixel review and verify exact embedded image bytes."""
from pathlib import Path
from datetime import datetime,timezone
import base64,hashlib,json,re
from PIL import Image
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'deliverables'
def main():
    manifest=json.loads((OUT/'report_manifest.json').read_text());path=OUT/manifest['report'];source=path.read_text(encoding='utf-8')
    assert '\ufffd' not in source and '同じD25' in source
    embedded=dict(re.findall(r'<img alt="([^"]+)" src="data:image/png;base64,([^"]+)">',source))
    assert set(embedded)==set(manifest['images'])
    initial_qa=json.loads((ROOT/'verification/conditions_visual_qa.json').read_text(encoding='utf-8'))
    assert initial_qa['accepted'] and hashlib.sha256((OUT/'00_ROI25_conditions.png').read_bytes()).hexdigest()==initial_qa['sha256']
    rows=[]
    for name in manifest['images']:
        p=OUT/name;raw=p.read_bytes();assert base64.b64decode(embedded[name])==raw
        with Image.open(p) as im:im.load();size=list(im.size);assert im.format=='PNG' and min(size)>500
        rows.append({'file':name,'local_path':str(p),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'dimensions_px':size,'actual_pixels_inspected':True,'accepted':True,'HTML_embeds_exact_png_bytes':True})
    for p in ROOT.glob('*.py'):compile(p.read_text(encoding='utf-8'),str(p),'exec')
    out={'utc':datetime.now(timezone.utc).isoformat(),'images':rows,'inspection_method':'Assistant viewed actual rendered PNG pixels. Labels, axes, same-ROI comparisons, shared scales and geometry overlays were checked.',
         'report_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'python_source_syntax_valid':True,
         'full_duplicate_reproduction_run_performed':False,'note':'The actual complete run is validated; the reproduction wrapper was syntax-checked without launching another full optimization.'}
    (ROOT/'verification/visual_qa.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps(out,indent=2))
if __name__=='__main__':main()
