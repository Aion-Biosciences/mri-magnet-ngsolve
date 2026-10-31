"""Read-only numerical audit plus concise outputs; run on Windows for host timing."""
import argparse, hashlib, json, math, os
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
        if not g['complete'] or len(g['gradients_per_radian']['J'])!=19:issues.append('bad_gradient:'+str(folder))
        if max(v['actual_relative_residual'] for v in g['linear'].values())>=1e-9:issues.append('adjoint_residual:'+str(folder))
    for fatal in folder.glob('ipc/*/fatal.json'):issues.append('worker_failure:'+str(fatal))
timing={}
for stage in ('initial','weight','gradient','optimize'):
    a=R/'validation'/('stage_'+stage+'.begin');b=a.with_suffix('.end')
    timing[stage+'_s']=b.stat().st_mtime-a.stat().st_mtime
a=R/'independent_checks/validation.begin';b=a.with_suffix('.end')
timing['independent_checks_s']=b.stat().st_mtime-a.stat().st_mtime
result=read(R/'results/optimization_result.json');initial=read(R/'output/initial_evaluation_and_weight.json')['initial_metrics']
endpoint=read(R/'independent_checks/results.json');final=endpoint['checks']['cold'];p5=endpoint['checks']['p5']
validation=read(R/'validation/segmented_gradient_validation.json')
audit=dict(passed=not issues,issues=issues,reference_files=len(refs),previous_code_files=len(oldmanifest),
           current_code_files=len(manifest),preserved_source_files=len(sources),worker_source_hashes_checked=workerfiles,
           stored_fields=len(fields),stored_gradients=len(gradients),
           maximum_nonlinear_residual=max(q['nonlinear_residual'] for q in fields),
           maximum_adjoint_true_residual=max(v['actual_relative_residual'] for g in gradients for v in g['linear'].values()),
           endpoint_accepted=endpoint['accepted'],new_gradient_checks_passed=validation['passed'])
write(R/'validation/final_audit.json',audit)
summary=dict(run=args.name,complete=not issues and endpoint['accepted'] and validation['passed'],
    initial=initial,selected_p4=result['selected'],validated_cold_p4=final,validated_p5=p5,termination=result['termination'],
    iterations=result['iterations'],gradient_evaluations=result['gradient_evaluations'],
    comparison_conditions=dict(ROI='same uniform-volume ellipsoid 15x10x3 mm',order=4,scale=1.3,extent_mm=480.,
                              quadrature=[24,32,64],objective_weight_fixed=initial['gradient_weight']),
    timing_windows_host=timing,initial_to_final_p4=dict(
        composite_objective_reduction_percent=100*(1-final['J']/initial['J']),
        raw_RMS_reduction_percent=100*(1-final['total_RMS_ppm']/initial['total_RMS_ppm']),
        detrended_RMS_reduction_percent=100*(1-final['residual_RMS_ppm']/initial['residual_RMS_ppm'])),audit=audit,
    limitations=['Local SLSQP result; global optimality and strict KKT not certified',
                 'Gradient magnitude 1 T/m is a soft preference, never a hard rejection',
                 'SLSQP gradients are local fixed-topology ALE derivatives; remesher is not differentiated',
                 'Elapsed times apply to this configuration and run, not a controlled CPU/GPU speed comparison'])
write(R/'output/FINAL_SUMMARY.json',summary)
text=f'''内側3分割・19変数・体積ROIの磁石設計
run: {args.name}

内側54個＋外側2個。内側長58/3 mm、分割間隙1 mm×2、全長60 mm。
ROI: 全幅15×奥行10×高さ3 mmの体積楕円体、中心(0,0,35) mm。
目的 J = 体積平均(傾斜除去残差²)/平均磁場² + λ ||g||²/(1 T/m)²。
λ={initial['gradient_weight']:.12g}。初期の正規化残差分散に等しく固定。
λ=({initial['residual_RMS_ppm']:.9f}/10^6)^2。傾斜1 T/mのコストを初期の傾斜除去分散と等しくする。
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

図: field_sections.png、residual_sections.png、geometry_sections.png、optimization_progress.png。
数値: metrics.csv、angles.csv、slice_*.npz、FINAL_SUMMARY.json。
詳細: ../independent_checks/results.json、../validation/segmented_gradient_validation.json。
再現手順: ../../../segmented_design/README.txt。
'''
(R/'output/RESULTS.txt').write_text(text,encoding='utf8')
print(json.dumps(dict(complete=summary['complete'],iterations=result['iterations'],timing=timing,
                     final_mean_mT=final['mean_mT'],final_gradient_T_m=final['gradient_norm_T_m'],audit=audit)))
assert summary['complete']
