"""Measured summary, CSV and standalone HTML for the82-magnet case."""
from pathlib import Path
import json,csv,datetime,base64,html
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];O=R/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'));dt=datetime.datetime.fromisoformat
b=read(R/'best_feasible.json');opt=read(R/'optimization_summary.json');pipe=read(R/'pipeline_summary.json')
iv=read(R/'validation/initial_field.json');cfg=read(R/'results/final_p5/case3d.json');ev=read(O/'evaluation.json')
checks={k:read(R/'validation'/f'final_{k}.json') for k in ('cold','p5','outer','ROI_quadrature')}
assert all(c['passed'] for c in checks.values())
assert cfg['physical_magnet_count']==82 and len(cfg['design_variables'])==24
assert not cfg['outer_variable_indices']
events=[json.loads(v) for v in (R/'logs/optimization.jsonl').read_text().splitlines()]
its=[v for v in events if v['event']=='iteration'];grads=[v for v in events if v['event']=='gradient_complete']
fields=list({v['label']:v for v in events if v['event']=='field_complete'}.values())
def stats(a):return dict(count=len(a),minimum_s=float(min(a)),median_s=float(np.median(a)),maximum_s=float(max(a))) if a else None
performance=dict(field=stats([v['host_s'] for v in fields]),gradient=stats([v['seconds'] for v in grads]),iteration=stats([v['iteration_s'] for v in its]),
    extra_boundary_field_evaluations=sum(v['extra_field_evaluations'] for v in grads),scope='Actual82-magnet24-variable case; CPU4 policy inherited. No new hardware speedup benchmark.')
rows=list(csv.DictReader((R/'logs/GPU_usage.csv').open(encoding='utf8')));valid=[v for v in rows if not v['error']]
ts=[dt(v['utc']) for v in valid];util=np.array([float(v['gpu_percent']) for v in valid]);mem=np.array([float(v['memory_used_MiB'])/1024 for v in valid])
mask=np.array([dt(opt['start_utc'])<=t<=dt(opt['end_utc']) for t in ts]);x=np.array([(t-ts[0]).total_seconds()/60 for t in ts])
gpu=dict(scope='Whole GPU including desktop activity; starts before field validation',samples=len(valid),errors=len(rows)-len(valid),
    maximum_sample_gap_s=float(np.diff([t.timestamp() for t in ts]).max()),maximum_memory_GiB=float(mem.max()),optimization_mean_utilization_percent=float(util[mask].mean()) if mask.any() else None)
fig,axs=plt.subplots(2,1,figsize=(12,6),sharex=True);fig.subplots_adjust(left=.09,right=.97,top=.88,bottom=.14,hspace=.2)
axs[0].plot(x,util,lw=.7);axs[0].set(ylabel='GPU utilization [%]',ylim=(0,105));axs[1].plot(x,mem,lw=.8);axs[1].set(ylabel='Device memory [GiB]',xlabel='Minutes since telemetry started')
for ax in axs:ax.grid(alpha=.2)
fig.suptitle('RTX5090 |82 magnets,24 inner angles, fixed outer16deg');fig.savefig(O/'GPU_usage.png',dpi=180);plt.close(fig)
initial=iv['initial_GPU']['metrics'];final=b['result']['metrics'];geometry=checks['cold']['geometry'];now=datetime.datetime.now(datetime.timezone.utc).isoformat()
comparison=dict(objective_reduction_percent=100*(1-final['J']/initial['J']),raw_RMS_reduction_percent=100*(1-final['total_RMS_ppm']/initial['total_RMS_ppm']),
    detrended_RMS_change_percent=100*(final['residual_RMS_ppm']/initial['residual_RMS_ppm']-1),gradient_soft_target_met=final['gradient_norm_T_m']<=1)
