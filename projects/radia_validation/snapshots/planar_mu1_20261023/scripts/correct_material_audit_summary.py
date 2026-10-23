"""Correct audit scalar-CF shape using saved arrays, with no numerical backend."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,pathlib,copy
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[1]
RUN=ROOT/'runs/20261023T070216017717Z'
result=json.loads((RUN/'result.json').read_text());corrected=copy.deepcopy(result)
for name in ('FEM_P2','FEM_P3'):
    data=np.load(RUN/(name+'_material.npz'));a=data['H_native_CF_A_m'].reshape(-1);b=data['H_original_A_m'].reshape(-1)
    assert a.shape==b.shape
    error=float(np.max(np.abs(a-b)));assert error<1e-7
    corrected['checks'][name]['max_H_native_CF_vs_original_A_m']=error
    corrected['checks'][name]['saved_native_CF_shape']=list(data['H_native_CF_A_m'].shape)
corrected['correction']={'original':str(RUN/'result.json'),'reason':'NGSolve scalar CF samples were (N,1), original H was (N,). Original summary subtraction broadcast to NxN. Flattened both to N and recomputed from unchanged saved arrays. No field or constitutive solve changed.',
    'affected_fields':['checks.FEM_P2.max_H_native_CF_vs_original_A_m','checks.FEM_P3.max_H_native_CF_vs_original_A_m'],
    'original_result_retained':True,'solver_rerun':False}
out=ROOT/'results/material_audit_corrected.json';out.write_text(json.dumps(corrected,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in corrected['checks'].items()},indent=2))
