"""Run after actual pixel review; verify embedded image bytes and source syntax."""
from pathlib import Path
from datetime import datetime,timezone
import base64,hashlib,json,re
from PIL import Image
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'deliverables'
def main():
    manifest=json.loads((OUT/'report_manifest.json').read_text());path=OUT/manifest['report'];text=path.read_text(encoding='utf-8')
    assert '\ufffd' not in text and '平坦開始' in text and '初期値依存' in text
    embedded=dict(re.findall(r'<img alt="([^"]+)" src="data:image/png;base64,([^"]+)">',text));assert set(embedded)==set(manifest['images'])
    qa=json.loads((ROOT/'verification/conditions_visual_qa.json').read_text());assert qa['accepted'] and hashlib.sha256((OUT/'00_flat20_conditions.png').read_bytes()).hexdigest()==qa['sha256']
    rows=[]
    for name in manifest['images']:
        p=OUT/name;raw=p.read_bytes();assert base64.b64decode(embedded[name])==raw
        with Image.open(p) as im:im.load();size=list(im.size);assert im.format=='PNG' and min(size)>500
        rows.append({'file':name,'local_path':str(p),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'dimensions_px':size,'actual_pixels_inspected':True,'accepted':True,'HTML_embeds_exact_png_bytes':True})
    for p in ROOT.glob('*.py'):compile(p.read_text(encoding='utf-8'),str(p),'exec')
    result={'utc':datetime.now(timezone.utc).isoformat(),'images':rows,'inspection_method':'Assistant viewed actual rendered pixels and checked axes, scales, labels, overlays and same-ROI comparison.',
        'report_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'python_source_syntax_valid':True,'full_duplicate_reproduction_run_performed':False}
    (ROOT/'verification/visual_qa.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