timing=dict(prepared_utc=read(R/'prepared.json')['utc'],report_utc=now,total_preparation_validation_optimization_to_report_s=(dt(now)-dt(read(R/'prepared.json')['utc'])).total_seconds(),
    optimization_start_utc=opt['start_utc'],optimization_end_utc=opt['end_utc'],optimization_s=opt['elapsed_s'],optimization_UTC_wall_s=(dt(opt['end_utc'])-dt(opt['start_utc'])).total_seconds(),
    initial_field_host_s=iv['initial_GPU']['host_elapsed_s'],pipeline_steps=pipe['steps'])
previous=read(R/'source/previous_summary.json')
performance['previous_run_measured_performance']=previous['performance']
performance['previous_run_mesh_quality']=previous['final_mesh_quality']
performance['comparison_note']='Different approved geometry and initial angles; timings are observational, not a controlled acceleration benchmark.'
summary=dict(run=R.name,selected=b['label'],initial_p4=initial,selected_p4=final,independent_p5=checks['p5']['metrics'],optimization=opt,validation=checks,geometry=geometry,
    ROI=cfg['ROI'],geometry_contract=cfg['geometry_contract'],material_assumptions=cfg['material_assumptions'],variable_names=cfg['variable_names'],angles_deg=np.rad2deg(b['q']).tolist(),
    physical_magnet_count=82,variable_count=24,timing=timing,performance=performance,GPU=gpu,constraint_margins=dict(mean_mT=final['mean_mT']-28,gap_mm=geometry['minimum_noncontact_gap_mm']-.5,steel_mm=geometry['remaining_yoke_mm']-3),
    numerical_validation_complete=True,visual_QA_pending=True,global_optimum_certified=False,manufacturability_certified=False,initial_final_comparison=comparison,
    final_mesh_quality=read(R/'validation/final_mesh_quality.json'),NGSolve_threads=4,BLAS_threads=1,initial_q_rad=read(R/'config/initial_angles.json')['q'],
    center_axis=dict(p5=ev['datasets']['p5']['center'],p4_p5_comparison=ev['p4_p5_axis_comparison'],definition=ev['gradient_definition']),
    previous_comparison=dict(run=previous['run'],selected=previous['selected'],p4=previous['selected_p4'],inner_volume_old_mm3=20160,inner_volume_new_mm3=20160,
        scope='Same ROI/objective/p4 and82magnet count. Yoke10to11.5mm downward,outer13to16deg fixed,all80inner magnets up0.5mm. Same inner volume20160mm3. Not a single-factor comparison.'),
    geometry_preparation=read(R/'validation/preparation.json'))
