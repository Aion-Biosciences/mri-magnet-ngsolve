"""Read-only numerical audit plus concise outputs; run on Windows for host timing."""
import argparse, csv, hashlib, json, math, os
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--name',required=True);args=p.parse_args()
assert os.name=='nt', 'Use Windows Python: NTFS host timestamps are authoritative'
PROJECT=Path(__file__).resolve().parents[1];R=PROJECT/'runs'/args.name
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

issues=[];manifest=read(R/'validation/code_manifest.json')
for name,expected in manifest.items():
    if sha(R/name)!=expected:issues.append('changed_code:'+name)
old=PROJECT/'runs/opt_reuse_gpu_20261030_v1'
oldmanifest=read(old/'validation/code_manifest.json')
for name,expected in oldmanifest.items():
    if sha(old/name)!=expected:issues.append('changed_previous_code:'+name)
sources=read(R/'validation/setup_source_manifest.json')['copied_sources']
for name,item in sources.items():
    if sha(Path(item['source']))!=item['sha256']:issues.append('changed_acceleration_source:'+name)
refs=read(R/'validation/reference_before.json')
if isinstance(refs,list):refs={q['path']:q['sha256'] for q in refs}
for name,expected in refs.items():
    if sha(PROJECT/name)!=expected:issues.append('changed_reference:'+name)
previous_files=read(R/'validation/three_segment_before.json')
for name,expected in previous_files.items():
    if sha(PROJECT/name)!=expected:issues.append('changed_three_segment:'+name)
fields=[];gradients=[];workerfiles=0
for folder in [R/'baseline',*sorted((R/'evaluations').glob('*'))]:
    if not (folder/'fit_result.json').exists():
        issues.append('incomplete_candidate:'+str(folder));continue
    row=read(folder/'fit_result.json');fields.append(row)
    if row['nonlinear_residual']>=1e-12:issues.append('unconverged:'+str(folder))
    for name,expected in read(folder/'worker_code_manifest.json')['files'].items():
        workerfiles+=1
        if sha(folder/'code'/name)!=expected or sha(R/'code'/name)!=expected:
            issues.append('worker_code_mismatch:'+str(folder/name))
    if (folder/'gradient.json').exists():
        g=read(folder/'gradient.json');gradients.append(g)
        if not g['complete'] or len(g['gradients_per_radian']['J'])!=28:issues.append('bad_gradient:'+str(folder))
        if max(v['actual_relative_residual'] for v in g['linear'].values())>=1e-9:issues.append('adjoint_residual:'+str(folder))
    for fatal in folder.glob('ipc/*/fatal.json'):issues.append('worker_failure:'+str(fatal))
timing={}
for stage in ('initial','baseline','gradient','optimize'):
    a=R/'validation'/('stage_'+stage+'.begin');b=a.with_suffix('.end')
    timing[stage+'_s']=b.stat().st_mtime-a.stat().st_mtime
a=R/'independent_checks/validation.begin';b=a.with_suffix('.end')
timing['independent_checks_s']=b.stat().st_mtime-a.stat().st_mtime
result=read(R/'results/optimization_result.json');initial=read(R/'output/initial_evaluation_fixed_weight.json')['initial_metrics']
endpoint=read(R/'independent_checks/results.json');final=endpoint['checks']['cold'];p5=endpoint['checks']['p5']
validation=read(R/'validation/segmented_gradient_validation.json')
previous=PROJECT/'runs/opt_segment3_ellipsoid_20261031_v1'
old_initial=read(previous/'output/initial_evaluation_and_weight.json')['initial_metrics']
old_final=read(previous/'results/endpoint_cold/endpoint.json')
mapping=read(R/'validation/initial_mapping.json')
comparison=[]
for label,segments,variables,volume,row in [('3_initial',3,19,20532,old_initial),('3_final',3,19,20532,old_final),('5_initial',5,28,19824,initial),('5_final',5,28,19824,final)]:
    comparison.append(dict(label=label,segments=segments,variables=variables,inner_volume_mm3=volume,order=4,extent_mm=480.,
                          **{k:row[k] for k in ('mean_mT','total_RMS_ppm','residual_RMS_ppm','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','J','gradient_weight')}))
