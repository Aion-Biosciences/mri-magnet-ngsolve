"""Write the ROI10 report from saved results only; never solve or optimize."""
from pathlib import Path
import json,csv,math,hashlib,datetime
R=Path(__file__).resolve().parents[1]
def read(name):return json.loads((R/name).read_text(encoding='utf-8'))
def save(name,data):(R/name).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
def np_mT(values):return [1000*v for v in values]
def main():
    opt=read('results/optimizer_result.json');initial=read('results/initial.json')
    verification=read('results/cold_verification.json');final=verification['cold']
    old=read('reference/previous_cold_verification.json')['cold']
    original=initial
    accuracy=read('results/accuracy_validation.json');check=read('results/gradient_validation.json')
    config=read('config/case.json');settings=read('config/optimization.json')
    assert accuracy['complete'] and check['passed'] and opt['actual_iterations']<=30 and opt['cumulative_iterations']<=30
    assert config['ROI']['width_mm']==10. and settings['same_objective_continuation'] is False
    figure=read('results/figure_timing.json');color=read('results/plot_metadata.json');counts=read('results/run_counts.json')
    evaluations=[json.loads(line) for line in (R/'results/evaluations.jsonl').read_text().splitlines()]
    iterations=[json.loads(line) for line in (R/'results/iterations.jsonl').read_text().splitlines()]
    for name,rows in [('evaluations',evaluations),('iterations',iterations)]:
        with (R/f'results/{name}.csv').open(encoding='utf-8-sig',newline='') as f:assert len(list(csv.DictReader(f)))==len(rows)
    br=4*math.pi*1e-7*config['magnet']['mur']*config['magnet']['Hc_A_m']
    strengths=final['strengths'];angles=final['theta_deg'];centers=config['geometry_mm']['inner_centers_x_mm']
    with (R/'results/optimal_magnets.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['magnet','center_x_mm','center_z_mm','width_mm','height_mm','shape_angle_deg','magnetization_angle_deg','strength_factor','Br_T','Hc_A_m','mur','variable_strength'])
        w.writerow(['main_left',-25,5,10,10,0,90,1,br,config['magnet']['Hc_A_m'],1.05,False])
        for i,(x,a,s) in enumerate(zip(centers,angles,strengths)):
            w.writerow([f'inner_{i+1}',x,5,3,3,0,a,s,br*s,config['magnet']['Hc_A_m']*s,1.05,True])
        w.writerow(['main_right',25,5,10,10,0,-90,1,br,config['magnet']['Hc_A_m'],1.05,False])
    cases=[('old_positions_best',10.,old),('moved_only_initial',10.,initial),('new_positions_optimized',10.,final)]+[(name,10.,q) for name,q in accuracy['cases'].items()]
    with (R/'results/comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['case','ROI_width_mm','ROI_thickness_mm','mean_B_mT','RMS_ppm','center_Bx_mT','center_Bz_mT','center_Bmag_mT'])
        for name,width,q in cases:w.writerow([name,width,2.,q['mean_B_T']*1000,q['RMS_ppm'],*np_mT(q['center_Bx_Bz_T']),q['center_Bmag_T']*1000])
    source=[]
    for item in read('reference/provenance.json'):
        now=hashlib.sha256(Path(item['path']).read_bytes()).hexdigest();assert now==item['sha256'],item['path']
        source.append(dict(**item,current_sha256=now,unchanged=True))
    prior_path=Path(settings['previous_run']);manifest=json.loads((prior_path/'checksums_manifest.json').read_text())
    for name,q in manifest.items():assert hashlib.sha256((prior_path/name).read_bytes()).hexdigest()==q['sha256'],name
    save('results/source_integrity.json',dict(all_unchanged=True,previous_indexed_files=len(manifest),files=source,verified_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    phases={}
    for phase in sorted(set(q['phase'] for q in evaluations)):
        rows=[q for q in evaluations if q['phase']==phase]
        phases[phase]=dict(new_objective_evaluations=len(rows),sensitivity_evaluations=sum(q['sensitivity'] is not None for q in rows),
            evaluation_s=sum(q['total_s'] for q in rows),state_solve_s=sum(q['state_solve']['wall_s'] for q in rows),
            sensitivity_s=sum((q['sensitivity'] or {}).get('wall_s',0) for q in rows))
    events=[json.loads(q) for q in (R/'logs/events.jsonl').read_text().splitlines()]
    ready=next(q for q in events if q['event']=='engine_ready')
    timings=dict(preparation_to_first_engine_s=(datetime.datetime.fromisoformat(ready['utc'])-datetime.datetime.fromisoformat(settings['created_utc'])).total_seconds(),
        moved_only_initial_s=initial['total_s'],gradient_validation_s=check['elapsed_s'],mesh_and_seed_s=read('results/geometry_validation.json')['mesh_and_seed_s'],
        optimizer_s=opt['optimizer_s'],cold_check_s=counts['cold_check_s'],accuracy_checks_s=accuracy['measured_active_work_s'],
        optimization_figures_s=figure['elapsed_s'],absolute_field_figures_s=sum(q['total'] for q in color['timing_history_s']),phases=phases)
    save('results/timing_summary.json',timings)
    steel={'baseline_L960':accuracy['baseline_steel_statistics'],**{name:q['steel_statistics'] for name,q in accuracy['cases'].items()}}
    summary=dict(complete=True,ROI=config['ROI'],old_position_RMS_ppm=old['RMS_ppm'],old_position_mean_mT=old['mean_B_T']*1000,
        previous_RMS_ppm=initial['RMS_ppm'],initial_ROI10_RMS_ppm=original['RMS_ppm'],final_RMS_ppm=final['RMS_ppm'],
        RMS_reduction_percent=100*(1-final['RMS_ppm']/initial['RMS_ppm']),previous_mean_mT=initial['mean_B_T']*1000,
        final_mean_mT=final['mean_B_T']*1000,mean_change_percent=100*(final['mean_B_T']/initial['mean_B_T']-1),
        final_center_Bx_Bz_mT=np_mT(final['center_Bx_Bz_T']),final_center_Bmag_mT=final['center_Bmag_T']*1000,
        p2p=accuracy['p2p'],theta_deg=angles,strengths=strengths,base_Br_T=br,inner_Br_T=[br*s for s in strengths],strength_bounds=[0.,3.],
        lower_bound_indices=opt['active_lower_indices'],upper_bound_indices=opt['active_upper_indices'],upper_bound_gaps=[3.-s for s in strengths],
        additional_iterations=opt['actual_iterations'],prior_iterations=settings['previous_completed_iterations'],
        cumulative_iterations=settings['previous_completed_iterations']+opt['actual_iterations'],
        cumulative_iterations_note='New fixed positions: independent run with max 30 iterations; previous geometry iterations not added.',
        same_objective_continuation=False,optimizer_memory_reset=True,optimizer_state_restored=False,objective_calls=opt['scipy_objective_calls'],gradient_calls=opt['scipy_gradient_calls'],
        optimizer_success=opt['success'],termination=opt['message'],raw_projected_gradient_inf=verification['raw_projected_gradient_inf'],
        raw_gradient_tolerance=opt['raw_gtol'],stationarity_tolerance_met=verification['raw_projected_gradient_inf']<=opt['raw_gtol'],
        zero_strength_material_kept=True,virtual_remanence_model=True,main_magnets_fixed=True,shape_angles_deg=[0]*4,
        new_mesh_created=True,old_mesh_reused=False,old_point_cache_reused=False,centers_x_mm=centers,ROI_definition_unchanged=True,prior_full_gradient_validation_reused=True,
        source_files_unchanged=True,accuracy=accuracy['comparison_to_optimizer_mesh'],timings=timings,stage2_executed=False,
        steel_diagnostics=steel,steel_fraction_method='Seven interior barycentric samples per triangle; sample counts, not area fractions.')
    summary['old_position_to_final_RMS_change_ppm']=final['RMS_ppm']-old['RMS_ppm']
    summary['optimization_RMS_reduction_ppm']=initial['RMS_ppm']-final['RMS_ppm']
    summary['previous_geometry_iteration30_RMS_ppm']=read('reference/previous_summary.json').get('iteration30_RMS_ppm')
    if opt.get('user_requested_stop'):
        summary['user_stop']=read('results/user_stop.json')
        summary['timings']['optimizer_time_definition']='Measured optimizer wall time through normal termination or cooperative user stop.'
        summary['call_counts_source']=opt.get('call_counts_source','Completed optimizer function calls')
    save('results/summary.json',summary)
    save('results/library_delivery_status.json',dict(attempted_this_run=False,delivered=False,library_file_id=None,
        reason='No retry authorized for this run. Prior official attempt ended with hosted apps tools/call request failed: DNS; prior HTTP403 recovery remains unconfirmed. Local delivery only.'))


    geom=read('results/geometry_validation.json')
    comparison_rows='\n'.join(f'| {name} | {q["mean_B_T"]*1000:.9f} | {q["RMS_ppm"]:.9f} | {q["center_Bmag_T"]*1000:.9f} |' for name,_,q in cases)
    magnet_rows='\n'.join(f'| {i+1} | {x:.9f} | {a:.9f} | {v:.12f} | {br*v:.9f} |' for i,(x,a,v) in enumerate(zip(centers,angles,strengths)))
    steel_rows='\n'.join(f'| {name} | {q["max_sampled_B_T"]:.9f} | {q["samples_above_table_endpoint"]}/{q["samples"]} | {q["percentiles_T"]["99"]:.6f} |' for name,q in steel.items())
    differences='\n'.join(f'- {name}: RMS差 {q["RMS_difference_ppm"]:+.6f} ppm、平均場差 {q["mean_B_difference_T"]*1e6:+.6f} μT、ROIベクトル最大差 {q["max_ROI_vector_difference_T"]*1e6:.6f} μT。' for name,q in accuracy['comparison_to_optimizer_mesh'].items())
    text=f"""# 外側2磁石を保持し、中央寄り2磁石だけ元位置へ戻した第1段階最適化

最終RMS {final['RMS_ppm']:.6f} ppm、平均磁束密度 {final['mean_B_T']*1000:.9f} mT。
配置変更のみの初期値から{summary['RMS_reduction_percent']:.6f}%改善。
前配置最良、同じ磁化設定で中央寄り2個だけ戻した初期状態、再最適化後を区別する。

| 条件 | 平均磁束密度 [mT] | RMS [ppm] | 中心磁束密度 [mT] |
|---|---:|---:|---:|
{comparison_rows}

新配置で{opt['actual_iterations']}/30反復。前配置の49反復は加算しない。
参考として、前配置の30反復時RMSは{summary['previous_geometry_iteration30_RMS_ppm']} ppmだった。
停止理由: {opt['message']}。optimizer success={opt['success']}。
投影勾配{verification['raw_projected_gradient_inf']:.9g}、基準{opt['raw_gtol']:.1g}、
勾配基準達成={summary['stationarity_tolerance_met']}。局所結果であり大域最適性は主張しない。

## 配置・磁化・目的

左から中心x=(-49/3,-43/6,43/6,49/3) mm、中心z=5 mm。
外側2個はx=±49/3 mmを保持し、中央寄り2個だけx=±43/6 mmへ戻した。
3×3 mmの正方形本体角は全0。位置は固定で最適化変数ではない。中央磁石なし。
主磁石との最短水平隙間は各{geom['gaps']['left_main_mm']:.9f} mm、
隣り合う内側磁石の隙間は{geom['gaps']['adjacent_inner_mm']} mm、ヨークとの垂直隙間3.5 mm。
交差検査、旧中央寄り位置の空気化、新位置の磁性材料、主磁石不変を確認した。
ヨークはx=−30..30,z=−5..0 mm。左主磁石x=−30..−20,z=0..10,+z、右x=20..30,z=0..10,−z。

| 内側磁石 | 中心x [mm] | 磁化角 [deg] | s | Br [T] |
|---|---:|---:|---:|---:|
{magnet_rows}

4角度と4強度は独立変数。角度は+xから+zが正。対称拘束なし。
sは基準N40に対するBr/Hc倍率[0,3]、基準Br={br:.9f} T、μr=1.05固定。
主磁石倍率は1。s=0でも磁性領域とμrを維持し、磁化源のみゼロ。
上限到達（1始まり）{[i+1 for i in opt['active_upper_indices']]}、下限到達{[i+1 for i in opt['active_lower_indices']]}。
Br可変の仮想モデルであり、実物N40の製造可能性は主張しない。

楕円ROIは中心(0,18) mm、全幅10 mm・全厚2 mmで固定。
平均μ=Σw|B|、J=Σw(|B|−μ)²/μ²、RMS ppm=10⁶√J。一次傾斜は差し引かない。
物理的平均場下限なし。ゼロ/非有限平均はエラー、分母クリップなし。
面積一様重み、半径Gauss100×角400の40,000点。人工一次傾斜がRMS5000 ppmとして残ることを確認。

## 求解・精度確認

基準外部境界±960 mm、H1次数3、{geom['ndof']}自由度。新geometryなので再メッシュし旧点キャッシュを破棄した。
新メッシュ内で位置探索と近傍解warm startを再利用。初期配置変更のみの状態はcold solve。
材料は前runのma2015鋼H(B) PCHIP、表上限1.91 T、vacuum_c1延長（遷移幅0.05 T）を維持。
Newton+backtracking、相対残差<2e−14、sparsecholesky、同一Jacobianの分解を共有した8暗黙感度。
新配置の混合方向中央差分h={check['mixed_checks'][0]['step']}、相対差{check['mixed_checks'][0]['relative_error']:.9g}。
既存の成分勾配検証を参照し、形状変更後の混合方向を新たに確認した。
L-BFGS-B、10⁶[J−J(initial)]、scaled gtol1e−5（raw1e−11）、ftol1e−12、maxls20、最大30反復。

中心Bx={final['center_Bx_Bz_T'][0]*1000:.9f} mT、Bz={final['center_Bx_Bz_T'][1]*1000:.9f} mT、
中心|B|={final['center_Bmag_T']*1000:.9f} mT。
標本p2p={accuracy['p2p']['p2p_mean_ppm']:.6f} ppm、{accuracy['p2p']['p2p_T']*1000:.9f} mT。
楕円内部/境界101,909点の標本値で、連続領域の厳密な最大最小保証ではない。
cold/warm RMS差{verification['RMS_ppm_difference']:.8g} ppm、ROIベクトル最大差{verification['max_ROI_vector_difference_T']:.8g} T。
ROI積分50×200、100×400、160×640のRMS: {[q['RMS_ppm'] for q in accuracy['quadrature']]} ppm。

{differences}

細密メッシュh_factor0.65→0.50、境界拡大±1920 mm（h_factor0.65）。再最適化せず同一最良角度・強度をcold検証。
独立メッシュのため境界差にはメッシュ差も含む。

| 条件 | 鋼の標本最大 [T] | 表外標本/全数 | 99百分位 [T] |
|---|---:|---:|---:|
{steel_rows}

各鋼三角形の内部7点による標本数で、面積割合ではない。角部付近の最大値はメッシュ依存で、広域飽和と同一視しない。
平面2D無限奥行き近似。実物奥行き60 mmの端効果は未評価。本体回転・3Dは実行していない。

## 時間・保存・再現

メッシュ/ゼロ状態作成{geom['mesh_and_seed_s']:.2f}秒、初期cold求解＋感度{initial['total_s']:.2f}秒、
混合方向確認{check['elapsed_s']:.2f}秒、最適化{opt['optimizer_s']:.2f}秒、最終cold{counts['cold_check_s']:.2f}秒、
積分/mesh/境界/鋼診断{accuracy['measured_active_work_s']:.2f}秒。
図は比較/履歴{figure['elapsed_s']:.2f}秒、絶対|B|分布{timings['absolute_field_figures_s']:.2f}秒。
目的/勾配呼出し{opt['scipy_objective_calls']}/{opt['scipy_gradient_calls']}回。反復と評価を区別し、status/CSV/JSONLに逐次保存。
NGSolve/OMP/BLAS環境設定1、BELOW_NORMAL、重い計算は逐次実行。BLAS実スレッド数の直接測定は未実施。

全体カラー図x=−40..40,z=−10..40 mm、空気|B| 0..500 mTで表示クリップを明示。材料内部は模式塗り。
ROI絶対値図は{color['ROI_color']['limits'][0]:.2f}..{color['ROI_color']['limits'][1]:.2f} mT、ROI内クリップなし。
ppm図は各ROI平均基準。輪郭/磁化矢印/固定楕円を描き、本体は非回転。保存最終解から描画し作図用再求解なし。
PNG6枚、A60_inner_return_ROI10_optimization_report.pdf、CSV、README、コード、軽量ZIPを保存。
重いvol/sol/npzはZIPから除外しローカル保持。前runの{len(manifest)}ファイルのSHA256不変を確認。

再現は独立フォルダへcode/config/referenceをコピーしoptimization.jsonの新runパスを更新。
initialize_geometry.py → validate_new_geometry.py → run8.py → validate_final8.py → make_figures8.py → plot_Bnorm_ROI10.py → review_artifacts.py → write_report8.py。
既存runに再実行しない。control/stop_request.jsonにstop_requested=trueとreasonを設定すると、現在の評価完了後に追加評価を始めず停止する。
Libraryは既知DNS/403障害のため本runでは再試行せず、成果物はローカル保存のみ。
"""
    (R/'README.md').write_text(text,encoding='utf-8')
    print(json.dumps({k:summary[k] for k in ['additional_iterations','old_position_RMS_ppm','initial_ROI10_RMS_ppm','final_RMS_ppm','final_mean_mT','termination']}))
if __name__=='__main__':main()