(O/'FINAL_SUMMARY.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
keys=[('mean_mT','平均 |B| [mT]'),('total_RMS_ppm','傾斜込み RMS [ppm]'),('residual_RMS_ppm','傾斜除去 RMS [ppm]'),('gradient_norm_T_m','3D fit 傾斜 [T/m]'),('J','目的関数 J')]
with (O/'design_comparison.csv').open('w',newline='',encoding='utf8') as f:
    w=csv.writer(f);w.writerow(['case','variables','inner_volume_mm3',*[k for k,_ in keys]])
    for name,n,volume,m in [('previous_yoke10_outer13_p4',24,20160,previous['selected_p4']),('new_geometry_initial_p4',24,20160,initial),('new_geometry_selected_p4',24,20160,final)]:
        w.writerow([name,n,volume,*[m[k] for k,_ in keys]])
conditions='内側N40・5×5×12 mmが60個、3×3×12 mmが20個。奥行12 mm×5、間隙2.5 mm×4、全長70 mm。内側全80個を前回から+z0.5 mm移動しx/yは不変。5 mm角中心z=4.55/12.15/19.75 mm、x絶対値=8.3/15.9、10.054598/17.654598、11.809197/19.409197 mm。3 mm角は中段x=±3.8,z=12.15、上段x=±4,z=19.75 mm。外側N35H・30×20×70 mmが2個、底面内側辺(±20,0)を軸に16°固定。ヨーク中央厚11.5 mm（下面へ1.5 mm追加）、上面z0、真円弧R30、スリットなし。'
initialnote='初期24角度は前回opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1の採用eval_0032を継承。全左向きへリセットしていない。内側の列配置の傾き13°は維持し、外側のみ16°固定。8左右ペア×中央/隣接/最外端の3奥行群＝24形状・磁化角度。左右鏡映、前後対称、強度1。'
objective='ROIは楕円体全径15×15×3 mm、中心(0,0,36) mm、中央ヨーク上面z0。J=傾斜除去分散/平均|B|²+4.562227340614752e−5×||g||²/(1T/m)²。平均28mT以上、非接触0.5mm以上、接触端と底面の鉛直距離3mm以上。内角±180°、外角16°固定。'
limits='停止理由と最適性の収束は区別する。全磁場求解は残差1e−12未満を確認。大域的最適性・加工公差・不可逆減磁は未認証。軸上局所微分とROI体積fit傾斜は別の量。近傍z2～30mmのp4/p5差は図に明示し、ROIの合格を全空間に拡張しない。'
tr=''.join(f'<tr><th>{label}</th><td>{initial[k]:.9g}</td><td>{final[k]:.9g}</td><td>{checks["p5"]["metrics"][k]:.9g}</td></tr>' for k,label in keys)
figures=[('geometry_3d.png','採用形状・等縮尺3D'),('magnetization_sections.png','各奥行群の形状と磁化'),('yoke_arc_detail.png','固定円弧ヨーク接触端'),('full_field_flux.png','全体磁場と磁束線'),('ROI_uniformity_sections.png','ROI磁場と残差'),('center_axis_field_gradient.png','中心軸磁場と局所勾配'),('GPU_usage.png','GPU使用状況')]
fig_html=''.join(f'<section><h2>{title}</h2><img src="data:image/png;base64,{base64.b64encode((O/name).read_bytes()).decode()}" alt="{title}"></section>' for name,title in figures)
angles=''.join(f'<tr><td>{html.escape(n)}</td><td>{a:.9f}</td></tr>' for n,a in zip(cfg['variable_names'],np.rad2deg(b['q'])))
doc=f'''<!doctype html><html lang="ja"><meta charset="utf-8"><title>ヨーク増厚・内側上昇 計算報告書</title><style>body{{font-family:Meiryo,sans-serif;max-width:1050px;margin:3em auto;line-height:1.7;color:#182a40}}img{{width:100%}}td,th{{padding:.5em;border-bottom:1px solid #bcc}}table{{border-collapse:collapse;width:100%}}section{{break-before:page}}</style><h1>中・上段3 mm角追加／82磁石・24変数</h1><p>採用 {b['label']}、停止理由 {opt['stop_reason']}、反復 {opt['iterations']}、最適化収束 {opt['success']}。</p><p>{conditions}</p><p>{initialnote}</p><p>{objective}</p><table><tr><th>指標</th><th>初期p4</th><th>採用p4</th><th>独立p5</th></tr>{tr}</table><p>cold・p5・外境界・ROI積分検証は合格。最小隙間 {geometry['minimum_noncontact_gap_mm']:.9f} mm、鉛直残厚 {geometry['remaining_yoke_mm']:.9f} mm。</p><p>最適化UTC経過 {timing['optimization_UTC_wall_s']/60:.2f}分、単調時計 {opt['elapsed_s']/60:.2f}分。準備から本資料まで {timing['total_preparation_validation_optimization_to_report_s']/60:.2f}分。</p><p>{limits}</p>{fig_html}<h2>採用内側角度</h2><table>{angles}</table><p>再現元: {R.name}。設定・コード・場・検証を保持。再計算は別runで行う。</p></html>'''
(O/'calculation_report.html').write_text(doc,encoding='utf8')
(O/'REPORT.txt').write_text('\n'.join([conditions,initialnote,objective,f'{b["label"]}: {opt["stop_reason"]}; iterations={opt["iterations"]}',*[f'{label}: {initial[k]:.9g} -> {final[k]:.9g}' for k,label in keys],limits]),encoding='utf8')
print(json.dumps(dict(selected=b['label'],metrics=final,timing=timing)),flush=True)
