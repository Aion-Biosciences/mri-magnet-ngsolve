"""Constitutive inversion feasibility only; no 3D FEM or changed material model."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import sys,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'case_copy/code'))
import numpy as np
from scipy.optimize import brentq
from scipy.interpolate import PchipInterpolator
from material_law import SteelLaw,MU0

def main():
    start=time.perf_counter();cfg=json.loads((ROOT/'case_copy/config/case.json').read_text());s=cfg['steel'];law=SteelLaw(s['selected'],s['tail'],s['tail_transition_T'])
    B=np.linspace(0.,2.2,1001);H=law.evaluate(B);dH=law.evaluate(B,1)
    assert np.all(dH>0) and np.all(np.diff(H)>0)
    back=np.array([0. if h==0 else brentq(lambda b:float(law.evaluate(b)-h),0.,3.,xtol=1e-14,rtol=1e-14) for h in H])
    inverse_slope=1/law.evaluate(back,1)
    interior=np.linspace(law.bh[0,1],law.bh[-1,1],2001)
    exact=np.array([0. if h==0 else brentq(lambda b:float(law.evaluate(b)-h),0.,2.2,xtol=1e-14,rtol=1e-14) for h in interior])
    swapped=PchipInterpolator(law.bh[:,1],law.bh[:,0])(interior)
    delta=swapped-exact
    result={'scope':'One-dimensional material-law diagnostic only; no 3D geometry, mesh or solve. Swapped interpolation is evaluated only to show its difference, never installed in the solver.','elapsed_s':time.perf_counter()-start,'samples_forward_inverse':len(B),'sampled_B_range_T':[0.,2.2],'table_max_B_T':float(law.bh[-1,0]),'dH_dB_min_A_per_m_T':float(dH.min()),'dH_dB_max_A_per_m_T':float(dH.max()),'max_inverse_B_roundtrip_error_T':float(np.max(abs(back-B))),'inverse_dB_dH_min_T_m_per_A':float(inverse_slope.min()),'inverse_dB_dH_max_T_m_per_A':float(inverse_slope.max()),'swapping_PCHIP_axes_changes_law':{'samples':len(interior),'max_abs_delta_B_T':float(np.max(abs(delta))),'RMS_delta_B_T':float(np.sqrt(np.mean(delta**2))),'max_relative_error_away_from_zero':float(np.max(abs(delta[1:])/exact[1:]))},'magnet_linear_Br_T_for_current_Hc':float(MU0*cfg['magnet']['mur']*cfg['magnet']['Hc_A_m']),'material_law_changed':False,'recommendation':'For an H-potential solve, implement and validate the inverse of the existing H(B) and derivative 1/(dH/dB), including the same tail. Do not assume reversed-table PCHIP is identical.'}
    (ROOT/'results/scalar_material_feasibility.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
