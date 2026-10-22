"""Package this z=7 mm run after numerical completion and actual visual review.
No solving, repository import, upload, commit, or push is performed.
"""
import ast,csv,datetime,hashlib,json,statistics,zipfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def read(p):return json.loads((R/p).read_text(encoding='utf-8-sig'))
def write(p,data):(R/p).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def rows(path):
    p=R/path
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []

def main():
    s=read('results/final_summary.json');opt=s['optimizer'];a=s['initial'];b=s['final_cold']
    cfg=read('config/case.json');old=read('reference/previous_stage2_cold.json')
    review=read('results/visual_review.json');assert review['passed']
    fig=read('results/figure_metadata.json');release=read('validation/optimization_release.json')
    assert release['released'] and s['final_validation_complete']
    assert cfg['geometry_mm']['inner_center_z']==7 and cfg['geometry_mm']['inner_sizes_mm']==[5,3,3,5]
    assert cfg['strengths']['inner_fixed']==[1]*4 and cfg['ROI']['center_mm']==[0,18]
    assert opt['accepted_iterations']<=30
    for p in ('pipeline.lock','optimization.lock','results/active_evaluation.lock'):assert not (R/p).exists(),p
    for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    sources=read('reference/source_copy_manifest.json')['original_files']
    for q in sources:assert sha(Path(q['source']))==q['sha256'],q['source']
    checks=read('validation/shape_gradient_validation.json')
    records={q['label']:q for q in rows('results/shape_evaluations.jsonl')}
    samples=[v for k,v in records.items() if k.startswith('check_mixed_')]
    grads=[v for k,v in records.items() if k.startswith('optimizer_')]
    gt=[v['timing_s']['factor_s']+v['timing_s']['adjoint_s']+v['timing_s']['shape_partial_and_contraction_s'] for v in grads]
    perf=dict(initial=a['timing_s'],optimization_s=opt['elapsed_s'],final_validation_s=s['verification_elapsed_s'],
        plotting_saved_solutions_s=fig.get('total_plotting_s',fig['plotting_s']),
        new_mixed_FD_completed_samples=len(samples),new_mixed_FD_sample_total_s=sum(q['timing_s']['total_s'] for q in samples),
        successful_gradient_validation_invocation_s=checks['elapsed_s'],
        reused_baseline_gradient_timing_s=read('validation/baseline_gradient.json')['timing'],
        adjoint_gradient_median_s=statistics.median(gt) if gt else None,
        adjoint_gradient_range_s=[min(gt),max(gt)] if gt else None,adjoint_gradient_samples=len(gt),
        full_optimizer_evaluation_median_s=statistics.median(q['timing_s']['total_s'] for q in grads) if grads else None,
        NGsolve_threads=1,OMP_OPENBLAS_MKL_environment_threads=1,BLAS_actual_threads_measured=False,
        priority='BELOW_NORMAL',connection_and_manual_preparation_time_excluded=True,
        note='Completed timings only; interrupted partial evaluation time is not fully recorded. No new four-component state-FD benchmark or matched-state speedup is claimed.')
    write('results/performance_summary.json',perf)
    with (R/'results/height_and_optimization_comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['case','height_mm','RMS_mean_ppm','mean_mT','center_norm_mT','center_Bx_mT','center_Bz_mT','quadrature_p2p_mean_ppm'])
        for name,z,q in [('previous_stage2_final',5,old),('raised_only',7,a),('raised_optimized_cold',7,b),('fine_mesh',7,s['fine_mesh']),('boundary_1920',7,s['expanded_boundary'])]:
            w.writerow([name,z,q['RMS_ppm'],q['mean_B_T']*1000,q['center_Bmag_T']*1000,*[c*1000 for c in q['center_Bx_Bz_T']],q['sampled_p2p_mean_ppm']])
    with (R/'results/final_magnets.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['magnet_left_to_right','x_mm','z_mm','square_side_mm','body_angle_deg','magnetization_angle_deg','N40_factor'])
        for i,(x,d,t) in enumerate(zip(cfg['geometry_mm']['inner_centers_x_mm'],cfg['geometry_mm']['inner_sizes_mm'],b['shape_angles_deg']),1):w.writerow([i,x,7,d,t,t,1])
    table='\n'.join(f"| {i} | {x:.9f} | 7 | {d} | {t:.9f} | 1 |" for i,(x,d,t) in enumerate(zip(cfg['geometry_mm']['inner_centers_x_mm'],cfg['geometry_mm']['inner_sizes_mm'],b['shape_angles_deg']),1))
    comp='\n'.join(f"| {name} | {q['RMS_ppm']:.6f} | {q['mean_B_T']*1000:.9f} | {q['center_Bmag_T']*1000:.9f} |" for name,q in [('旧 z=5 mm・第2段階最終',old),('z=7 mm・移動のみ',a),('z=7 mm・再最適化 cold',b)])
    sens='\n'.join(f"- {name}: RMS差 {q['delta_RMS_ppm']:+.6f} ppm、平均場差 {q['delta_mean_mT']:+.9f} mT、中心場差 {q['delta_center_mT']:+.9f} mT。ROIの平均正規化ppm残差分布の差は重み付きRMS {q['mean_normalized_ppm_residual_difference_RMS']:.6f} ppm。" for name,q in s['sensitivity'].items())
    text=f"""# 第2段階：4磁石を高さ z=7 mm に移動して再最適化

最大30 accepted iterations の実行を終了しました。停止理由：**{opt['stop_reason']}**。
実反復 **{opt['accepted_iterations']}**、目的・勾配評価 **{opt['objective_and_gradient_evaluations']}**、converged={opt['converged']}。
反復上限で終了した場合は収束達成を意味しません。以下は最良候補を新規メッシュ・cold startで確認した値です。

| 条件 | 平均基準RMS [ppm] | 平均磁束密度 [mT] | 中心磁束密度 [mT] |
|---|---:|---:|---:|
{comp}

高さ変更後の初期状態からRMSが {s['improvement_RMS_percent']:.4f}% 低下しました。
最終中心 Bx={b['center_Bx_Bz_T'][0]*1000:.9f} mT、Bz={b['center_Bx_Bz_T'][1]*1000:.9f} mT。
最終quadrature標本p2p/平均は {b['sampled_p2p_mean_ppm']:.6f} ppm（連続領域の厳密な最大最小ではありません）。

## 固定条件と最終角度

| 左から | x [mm] | z [mm] | 正方形辺 [mm] | 本体＝磁化角 [deg] | N40係数 |
|---|---:|---:|---:|---:|---:|
{table}

角度0は軸平行の正方形・+x磁化、正角度は+xから+zへの反時計回りです。
4角度は独立で左右対称の拘束はありません。中心と寸法、強度係数1、主磁石とヨークは固定です。
中央磁石はありません。ROIは楕円全幅10 mm・全厚2 mm、中心(0,18) mmに固定。
磁石だけを+2 mm移動し、ROIは移動していません。第1段階z=7.5 mmの結果は使用していません。

目的は均一な面積重みで variance(|B|)/mean(|B|)^2、報告RMSはその平方根×1e6です。
一次傾斜を除去せず、平均場下限や分母クリップも追加していません。
全独立回転角での保守的な隙間下限1.131133 mm、ROIとの鉛直分離下限6.464466 mmを外接円で証明しています。
加工公差を含む評価ではありません。全入力は config/case.json、config/optimization.json を参照してください。

## 今回実行した検証

新しい高さで4成分の残差ADを固定状態の中央差分と照合し、随伴と4右辺接線も照合しました。
状態を再求解する混合方向中央差分・Taylor試験は0.2/0.1/0.05度の3段階、両符号6評価を新たに実行しました。
剛体回転写像・固定領域写像を確認し、混合方向+0.2度の1点は独立した新規メッシュでも照合しています。
旧配置での全成分状態差分は reference/previous_full_gradient_validation.json に保持し、今回の新規試験とは区別します。
純粋な一次傾斜がRMSに残るテストと、平均正規化の微分テストも通過してから本番を開始しました。
方法の詳細は [METHOD.md](METHOD.md)、数値は validation/ に保存しています。

最終cold非線形残差 {b['state_solve']['final_relative_residual']:.8g}（基準2e-14）。
基準はH1次数3、h係数0.65、外境界±960 mm。独立にh=0.5と外境界±1920 mmを確認しました。
{sens}
- ROI積分40,000→160,000点のRMS差 {s['ROI_high_quadrature']['delta_RMS_ppm']:+.6f} ppm。

鋼内の標本最大|B|は {s['steel']['max_sampled_B_T']:.6f} T、B-H表上限は {s['steel']['table_endpoint_B_T']:.2f} T、
表外標本は {s['steel']['samples_above_table_endpoint']}/{s['steel']['samples']} です。
各鋼三角形内7点の標本数比であり、面積割合や厳密な点最大値ではありません。
鋭角部の値はメッシュ依存です。従来の公開45#鋼PCHIPとC1表外延長を維持しており、実物ロットの測定値ではありません。
平面2D・無限奥行き近似なので、実物奥行き60 mmの端効果は含みません。3Dや曲線要素への拡張は今回未実施です。

## 実測時間と中断

初期cold評価：mesh {a['timing_s']['mesh']:.3f}秒、setup {a['timing_s']['setup_s']:.3f}秒、
nonlinear solve {a['timing_s']['nonlinear_solve_s']:.3f}秒、ROI {a['timing_s']['ROI']:.3f}秒、total {a['timing_s']['total']:.3f}秒。
最適化 {opt['elapsed_s']:.3f}秒、最終精度検証 {s['verification_elapsed_s']:.3f}秒、
保存解からの描画 {perf['plotting_saved_solutions_s']:.3f}秒です。
勾配単独の中央値は {perf['adjoint_gradient_median_s']}秒、目的＋順解析＋勾配の中央値は {perf['full_optimizer_evaluation_median_s']}秒。
検証・準備時間と本反復時間は分離しています。詳細は results/performance_summary.json。

02:17 UTC付近の接続断で旧実行セッションが復元不能となり、ログ無更新を確認して初期解と完了したAD結果を保持し02:24:44 UTCに再開しました。
02:20の隠し起動はログ・lockを作成せず、attached実行へ切り替えました。
別コマンドのGet-Processでは稼働中と分かっている今回のPIDも見えなかったため、そのPID不在だけでは終了の証明になりません。再開後の稼働は実行セッションと継続する数値ログで確認しています。CPU使用時間は独立取得できていません。
原ログと復旧記録を logs/、results/recovery_*.json に保持しています。
中断された途中評価の実行時間は完全には記録できておらず、完了済み計測と混ぜていません。
NGSolve1スレッド、OMP/OPENBLAS/MKL設定1、Windows BELOW_NORMAL、重い求解は逐次実行です。
BLAS実スレッド数の独立測定や新規インストールはしていません。

## 成果物と保存範囲

- [全体カラー磁束密度ノルム](figures/field_norm_whole.png)：実座標mm、mT、0–250 mT。上限クリップを表示。
- [ROIの絶対値mT図](figures/field_norm_ROI.png)。
- [最終ROI中心正規化ppm図](figures/ROI_center_normalized_ppm_final.png)：目的の平均基準RMSと区別。
- [初期・最終配置図](figures/initial_final_geometry.png)、[履歴](figures/optimization_history.png)。
- [7ページPDF](figures/stage2_optimization_report.pdf)。
- [旧高さ→移動のみ→最適化の比較CSV](results/height_and_optimization_comparison.csv)。
- raw解は evaluations/{b['tag']}/mesh.vol と solution.sol、初期解は reference/initial_*。
- 変形メッシュ途中解は checkpoints/ の基準メッシュ・基準角・変形角とセットで解釈します。
- [軽量ZIP](stage2_z7_lightweight.zip) はコード・設定・レポート・ログを含み、巨大mesh/solution/配列を除外します。

全PNG・PDFを実表示確認し、原本ソースのSHA256不変とZIPの各内容ハッシュ・CRCを確認しました。
checksums_manifest.json はrawを含むローカルファイル索引です。ZIPやGitだけでは完全な生データバックアップになりません。
今回は許可されたtask領域にのみ保存。凍結repoへの取り込み、commit、push、Library転送は実行していません。

## 再現・再利用

完成runを直接再実行して上書きしないでください。新しい一意なtask runを作り、入力・寸法・保存先をレビューします。
既存のNGSolve環境 C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe を使用しました。
Python3.11.9、NGSolve/Netgen6.2.2608、NumPy2.4.6、SciPy1.17.1、Matplotlib3.11.2。
独立PDF確認用PythonのPyMuPDF/Pillowは表示確認だけに使用しています。新規環境設定は不要でした。

新runは configとcodeをコピーして高さ・初期角・source_run・識別子を更新し、新しい初期native解を evaluate_stage2.py で作成します。
initialのmesh/solution/resultをreferenceへコピーしてSHA256を記録してから、
run_new_geometry_pipeline.py が validate_shape → check_new_physical_mapping → release_optimizer →
optimize_stage2 → final_validate → draw_final を逐次実行します。
release前の勾配検証省略や既存checkpointの別geometry流用は不可です。
元runから継承された package_results.py / continue_pipeline.py / check_physical_mapping.py は今回の入口ではありません。
今回の最終化は code/finalize_z7_results.py。原本copy manifestとコード差分を追跡してください。
"""
    (R/'README.md').write_text(text,encoding='utf-8')
    stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
    completion=dict(complete=True,utc=stamp,accepted_iterations=opt['accepted_iterations'],
        objective_and_gradient_evaluations=opt['objective_and_gradient_evaluations'],stop_reason=opt['stop_reason'],converged=opt['converged'],
        angles_deg=b['shape_angles_deg'],RMS_ppm=b['RMS_ppm'],mean_mT=b['mean_B_T']*1000,center_mT=b['center_Bmag_T']*1000,
        initial_RMS_ppm=a['RMS_ppm'],previous_z5_RMS_ppm=old['RMS_ppm'],improvement_percent=s['improvement_RMS_percent'],
        original_sources_verified_unchanged=len(sources),visual_review_passed=True,no_repo_import_or_commit_or_push=True,
        no_external_transfer=True,raw_run_path=str(R),timing_s=perf)
    write('results/completion_summary.json',completion)
    write('results/status_before_packaging.json',read('status.json'))
    write('status.json',dict(stage='complete',utc=stamp,**{k:v for k,v in completion.items() if k!='utc'}))
    pipeline=read('pipeline.json');write('results/pipeline_before_packaging.json',pipeline)
    pipeline.update(stage='complete',active=False,current_script=None,updated_utc=stamp,completion='results/completion_summary.json')
    write('pipeline.json',pipeline)
    exclude={'checksums_manifest.json','stage2_z7_lightweight.zip','package_integrity.json'}
    files=sorted(p for p in R.rglob('*') if p.is_file() and p.name not in exclude and '__pycache__' not in p.parts)
    manifest=[dict(path=p.relative_to(R).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in files]
    write('checksums_manifest.json',manifest)
    selected=[p for p in files if p.suffix.lower() in {'.py','.json','.jsonl','.csv','.md','.png','.pdf','.log'} and p.relative_to(R).parts[0] not in {'checkpoints','evaluations','meshes','review'}]
    selected.append(R/'checksums_manifest.json');zpath=R/'stage2_z7_lightweight.zip'
    with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in selected:z.write(p,p.relative_to(R).as_posix())
    with zipfile.ZipFile(zpath) as z:
        assert z.testzip() is None
        for p in selected:assert hashlib.sha256(z.read(p.relative_to(R).as_posix())).hexdigest()==sha(p)
        count=len(z.namelist())
    for q in manifest:assert sha(R/q['path'])==q['sha256'],q['path']
    integrity=dict(manifest_files=len(manifest),all_manifest_hashes_verified=True,zip_entries=count,zip_bytes=zpath.stat().st_size,
        zip_sha256=sha(zpath),zip_crc_passed=True,all_zip_entry_hashes_verified=True,original_sources_verified=len(sources),utc=stamp)
    write('package_integrity.json',integrity)
    print(json.dumps(dict(completion=completion,integrity=integrity)),flush=True)
if __name__=='__main__':main()

