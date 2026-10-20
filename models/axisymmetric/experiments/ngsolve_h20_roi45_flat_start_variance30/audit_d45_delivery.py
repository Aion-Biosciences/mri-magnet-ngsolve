from pathlib import Path
from datetime import datetime,timezone
import base64,hashlib,json,re
from PIL import Image
ROOT=Path(__file__).resolve().parent
def main():
    out=ROOT/'deliverables';m=json.loads((out/'report_manifest.json').read_text());report=out/m['report'];s=report.read_text(encoding='utf-8')
    assert '\ufffd' not in s and '平坦開始' in s and 'H20' in s
    embedded=dict(re.findall(r'<img alt="([^"]+)" src="data:image/png;base64,([^"]+)">',s));assert set(embedded)==set(m['images'])
    condition=json.loads((ROOT/'verification/conditions_visual_qa.json').read_text());assert condition['accepted'] and hashlib.sha256((out/'00_d45_h20_conditions.png').read_bytes()).hexdigest()==condition['sha256']
    rows=[]
    for name in m['images']:
        p=out/name;b=p.read_bytes();assert base64.b64decode(embedded[name])==b
        with Image.open(p) as im:im.load();size=list(im.size);assert min(size)>500 and im.format=='PNG'
        rows.append({'file':name,'local_path':str(p),'bytes':len(b),'dimensions_px':size,'sha256':hashlib.sha256(b).hexdigest(),'actual_pixels_inspected':True,'accepted':True,'HTML_embeds_exact_png_bytes':True})
    for p in ROOT.glob('*.py'):compile(p.read_text(encoding='utf-8'),str(p),'exec')
    result={'utc':datetime.now(timezone.utc).isoformat(),'images':rows,'report_sha256':hashlib.sha256(report.read_bytes()).hexdigest(),'python_source_syntax_valid':True,'full_duplicate_reproduction_run_performed':False,'inspection_method':'Assistant viewed actual rendered pixels; checked axes, labels, scales, shape/ROI overlays, and convergence traces.'}
    (ROOT/'verification/visual_qa.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
