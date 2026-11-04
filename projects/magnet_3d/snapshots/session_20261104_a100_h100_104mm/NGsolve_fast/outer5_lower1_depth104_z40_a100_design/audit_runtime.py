"""Assert actual GPU FP64 execution, without starting another field solve."""
import json
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1'
read=lambda p:json.loads(p.read_text())
f=read(R/'initial_evaluation/results/field/result.json');g=read(R/'validation/initial_gradient.json')
assert f['complete'] and f['nonlinear_relative_residual']<1e-12
assert f['backend']=='gpu' and f['device']['backend']=='cuda' and 'A100' in f['device']['device']
assert f['device']['precision']=='float64' and 'Resident FP64 CSR' in f['device']['matrix']
checks={}
for name,result in [('field',f),('adjoint',g)]:
 assert result['complete'] and result['backend']=='gpu'
 s=result['setup'];a=s['assembly'];c=s['gpu_coarse'];r=a['resident_matrix']
 assert s['backend']=='gpu-assembly' and a['precision']=='float64' and a['resident_matrix_enabled']
 assert c['precision']=='float64' and not c['hybrid_execute'] and not c['factor_downcast'] and not c['fp64_emulation']
 assert c['device_apply_calls']>0 and c['host_apply_calls']==0
 assert r['csr_values_reupload_bytes']==0 and r['device_apply_entry_calls']>0 and r['host_apply_entry_calls']==0
 checks[name]={'setup':s,'timing_s':result.get('timing_s'),'total_s':result.get('total_s',result.get('total_wall_s'))}
assert f['setup']['cache']['graph_reuses']>0 and f['setup']['gpu_coarse']['refactor_calls']>0
assert f['residual_reuse']['enabled'] and f['residual_reuse']['reused_iteration_residuals']>0
assert len(g['gradients_per_radian']['J'])==30
out={'passed':True,'actual_device':f['device'],'checks':checks,'residual_reuse':f['residual_reuse'],'CPU_fallback_observed':False,'forward_adjoint_persistent_worker_reuse':'To be checked from the first optimizer evaluation; initial gradient validation deliberately uses a separate setup.','CPU_work_remaining':['mesh','nonlinear residual/material evaluation','BDDC local blocks and coarse reordering','mesh deformation/shape derivative','ROI integration','SLSQP']}
(R/'validation/a100_runtime_verified.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({'stage':'actual_A100_runtime_verified','device':f['device']['device'],'FP64':True,'resident_CSR':True,'cuDSS_refactors':f['setup']['gpu_coarse']['refactor_calls'],'nonlinear_residual':f['nonlinear_relative_residual']}),flush=True)