with (R/'output/comparison_3_vs_5.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(comparison[0]));w.writeheader();w.writerows(comparison)
write(R/'output/comparison_3_vs_5.json',dict(rows=comparison,physical_change=mapping,
      five_vs_three_final_J_reduction_percent=100*(1-final['J']/old_final['J']),
      caveat='Different magnet volume and initial geometry; this is not a pure degrees-of-freedom comparison.'))
audit=dict(passed=not issues,issues=issues,reference_files=len(refs),previous_code_files=len(oldmanifest),
           current_code_files=len(manifest),preserved_source_files=len(sources),preserved_three_segment_files=len(previous_files),worker_source_hashes_checked=workerfiles,
           stored_fields=len(fields),stored_gradients=len(gradients),
           maximum_nonlinear_residual=max(q['nonlinear_residual'] for q in fields),
           maximum_adjoint_true_residual=max(v['actual_relative_residual'] for g in gradients for v in g['linear'].values()),
           endpoint_accepted=endpoint['accepted'],new_gradient_checks_passed=validation['passed'])
write(R/'validation/final_audit.json',audit)
summary=dict(run=args.name,complete=not issues and endpoint['accepted'] and validation['passed'],
    initial=initial,selected_p4=result['selected'],validated_cold_p4=final,validated_p5=p5,termination=result['termination'],
    iterations=result['iterations'],gradient_evaluations=result['gradient_evaluations'],three_vs_five=comparison,initial_mapping=mapping,
    comparison_conditions=dict(ROI='same uniform-volume ellipsoid 15x10x3 mm',order=4,scale=1.3,extent_mm=480.,
                              quadrature=[24,32,64],objective_weight_fixed=initial['gradient_weight']),
    timing_windows_host=timing,initial_to_final_p4=dict(
        composite_objective_reduction_percent=100*(1-final['J']/initial['J']),
        raw_RMS_reduction_percent=100*(1-final['total_RMS_ppm']/initial['total_RMS_ppm']),
        detrended_RMS_reduction_percent=100*(1-final['residual_RMS_ppm']/initial['residual_RMS_ppm'])),audit=audit,
    limitations=['Inner magnet volume reduced by 3.448275862 percent: not a pure variable-count comparison',
                 'Local SLSQP result; global optimality and strict KKT not certified',
                 'Gradient magnitude 1 T/m is a soft preference, never a hard rejection',
                 'SLSQP gradients are local fixed-topology ALE derivatives; remesher is not differentiated',
                 'Elapsed times apply to this configuration and run, not a controlled CPU/GPU speed comparison'])
write(R/'output/FINAL_SUMMARY.json',summary)
text=f'''内側5分割・28変数・体積ROIの磁石設計
run: {args.name}

内側90個＋外側2個。各内側長11.2 mm、分割間隙1 mm×4、全長60 mm。
中央・隣接ペア・最外端ペアの3角度。前後共有、左右符号反転。外側は未分割。
初期値: 新セグメント中心の旧磁石に対応し、中央=旧中央、隣接/最外端=旧両端。
新隣接区間は旧境界をまたぐため、完全な移植ではない。
内側体積20532→19824 mm³（3.448276%減）。自由度だけの比較ではない。
ROI: 全幅15×奥行10×高さ3 mmの体積楕円体、中心(0,0,35) mm。
目的 J = 体積平均(傾斜除去残差²)/平均磁場² + λ ||g||²/(1 T/m)²。
λ={initial['gradient_weight']:.16g}。3分割時の係数を正確に据え置き、5分割では再校正しない。
1 T/mはsoft目標。平均28 mT、間隙0.5 mm、ヨーク残厚3 mmはhard制約。

                        初期p4            最終p4（独立cold）
平均磁場 [mT]          {initial['mean_mT']:.6f}          {final['mean_mT']:.6f}
全RMS [ppm]           {initial['total_RMS_ppm']:.3f}          {final['total_RMS_ppm']:.3f}
傾斜除去RMS [ppm]     {initial['residual_RMS_ppm']:.3f}          {final['residual_RMS_ppm']:.3f}
gx [T/m]              {initial['gx_T_m']:.9g}          {final['gx_T_m']:.9g}
gy [T/m]              {initial['gy_T_m']:.9g}          {final['gy_T_m']:.9g}
gz [T/m]              {initial['gz_T_m']:.9g}          {final['gz_T_m']:.9g}
傾斜ノルム [T/m]      {initial['gradient_norm_T_m']:.6f}          {final['gradient_norm_T_m']:.6f}
複合目的J             {initial['J']:.12g}          {final['J']:.12g}

比較条件は同一体積ROI、p4、scale1.3、外境界±480 mm、49,152体積積分点、同一λ。
3分割初期: 平均{old_initial['mean_mT']:.6f} mT、全RMS{old_initial['total_RMS_ppm']:.3f} ppm、残差RMS{old_initial['residual_RMS_ppm']:.3f} ppm、傾斜{old_initial['gradient_norm_T_m']:.6f} T/m。
3分割最終: 平均{old_final['mean_mT']:.6f} mT、全RMS{old_final['total_RMS_ppm']:.3f} ppm、残差RMS{old_final['residual_RMS_ppm']:.3f} ppm、傾斜{old_final['gradient_norm_T_m']:.6f} T/m。
3分割最終→5分割最終の目的J低下率: {100*(1-final['J']/old_final['J']):.6f}%。
独立p5: 平均 {p5['mean_mT']:.6f} mT、全RMS {p5['total_RMS_ppm']:.3f} ppm、
傾斜除去RMS {p5['residual_RMS_ppm']:.3f} ppm、傾斜ノルム {p5['gradient_norm_T_m']:.6f} T/m。

反復: {result['iterations']}。終了: {result['termination']['reason']}。
SLSQP成功: {result['termination']['optimizer_success']}。大域最適・厳密KKTは未認証。
最小間隙 {final['minimum_gap_mm']:.9f} mm、ヨーク残厚 {final['geometry_guard']['outer_remaining_thickness_mm']:.9f} mm。
独立cold/p5/外境界検証の合格: {endpoint['accepted']}。保存コード・凍結資料監査: {audit['passed']}。

Windows実時間: 初期場 {timing['initial_s']:.2f}秒、勾配検証 {timing['gradient_s']/60:.2f}分、
最適化 {timing['optimize_s']/60:.2f}分、独立最終検証 {timing['independent_checks_s']/60:.2f}分。
これらは実行区間ごとの時間であり、実装作業時間や図の作成時間は含まない。
CPU/GPU速度比の比較試験ではない。

図: field_sections.png、residual_sections.png、geometry_sections.png、geometry_3d.png、optimization_progress.png。
3分割最終との直接比較図: field_final_3_vs_5.png、residual_final_3_vs_5.png。
数値: comparison_3_vs_5.csv、metrics.csv、angles.csv、slice_*.npz、FINAL_SUMMARY.json。
詳細: ../independent_checks/results.json、../validation/segmented_gradient_validation.json。
再現手順: ../../../segmented5_design/README.txt。
'''
(R/'output/RESULTS.txt').write_text(text,encoding='utf8')
print(json.dumps(dict(complete=summary['complete'],iterations=result['iterations'],timing=timing,
                     final_mean_mT=final['mean_mT'],final_gradient_T_m=final['gradient_norm_T_m'],audit=audit)))
assert summary['complete']
