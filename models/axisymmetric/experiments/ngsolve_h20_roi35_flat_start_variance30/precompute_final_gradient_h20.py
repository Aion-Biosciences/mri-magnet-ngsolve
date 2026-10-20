from validate_h20 import ROOT,load,write_json
from gradient_h20 import final_gradient
import numpy as np
if __name__=='__main__':
    p=np.asarray(load(ROOT/'study/optimization_summary.json')['selected_p_mm'])
    result=final_gradient(p)
    write_json(ROOT/'verification/final_gradient_parameters.json',{'p_mm':p,'optimization_n':load(ROOT/'study/numerical_settings.json')['optimization_n']})
    if not result['passed']:raise RuntimeError('Final derivative check failed; retain step-size evidence and diagnose')
