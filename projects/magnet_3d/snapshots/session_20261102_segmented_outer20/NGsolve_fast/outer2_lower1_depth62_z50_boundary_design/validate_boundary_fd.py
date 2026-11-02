"""Independent remeshed one-sided second-order derivative at CAD topology limit."""
import json,math,sys,time
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z50_20261102_v2';sys.path.insert(0,str(R/'code'))
from gpu_search import prepare_field,worker
from design3d import valid
read=lambda p:json.loads(p.read_text())
spec=read(R/'config/experiment.json');template=read(R/'config/geometry_template.json')
source=R/'evaluations/eval_0003_3d21893f2cd4ed24_linesearch';base=read(source/'fit_result.json');x=np.array(base['angles_rad']);j=28;h=math.radians(.25)
root=R/'validation/boundary_fd';root.mkdir(exist_ok=False);start=time.perf_counter();started=datetime.now(timezone.utc).isoformat();rows={}
for factor in (.5,1.,2.):
 y=x.copy();y[j]-=factor*h;assert valid(template,y)
 folder=root/('step_'+str(factor));prepare_field(folder,y,spec,template);worker(folder,'field',spec)
 row=read(folder/'fit_result.json');assert row['nonlinear_residual']<1e-12;rows[factor]=row
 print(json.dumps(dict(factor=factor,mean_mT=row['mean_mT'],J=row['J'])),flush=True)
derivatives={}
for metric in ('J','mean_mT'):
 coarse=(3*base[metric]-4*rows[1.][metric]+rows[2.][metric])/(2*h)
 fine=(3*base[metric]-4*rows[.5][metric]+rows[1.][metric])/h
 derivatives[metric]=dict(coarse_per_rad=coarse,fine_per_rad=fine,relative_step_difference=abs(coarse-fine)/max(abs(fine),1e-12))
out=dict(passed=all(q['relative_step_difference']<.03 for q in derivatives.values()),threshold_relative=.03,
 precision_and_physical_bounds_unchanged=True,scheme='inward second-order backward remeshed differences at h and h/2',h_degrees=.25,variable=j,source=str(source),
 derivatives=derivatives,rows={str(k):v for k,v in rows.items()},started_utc=started,finished_utc=datetime.now(timezone.utc).isoformat(),elapsed_s=time.perf_counter()-start,new_field_solves=3)
(R/'validation/boundary_fd_validation.json').write_text(json.dumps(out,indent=2))
print(json.dumps({k:v for k,v in out.items() if k!='rows'}),flush=True)
assert out['passed'],'Remeshed finite difference is not stable; do not substitute it'
