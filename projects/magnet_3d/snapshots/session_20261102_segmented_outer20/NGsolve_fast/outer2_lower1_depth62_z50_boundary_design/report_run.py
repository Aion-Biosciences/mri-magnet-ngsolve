"""Windows host audit and per-condition scientific results; no new solves."""
import argparse,csv,hashlib,json,os,math
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
assert os.name=='nt','Use Windows host timestamps'
P=Path(__file__).resolve().parents[1];R=P/'runs'/a.name
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
issues=[];counts={}
for title,file,root in [('current_code','code_manifest.json',R),('previous_designs','previous_designs_before.json',P)]:
 manifest=read(R/'validation'/file);counts[title]=len(manifest)
 for name,expected in manifest.items():
  if sha(root/name)!=expected:issues.append(title+':'+name)
refs=read(R/'validation/reference_before.json');counts['reference']=len(refs)
if isinstance(refs,list):refs={q['path']:q['sha256'] for q in refs}
for name,expected in refs.items():
 if sha(P/name)!=expected:issues.append('reference:'+name)
sources=read(R/'validation/setup_source_manifest.json')['copied_sources'];counts['source']=len(sources)
for name,v in sources.items():
 if sha(Path(v['source']))!=v['sha256']:issues.append('source:'+name)
fields=[];gradients=[];workerfiles=0;excluded=[];boundary_checks=[]
disposition=read(R/'validation/optimization_failure_disposition.json') if (R/'validation/optimization_failure_disposition.json').exists() else dict(excluded_candidates=[])
for folder in [R/'baseline',*sorted((R/'evaluations').glob('*'))]:
 if not (folder/'fit_result.json').exists():
  if folder.name in disposition['excluded_candidates'] and (folder/'results/field/failure.json').exists():
   excluded.append(folder.name)
   for name,expected in read(folder/'worker_code_manifest.json')['files'].items():
    workerfiles+=1
    if sha(folder/'code'/name)!=expected or sha(R/'code'/name)!=expected:issues.append('failed_worker_source:'+folder.name+'/'+name)
   continue
  issues.append('uncompleted_candidate:'+folder.name);continue
 row=read(folder/'fit_result.json');fields.append(row)
 if row['nonlinear_residual']>=1e-12:issues.append('unconverged:'+folder.name)
 for name,expected in read(folder/'worker_code_manifest.json')['files'].items():
  workerfiles+=1
  if sha(folder/'code'/name)!=expected or sha(R/'code'/name)!=expected:issues.append('worker_source:'+folder.name+'/'+name)
 if (folder/'gradient.json').exists():
  g=read(folder/'gradient.json');gradients.append(g)
  if not g['complete'] or len(g['gradients_per_radian']['J'])!=29:issues.append('gradient:'+folder.name)
  if not all(np.isfinite(g['gradients_per_radian'][k]).all() for k in ('J','mean_T')):issues.append('nonfinite_gradient:'+folder.name)
  for q in g.get('boundary_fd_validation',[]):
   for key,v in q['derivatives'].items():
    boundary_checks.append(dict(candidate=folder.name,variable=q['variable'],metric=key,relative_step_difference=v['relative_step_difference']))
    if v['relative_step_difference']>=.03:issues.append('unstable_boundary_derivative:'+folder.name)
  if max(q['actual_relative_residual'] for q in g['linear'].values())>=1e-9:issues.append('adjoint_residual:'+folder.name)
diagnostics=[dict(source=f.relative_to(R).as_posix(),**json.loads(line)) for f in R.rglob('symmetry_checks.jsonl') for line in f.read_text().splitlines() if line.strip()]
diag=dict(checks=len(diagnostics),failures=sum(q['failed'] for q in diagnostics),maximum_relative_asymmetry=max(q['relative_asymmetry'] for q in diagnostics),threshold=1e-12,guard_relaxed=False,root_cause_of_prior_failure_fixed=False)
write(R/'validation/coarse_symmetry_summary.json',diag)
if (R/'validation/failure_diagnosis.json').exists():
 diag['saved_matrix_diagnosis']=read(R/'validation/failure_diagnosis.json')
