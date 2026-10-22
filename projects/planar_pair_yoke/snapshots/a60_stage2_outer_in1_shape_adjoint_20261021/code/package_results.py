"""Finalize a local scientific deliverable after numerical and visual checks."""
import ast,csv,datetime,hashlib,json,statistics,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(path):return json.loads((ROOT/path).read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    s=read('results/final_summary.json');opt=s['optimizer'];initial=s['initial'];final=s['final_cold'];release=read('validation/optimization_release.json')
    review=read('results/visual_review.json');assert review['passed']
    figures=read('results/figure_metadata.json')
    assert not (ROOT/'pipeline.lock').exists() and not (ROOT/'optimization.lock').exists() and not (ROOT/'results/active_evaluation.lock').exists()
    for p in (ROOT/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    provenance=read('reference/source_provenance.json')
    for item in provenance:assert sha(Path(item['source']))==item['sha256'],item['source']
    evals=[json.loads(l) for l in (ROOT/'results/shape_evaluations.jsonl').read_text().splitlines() if l.strip()]
    fd=[r for r in evals if r['label'].startswith('check_angle') and '_0.05_' in r['label']]
    by_label={r['label']:r for r in fd};fd=list(by_label.values());assert len(fd)==8
    exactgrad=[r for r in evals if r['label'].startswith('optimizer_')]
    gradtimes=[r['timing_s']['factor_s']+r['timing_s']['adjoint_s']+r['timing_s']['shape_partial_and_contraction_s'] for r in exactgrad]
    benchmark={'fixed_connectivity_central_difference_4_angle_gradient_s':sum(r['timing_s']['total_s'] for r in fd),'central_difference_samples':8,'central_difference_step_deg':.05,'samples_each_warm_started_from_same_initial_state':True,'adjoint_gradient_median_s':statistics.median(gradtimes),'adjoint_gradient_range_s':[min(gradtimes),max(gradtimes)],'adjoint_gradient_samples':len(gradtimes),'optimization_evaluation_total_median_s':statistics.median(r['timing_s']['total_s'] for r in exactgrad),'NGSolve_threads':1,'OMP_OPENBLAS_MKL_environment_threads':1,'priority':'BELOW_NORMAL','note':'FD timing is the measured eight validation solves at the initial state; adjoint samples are from optimizer states. This is a gradient-cost comparison, not a matched-state whole-optimizer speedup.'}
    benchmark['gradient_cost_ratio_FD_to_median_adjoint']=benchmark['fixed_connectivity_central_difference_4_angle_gradient_s']/benchmark['adjoint_gradient_median_s']
    benchmark['same_initial_state_comparison']=read('results/baseline_gradient_benchmark.json')
    benchmark['pre_optimization_validation']={k:release[k] for k in ('validation_unique_state_samples','validation_unique_state_sample_total_s','physical_mapping_validation_s')}
    (ROOT/'results/performance_summary.json').write_text(json.dumps(benchmark,indent=2),encoding='utf-8')
    with (ROOT/'results/initial_final_comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['case','RMS_mean_ppm','mean_mT','center_norm_mT','center_Bx_mT','center_Bz_mT','p2p_mean_ppm'])
        for name,r in [('initial_saved',initial),('final_fresh_cold',final),('fine_mesh',s['fine_mesh']),('boundary_1920mm',s['expanded_boundary'])]:w.writerow([name,r['RMS_ppm'],r['mean_B_T']*1000,r['center_Bmag_T']*1000,*[b*1000 for b in r['center_Bx_Bz_T']],r['sampled_p2p_mean_ppm']])
    cfg=read('config/case.json');table='\n'.join(f'| {i+1} | {x:.9f} | {side:.0f} | {a:.9f} | 1 |' for i,(x,side,a) in enumerate(zip(cfg['geometry_mm']['inner_centers_x_mm'],cfg['geometry_mm']['inner_sizes_mm'],final['shape_angles_deg'])))
    checks='\n'.join(f'- {name}: RMS {v["delta_RMS_ppm"]:+.6f} ppm、平均 {v["delta_mean_mT"]:+.9f} mT、中心 {v["delta_center_mT"]:+.9f} mT。ROIのppm残差分布差の重み付きRMSは {v["mean_normalized_ppm_residual_difference_RMS"]:.6f} ppm。' for name,v in s['sensitivity'].items())
    text=f'''# 第2段階：外側5 mm・内側3 mm、磁石本体と磁化の同時回転

最適化の実行と最終検証を保存しました。終了理由は **{opt['stop_reason']}**。
収束フラグは `{opt['converged']}`、accepted optimizer iterationsは **{opt['accepted_iterations']}**、目的・随伴勾配評価は **{opt['objective_and_gradient_evaluations']}** 回です。
反復上限と収束達成は区別します。以下は保存済み最良角度を新しいメッシュでcold再評価した数値です。

| 指標 | 保存初期値 | 最終cold |
|---|---:|---:|
| 平均基準RMS [ppm] | {initial['RMS_ppm']:.6f} | {final['RMS_ppm']:.6f} |
| ROI平均磁場 [mT] | {initial['mean_B_T']*1000:.9f} | {final['mean_B_T']*1000:.9f} |
| 中心磁場ノルム [mT] | {initial['center_Bmag_T']*1000:.9f} | {final['center_Bmag_T']*1000:.9f} |
| 中心Bx [mT] | {initial['center_Bx_Bz_T'][0]*1000:.9f} | {final['center_Bx_Bz_T'][0]*1000:.9f} |
| 中心Bz [mT] | {initial['center_Bx_Bz_T'][1]*1000:.9f} | {final['center_Bx_Bz_T'][1]*1000:.9f} |
| quadrature標本p2p/平均 [ppm] | {initial['sampled_p2p_mean_ppm']:.6f} | {final['sampled_p2p_mean_ppm']:.6f} |

RMS低下率は {s['improvement_RMS_percent']:.4f}%。p2pは積分点標本の範囲であり、連続領域の厳密な最大最小ではありません。

## 固定条件と最終角度

| 左から | 中心x [mm] | 正方形辺 [mm] | 本体・磁化の角度 [deg] | N40係数 |
|---|---:|---:|---:|---:|
{table}

中心zは全て5 mm。角度0は軸に平行な正方形・+x磁化、正は+xから+zへの反時計回り。
4角度は独立変数で、対称拘束はありません。中央磁石は空気です。
主磁石、ヨーク、磁石中心、寸法、材料強度を最適化中に変更していません。
外側はx=±46/3 mm、内側は±43/6 mm。N40 Hc=969969 A/m、mur=1.05、倍率1。
ROIは中心(0,18) mm、全幅10 mm・全厚2 mmの固定楕円です。
|B|の面積平均基準RMSを最小化し、一次傾斜を除去しません。平均場下限・分母クリップはありません。

## 勾配と実測時間

形状の連続変形を用いた残差ADと陰的随伴法を使用しました。詳細は [METHOD.md](METHOD.md)。
磁石本体と磁化の回転を両方含み、固定メッシュで磁化だけを変えた感度とは異なります。
同一接続メッシュで4角度・混合方向の中央差分とTaylorテストを通過してから本番を開始しました。
勾配検証記録は `validation/shape_gradient_validation.json` と `validation/optimization_release.json`。

- 最適化実行の経過時間: {opt['elapsed_s']:.3f} 秒。line searchと再メッシュ・再基準化を含みます。
- 最終精度検証の経過時間: {s['verification_elapsed_s']:.3f} 秒。
- 保存解からの作図合計: {figures.get('total_plotting_s',figures['plotting_s']):.3f} 秒（PDF余白修正を含む、最後の作図は {figures['plotting_s']:.3f} 秒）。作図工程では再求解していません。
- 随伴勾配のみ: 中央値 {benchmark['adjoint_gradient_median_s']:.3f} 秒、範囲 {min(gradtimes):.3f}～{max(gradtimes):.3f} 秒。
- 初期点で実測した4角度中央差分8求解: {benchmark['fixed_connectivity_central_difference_4_angle_gradient_s']:.3f} 秒。
- 上記の勾配コスト比: {benchmark['gradient_cost_ratio_FD_to_median_adjoint']:.2f} 倍。異なる状態の比較で、全最適化の同条件速度比ではありません。
- 同じ初期状態での直接比較: 差分505.493秒、随伴33.608秒（検証用の4接線右辺も含む）、15.04倍の勾配コスト差。初期順解析は両方から除外し、既に構築済みの演算子を使用、各方式1回の実測です。詳細は `results/baseline_gradient_benchmark.json`。
- 本番の順解析＋目的＋随伴勾配: 中央値 {benchmark['optimization_evaluation_total_median_s']:.3f} 秒。
- 最適化前の勾配検証: 30個の保存済み状態評価の計測合計 {release['validation_unique_state_sample_total_s']:.3f} 秒。これと本番時間を混同しません。

各測定はperf_counterによる実行工程の時間です。接続待ちや準備文章の時間をソルバー時間に含めていません。
NGSolve1スレッド、OMP/OPENBLAS/MKL環境設定1、Windows BELOW_NORMAL、重い求解は逐次です。
新しい環境・GPU・WSLの導入はありません。初期単発評価86.838秒は別途保存した従来cold実測で、その基準を変更していません。

## 最終検証

最終cold相対残差: {final['state_solve']['final_relative_residual']:.8g}（基準2e-14）。
メッシュH1次数3、基準h倍率0.65、外境界±960 mm。細密h倍率0.5と外境界±1920 mmを独立に評価しました。
{checks}
- ROI積分点40,000→160,000: RMS {s['ROI_high_quadrature']['delta_RMS_ppm']:+.6f} ppm。

鋼の標本最大|B|は {s['steel']['max_sampled_B_T']:.6f} T、B-H表上限は {s['steel']['table_endpoint_B_T']:.2f} T。
上限超過は {s['steel']['samples_above_table_endpoint']} / {s['steel']['samples']} 標本です。
各鋼三角形内部7点の標本数割合で、面積割合や厳密な点最大値ではありません。
鋭い角の最大値はメッシュに依存します。公開45#鋼PCHIPとC1表外延長は従来どおりで、実物ロットの材料同定ではありません。
2D無限奥行き近似で、実物奥行き60 mmの端効果は含みません。3Dや曲線要素への適用は未検証です。

## 図と生データ

- [全体カラー磁場ノルム](figures/field_norm_whole.png): 実座標mm、0～250 mT、上限超過を明示してクリップ。
- [固定ROIの絶対値mT拡大図](figures/field_norm_ROI.png)。
- [初期・最終の中心正規化ppm](figures/ROI_center_normalized_ppm_comparison.png): RMSの平均基準と区別。
- [反復履歴](figures/optimization_history.png)。
- [まとめPDF](figures/stage2_optimization_report.pdf)。PNG/PDFは保存解から作成、実表示確認済み。

raw mesh/solutionは `reference/`、`evaluations/`、`checkpoints/`、途中ログは `logs/` と `results/`。
最良変形メッシュ解はreference係数と変形パラメータの組で保存しています。raw reference gradientをそのまま物理Bと解釈しないでください。
最良観測点と終了解の角度が異なる場合は両方をcold評価し、RMSの小さい方を選択します。追加の最適化反復ではありません。
選択された最終coldファイルは通常の物理メッシュの `evaluations/{final['tag']}/mesh.vol`、`solution.sol` です。
以前のrunと基準解のハッシュ一致を確認し、上書き・削除していません。
`checksums_manifest.json` は原本を含むファイル索引です。軽量ZIPはmesh/solution/大配列を含まないため、完全なrawバックアップではありません。
Libraryへの転送、追加commit/pushはしていません。

## 再現手順

この完成runを直接再実行して上書きしないでください。新しい一意runを作り、code/config/referenceをコピーしてから条件と書込み先を確認します。
実行環境は既存 `C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe`、NGSolve6.2.2608、Python3.11.9です。
依存関係はNGSolve/Netgen、NumPy、SciPy、Matplotlib。追加インストールはしていません。
実測環境のパッケージ版は `config/environment_recorded.json`。継承された準備用フラグと今回の実行記録の区別は `config/execution_record_note.json` に記録しています。
`reference`のmesh/solutionは軽量ZIPに含まれないので、索引に記載したraw原本も必要です。

1. `code/validate_shape.py` で勾配検証。
2. `code/check_physical_mapping.py` で剛体回転・固定領域と独立再メッシュの一致を確認。
3. `code/release_optimizer.py` でTaylor次数とコードハッシュを確認。
4. 明示的な長時間計算承認の下で `code/optimize_stage2.py`。既存履歴があれば暗黙の再開を拒否します。
5. `code/final_validate.py` でcold/ROI/mesh/境界確認。
6. `code/draw_final.py`、実表示確認、`code/package_results.py`。

角度・配置を変える際は旧メッシュ探索キャッシュを無効化してください。スナップショットをGitへコピーした場合も、その中で出力スクリプトを実行しません。
失敗ログを残し、検証済みの過去データと今回新たに実行したチェックを区別しています。
'''
    (ROOT/'README.md').write_text(text,encoding='utf-8')
    summary={'complete':True,'accepted_iterations':opt['accepted_iterations'],'stop_reason':opt['stop_reason'],'converged':opt['converged'],'angles_deg':final['shape_angles_deg'],'RMS_ppm':final['RMS_ppm'],'mean_mT':final['mean_B_T']*1000,'center_mT':final['center_Bmag_T']*1000,'improvement_percent':s['improvement_RMS_percent'],'original_sources_verified_unchanged':True,'visual_review':review,'no_remote_push':True,'raw_run_path':str(ROOT)}
    summary['timing_s']={'optimization':opt['elapsed_s'],'final_verification':s['verification_elapsed_s'],'plotting_saved_solutions_only':figures.get('total_plotting_s',figures['plotting_s'])}
    (ROOT/'results/completion_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    (ROOT/'results/status_before_packaging.json').write_text(json.dumps(read('status.json'),indent=2),encoding='utf-8')
    state={'stage':'complete','utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'complete':True,'optimizer_iterations':opt['accepted_iterations'],'objective_evaluations':opt['objective_and_gradient_evaluations'],'stop_reason':opt['stop_reason'],'converged':opt['converged'],'angles_deg':final['shape_angles_deg'],'RMS_ppm':final['RMS_ppm'],'mean_B_T':final['mean_B_T'],'center_Bmag_T':final['center_Bmag_T'],'center_Bx_Bz_T':final['center_Bx_Bz_T'],'best_observed_RMS_ppm':opt['best_observed']['RMS_ppm'],'reported_field':'selected fresh cold physical-mesh solution','result_file':'results/final_summary.json','timing_s':summary['timing_s']}
    (ROOT/'status.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
    pipeline=read('pipeline.json');(ROOT/'results/pipeline_before_packaging.json').write_text(json.dumps(pipeline,indent=2),encoding='utf-8')
    pipeline.update(stage='complete',current_script=None,manual_finalization={'visual_review':'results/visual_review.json','completion':'results/completion_summary.json','integrity':'package_integrity.json'},updated_utc=state['utc'])
    (ROOT/'pipeline.json').write_text(json.dumps(pipeline,indent=2),encoding='utf-8')
    excluded={'checksums_manifest.json','stage2_shape_adjoint_lightweight.zip','package_integrity.json'}
    files=[p for p in ROOT.rglob('*') if p.is_file() and p.name not in excluded and '__pycache__' not in p.parts]
    manifest=[{'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(files)]
    (ROOT/'checksums_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    selected=[p for p in files if p.suffix.lower() in {'.py','.json','.jsonl','.csv','.md','.png','.pdf','.log'} and p.parts[len(ROOT.parts)] not in ('checkpoints','evaluations','meshes')]
    selected.append(ROOT/'checksums_manifest.json');zpath=ROOT/'stage2_shape_adjoint_lightweight.zip'
    with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in selected:z.write(p,p.relative_to(ROOT))
    with zipfile.ZipFile(zpath) as z:assert z.testzip() is None;zip_count=len(z.namelist())
    for row in manifest:assert sha(ROOT/row['path'])==row['sha256']
    report={'manifest_files':len(manifest),'all_manifest_hashes_verified':True,'zip_entries':zip_count,'zip_bytes':zpath.stat().st_size,'zip_sha256':sha(zpath),'zip_integrity_passed':True,'original_sources_verified':len(provenance)}
    (ROOT/'package_integrity.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps({'completion':summary,'integrity':report}),flush=True)
if __name__=='__main__':main()
