"""Fresh independent checks at a minimum-angle numerical-margin design."""
import json,time,traceback
import numpy as np
from run_optimize import Search,R,save,utc
from design3d import valid
s=Search()
try:
 raw=json.loads((R/'results/selected_candidate.json').read_text())
 projection=json.loads((R/'validation/small_margin_geometry.json').read_text())
 x=np.asarray(projection['angles10_rad']); assert valid(s.template,x)
 assert np.max(np.abs(np.rad2deg(x-np.array(raw['angles10_rad']))))<.1
 settings={'cold':{'order':4,'scale':1.3,'extent':480.},'p5':{'order':5,'scale':1.3,'extent':480.},'outer':{'order':4,'scale':1.3,'extent':960.}}
 start=time.monotonic();s.emit('small_margin_independent_checks',angle_change_deg=projection['angle_change_deg'])
 jobs={n:s.pool.submit(s.evaluate,x,'final_small_margin_'+n,v) for n,v in settings.items()}
 checks={n:f.result() for n,f in jobs.items()}
 assert all(r['mean_mT']>=28. and r['nonlinear_residual']<1e-12 and r['minimum_gap_mm']>=.5-1e-8 for r in checks.values()), 'Independent check failed; do not adopt'
 selected=checks['cold'];assert selected['J']<s.initial['J']
 out=dict(utc=utc(),raw_optimizer_endpoint=raw,adopted_design=selected,independent_checks=checks,validation_margin_restoration=[projection],angle_change_from_raw_deg=np.rad2deg(x-np.array(raw['angles10_rad'])).tolist(),physical_mean_floor_mT=28.,all_mean_constraints_passed=True,reference_for_final_plot='p5',reference=checks['p5'],strict_KKT_certified=False,parallel_check_wall_s=time.monotonic()-start,concurrency='three separate 16-NGSolve-thread processes; BLAS1',superseded_margin_attempt='phase_archive/superseded_large_margin; not adopted due unnecessarily large angle displacement')
 save(R/'results/final_validation.json',out);s.emit('independent_verification_complete',verified_mean_mT=checks['p5']['mean_mT'],verified_weighted_RMS_ppm=checks['p5']['weighted_RMS_ppm'])
except BaseException as e:
 save(R/'results/validation_failure_small_margin.json',dict(utc=utc(),error=repr(e),traceback=traceback.format_exc()));s.emit('validation_failed',error=repr(e));raise
finally:s.close()
