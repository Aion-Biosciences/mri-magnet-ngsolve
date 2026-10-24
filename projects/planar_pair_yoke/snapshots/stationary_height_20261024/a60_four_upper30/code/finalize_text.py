"""Create the local human-readable result and integrity inventory from saved data."""
from pathlib import Path
import json,hashlib,datetime,ast,csv,io
import numpy as np
R=Path(__file__).resolve().parents[1]


def main():
    s=json.loads((R/'results/summary.json').read_text());t=json.loads((R/'config/trial.json').read_text())
    base=json.loads((R/'results/final_validation_base.json').read_text());fine=json.loads((R/'results/final_validation_mesh_refined.json').read_text())
    opt=s['optimizer'];b=s['final'];init=s['initial'];v=s['gradient_verification']
    diag=json.loads((R/'results/initial_diagnosis.json').read_text())
    physical=np.array([x['gradient_T_per_mm'] for x in base['recovery_checks']+fine['recovery_checks']])
    tolerance=np.array(t['provisional_physical_gradient_tolerance_T_per_mm'])
    maximum=np.max(abs(physical),axis=0);physical_pass=bool(np.all(maximum<=tolerance))
    native_small=np.array(fine['native_central_differences'][0]['gradient_T_per_mm'])
    native_pass=bool(np.all(abs(native_small)<=tolerance))
    s['all_base_fine_recovery_gradients_within_initial_tolerance']=physical_pass
    s['max_absolute_recovery_gradient_T_per_mm']=maximum.tolist()
    s['native_smallest_stencil_within_initial_tolerance']=native_pass
    s['native_smallest_stencil_gradient_T_per_mm']=native_small.tolist()
    s['center_recovery_minus_native_uT']={name:(info['cold']['B_recovered_T']-info['cold']['B_native_T'])*1e6 for name,info in [('base',base),('refined',fine)]}
    s['physical_feasibility_status']='Recovered constraints pass, but native smallest-stencil x gradient exceeds the preset tolerance; exact point/continuum feasibility is not certified.' if not native_pass else 'Within the tested numerical tolerances; not a proof of exact continuum stationarity.'
    events=[json.loads(l) for l in (R/'logs/events.jsonl').read_text().splitlines() if l.strip()]
    states=[e for e in events if e['event']=='height_state_ready' and e['phase'] in ['validation','feasibility','height_optimizer']]
    timing=dict(saved_solution_diagnosis_s=diag['elapsed_s'],gradient_validation_s=v['elapsed_s'],
                feasibility_and_optimizer_s=opt['elapsed_s'],optimizer_nonlinear_s=sum(e['nonlinear_s'] for e in states),
                optimizer_sensitivity_s=sum(e['sensitivity_s'] for e in states),
                final_base_total_s=base['total_s'],final_refined_total_s=fine['total_s'],
                figures_and_PDF_s=s['figure_and_report_s'])
    timing['optimizer_other_s']=timing['feasibility_and_optimizer_s']-timing['optimizer_nonlinear_s']-timing['optimizer_sensitivity_s']
    if (R/'results/render_history.jsonl').exists():
        renders=[json.loads(l) for l in (R/'results/render_history.jsonl').read_text().splitlines() if l.strip()]
        timing['figures_and_PDF_s']=sum(x['elapsed_s'] for x in renders)
        timing['figure_render_passes']=len(renders)
    s['timing_s']=timing
    s['iteration_count_note']='SLSQP reports 2 feasibility + 10 height iterations. Callback history includes the final repeated candidate; 11 distinct changed candidates, 12 state evaluations including the initial saved-state residual check.'
    s['final_checks_completed']=True
    s['native_point_feasibility_certified']=False
    s['optimizer']['independent_final_validation_pending']=False
    s['optimizer']['validation_reports']=['results/final_validation_base.json','results/final_validation_mesh_refined.json']
    (R/'results/summary.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    rows=[]
    for i,(x,angle,strength) in enumerate(zip([-49/3,-43/6,43/6,49/3],b['angles_deg'],b['strengths']),1):
        rows.append(f'| {i} | {x:.9f} | 7.5 | {angle:.8f} | {strength:.10f} |')
    checkrows=[]
    fdrows=[]
    for case,info in [('基準mesh',base),('細密mesh',fine)]:
        q=info['recovery_checks'][0];rootz=min(q['vertical_roots_z_mm'],key=lambda z:abs(z-b['z_mm']))
        checkrows.append(f"| {case} | {info['cold']['source_state_record']['ndof']:,} | {rootz:.8f} | {q['gradient_T_per_mm'][0]*1e6:.6f} | {q['gradient_T_per_mm'][1]*1e6:.6f} | {info['ROI_metrics'][1]['ROI_RMS_mean_ppm']:.6f} |")
        for f in info['native_central_differences']:
            fdrows.append(f"| {case} | {f['step_mm']:.3f} | {f['gradient_T_per_mm'][0]*1e6:.6f} | {f['gradient_T_per_mm'][1]*1e6:.6f} |")
    initial_roi=s['initial_reference_ROI'];final_roi=s['final_reference_ROI']
    text=f'''# 第一段階・停留点高さ最大化の9変数試行

候補高さは **{init['z_mm']:.6f} → {b['z_mm']:.6f} mm**、上昇 **{s['height_gain_mm']:.6f} mm**。最終中心磁場は **{base['cold']['B_native_T']*1000:.6f} mT**。
SLSQPは初期可行化{opt['feasibility']['iterations']}反復＋高さ最大化{opt['height_optimizer']['iterations']}反復で正常終了。局所的な試行であり、大域最大の証明ではありません。上端30 mmは非活性です。
**平滑化した近似場で収束した候補です。細密FEMの最小差分幅では横勾配が事前許容値を超えるため、元FEM場の点勾配制約の可行性は未認定です。**

## 条件と目的

原本: `{t['source']}`。最新の第一段階z=7.5 mmだけを使用し、第二段階の5/3 mm回転磁石を混ぜていません。
平面2D Ay・無限奥行き、A60ヨークx=−30..30,z=−5..0 mm。左右主磁石は10 mm角、左+z／右−z、固定N40。内側4個は全て3 mm角・軸平行固定、中心x=[−49/3,−43/6,43/6,49/3]、z=7.5 mm。中央磁石なし。
Br基準1.279843943536 T、recoil μr=1.05、ma2015 PCHIP H(B)とvacuum_c1延長を継承。境界±960 mm。NGSolve/BLAS 1 thread、BELOW_NORMAL。
1 CPUスレッドはこのrepoのAGENTSに定められた既定の資源方針を継承しました。以前の8スレッド改善をこの新目的で再測定したわけではなく、進行中の設定変更や速度比較のための再計算はしていません。

変数は磁化角4、基準N40のBr/Hc強度倍率4（0..3）、評価高さzの計9。評価x=0、z∈[10,30] mm。角度0は+x、正は+x→+z。対称拘束、平均場下限、本体回転、位置変数は追加していません。目的は−z、制約は回復した∂|B|/∂x=0と∂|B|/∂z=0を別々に課す等式です。勾配ノルムを等式にしていません。
参考楕円ROIは全幅10×全厚2 mm、中心(0,z候補)、面積重み付き。線形傾斜は除きません。ROI統計を今回の目的に加えていません。config/case.jsonの旧ROI中心18 mmは原本メタデータで、能動的な試行仕様はconfig/trial.jsonです。

| 左から | x mm | z mm | 磁化角 deg | 強度倍率 |
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

中央寄り2個の強度は0に到達しました。μr=1.05の固定磁石領域は残り、磁化源だけがゼロです。この2個の角度は物理的に不定で、角度値の優劣を解釈しません。外側2個は上限3倍。3倍のBrを実物N40で製造できるという意味ではありません。

## 診断・微分・可行性

旧図の14 mmを直接採用せず、原本の基準・細密・境界拡大保存解を読み取り診断しました。初期の縦方向根は約14.32 mm、横勾配約6.3 µT/mmが残っており、初期状態は2方向の停留点ではありませんでした。
固定空気点x=±0.8 mmの9点、z=9..31 mmを0.05 mm刻みで評価し、xの4次多項式とzの5次B-spline（節点間隔1 mm）へ最小二乗回復しています。各評価で同じ点と重みを使い、可変zだけを滑らかなスプライン座標として扱います。試料位置を動かす要素探索の切替を目的Jacobianに混ぜません。
原本p3の磁束密度は要素境界をまたぐ微小差分に雑音があるため、幅・次数・節点間隔・標本間隔と独立meshを比較しました。平滑化した場の等式と、連続体の厳密な等式は区別します。

収束残差の整合接線をNGSolve ADで組立て、1分解を共有した8本の陰的状態感度を解き、d|B|=(B·dB)/|B|を線形回復へ通しました。高さJacobianはスプラインの解析微分です。非線形反復履歴全体のADや形状微分ではありません。ゼロ場では|B|が微分不能なため数値異常として検知し、分母クリップは使いません。物理的な磁場下限ではありません。
9成分の混合方向中央差分で相対差最大 **{max(x['relative_error'] for x in v['checks'])*100:.6f}%**、刻み半減で差は約1/4、Taylor次数 **{v['Taylor_order']:.6f}**。新目的の全成分を独立FDしたわけではなく、既検証の8状態感度と新しい混合方向・高さ微分の検査です。

回復場の内部等式基準は各1e−9 T/mm、SLSQP ftol=1e−10（制約は1e−3 T/mmでスケーリング）。最終内部勾配は{b['gradient_T_per_mm']} T/mm。初期のmesh/境界/回復幅の差の2倍から、物理判定用の暫定許容幅をx={tolerance[0]*1e6:.6f}、z={tolerance[1]*1e6:.6f} µT/mmと先に設定しました。成功表示のための緩和はしていません。

| 独立cold確認 | DOF | 縦方向根z mm | 候補x=0,zでgx µT/mm | gz µT/mm | 参考ROI RMS ppm |
|---|---:|---:|---:|---:|---:|
{chr(10).join(checkrows)}

全基準・細密の回復条件での絶対勾配上限はx={maximum[0]*1e6:.6f}、z={maximum[1]*1e6:.6f} µT/mm。**回復場の事前許容値内: {physical_pass}**。局所2D根、両側の勾配符号、Hessianはresults/final_validation_*.jsonに保存。縦曲率負・横曲率正の鞍点で、周辺の2D極大ではありません。
候補中心での近似場−元FEM場の|B|差は、基準mesh {s['center_recovery_minus_native_uT']['base']:.6f} µT、細密mesh {s['center_recovery_minus_native_uT']['refined']:.6f} µTです。これは一点の近似差で、領域全体の誤差上限ではありません。

元のFEM磁場を回復せず直接評価した中央差分は以下です。小さい刻みは要素境界・場の離散化誤差、大きい刻みは曲率以降の切捨て誤差を含みます。

| 元FEM場 | 中央差分半幅 mm | gx µT/mm | gz µT/mm |
|---|---:|---:|---:|
{chr(10).join(fdrows)}

**細密meshの最小刻み0.025 mmではx成分{native_small[0]*1e6:.6f} µT/mmが事前許容値{tolerance[0]*1e6:.6f} µT/mmを超えました。元FEM場の厳密な点勾配の可行性は未認定です。** 中程度の差分幅と滑らかな回復では許容内ですが、それを根拠に最小刻みの超過を隠したり、許容値を緩めたりしていません。「近似場で収束し高さが安定した停留点候補」と表現し、真の連続体可行点の保証にはしません。
最大高さの探索は観測候補からの局所経路です。途中の非可行候補も履歴へ残しました。別初期点・別枝の大域探索は未実施。最終境界拡大の再求解は行わず、初期保存解の境界感度を診断した範囲に留まります。

## 参考ROIと図

初期候補高さの参考ROI: 平均{initial_roi['ROI_mean_Bmag_T']*1000:.6f} mT、RMS{initial_roi['ROI_RMS_mean_ppm']:.6f} ppm。
最終候補高さの参考ROI: 平均{final_roi['ROI_mean_Bmag_T']*1000:.6f} mT、RMS **{final_roi['ROI_RMS_mean_ppm']:.6f} ppm**、標本p2p **{final_roi['p2p_mean_ppm']:.6f} ppm**。点の勾配が0でも、有限のROIでは曲率による不均一が残ります。原本のz=18 mmのROI均一度目的とは評価位置・目的が異なります。

- [配置・磁化の初期最終比較](figures/configuration_initial_final.png)
- [絶対磁束密度ノルム](figures/Bnorm_initial_final.png)
- [空間勾配分布](figures/spatial_gradient_initial_final.png)
- [中央線の両勾配と磁場](figures/central_line_comparison.png)
- [最終参考ROI・中心正規化ppm](figures/final_ROI_center_ppm.png)
- [収束履歴](figures/optimization_history.png)
- [図まとめPDF](stationary_height_trial_report.pdf)

勾配分布図は空気領域でh=0.2 mmの中央差分。点制約の滑らかな回復勾配とは表示方法を区別しています。ROI図は中心正規化、RMSは面積平均正規化です。図の色上限や除外領域は図中に明記しました。
PNG全6枚を実表示し、形状・磁化・単位・比較範囲を確認しました。図まとめPDFは保存しましたが、独立したPDF再描画は未確認です。既存solver環境にPDFレンダラはなく、追加依存のインストールは行っていません。確認内容はresults/visual_QA.jsonに記録しました。

## 実測時間・記録

| 範囲 | 秒 |
|---|---:|
| 3保存解の初期診断（新規求解なし） | {timing['saved_solution_diagnosis_s']:.3f} |
| 微分検証（状態評価{v['nonlinear_solve_count']}回） | {timing['gradient_validation_s']:.3f} |
| 可行化＋高さ最適化全体 | {timing['feasibility_and_optimizer_s']:.3f} |
| 上記の非線形状態処理 | {timing['optimizer_nonlinear_s']:.3f} |
| 上記の感度処理 | {timing['optimizer_sensitivity_s']:.3f} |
| 上記の準備・回復・保存等 | {timing['optimizer_other_s']:.3f} |
| 最終基準cold＋局所/ROI検査 | {timing['final_base_total_s']:.3f} |
| 最終細密cold＋局所/ROI検査 | {timing['final_refined_total_s']:.3f} |
| 保存解からの図・PDF生成 | {timing['figures_and_PDF_s']:.3f} |

上位の全体行と、その内訳行を二重に加算しません。最適化中の状態評価は{opt['state_evaluations']}回で、初期保存解の残差再確認（Newton更新0回）1回を含みます。SLSQP報告の合計12反復、末尾同一点のcallback重複1回、異なる更新候補11回を区別します。計算前の手作業実装・ツール接続待ちはソルバー時間に含めません。
図の時間は最初の描画と、視覚確認後にゼロ強度の磁化矢印をM=0表示へ直した再描画の合計です。磁場の再求解は行っていません。
results/iterations.csv・jsonl、state_evaluations.jsonl、status.json、checkpoints/best.json・best.solに記録。途中の非可行候補を成功扱いにしていません。

## 再現と保全

原本とrepoは変更せず、この独立フォルダに保存。Git commit/push、外部送信、GPU使用、環境設定変更なし。config/source_manifest.jsonとsource_preservation_audit.jsonに原本と作業コピーのハッシュを記録。原本case/optimization JSONはinputsにも保持しました。
再実行はこのフォルダを新しい名前でコピーし、config/optimization.jsonのmesh_file/initial_solutionと出力先を確認してから行います。同じフォルダへの再実行は過去ログ・成果を上書きするため避けてください。Python3.11.9、NGSolve6.2.2608、NumPy2.4.6、SciPy1.17.1の既存環境です。実行順はcode/diagnose_saved.py → validate_height.py → optimize_height.py → final_checks.py --case base → final_checks.py --case mesh_refined → make_trial_report.py → finalize_text.py。新しい数値実行は明示された範囲でのみ行います。

採用API: [SciPy SLSQP公式説明](https://docs.scipy.org/doc/scipy/reference/optimize.minimize-slsqp.html)。SLSQPの成功は離散化した回復目的・制約に対する停止判定であり、独立精度検証の代わりではありません。
'''
    (R/'README.md').write_text(text,encoding='utf-8')
    rows=[]
    for p in sorted(R.rglob('*')):
        if not p.is_file() or any(part in {'.mplconfig','__pycache__'} for part in p.relative_to(R).parts) or p.name=='artifact_manifest.json':continue
        raw=p.read_bytes();rows.append(dict(path=p.relative_to(R).as_posix(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    (R/'artifact_manifest.json').write_text(json.dumps(dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),files=rows),indent=2),encoding='utf-8')
    print(json.dumps({'event':'summary_complete','recovery_tolerance_passed':physical_pass,'native_smallest_stencil_passed':native_pass,'max_recovered_gradient_T_per_mm':maximum.tolist(),'files':len(rows),'README':str(R/'README.md')}))


if __name__=='__main__':main()
