"""Audit saved execution metadata across the finished run; no compute launch."""
import json
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v2';read=lambda p:json.loads(p.read_text(encoding='utf8'))
assert read(R/'independent_checks/results.json')['accepted']
rows=[];incomplete=[]
sources=[R/'initial_evaluation/results/field/result.json',*(R/'evaluations').glob('*/results/field/result.json'),*(R/'evaluations').glob('*/gradient.json')]
for p in sources:
 f=read(p)
 if not f.get('complete'):
  incomplete.append(p.relative_to(R).as_posix());continue
 s=f['setup'];a=s['assembly'];c=s['gpu_coarse'];r=a['resident_matrix']
 assert f['backend']=='gpu' and s['backend']=='gpu-assembly'
 assert a['precision']==c['precision']=='float64' and a['resident_matrix_enabled']
 assert not any(c[k] for k in ('hybrid_execute','factor_downcast','fp64_emulation'))
 assert c['device_apply_calls']>0 and c['host_apply_calls']==r['host_apply_entry_calls']==0
 assert r['csr_values_reupload_bytes']==0 and r['device_apply_entry_calls']>0
 residual=f.get('nonlinear_relative_residual',f.get('base_nonlinear_residual'));assert residual is not None and residual<1e-12
 shared=f.get('shared_context',{})
 if shared.get('reused'):assert shared['exact_tangent_refreshed'] and not shared['stale_forward_tangent_used']
 rows.append(dict(path=p.relative_to(R).as_posix(),residual=residual,device_coarse_apply_calls=c['device_apply_calls'],GPU_refactor_calls=c['refactor_calls'],resident_CSR_reuploads_bytes=r['csr_values_reupload_bytes'],shared_context_reused=shared.get('reused',False),boundary_FD_columns_verified=len(f.get('boundary_fd_validation',[]))))
independent=[]
for name in ('cold','p5','outer'):
 p=R/'results'/('endpoint_'+name)/'result.json';f=read(p)
 assert f['complete'] and f['backend']=='gpu' and f['nonlinear_relative_residual']<1e-12
 independent.append(dict(case=name,setup_backend=f['setup']['backend'],linear_backend=f['backend'],purpose='Intentional independent stock assembly; not an implicit fallback.'))
out=dict(passed=True,completed_fast_execution_count=len(rows),executions=rows,incomplete_metadata_not_claimed_valid=incomplete,independent_stock_executions=independent,CPU_fallback_observed=False,new_field_solves=0)
out.update(reused_initial_execution_records=sum(q['path'].startswith('initial_evaluation/') for q in rows),
 new_fast_execution_count=sum(not q['path'].startswith('initial_evaluation/') for q in rows),
 failed_field_attempts=[p.relative_to(R).as_posix() for p in (R/'evaluations').glob('*/results/field/failure.json')],
 failed_attempts_claimed_valid=False,
 note='Initial field record belongs to the verified phase1 selected point; all evaluation/gradient records belong to phase2. No new initial solve is claimed.')
(R/'validation/a100_all_execution_metadata.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k not in ('executions','independent_stock_executions')}))