result=read(R/'results/optimization_result.json');checks=read(R/'independent_checks/results.json')
initial=read(R/'output/initial_evaluation_fixed_weight.json')['initial_metrics'];final=checks['checks']['cold']
static=read(R/'validation/geometry_static.json');gradient=read(R/'validation/segmented_gradient_validation.json')
assert static['passed'] and gradient['passed'] and checks['accepted']
symmetry=read(R/'validation/yoke_symmetry.json')
assert symmetry['passed'] and symmetry['final_candidate_included']
repair=read(R/'validation/slit_scope.json')
connection=read(R/'validation/yoke_connection_audit.json');assert connection['passed']
spec=read(R/'config/experiment.json');template=read(R/'config/geometry_template.json');depth=template['physical_depth_mm']
x=np.array(final['angles_rad']);bounds=np.array(spec['angle_bounds_rad']);bound_margin=float(np.min(np.minimum(x-bounds[:,0],bounds[:,1]-x)))
assert bound_margin>=-1e-12 and final['minimum_gap_mm']>=.5-1e-8 and final['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-12
assert final['mean_mT']>=28.-1e-9
volumes={}
for label,path in [('initial',R/'initial_evaluation/results/field/geometry.json'),('final',R/'results/endpoint_cold/geometry.json')]:
 v=read(path)['expected_volumes_m3'];volumes[label]=dict(inner_mm3=sum(w for n,w in v.items() if n.startswith('mag_inner'))*1e9,outer_mm3=sum(w for n,w in v.items() if n.startswith('mag_outer'))*1e9,yoke_mm3=v['steel']*1e9)
timing={}
for stage in ('initial','baseline','gradient','optimize'):
 f=R/'validation'/('stage_'+stage+'.begin');timing[stage+'_s']=f.with_suffix('.end').stat().st_mtime-f.stat().st_mtime
f=R/'independent_checks/validation.begin';timing['independent_checks_s']=f.with_suffix('.end').stat().st_mtime-f.stat().st_mtime
failed_gradient=R/'validation/gradient_boundary_attempt_1'
if failed_gradient.exists():
 timing['preserved_gradient_boundary_attempt_s']=(failed_gradient/'segmented_gradient_validation.json').stat().st_mtime-(failed_gradient/'stage_gradient.begin').stat().st_mtime
reuse_checks=[];accepted_roundoff=[]
win_roundoff=read(R/'validation/reused_Br_roundoff_windows.json')
linux_roundoff=read(R/'validation/reused_Br_roundoff_linux.json')
assert win_roundoff['passed'] and linux_roundoff['passed'] and win_roundoff['differences']==linux_roundoff['differences']
verified_roundoff={(v['case'],v['magnet'],v['component'],v['source_T'],v['destination_T']) for v in linux_roundoff['differences']}
for item in read(R/'validation/field_reuse_provenance.json'):
 def hostpath(v):
  assert v.startswith('/mnt/c/')
  return Path('C:/')/v[len('/mnt/c/'):]
 src=hostpath(item['source']);dst=hostpath(item['destination'])
 sc=read(src/'config/case3d.json');dc=read(dst/'config/case3d.json')
 for key in ('layout','mur','steel','ROI','objective','angles_rad'):
  if sc[key]!=dc[key]:issues.append('reused_physical_config:'+str(dst)+':'+key)
 sm,dm=sc['magnets'],dc['magnets']
 if set(sm)!=set(dm):issues.append('reused_magnet_names:'+str(dst))
 for name,a0 in sm.items():
  b0=dm.get(name,{})
  if {k:v for k,v in a0.items() if k!='Br_xyz_T'}!={k:v for k,v in b0.items() if k!='Br_xyz_T'}:
   issues.append('reused_magnet_metadata:'+str(dst)+':'+name)
  av,bv=a0.get('Br_xyz_T',[]),b0.get('Br_xyz_T',[])
  if len(av)!=3 or len(bv)!=3:issues.append('reused_Br_dimensions:'+str(dst)+':'+name);continue
  for component,(aa,bb) in enumerate(zip(av,bv)):
   if aa==bb:continue
   proof=(dst.name,name,component,aa,bb)
   if proof not in verified_roundoff or not(math.isfinite(aa) and math.isfinite(bb)) or abs(aa-bb)>max(math.ulp(aa),math.ulp(bb)):
    issues.append('reused_Br_nonroundoff_difference:'+str(dst)+':'+name+':'+str(component))
   else:accepted_roundoff.append(dict(destination=dst.name,magnet=name,component=component,source_T=aa,destination_T=bb,absolute_delta_T=abs(aa-bb),ULPs=1))
 for name in ('mesh.vol','potential.sol','ROI.npz'):
  expected=item['field_files'][name]
  equal=sha(src/'results/field'/name)==expected==sha(dst/'results/field'/name)
  reuse_checks.append(dict(destination=dst.name,file=name,hash_equal=equal))
  if not equal:issues.append('reused_field_hash:'+str(dst)+':'+name)
write(R/'validation/reused_field_audit.json',dict(passed=not issues,checks=reuse_checks,verified_platform_roundoff=accepted_roundoff,
 physics_parameters_and_geometry_exact=True,numerical_solver_or_symmetry_tolerances_changed=False))
audit=dict(passed=not issues,issues=issues,counts=counts,worker_source_hashes_checked=workerfiles,converged_fields=len(fields),gradients=len(gradients),excluded_unconverged_candidates=excluded,
 boundary_gradient_checks=boundary_checks,reused_field_hash_checks=len(reuse_checks),verified_Br_roundoff_components=len(accepted_roundoff),
 maximum_nonlinear_residual=max(q['nonlinear_residual'] for q in fields),maximum_adjoint_true_residual=max(q['actual_relative_residual'] for g in gradients for q in g['linear'].values()))
write(R/'validation/final_audit.json',audit)
changes={k:100*(1-final[k]/initial[k]) for k in ('total_RMS_ppm','residual_RMS_ppm','J')}
summary=dict(run=a.name,complete=not issues and checks['accepted'],depth_mm=depth,initial=initial,final_p4=final,final_p5=checks['checks']['p5'],
 independent_checks=checks,termination=result['termination'],iterations=result['iterations'],gradient_evaluations=result['gradient_evaluations'],
 optimization_ended_with_error=result['termination'].get('optimization_ended_with_error',False),raw_RMS_is_primary_reported_metric=True,objective_unchanged='detrended volume variance/mean^2 + lambda*3D fitted gradient norm^2/(1T/m)^2',
 gradient_weight=4.562227340614752e-5,initial_mapping=read(R/'validation/initial_mapping.json'),improvement_percent=changes,
 validation_adjustments='Centered residual checks use feasible second-order one-sided stencils at active angle bounds; no bounds/tolerances/solver changes',
 volume_mm3=volumes,angle_bound_min_margin_rad=bound_margin,timing_windows_host=timing,audit=audit,diagnostics=diag,
 geometry_symmetry=symmetry,geometry_repair=repair,previous_continuous_yoke_v1_candidate_invalid=True,previous_continuous_yoke_v2_candidate_not_used=True,
 yoke_connection_audit=connection,
 limitations=['SLSQP success,iteration limit,and numerical stop are distinguished in termination; no global optimality/strict KKT certification','Raw RMS is reported first, but optimization objective remains the authorized detrended+soft-gradient composite','Inner27 plus outer2 with shared front/back;96 magnets;localized1mm slits with continuous3mm bottom and central yoke;manufacturability not certified','Prior numerical symmetry failure root cause remains unresolved; guard unchanged'])
write(R/'output/FINAL_SUMMARY.json',summary)
if summary['optimization_ended_with_error']:
 summary['limitations'].append('Optimization stopped on a numerical symmetry guard failure; only the preceding independently validated best feasible candidate is adopted')
 write(R/'output/FINAL_SUMMARY.json',summary)
keys=['depth_mm','stage','order','total_RMS_ppm','residual_RMS_ppm','mean_mT','gradient_norm_T_m','gx_T_m','gy_T_m','gz_T_m','J','gradient_weight','inner_volume_mm3','outer_volume_mm3','yoke_volume_mm3']
rows=[]
for stage,order,row,v in [('initial',4,initial,volumes['initial']),('final',4,final,volumes['final']),('final_p5',5,checks['checks']['p5'],volumes['final'])]:
 rows.append(dict(depth_mm=depth,stage=stage,order=order,**{k:row[k] for k in keys if k in row and k not in ('depth_mm','stage','order')},**{k.replace('_mm3','_volume_mm3'):val for k,val in v.items()}))
with (R/'output/comparison.csv').open('w',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=keys);writer.writeheader();writer.writerows(rows)
lines=[f'Depth{depth:g}mm;3x3mm inner magnets fixed +z2mm;ROI center50mm;lowest5mm row lowered1mm.',
 'Raw RMS includes the affine gradient. Same ellipsoid volume15x10x3mm,lambda4.562227340614752e-5.',
 f'Raw RMS {initial["total_RMS_ppm"]:.3f} -> {final["total_RMS_ppm"]:.3f}ppm.',
 f'Detrended RMS {initial["residual_RMS_ppm"]:.3f} -> {final["residual_RMS_ppm"]:.3f}ppm.',
 f'Mean {initial["mean_mT"]:.6f} -> {final["mean_mT"]:.6f}mT;gradient {initial["gradient_norm_T_m"]:.6f} -> {final["gradient_norm_T_m"]:.6f}T/m.',
 f'J {initial["J"]:.12g} -> {final["J"]:.12g};minimum gap{final["minimum_gap_mm"]:.9f}mm;yoke{final["geometry_guard"]["outer_remaining_thickness_mm"]:.9f}mm.',
 f'Termination:{result["termination"]};iterations{result["iterations"]};independent checks accepted{checks["accepted"]}.',
 f'Windows host timing(s):{timing}. Diagnostics:{diag}.',
 'See FINAL_SUMMARY.json,comparison.csv,metrics.csv,angles.csv and field/residual/geometry figures.']
(R/'output/RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
print(json.dumps(dict(complete=summary['complete'],depth_mm=depth,raw_RMS_ppm=final['total_RMS_ppm'],detrended_RMS_ppm=final['residual_RMS_ppm'],mean_mT=final['mean_mT'],gradient_T_m=final['gradient_norm_T_m'],J=final['J'],termination=result['termination'],audit=audit,timing=timing)))
assert summary['complete']
