"""Read-only source inventory; copy light evidence into a new catalog."""
import json,shutil,hashlib,re
from pathlib import Path
from datetime import datetime,timezone
C=Path(__file__).resolve().parent;P=C.parents[1]
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
specs=[('A','opt_outer3_slit_depth62_z36_20261101_v1',36,30,0),('B','opt_outer3_slit_depth62_z32_20261102_v1',32,30,0),('C','opt_outer2_lower1_depth62_z50_20261102_v2',50,29,1),('D','opt_outer2_lower1_depth62_z40_20261102_v1',40,29,1)]
for d in ['sources','data','figures','output/pdf','tmp/pdfs']:(C/d).mkdir(parents=True,exist_ok=True)
assert not (C/'catalog_data.json').exists(),'Do not overwrite an existing catalog inventory'
cases=[];manifest=[]
for label,name,z,n,lower in specs:
 R=P/'runs'/name;D=C/'sources'/label;D.mkdir();s=read(R/'output/FINAL_SUMMARY.json');cfg=read(R/'results/endpoint_cold/case3d.json');sel=read(R/'results/selected_candidate.json');exp=read(R/'config/experiment.json')
 assert s['complete'] and s['independent_checks']['accepted'] and cfg['ROI']['center_xyz_mm']==[0.,0.,float(z)]
 assert len(cfg['angles_rad'])==n and len(cfg['layout']['solids'])==97 and cfg['depth_mm']==62
 evidence=['output/FINAL_SUMMARY.json','results/selected_candidate.json','results/optimization_result.json','results/endpoint_cold/case3d.json','results/endpoint_cold/endpoint.json','results/endpoint_p5/endpoint.json','results/endpoint_outer/endpoint.json','config/experiment.json','config/geometry_template.json','validation/final_audit.json','validation/final_slit_geometry.json','validation/yoke_connection_audit.json','validation/yoke_symmetry.json','output/timing_summary.json','output/delivery_completion.json','task_timing.json','prepared.json','output/REPORT_ja.md','output/geometry_3d.png','output/yoke_connection_detail.png','output/lower_row_detail.png','output/angles.csv','output/metrics.csv']
 for rel in evidence:
  p=R/rel
  if not p.exists():continue
  dest=D/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest);manifest.append(dict(source=str(p.relative_to(P)),copy=str(dest.relative_to(C)),sha256=sha(p),bytes=p.stat().st_size))
 for rel in ['results/endpoint_cold/mesh.vol','results/endpoint_cold/potential.sol','results/endpoint_p5/mesh.vol','results/endpoint_p5/potential.sol']:
  p=R/rel;assert p.exists();manifest.append(dict(source=str(p.relative_to(P)),sha256=sha(p),bytes=p.stat().st_size,copied=False))
 for plane in ['01','02','12']:
  p=R/'output'/f'slice_depth62_final_{plane}.npz';shutil.copy2(p,D/p.name);manifest.append(dict(source=str(p.relative_to(P)),copy=str((D/p.name).relative_to(C)),sha256=sha(p),bytes=p.stat().st_size))
 timing=read(R/'output/timing_summary.json') if (R/'output/timing_summary.json').exists() else None
 if label=='A':
  text=(R/'output/REPORT_ja.md').read_text(encoding='utf8');match=re.search(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+\+00:00',text)
  started=read(R/'prepared.json')['utc'];finished=match.group(0);total=(datetime.fromisoformat(finished)-datetime.fromisoformat(started)).total_seconds()
  timing=dict(optimization_s=s['timing_windows_host']['optimize_s'],overall_elapsed_s=total,started_utc=started,finished_utc=finished,scope='Prepared-run timestamp to original report timestamp; earlier design discussion excluded. Optimization uses Windows marker interval.')
 elif label=='D':
  timing['overall_elapsed_s']=read(R/'output/delivery_completion.json')['total_elapsed_including_preparation_numerics_QA_and_denied_save_s'];timing['optimization_s']=timing['optimization_s'];timing['scope']='From unique-run preparation through original report QA and first denied save; later upload retries excluded.'
 angles=sel.get('angles_deg',[v*180/3.141592653589793 for v in cfg['angles_rad']]);outer=angles[27:] if n==30 else [angles[27],angles[28],angles[27]]
 stop={'A':'数値対称性ガード停止','B':'30反復の上限到達','C':'合計30反復の上限到達','D':'境界感度ガード停止'}[label]
 info=dict(id=label,run=name,roi_z_mm=z,variables=n,lower_row_shift_mm=-lower,selected=Path(sel['source_folder']).name,outer_front_center_back_deg=outer,
  initial=s['initial'],final=s['final_p4'],p5=s['final_p5'],termination=s['termination'],stop_ja=stop,phase_iterations=s['iterations'],total_iterations=s['iterations']+exp.get('prior_optimization_iterations',0),
  checks=s['independent_checks'],diagnostics=s['diagnostics'],timing=timing,initial_angle_source=exp.get('initial_design_source',exp.get('source_initial_file')),initial_angles_rad=exp['initial_x_rad'],
  figure_source='sources/'+label+'/output/geometry_3d.png',notes=[])
 if label=='C':info['notes'].append('旧v1の3反復後、CAD境界で随伴変位が未定義となり停止。片側再メッシュ差分を回帰検証してv2へ継続し27反復。合計30反復。')
 if label=='D':info['notes'].append('28反復目で境界勾配の刻み差5.633%が3%基準を超過。評価153の差分候補場が最良可行で、独立検証後に採用。')
 if label=='A':info['notes'].append('試行13の行列対称性ガードで停止。失敗候補は除外し試行12の可行解を独立検証。')
 (C/'data'/label).mkdir();cases.append(info)
 if label in ['C','D']:
  old=P/'artifacts'/f'axis_z{z}_20261102_v1'
  for name2 in ['cold_axis_samples.npz','p5_axis_samples.npz','cold_axis_elements.npz','p5_axis_elements.npz','axis_evaluation.json','axis_features.json','method_and_source.json','center_axis_field_gradient.csv','stationary_candidates.csv']:
   p=old/name2;assert p.exists();shutil.copy2(p,C/'data'/label/name2);manifest.append(dict(source=str(p.relative_to(P)),copy=str((C/'data'/label/name2).relative_to(C)),sha256=sha(p),bytes=p.stat().st_size))
excluded=[dict(run='opt_outer3_depth62_z36_20261101_v1',status='不採用',reason='左右鏡映の不整合が判明。比較対象から除外。'),dict(run='opt_outer3_depth62_z36_20261101_v2',status='参考のみ',reason='上側の異角度間を連続接続した旧ヨーク。数値停止後の検証中にユーザー依頼で中止。最終合格SUMMARYなし。'),dict(run='opt_outer2_lower1_depth62_z50_20261102_v1',status='継続元',reason='Cの途中計算。独立の完成候補として重複掲載しない。')]
write(C/'catalog_data.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),scope='Outer20mm cubes x3/side,depth62mm,slit yoke;four independently validated candidates,none certified optimal',cases=cases,excluded=excluded,new_field_solves=0,new_optimization_iterations=0))
write(C/'source_manifest.json',manifest)
print(json.dumps([dict(id=c['id'],run=c['run'],selected=c['selected'],stop=c['termination']['reason'],optimization_s=c['timing']['optimization_s'],overall_s=c['timing']['overall_elapsed_s']) for c in cases]))
