import numpy as np
from run_d45 import ROOT,load
from optimization_run import write_json
from gradient_d45 import final_gradient

def main():
 p=np.asarray(load(ROOT/'study/optimization_summary.json')['selected_p_mm'])
 meta={'p_mm':p.tolist(),'optimization_n':load(ROOT/'study/numerical_settings.json')['optimization_n']}
 if (ROOT/'verification/final_gradient_parameters.json').exists() and (ROOT/'verification/final_gradient_validation.json').exists() and load(ROOT/'verification/final_gradient_parameters.json')==meta and load(ROOT/'verification/final_gradient_validation.json')['passed']:
  print('FINAL GRADIENT ALREADY VERIFIED',flush=True);return
 g=final_gradient(p)
 write_json(ROOT/'verification/final_gradient_parameters.json',{'p_mm':p.tolist(),'optimization_n':load(ROOT/'study/numerical_settings.json')['optimization_n']})
 if not g['passed']:raise RuntimeError('Final gradient gate failed')
if __name__=='__main__':main()
