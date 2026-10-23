"""Distinguish a true polygon face switch from its conservative smoothing."""
import json,math,time
import numpy as np
from design_coordinates import separation_x,Dual
from case_spec import read_case,layout
from telemetry import ROOT,atomic_json,emit
def main():
    c=read_case();t=math.pi/4;g=np.eye(12)[0]
    d=separation_x(Dual(t,g),t,5.4,4.9,5,3,c);v=d.v;ad=d.g[0];rows=[]
    for h in [1e-3,1e-4,1e-5,1e-6,1e-7,3e-8,1e-8]:
        plus=separation_x(t+h,t,5.4,4.9,5,3,c);minus=separation_x(t-h,t,5.4,4.9,5,3,c)
        rows.append(dict(step_rad=h,right=(plus-v)/h,left=(v-minus)/h,central=(plus-minus)/(2*h),Taylor_plus=abs(plus-v-h*ad),Taylor_minus=abs(minus-v+h*ad)))
    orders=[math.log(rows[j-1]['Taylor_plus']/rows[j]['Taylor_plus'])/math.log(rows[j-1]['step_rad']/rows[j]['step_rad']) for j in range(1,len(rows))]
    exact=json.loads((ROOT/'validation/exact_face_switch_probe.json').read_text())
    last=rows[-1];assert abs(last['central']-ad)/abs(ad)<5e-5
    # One-sided estimates have O(h) bias. Verify their limiting agreement
    # by measured first-order gap decay and one-sided Richardson limits.
    prev=rows[-2];h1,h2=prev['step_rad'],last['step_rad']
    limits={k:(h1*last[k]-h2*prev[k])/(h1-h2) for k in ('right','left')}
    gap_order=math.log(abs(prev['right']-prev['left'])/abs(last['right']-last['left']))/math.log(h1/h2)
    assert .9<gap_order<1.1,(gap_order,rows)
    assert max(abs(v-ad) for v in limits.values())<2e-5,(ad,limits)
    assert abs(limits['right']-limits['left'])<2e-5,(ad,limits)
    assert 1.8<orders[-1]<2.2,orders
    assert abs(exact['exact_one_sided'][-1]['right']-exact['exact_one_sided'][-1]['left'])>.1
    boundary=[]
    for dx in [-1e-4,0,1e-4]:
        x=[-13.8,-13.8+exact['exact_threshold_mm']+dx,43/6,46/3]
        try:q=layout(c,[45,45,-60,104],[5.4,4.9,4.54,5.55],x);ok=True;gap=q['minimum_clearance_mm']
        except ValueError as ex:ok=False;gap=str(ex)
        assert ok==(dx>=0),(dx,ok,gap);boundary.append(dict(dx_from_exact_boundary_mm=dx,accepted=ok,clearance_or_error=gap))
    r=dict(passed=True,exact_geometry_is_piecewise_smooth=True,exact_one_sided=exact['exact_one_sided'],smoothed_derivative_mm_per_rad=ad,smoothed_rows=rows,Taylor_orders=orders,one_sided_gap_order=gap_order,one_sided_Richardson_limits=limits,smoothing=c['design'],extra_conservatism_at_probe_mm=v-exact['exact_threshold_mm'],boundary_tests=boundary,note='The support minimum uses a symmetric log-sum-exp upper approximation; absolute values and bounds use positive-width sqrt smoothing. Exact polygon distance is a feasibility gate, not differentiated at a face switch. Raw finite-step one-sided derivatives differ by O(h); extrapolated limits and second-order remainders verify the smooth representation. This does not assert differentiability of the original exact constraint or equate its one-sided derivatives with the surrogate gradient. Neither physical objective nor 0.02 mm clearance was relaxed.')
    atomic_json(ROOT/'validation/smooth_face12.json',r);emit('smooth_face12_passed',derivative=ad,last_right=last['right'],last_left=last['left'],last_Taylor_order=orders[-1],extra_conservatism_mm=r['extra_conservatism_at_probe_mm'])
if __name__=='__main__':
    try:main()
    except BaseException:
        import traceback
        (ROOT/'logs'/('smooth_face_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');raise
