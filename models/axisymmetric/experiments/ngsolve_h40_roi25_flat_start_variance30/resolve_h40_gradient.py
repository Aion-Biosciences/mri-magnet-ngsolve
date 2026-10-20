"""Preserve the coarse-step check and verify its truncation error with finer steps."""
from pathlib import Path
import json,shutil
import numpy as np
from gradient_h40 import final_gradient
from optimization_run import write_json
ROOT=Path(__file__).resolve().parent
def main():
    path=ROOT/'study/final_summary.json';s=json.loads(path.read_text())
    if not all(c['passed'] for c in s['checks']):raise RuntimeError('Forward numerical check failed; diagnose that separately before resolving gradient')
    archive=ROOT/'verification/final_gradient_before_step_refinement.json'
    if archive.exists():raise FileExistsError('Gradient refinement already attempted')
    shutil.copyfile(ROOT/'verification/final_gradient_validation.json',archive)
    shutil.copyfile(path,ROOT/'study/validation_before_gradient_refinement.json')
    g=final_gradient(np.array(s['optimization']['selected_p_mm']));s['final_gradient_validation']=g;s['validation_passed']=g['passed']
    s['timing_s']['additional_gradient_step_refinement']=g['wall_s'];s['timing_s']['validation_current_run']+=g['wall_s']
    write_json(path,s)
    if not g['passed']:raise RuntimeError('Refined final gradient verification failed')
if __name__=='__main__':main()
