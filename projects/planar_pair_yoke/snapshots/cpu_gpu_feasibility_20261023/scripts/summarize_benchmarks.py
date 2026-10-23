"""Aggregate saved/new measurements and verify source preservation; no FEM execution."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import json,csv,hashlib,ast,statistics
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def writecsv(p,rows):
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
tags=['coarse_1_noTM','coarse_1_TM','coarse_4_TM','coarse_8_TM','production_1_noTM','production_8_TM_load','production_1_noTM_load']
data={tag:read(ROOT/'results'/tag/'result.json') for tag in tags}
rows=[]
for tag,d in data.items():
    assert d['complete'] and d['optimization_iterations_started']==0
    for r in d['records']:
        assert r['state']['final_relative_residual']<2e-14
        assert r['scaled_tangent_adjoint_relative_L2']<1e-9
        rows.append(dict(tag=tag,scale=d['scale'],threads=d['NGSolve_threads'],TaskManager=d['TaskManager'],repeat=r['repeat'],
        ndof=d['setup']['ndof'],elements=d['setup']['elements'],setup_s=d['setup']['total_s'],eval_s=r['evaluation_wall_s'],
        process_CPU_s=r['process_CPU_s'],Newton_updates=r['state']['Newton_updates'],residual=r['state']['final_relative_residual'],
        ROI_s=r['ROI_s'],RMS_ppm=r['metrics']['RMS_ppm'],mean_mT=r['metrics']['mean_B_T']*1000,
        peak_working_set_GiB=d['memory']['native_peak_working_set_bytes']/1024**3,
        peak_private_commit_GiB=None if d['memory'].get('native_peak_pagefile_commit_bytes') is None else d['memory']['native_peak_pagefile_commit_bytes']/1024**3,
        other_busy_cores=r.get('concurrent_load',{}).get('mean_other_busy_logical_cores_estimate'),
        output_s=r['field_solution_output_s']))
writecsv(ROOT/'results/benchmark_comparison.csv',rows)
one=data['production_1_noTM_load'];eight=data['production_8_TM_load']
assert one['mesh_sha256']==eight['mesh_sha256']
a=one['records'][0];b=eight['records'][0]
na=np.load(ROOT/'results/production_1_noTM_load/ROI_1.npz');nb=np.load(ROOT/'results/production_8_TM_load/ROI_1.npz')
assert np.array_equal(na['weights'],nb['weights'])
scale=np.r_[np.ones(4),np.full(8,.001)]
gd=(nb['gradient']-na['gradient'])*scale
delta=nb['B']-na['B']
cross={'same_mesh_sha256':one['mesh_sha256'],'ROI_weights_bitwise_identical':True,
       'max_abs_Bx_Bz_difference_T':abs(delta).max(axis=0).tolist(),
       'B_vector_relative_L2':float(np.linalg.norm(delta)/np.linalg.norm(na['B'])),
       'scaled_gradient_relative_L2':float(np.linalg.norm(gd)/np.linalg.norm(na['gradient']*scale)),
       'scaled_gradient_max_abs':float(abs(gd).max()),
       'gradient_absolute_difference_per_rad_then_m':abs(nb['gradient']-na['gradient']).tolist(),
       'scaling':'angles per rad; height/x multiplied by .001 m, so each coordinate unit is 1 mm',
       'RMS_difference_ppm':b['metrics']['RMS_ppm']-a['metrics']['RMS_ppm'],
       'mean_B_difference_T':b['metrics']['mean_B_T']-a['metrics']['mean_B_T'],
       'center_B_difference_T':(np.array(b['metrics']['center_Bx_Bz_T'])-np.array(a['metrics']['center_Bx_Bz_T'])).tolist(),
       'p2p_difference_ppm':b['metrics']['sampled_p2p_mean_ppm']-a['metrics']['sampled_p2p_mean_ppm']}
assert cross['B_vector_relative_L2']<1e-10 and cross['scaled_gradient_relative_L2']<1e-8
components=[
('geometry_quality',['geometry_and_mesh_quality_s']),
('state_residual_and_backtracking',['state_residual_apply_s','state_backtrack_residual_s']),
('state_tangent_assembly',['state_tangent_assembly_s']),
('state_factorization',['state_factorization_s']),
('state_correction_solves',['state_linear_correction_s']),
('gradient_tangent_assembly',['gradient_tangent_assembly_s']),
('gradient_factorization',['gradient_factorization_s']),
('objective_rhs_and_adjoint',['objective_rhs_s','adjoint_linear_solve_s']),
('12_parameter_residual_derivatives',['parameter_residual_derivatives_s']),
('12_field_tangent_predictor_solves',['predictor_tangent_solves_s'])]
parts=[dict(component=name,one_thread_s=sum(a['profile_seconds'][k] for k in keys),eight_threads_s=sum(b['profile_seconds'][k] for k in keys)) for name,keys in components]
parts.append(dict(component='ROI_metrics',one_thread_s=a['ROI_s'],eight_threads_s=b['ROI_s']))
parts.append(dict(component='other_inside_eval',one_thread_s=a['evaluation_wall_s']-sum(x['one_thread_s'] for x in parts),eight_threads_s=b['evaluation_wall_s']-sum(x['eight_threads_s'] for x in parts)))
assert all(x['one_thread_s']>=0 and x['eight_threads_s']>=0 for x in parts)
writecsv(ROOT/'results/production_timing_components.csv',parts)
kernels=['state_residual_apply_s','state_backtrack_residual_s','state_tangent_assembly_s','gradient_tangent_assembly_s','parameter_residual_derivatives_s']
fraction1=sum(a['profile_seconds'][k] for k in kernels)/a['evaluation_wall_s']
fraction8=sum(b['profile_seconds'][k] for k in kernels)/b['evaluation_wall_s']
baseline=read(ROOT/'source_baseline.json');source=Path(baseline['source'])
changed=[];missing=[]
for f in baseline['files']:
    p=source/f['path']
    if not p.is_file():missing.append(f['path'])
    elif p.stat().st_size!=f['bytes'] or digest(p)!=f['sha256']:changed.append(f['path'])
expected={x['path'] for x in baseline['files']}
added=sorted(p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file() and p.relative_to(source).as_posix() not in expected)
copyresults=[]
for sub in ['code','config']:
    for p in (ROOT/'case_copy'/sub).rglob('*'):
        if p.is_file():
            rel=p.relative_to(ROOT/'case_copy')
            q=source/rel
            copyresults.append({'path':rel.as_posix(),'sha256':digest(p),'equal_to_original':q.is_file() and digest(q)==digest(p)})
assert not changed and not missing and not added and all(x['equal_to_original'] for x in copyresults)
scripts=[]
for p in (ROOT/'scripts').glob('*.py'):
    ast.parse(p.read_text(encoding='utf-8'),filename=str(p));scripts.append(p.name)
preservation={'checked_utc':datetime.now(timezone.utc).isoformat(),'source_files_checked':len(expected),'source_total_bytes':sum(x['bytes'] for x in baseline['files']),
              'changed':changed,'missing':missing,'added':added,'copied_code_config':copyresults,'parsed_scripts':scripts}
save(ROOT/'results/source_preservation_check.json',preservation)
summary={'measured_utc':datetime.now(timezone.utc).isoformat(),'production_speedup_1_noTM_over_8_TM':a['evaluation_wall_s']/b['evaluation_wall_s'],
         'main_production_rows':[x for x in rows if x['tag'] in ('production_1_noTM_load','production_8_TM_load')],
         'coarse_means_s':{tag:statistics.mean(r['evaluation_wall_s'] for r in data[tag]['records']) for tag in tags if tag.startswith('coarse')},
         'production_components':parts,'cross_thread_accuracy':cross,
         'element_kernel_wall_fraction':{'one_thread':fraction1,'eight_threads':fraction8},
         'amdahl_conditional_examples_NOT_GPU_predictions':[{'kernel_speedup_assumed':s,'whole_speedup_if_only_these_kernels_accelerate':1/(1-fraction8+fraction8/s)} for s in (2,5,10)],
         'source_files_unchanged':len(expected),'copied_code_config_unchanged':len(copyresults),'optimization_iterations_started':0,
         'benchmark_limits':['Production one repeated evaluation per setting; coarse two per setting. No excluded numerical warmup.','Production starts from same previous solution without serialized tangent predictor; 3 Newton updates, not historical final 2.','CPU affinity unpinned; other work estimated about 0.8 logical cores on average; timing is observed, not a noise-free guarantee.','No GPU numerical run or Lambda execution; no 3D solve.','Original code and numerical criteria preserved. Native JIT not executed.']}
save(ROOT/'results/final_summary.json',summary)
print(json.dumps(summary,indent=2))

