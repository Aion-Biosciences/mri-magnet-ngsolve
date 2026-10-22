"""Summarize saved results and join already-rendered figures; no FEM solves."""
import csv,datetime,hashlib,json,math,os,platform,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(R/'.mplconfig')
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def save(p,q):(R/p).write_text(json.dumps(q,indent=2,ensure_ascii=False),encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    initial=read('results/initial.json');old=read('reference/previous_cold_verification.json')['cold']
    cv=read('results/cold_verification.json');final=cv['cold'];opt=read('results/optimizer_result.json')
    acc=read('results/accuracy_validation.json');grad=read('results/gradient_validation.json')
    cfg=read('config/case.json');geo=read('results/geometry_validation.json');settings=read('config/optimization.json')
    assert acc['complete'] and grad['passed'] and opt['actual_iterations']<=30
    assert cfg['geometry_mm']['inner_center_z']==7.5 and cfg['geometry_mm']['inner_size']==3.
    assert final['shape_angles_deg']==[0]*4 and not opt['stage2_executed']
    assert cfg['ROI']['center_mm']==[0.,18.] and cfg['ROI']['remove_linear_trend'] is False
    rows=[]
    for label,z,q in [('old_height_best',5.,old),('new_height_only',7.5,initial),('new_height_optimized',7.5,final)]:
        rows.append(dict(case=label,center_z_mm=z,mean_B_mT=q['mean_B_T']*1000,center_B_mT=q['center_Bmag_T']*1000,
            center_Bx_mT=q['center_Bx_Bz_T'][0]*1000,center_Bz_mT=q['center_Bx_Bz_T'][1]*1000,RMS_ppm=q['RMS_ppm']))
    with (R/'results/comparison.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    br=4*math.pi*1e-7*cfg['magnet']['mur']*cfg['magnet']['Hc_A_m']
    magnets=[dict(index=i+1,x_mm=x,z_mm=7.5,size_x_mm=3.,size_z_mm=3.,shape_angle_deg=0.,
        magnetization_angle_deg=a,strength_N40=s,Br_T=br*s,Hc_A_m=cfg['magnet']['Hc_A_m']*s)
        for i,(x,a,s) in enumerate(zip(cfg['geometry_mm']['inner_centers_x_mm'],final['theta_deg'],final['strengths']))]
    with (R/'results/optimal_magnets.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(magnets[0]));w.writeheader();w.writerows(magnets)
    evals=[json.loads(s) for s in (R/'results/evaluations.jsonl').read_text().splitlines() if s]
    opt_evals=[q for q in evals if q['phase']=='optimizer']
    timing=dict(initial_mesh_and_zero_seed_s=geo['mesh_and_seed_s'],initial_state_s=initial['state_solve']['wall_s'],
        initial_gradient_s=initial['sensitivity']['wall_s'],initial_evaluation_s=initial['total_s'],
        initial_process_s=read('results/initial_preparation_timing.json')['total_s'],
        new_geometry_mixed_gradient_check_s=grad['elapsed_s'],optimizer_wall_s=opt['optimizer_s'],
        optimizer_new_state_s=sum(q['state_solve']['wall_s'] for q in opt_evals),
        optimizer_new_gradient_s=sum(q['sensitivity']['wall_s'] for q in opt_evals if q['sensitivity']),
        final_cold_evaluation_s=final['total_s'],accuracy_validation_s=acc['elapsed_s'],
        core_figures_s=read('results/figure_timing.json')['elapsed_s'],
        absolute_field_figures_s=sum(q['total'] for q in read('results/plot_metadata.json')['timing_history_s']))
    save('results/timing_summary.json',timing)
    provenance=read('reference/source_copy_manifest.json');checks=[]
    for entry in provenance['copied_files']:
        p=Path(entry['source']);assert sha(p)==entry['sha256'],str(p)
        checks.append(dict(source=str(p),sha256=entry['sha256'],unchanged=True))
    engine_original=Path(settings['previous_run'])/'code/engine8.py'
    assert sha(engine_original)==sha(R/'code/engine8.py'),'Validated sensitivity kernel must remain unchanged'
    save('results/source_integrity.json',dict(passed=True,checked_originals=checks,source_count=len(checks),
        unchanged_sensitivity_kernel_sha256=sha(engine_original),previous_mesh_sha256=provenance['previous_mesh_sha256']))
    summary=dict(case=R.name,comparison=rows,final=final,optimizer=dict(iterations=opt['actual_iterations'],
        success=opt['success'],stop_reason=opt['message'],objective_calls=opt['scipy_objective_calls'],gradient_calls=opt['scipy_gradient_calls'],
        active_lower_indices=opt['active_lower_indices'],active_upper_indices=opt['active_upper_indices'],
        projected_gradient_inf=cv['raw_projected_gradient_inf']),magnets=magnets,
        relative_improvement_vs_moved_initial_percent=100*(1-final['RMS_ppm']/initial['RMS_ppm']),
        relative_improvement_vs_old_best_percent=100*(1-final['RMS_ppm']/old['RMS_ppm']),
        gradient_check=grad['mixed_checks'],cold_warm_RMS_difference_ppm=cv['RMS_ppm_difference'],
        accuracy_comparison=acc['comparison_to_optimizer_mesh'],ROI_p2p=acc['p2p'],
        ROI_quadrature_RMS_difference_ppm=acc['quadrature'][-1]['RMS_ppm']-acc['quadrature'][1]['RMS_ppm'],
        steel_statistics=acc['baseline_steel_statistics'],timing_s=timing,geometry=cfg['geometry_mm'],ROI=cfg['ROI'],
        stage2_executed=False,repository_imported=False,commit_or_push_performed=False,external_transfer_performed=False,
        generated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    save('results/summary.json',summary)
    # Dependencies are the actual numerical environment, not the separate report renderer.
    import scipy,ngsolve
    env=dict(python=sys.version,platform=platform.platform(),ngsolve=ngsolve.__version__,numpy=np.__version__,
        scipy=scipy.__version__,matplotlib=matplotlib.__version__,threads=1,priority='BELOW_NORMAL',
        executable=sys.executable,resource_measurement='results/accuracy_resource_policy.json')
    save('config/environment.json',env)
    table='\n'.join(f"| {q['case']} | {q['center_B_mT']:.6f} | {q['mean_B_mT']:.6f} | {q['RMS_ppm']:.6f} |" for q in rows)
    magnet_table='\n'.join(f"| {q['index']} | {q['x_mm']:.9f} | {q['magnetization_angle_deg']:.9f} | {q['strength_N40']:.9f} | {q['Br_T']:.6f} |" for q in magnets)
    sensitivities='\n'.join(f"- {k}: RMS差 {v['RMS_difference_ppm']:+.6f} ppm、平均場差 {v['mean_B_difference_T']*1000:+.6f} mT、ROI ppm分布の差のRMS {v['RMS_ppm_residual_difference']:.6f} ppm。" for k,v in acc['comparison_to_optimizer_mesh'].items())
    text=f'''# A60 第一段階・4磁石を2.5 mm上方移動

新しい独立run。元の第一・第二段階成果は変更していません。第2段階の本体回転や5 mm角磁石を使用していません。

## 比較と停止状態

| 条件 | 中心 |B| mT | 平均 |B| mT | 平均基準 RMS ppm |
|---|---:|---:|---:|
{table}

最大30反復のうち実際は **{opt['actual_iterations']}反復**。目的関数/勾配呼出し **{opt['scipy_objective_calls']}/{opt['scipy_gradient_calls']}**。
停止理由: `{opt['message']}`。最適化success={opt['success']}。上限停止は収束達成とは扱いません。
最良評価点を保持し、ゼロ解からのcold再評価を実施。cold/warm RMS差 {cv['RMS_ppm_difference']:.6g} ppm。
新高さ初期比のRMS改善率 {summary['relative_improvement_vs_moved_initial_percent']:.3f}%、旧高さ最良比 {summary['relative_improvement_vs_old_best_percent']:.3f}%（負は悪化）。
最終の標本p2p: {acc['p2p']['p2p_mean_ppm']:.3f} ppm。稠密内部・境界標本の値で、連続領域の厳密最大最小ではありません。

## 条件・角度・強度

左右主磁石とヨークはA60の従来条件。4個は全て3×3 mm、中心z=7.5 mm、正方形本体の角度は全0固定。
x=(-49/3,-43/6,43/6,49/3) mm。中央磁石なし。ROIは上へ動かさず、中心(0,18) mmの全幅10×全厚2 mm楕円。
0度は+x、正角は+xから+zへ反時計回り。角度4個と強度4個を独立に最適化、左右対称制約なし。
強度は基準N40のBr/Hc倍率0..3。主磁石倍率1、全磁石mur=1.05。s=0でも材料領域を空気へ変えません。
平均磁場下限なし。目的は面積重み付きmean(|B|)正規化のRMS。一次傾斜の差引きなし。

| 左から | x mm | 磁化角 deg | N40強度倍率 | 等価Br T |
|---|---:|---:|---:|---:|
{magnet_table}

上限到達indices(0始まり): {opt['active_upper_indices']}。下限: {opt['active_lower_indices']}。
強度可変は仮想モデルで、表のBrを実物N40磁石で製造可能とする主張ではありません。

## 数値確認

境界±960 mm、H1次数3、基準h係数0.65、自由度{geo['ndof']}。新形状を再メッシュし、旧位置探索キャッシュは破棄。
非線形相対残差基準2e-14、最終cold残差 {final['state_solve']['final_relative_residual']:.3g}。
固定形状の整合接線行列を1回分解して8右辺を解く陰的感度を使用。元engine8.pyとSHA256一致。
新配置の混合方向中央差分との相対差 {grad['mixed_checks'][0]['relative_error']:.3g}（刻み1e-4）。
4万点の楕円積分。10万2400点積分との差 {summary['ROI_quadrature_RMS_difference_ppm']:+.6f} ppm。
合成一次傾斜のRMS=5000 ppmを保持するテストに合格（傾斜を除去していないことを確認）。
{sensitivities}

鋼の基準メッシュ標本最大 {acc['baseline_steel_statistics']['max_sampled_B_T']:.6f} T、B-H表終端1.91 T超え {acc['baseline_steel_statistics']['samples_above_table_endpoint']}/{acc['baseline_steel_statistics']['samples']}標本。
鋼の直線三角形1要素あたり7内部標本。標本比は面積比ではなく、角部の点最大値も連続領域最大を保証しません。
材料則は従来ma2015 PCHIPとvacuum_c1延長を維持。未同定の暫定鋼材料、平面2D無限奥行き近似で、実物奥行き60 mmの端効果は含みません。
この精度検証は固定最良点の感度確認であり、全メッシュで再最適化したものではありません。

## 実測時間とログ

- 初期mesh/seed {timing['initial_mesh_and_zero_seed_s']:.2f}秒、初期非線形求解 {timing['initial_state_s']:.2f}秒、8成分感度 {timing['initial_gradient_s']:.2f}秒。
- 新配置の勾配チェック {timing['new_geometry_mixed_gradient_check_s']:.2f}秒、最適化 {timing['optimizer_wall_s']:.2f}秒、最終cold評価 {timing['final_cold_evaluation_s']:.2f}秒。
- メッシュ/境界/ROI検証 {timing['accuracy_validation_s']:.2f}秒、作図 {timing['core_figures_s']+timing['absolute_field_figures_s']:.2f}秒。
- NGSolve/BLAS/OMP 1スレッド、BELOW_NORMAL。接続待ち・実装準備時間は求解時間に含めません。
- `results/status.json`, `evaluations.jsonl/csv`, `iterations.jsonl/csv`, `optimizer_calls.jsonl`, `checkpoints/best.json/sol` が途中記録。
- `results/timing_summary.json`, `accuracy_validation.json`, `gradient_validation.json`, `source_integrity.json` に根拠。

## 図・再現手順・保存制限

`A60_z7p5_ROI10_report.pdf`、`A60_z7p5_ROI10_Bnorm.pdf`、`figures/`を参照。
全体図の空気|B|は0..500 mT表示で、超過は上端色。材料内部は模式色。
ROI絶対値図は別カラースケール。ppm図は**各状態のROI中心|B|で正規化**、数値RMSは**面積平均|B|で正規化**。同じ量と混同しないでください。

再計算は明示指示があるときだけ、別の新規runへcode/configをコピーして実行します。
`config/optimization.json`のsource_run・mesh_file・initial_solution・objective_reference_ROIをその新runへ変更し、created_utcを更新。
同じ結果フォルダへの上書き再実行は禁止。`pipeline.py`には既存mesh/履歴/lockによる重複起動防止があります。
数値環境は`config/environment.json`参照。NGSolveの既存venvで `python -B -u -X utf8 code/pipeline.py` を実行すると
初期評価→方向勾配検証→最大30反復→cold確認。続いて `code/pipeline.py validate_final8.py`。
保存解の図だけなら `code/make_figures8.py` と `code/plot_Bnorm_ROI10.py`、まとめは `code/assemble_report.py`。
PDF結合・プレビュー生成は既存のレポート用Python（PyMuPDF/Pillow）で `code/package_review.py prepare`。
図を実表示して `results/visual_review.json` に確認結果を記録した後、`code/package_review.py finalize` でハッシュ/ZIPを検証します。
数値用とレポート用のPython環境は別で、両方のバージョンをconfig内に記録しています。新規インストールは行っていません。
全計算の承認と元の物理条件を新ケースごとに確認してください。制御停止は `control/stop_request.json` にstop_requested=trueとreasonを記入（評価境界で停止）。

このrunの原本: `{R}`
前ケース: `{settings['previous_run']}`
今回repo取り込み、commit/push、Libraryアップロード、外部転送は行っていません。
元コードの未使用report/packagingエントリポイントは今回実行していません。上記の実行済み手順を使用してください。
Gitのみではmesh/solution等の完全バックアップになりません。軽量ZIPには生のmesh/solution/配列キャッシュを含めず、原本とハッシュ索引を保持します。
'''
    # Escape vertical bars inside table headings so Markdown has exactly four columns.
    text=text.replace('| 中心 |B| mT | 平均 |B| mT |','| 中心磁場 mT | 平均磁場 mT |')
    (R/'README.md').write_text(text,encoding='utf-8')
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11})
    fig=plt.figure(figsize=(8.27,11.69));ax=fig.add_axes([.08,.07,.84,.85]);ax.axis('off')
    ax.text(0,1,'A60 stage 1 | all four magnets raised 2.5 mm',fontsize=17,weight='bold',va='top')
    lines=['Fixed 3 mm squares at z=7.5 mm; magnetization angles + strengths only.',
        'Fixed 10 x 2 mm elliptical ROI at (0,18) mm. No slope subtraction.', '',
        '                                    Center mT       Mean mT          RMS ppm']
    for q in rows:lines.append(f"{q['case']:<24} {q['center_B_mT']:10.5f} {q['mean_B_mT']:13.5f} {q['RMS_ppm']:16.3f}")
    lines+=['',f"Accepted iterations: {opt['actual_iterations']}/30; objective/gradient calls: {opt['scipy_objective_calls']}/{opt['scipy_gradient_calls']}",
        f"Stop: {opt['message']}",f"Convergence flag: {opt['success']}; retained best is cold-verified.",
        f"Cold nonlinear residual: {final['state_solve']['final_relative_residual']:.3e}",
        f"Cold/warm RMS difference: {cv['RMS_ppm_difference']:.3e} ppm",'',
        'i       x mm        z mm       angle deg       N40 factor       Br T']
    for q in magnets:lines.append(f"{q['index']} {q['x_mm']:12.6f}     7.5 {q['magnetization_angle_deg']:16.6f} {q['strength_N40']:14.8f} {q['Br_T']:10.5f}")
    lines+=['','Verification differences at the retained parameters:']
    for k,v in acc['comparison_to_optimizer_mesh'].items():lines.append(f"{k}: RMS {v['RMS_difference_ppm']:+.5f} ppm; mean {v['mean_B_difference_T']*1000:+.6f} mT")
    lines += [f"ROI quadrature change: {summary['ROI_quadrature_RMS_difference_ppm']:+.5f} ppm",
        f"Mixed derivative relative error: {grad['mixed_checks'][0]['relative_error']:.3e}",
        f"Sampled ROI p2p: {acc['p2p']['p2p_mean_ppm']:.2f} ppm",'',
        f"Optimizer time: {opt['optimizer_s']:.1f} s; accuracy checks: {acc['elapsed_s']:.1f} s.",
        '1 NGSolve/BLAS thread; BELOW_NORMAL; unchanged nonlinear B-H model.','',
        'Planar infinite-depth model. Finite 60 mm depth/end effects are omitted.',
        'Strength multipliers are virtual; physical N40 manufacturability is not asserted.',
        'B-H extrapolation and sampled steel statistics are recorded in the README.',
        'Maps: center-normalized ppm. Numerical RMS: area-mean-normalized.',
        'No stage2 shape rotation, no further optimization, no remote push.']
    ax.text(0,.93,'\n'.join(lines),fontsize=9,fontfamily='DejaVu Sans Mono',va='top',linespacing=1.45)
    fig.savefig(R/'summary_page.pdf');plt.close(fig)
    # PDF assembly/review runs in the existing report Python, which has PyMuPDF.
    print(json.dumps(dict(summary=str(R/'results/summary.json'),report_assembly_pending=True,RMS_ppm=final['RMS_ppm'])))
if __name__=='__main__':main()
