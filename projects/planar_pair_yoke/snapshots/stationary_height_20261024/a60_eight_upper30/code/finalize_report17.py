"""Build the local report from recorded results, without new numerical solves."""
from pathlib import Path
import json,datetime,hashlib,csv,ast,re
import numpy as np
R=Path(__file__).resolve().parents[1]
def main():
    load=lambda p:json.loads((R/p).read_text(encoding='utf-8'))
    s=load('results/summary.json');trial=load('config/trial.json');case=load('config/case.json');base=load('results/final_validation_base.json');fine=load('results/final_validation_mesh_refined.json');old=load('inputs/summary.json');opt=s['optimizer'];best=s['final'];init=s['initial'];val=load('results/gradient_validation.json');diag=load('results/initial_diagnosis.json');cal=load('results/preoptimization_calibration.json')
    tol=np.array(trial['provisional_physical_gradient_tolerance_T_per_mm'])
    native=np.array([q['native_central_differences'][0]['gradient_T_per_mm'] for q in [base,fine]])
    recovery=np.array([x['gradient_T_per_mm'] for q in [base,fine] for x in q['recovery_checks']])
    recovery_pass=bool(np.all(abs(recovery)<=tol));native_pass=bool(np.all(abs(native)<=tol))
    s.update(final_checks_completed=True,native_finest_stencil_passed=native_pass,recovery_variations_passed=recovery_pass,global_maximum_proven=False,upper_window_censored=best['z_mm']>=29.999,previous_height9=old['final'],new_geometry=True,native_point_continuum_certified=False)
    events=[json.loads(x) for x in (R/'logs/events.jsonl').read_text().splitlines() if x.strip()]
    # Optimizer engine counters restart in a fresh process; use timestamp interval.
    begin=opt['initial']['source_state_record']['utc'];finish=opt['latest']['utc']
    state=[x for x in events if x['event']=='height_state_ready' and begin<=x['utc']<=finish]
    timing=dict(initial_mesh_s=diag['mesh_s'],initial_total_s=diag['total_s'],gradient_validation_and_calibration_s=val['elapsed_s'],optimizer_total_s=opt['elapsed_s'],optimizer_nonlinear_s=sum(q['nonlinear_s'] for q in state),optimizer_sensitivity_s=sum(q['sensitivity_s'] for q in state),final_base_total_s=base['total_s'],final_refined_total_s=fine['total_s'],refined_mesh_s=load('meshes/mesh_refined/mesh_metadata.json')['mesh_s'],figures_s=s['figure_and_report_s'])
    prior=load('prior_recovery_knot1/results/optimizer_result.json')
    prior_summary=load('prior_recovery_knot1/results/summary.json')
    timing['prior_optimizer_s']=prior['elapsed_s']
    timing['prior_gradient_validation_s']=load('prior_recovery_knot1/results/gradient_validation.json')['elapsed_s']
    timing['prior_base_final_check_s']=load('prior_recovery_knot1/results/final_validation_base.json')['total_s']
    timing['prior_refined_final_check_s']=load('prior_recovery_knot1/results/final_validation_mesh_refined.json')['total_s']
    timing['prior_figures_s']=prior_summary['figure_and_report_s']
    renders=[json.loads(x) for x in (R/'results/render_history.jsonl').read_text().splitlines() if x.strip()]
    timing['figures_s']=sum(q['elapsed_s'] for q in renders)-timing['prior_figures_s']
    s['total_SLSQP_iterations']=8+opt['total_accepted_callbacks']
    timing['pilot_initial_total_s']=load('results/pilot_h1/initial_diagnosis.json')['total_s']
    timing['optimizer_other_s']=timing['optimizer_total_s']-timing['optimizer_nonlinear_s']-timing['optimizer_sensitivity_s'];s['timing_s']=timing
    s['optimizer']['independent_final_validation_pending']=False
    (R/'results/summary.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    rows=[]
    for i,(xz,a,ss) in enumerate(zip(case['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1):rows.append(f'| {i} | {xz[0]:.8f} | {xz[1]:.3f} | {a:.8f} | {ss:.9f} |')
    checks=[];fd=[]
    for n,q in [('基準',base),('細密',fine)]:
        f=q['recovery_checks'][0];ng=q['native_central_differences'][0]['gradient_T_per_mm'];bz=q['cold']['B_native_T']*1000
        checks.append(f"| {n} | {q['cold']['source_state_record']['ndof']:,} | {bz:.8f} | {f['gradient_T_per_mm'][0]*1e6:.6f} | {f['gradient_T_per_mm'][1]*1e6:.6f} | {ng[0]*1e6:.6f} | {ng[1]*1e6:.6f} |")
        for d in q['native_central_differences']:fd.append(f"| {n} | {d['step_mm']:.3f} | {d['gradient_T_per_mm'][0]*1e6:.6f} | {d['gradient_T_per_mm'][1]*1e6:.6f} |")
    stop=opt['height_optimizer']['message'] if opt['height_optimizer'] else str(opt['failure'])
    maxerr=max(q['relative_error'] for q in val['checks'])*100
    text=f"""# 8小磁石・停留点高さの17変数試行

近似場の候補高さ: 前回4磁石 {old['final']['z_mm']:.8f} mm → 追加後初期 {init['z_mm']:.8f} mm → 今回 {best['z_mm']:.8f} mm。
最終中心 |B|={base['cold']['B_native_T']*1000:.8f} mT。停止理由: {stop}。
上限30 mm到達: **{s['upper_window_censored']}**。到達した場合は指定窓での候補であり、真の最高停留点と呼びません。大域最適性は未証明です。
近似場の回復条件比較は許容内 **{recovery_pass}**、基準/細密FEMの最小差分幅0.025 mm比較は許容内 **{native_pass}**。これは検査した離散化での結果であり、厳密な連続体の点制約を証明しません。

## 配置・材料・初期化

全小磁石3 mm角・軸平行固定。1..4は前回を維持、5/6は上段追加、7/8は下段追加。全10磁石（固定主磁石2＋可変小磁石8）とヨークです。
A60ヨークx−30..30,z−5..0 mm。主磁石はx−30..−20と20..30,z0..10 mm、左+z／右−z。内側形状・中心は固定で回転しません。
N40基準Hc969969 A/m、recoil μr1.05、従来ma2015 PCHIP H(B)＋vacuum_c1延長。2D Ay無限奥行き近似、外境界±960 mm。有限60 mm奥行き3Dの結果ではありません。
主磁石倍率1固定、小磁石は基準N40の0..3倍。平均磁場の下限、左右対称拘束、ROI均一度目的は追加していません。3倍のBrを実物N40で製造可能とは主張しません。

|番号|中心x mm|中心z mm|最終磁化角deg|最終強度|
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

角度0は+x、正は+x→+z。ユーザー画像は親が実表示確認し、数値寸法がないため明示座標を正としました。この実行環境ではLibrary画像を再取得していません。
原本の4磁石の最終磁化を初期値とし、追加4個は強度0.1、左は前回外側左の角度、右はその符号反転を採用。旧ゼロ磁化2個も可変です。
内部ではmx=s cosθ,mz=s sinθの16成分＋z/10で最適化し、各mx²+mz²≤9。これは8角度・8強度の実現可能集合と同じで、ゼロ強度で角度感度が消えて再磁化を妨げることを避けます。s=0でもμr1.05領域を残します。反復途中にはSLSQPの非可行試行点があり、最良保存には勾配と強度の両制約を確認します。
最小実形状間隔1.5 mm。配置はconfig/layout.jsonとinitial_geometry.pngに保存。新しいメッシュを生成し、旧4磁石の解は新メッシュへ読み込んでいません。

## 目的・微分と初期誤差

評価点x=0,z10..30 mm。目的は高さ最大化、制約は回復した∂|B|/∂xと∂|B|/∂zの独立等式。前回24.026 mmに最も近い縦曲率負の根から開始。遠方低勾配や単なる上端を停留点と混同しません。
x±0.8 mm9点の4次多項式とz9..31 mm/0.05 mm刻みの5次スプライン（能動節点0.5 mm）に同じFEM標本を回復。高さ微分は解析スプライン微分。平均下限は設けず、|B|=0での微分不能だけを数値異常として検出します。
収束済み残差の整合接線をADで組立て、分解を共有する16本の陰的接線解から制約Jacobianを計算しました。非線形反復全履歴のADではありません。追加磁石を含む17成分混合方向をCartesian成分と物理角度/強度の双方で中央差分・Taylor検査。最大相対差 **{maxerr:.6f}%**、Taylor検査結果 {val['Taylor']}。

前回から保持した物理勾配許容値はx **{tol[0]*1e6:.6f}**、z **{tol[1]*1e6:.6f} µT/mm**。結果に合わせて変更していません。内部近似等式基準1e−9 T/mm、SLSQP ftol1e−10、制約スケール1e−3 T/mm。
原本と同じ全域h_factor0.65を使い、x±1.6 mm,z10..31 mmの空気だけを追加細分化（最大辺基準0.143 mm）。細密検証は全域0.50、局所0.110 mm。初回h_factor1の粗い起動確認はresults/pilot_h1に分離保存し、本試行の値には使いません。
最適化前の回復幅/次数/節点・生FEM差分誤差はresults/preoptimization_calibration.json。初期生FEM h0.025 mmでの勾配は{cal['native_central_differences'][0]['gradient_T_per_mm']} T/mm。許容値の較正に最終結果を利用していません。

## 近似の修正と独立cold・細密検証

最初の1 mm節点の近似では30 mmで内部等式が収束しても、生FEMのgzが約−13.2 µT/mm残りました。0.5 mm節点では同じ物理解の縦根は約29.936 mmになり生FEMと整合したため、許容値を変えずに近似を修正しました。修正前の8反復・コード・図・独立検証はprior_recovery_knot1に保存し、17成分の微分を再確認して残り予算内で続行。古い成功表示を最終結果と混同しないでください。

|mesh|DOF|中心mT|近似gx µT/mm|近似gz|生FEM gx h.025|生FEM gz h.025|
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(checks)}

|mesh|中央差分半幅mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|
{chr(10).join(fd)}

回復幅/次数/節点/標本刻みの比較、局所2D根と両側符号、Hessianはfinal_validation_*.json。半幅の大きい差分は切捨て誤差も含みます。新配置の外境界拡大感度は未実施で、±960 mmを継承した限定試行です。
前回4磁石の細密FEM・半幅0.025 mmではgx=1.201118 µT/mmが事前許容値1.111775 µT/mmを超え、元FEM点勾配の可行性は未認定でした。今回も同じ許容値と半幅を併記し、前回の留保を取り消していません。今回の局所細分化による改善と、磁石追加による設計変更は区別してください。

最終候補の近似Hessian対角はx={base['cold']['hessian_T_per_mm2'][0][0]:.9g}、z={base['cold']['hessian_T_per_mm2'][1][1]:.9g} T/mm²です。縦に極大・横に極小の鞍点で、周辺2D全体の極大ではありません。

参考ROIは候補中心に置いた全幅10×全厚2 mm楕円、均等面積重み、線形傾斜除去なし。最終平均{base['ROI_metrics'][1]['ROI_mean_Bmag_T']*1000:.8f} mT、平均基準RMS **{base['ROI_metrics'][1]['ROI_RMS_mean_ppm']:.5f} ppm**、標本p2p{base['ROI_metrics'][1]['p2p_mean_ppm']:.5f} ppm。細密RMS{fine['ROI_metrics'][1]['ROI_RMS_mean_ppm']:.5f} ppm。これらは参考値で今回の目的ではありません。点勾配ゼロでも有限領域の均一性は保証されません。

鋼内の標本最大|B|は基準{base['steel']['max_sampled_B_T']:.6f} T、細密{fine['steel']['max_sampled_B_T']:.6f} T、表上限{base['steel']['table_endpoint_B_T']:.2f} T。表外標本割合は基準{base['steel']['fraction_samples_above_table_endpoint']:.6f}、細密{fine['steel']['fraction_samples_above_table_endpoint']:.6f}。各鋼三角形内部7点の標本であり、角部の厳密な最大値の証明ではありません。

## 実測・保存・再現

全数値処理は1 NGSolve/BLASスレッド・BELOW_NORMAL。AGENTSの既定方針を継承し、8スレッド比較は今回行っていません。
|処理範囲|秒|
|---|---:|
|予備粗mesh起動（本試行と別）|{timing['pilot_initial_total_s']:.3f}|
|新配置初期メッシュ|{timing['initial_mesh_s']:.3f}|
|新配置初期準備＋cold全体（上記含む）|{timing['initial_total_s']:.3f}|
|最初の微分検証（修正前）|{timing['prior_gradient_validation_s']:.3f}|
|最初の最適化（修正前8反復）|{timing['prior_optimizer_s']:.3f}|
|修正前基準cold検証|{timing['prior_base_final_check_s']:.3f}|
|修正前細密cold検証|{timing['prior_refined_final_check_s']:.3f}|
|修正前作図|{timing['prior_figures_s']:.3f}|
|修正後微分検証|{timing['gradient_validation_and_calibration_s']:.3f}|
|可行化＋高さ最適化全体|{timing['optimizer_total_s']:.3f}|
|その非線形状態処理|{timing['optimizer_nonlinear_s']:.3f}|
|その接線感度処理|{timing['optimizer_sensitivity_s']:.3f}|
|その残り（回復・保存等）|{timing['optimizer_other_s']:.3f}|
|最終基準cold＋ROI/局所検査|{timing['final_base_total_s']:.3f}|
|細密メッシュ生成|{timing['refined_mesh_s']:.3f}|
|最終細密cold＋ROI/局所検査|{timing['final_refined_total_s']:.3f}|
|保存解からの図とPDF|{timing['figures_s']:.3f}|

包含する行と内訳を二重加算しません。手作業実装・接続待ちを求解時間に混ぜません。最初の近似で8反復、近似修正後{opt['total_accepted_callbacks']}反復、合計{s['total_SLSQP_iterations']}反復（上限30）。実反復・評価数はoptimizer_result.json、経過はiterations.csv/jsonlとstate_evaluations.jsonl、最良状態はcheckpoints/best.json/.sol。
新しいフォルダへ保存し、原本はコピー時SHA256と終了時SHA256を照合。元repo、前回結果は不変。commit/push、外部転送、GPU、インストールなし。
再実行はこのフォルダを別名コピーしconfig/optimization.jsonのパスを更新してから実施。新メッシュ時はinitial_solution=nullに戻し、互換性のない解をロードしないこと。既存フォルダ内での再実行は履歴を上書きするので避けます。
初回手順: prepare_initial.py → validate_height17.py → optimize_height.py; 記録済みの近似修正はvalidate_refined_fit.py → optimize_height.py → prepare_initial.py --case mesh_refined → final_checks.py --case base / mesh_refined → make_trial_report.py → finalize_report17.py。旧engine8.pyは由来記録用で、実行エンジンはengine16.py/height_engine.pyです。
最終候補だけを独立cold再検証する場合は、フォルダを別名コピーし、config/optimization.jsonのmesh_fileをコピー先meshes/base/mesh.volに更新、initial_solutionをnullにしてfinal_checks.py --case baseおよび--case mesh_refinedを実行します。最初からの試行を再現する場合は初回コード/設定をprior_recovery_knot1から新runへ復元し、初期値をresults/initialization_contract.jsonに照合してください。現config/trial.jsonは近似修正後の再開設定であり、初回の強度0.1配置から始まる設定ではありません。

- [前回・追加初期・最終の比較CSV](results/comparison.csv)
- [最終8磁石の角度・強度CSV](results/optimal_magnets.csv)
- [配置](figures/configuration_initial_final.png)
- [磁束密度ノルム](figures/Bnorm_initial_final.png)
- [空間勾配](figures/spatial_gradient_initial_final.png)
- [中央線](figures/central_line_comparison.png)
- [参考ROI ppm](figures/final_ROI_center_ppm.png)
- [履歴](figures/optimization_history.png)
- [図まとめPDF](stationary_height_trial_report.pdf)

中央線図は元FEM（実線、勾配半幅0.05 mm）と近似（破線）を区別しました。別の低磁場尖点近傍では近似の平滑化・振動があり、そこを認定停留点と扱いません。中央線図は両側符号を見せる診断用に31 mmまで表示し、30 mm超を網掛けしています。探索範囲は10..30 mmのままです。図のppmは中心基準、RMSは面積平均基準。実表示確認結果はresults/visual_QA.json。PDFは保存し、独立再描画ができなければ未確認と記録します。
"""
    (R/'README.md').write_text(text,encoding='utf-8')
    audit=[]
    for q in load('config/source_manifest.json'):
        actual=hashlib.sha256(Path(q['source']).read_bytes()).hexdigest();audit.append(dict(**q,source_preserved=actual==q['sha256']))
    (R/'results/source_preservation_audit.json').write_text(json.dumps(audit,indent=2));assert all(q['source_preserved'] for q in audit)
    manifest=[]
    for p in sorted(R.rglob('*')):
        if p.is_file() and not any(x in p.parts for x in ['.mplconfig','__pycache__']) and p.name!='artifact_manifest.json':
            b=p.read_bytes();manifest.append(dict(path=p.relative_to(R).as_posix(),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    (R/'artifact_manifest.json').write_text(json.dumps(dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),files=manifest),indent=2))
    print(json.dumps(dict(event='report_complete',native_finest_passed=native_pass,recovery_passed=recovery_pass,upper_bound=s['upper_window_censored'],files=len(manifest))))
if __name__=='__main__':main()
