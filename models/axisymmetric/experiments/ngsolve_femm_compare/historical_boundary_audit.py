"""Read-only audit of representative saved FEMM models, no active-run writes."""
from pathlib import Path
import re,json,hashlib
ROOT=Path(r'C:\Users\shiro\Documents\Codex\2026-10-12\task\FemmOpt_one_sided\runs')
DEST=Path(r'C:\dev\ngsolve_femm_compare\deliverables')
def section(t,key):
    m=re.search(r'\['+key+r'\]\s*=\s*(\d+)\s*\n',t)
    if not m:return []
    return [list(map(float,s.split())) for s in t[m.end():].splitlines()[:int(m[1])]]
rows=[]
for folder in sorted(ROOT.iterdir()):
    if not folder.is_dir() or not any(x in folder.name for x in ['H7','H17','H25','H40']):continue
    candidates=[folder/'initial_model.fem',folder/'best_model.fem']
    if not any(p.exists() for p in candidates):candidates=list(folder.glob('*.fem'))[:3]
    for p in candidates:
        if not p.exists():continue
        t=p.read_text();v=lambda k:float(re.search(r'\['+k+r'\]\s*=\s*(\S+)',t)[1]) if re.search(r'\['+k+r'\]',t) else None
        bd=[int(n) for n in re.findall(r'<BdryType>\s*=\s*(\d+)',t)];labels=section(t,'NumBlockLabels');arcs=section(t,'NumArcSegments');pts=section(t,'NumPoints')
        external=[x for x in labels if int(x[-1])&1];periodic=any(b in [4,5] for b in bd)
        attached=bool(external) and not periodic and v('extRi') and v('extRo')
        rows.append({'run':folder.name,'file':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'extRi_mm':v('extRi'),'extRo_mm':v('extRo'),'extZo_mm':v('extZo'),'boundary_formats':bd,'periodic_present':periodic,'external_labels':external,'arc_segments':arcs,'arc_endpoints_mm':[[pts[int(s[0])][:2],pts[int(s[1])][:2]] for s in arcs],'diagnosis':'legacy attached external annulus; invalid open-boundary topology' if attached else 'no legacy topology detected; inspect individual details','inner_effective_mu_r':(v('extRo')/v('extRi'))**3 if attached else None,'outer_effective_mu_r':v('extRo')/v('extRi') if attached else None})
out={'scope':'Representative root initial/best saved models; no workers or running files modified. Percent field shifts are geometry-dependent and cannot be transferred between H7/H17/H25/D80H40.','models':rows}
(DEST/'historical_boundary_audit.json').write_text(json.dumps(out,indent=2));print(json.dumps([{k:x[k] for k in ['run','diagnosis','extRi_mm','extRo_mm']} for x in rows],indent=2))
