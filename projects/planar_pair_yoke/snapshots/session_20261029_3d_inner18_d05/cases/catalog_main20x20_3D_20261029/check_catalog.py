"""Validate all displayed metrics against corresponding saved map centers."""
from pathlib import Path
import json,numpy as np,hashlib
R=Path(__file__).resolve().parent;rows=json.loads((R/'catalog_metrics.json').read_text(encoding='utf-8'));checks=[]
for c in rows:
 q=np.load(R/'data'/c['id']/'map.npz');x=q['x_mm'];z=q['z_mm'];B=q['B_T'];ix=int(np.argmin(abs(x)));iz=int(np.argmin(abs(z-c['ROI_z_mm'])))
 assert abs(x[ix])<1e-9 and abs(z[iz]-c['ROI_z_mm'])<1e-9
 center=float(np.linalg.norm(B[iz,ix])*1000);err=center-c['center_mT'];assert abs(err)<1e-7
 assert abs(c['residual_RMS_ppm']*1e-6*c['mean_mT']-c['residual_RMS_mT'])<1e-10
 assert abs(c['total_RMS_ppm']*1e-6*c['mean_mT']-c['total_RMS_mT'])<1e-10
 assert c['residual_RMS_ppm']<=c['total_RMS_ppm']+1e-7
 checks.append(dict(id=c['id'],map_center_mT=center,metric_center_mT=c['center_mT'],difference_mT=err,map_range_mm=[float(x.min()),float(x.max()),float(z.min()),float(z.max())]))
audit=json.loads((R/'source_hashes.json').read_text(encoding='utf-8'));assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==d['sha256'] for p,d in audit.items())
(R/'map_metric_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8');print(json.dumps(dict(cases=len(checks),max_center_difference_mT=max(abs(c['difference_mT']) for c in checks),all_source_hashes_unchanged=True)))
