import sys,json,copy
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R.parent/'code'))
from roundoff_gate import accepted,CEILING,LIMITS
d=dict(before_relative_residual=2.33e-14,corrected_relative_residual=2.331e-14,recomputed_relative_residuals=[2.33e-14,2.33e-14],correction_relative=1e-15,ROI_vector_change_relative=1e-13,CV_change_ppm=1e-8,objective_change_relative=1e-12)
assert accepted(d);checks=['verified_floor_accepted']
for key,value in [('before_relative_residual',5.01e-14),('corrected_relative_residual',1e-14),('correction_relative',2e-12),('ROI_vector_change_relative',1e-8),('CV_change_ppm',1e-4),('objective_change_relative',1e-8),('correction_relative',float('nan'))]:
 x=copy.deepcopy(d);x[key]=value;assert not accepted(x),key;checks.append('reject_'+key)
x=copy.deepcopy(d);x['recomputed_relative_residuals']=[2.33e-14,3e-14];assert not accepted(x);checks.append('reject_unstable_residual')
out=dict(passed=True,checks=checks,ceiling=CEILING,limits=LIMITS,strict_target_unchanged=2e-14)
(R/'ROUNDOFF_REGRESSION_RETEST.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
