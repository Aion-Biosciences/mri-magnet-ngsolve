"""Summarize saved results and hash artifacts. No FEM solve or optimization."""
from pathlib import Path
import json,csv,hashlib,datetime,ast
import numpy as np
R=Path(__file__).resolve().parents[1]
def read(s):return json.loads((R/s).read_text(encoding='utf-8'))
def save(s,o):(R/s).write_text(json.dumps(o,indent=2,ensure_ascii=False),encoding='utf-8')
def main():
    trial=read('config/trial.json');case=read('config/case.json');opt=read('results/optimizer_result.json')
    best=read('checkpoints/best.json');init=read('results/initial_objective.json');diag=read('results/initial_diagnosis.json');deriv=read('results/gradient_validation.json');cal=read('results/preoptimization_calibration.json')
    prev=read('inputs/previous_results_summary.json');val={n:read(f'results/final_validation_{n}.json') for n in ['base','mesh_refined','boundary_expanded']}
    tol=np.array(trial['provisional_physical_gradient_tolerance_T_per_mm'])
    native_pass=all(np.all(abs(np.array(v['native_central_differences'][0]['gradient_T_per_mm']))<=tol) for v in val.values())
    recovered_pass=all(np.all(abs(np.array(c['gradient_T_per_mm']))<=tol) for v in val.values() for c in v['recovery_checks'])
    tests=[]
    for name,v in val.items():
        rec=v['cold'];g=np.array(v['native_central_differences'][0]['gradient_T_per_mm']);h=np.array(rec['hessian_T_per_mm2']);root=v['recovery_checks'][0]['local_2d_stationary_xz_mm']
        tests.append(dict(name=name,ndof=rec['source_state_record']['ndof'],center_mT=rec['B_native_T']*1000,gradient_h025_uT_per_mm=(g*1e6).tolist(),recovered_gradient_uT_per_mm=(np.array(rec['gradient_T_per_mm'])*1e6).tolist(),local_root_xz_mm=root,
            center_delta_uT=(rec['B_native_T']-val['base']['cold']['B_native_T'])*1e6,local_root_dz_mm=root[1]-val['base']['recovery_checks'][0]['local_2d_stationary_xz_mm'][1],
            hessian_T_per_mm2=h.tolist(),native_passed=bool(np.all(abs(g)<=tol)),Newton_updates=rec['source_state_record']['state_solve']['Newton_updates'],residual=rec['source_state_record']['state_solve']['final_relative_residual'],total_s=v['total_s']))
    events=[json.loads(x) for x in (R/'logs/events.jsonl').read_text().splitlines() if x.strip()]
    begin=opt['initial']['source_state_record']['utc'];end=next(x['utc'] for x in reversed(events) if x['event']=='trial_optimizer_complete')
    measured=[x for x in events if x['event']=='height_state_ready' and begin<=x['utc']<=end]
    timing=dict(initial_total_s=diag['total_s'],initial_mesh_s=diag['mesh_s'],initial_nonlinear_s=diag['initial']['source_state_record']['state_solve']['wall_s'],gradient_validation_and_calibration_s=deriv['elapsed_s'],optimizer_total_s=opt['elapsed_s'],optimizer_nonlinear_s=sum(x['nonlinear_s'] for x in measured),optimizer_sensitivity_s=sum(x['sensitivity_s'] for x in measured))
    timing['optimizer_other_s']=timing['optimizer_total_s']-timing['optimizer_nonlinear_s']-timing['optimizer_sensitivity_s']
    for name,v in val.items():timing[f'final_{name}_checks_s']=v['total_s']
    for name in ['mesh_refined','boundary_expanded']:timing[f'{name}_generation_s']=read(f'meshes/{name}/mesh_metadata.json')['mesh_s']
    figures=read('results/summary.json');timing['figures_and_PDF_s']=sum(json.loads(line)['elapsed_s'] for line in (R/'results/render_history.jsonl').read_text().splitlines() if line.strip());timing['final_figure_pass_s']=json.loads((R/'results/render_history.jsonl').read_text().splitlines()[-1])['elapsed_s'];timing['local_profile_PNG_from_CSV_s']=read('results/local_plot_timing.json')['elapsed_s']
    timing['geometry_label_plot_s']=read('results/geometry_label_plot_timing.json')['elapsed_s']
    timing['previous_comparison_PNG_s']=read('results/comparison_plot_timing.json')['elapsed_s']
    timing['independent_PDF_render_s']=sum(json.loads(line)['elapsed_s'] for line in (R/'results/pdf_rendering_history.jsonl').read_text().splitlines() if line.strip())
    top_level_time_keys=['initial_total_s','gradient_validation_and_calibration_s','optimizer_total_s','final_base_checks_s','final_mesh_refined_checks_s','final_boundary_expanded_checks_s','mesh_refined_generation_s','boundary_expanded_generation_s','figures_and_PDF_s','local_profile_PNG_from_CSV_s','independent_PDF_render_s','previous_comparison_PNG_s','geometry_label_plot_s']
    accounted_time=sum(timing[k] for k in top_level_time_keys)
    opt['independent_final_validation_pending']=False;save('results/optimizer_result.json',opt)
    summary=dict(previous_A80_eight_upper70=prev['final'],initial=init,final=best,optimizer=opt,total_SLSQP_iterations=opt['total_accepted_callbacks'],independent_validations=tests,
        native_h025_all_passed=native_pass,recovery_variations_all_passed=recovered_pass,physical_gradient_tolerance_T_per_mm=tol.tolist(),final_reference_ROI=val['base']['ROI_metrics'][1],refined_reference_ROI=val['mesh_refined']['ROI_metrics'][1],expanded_boundary_reference_ROI=val['boundary_expanded']['ROI_metrics'][1],initial_reference_ROI=figures['initial_reference_ROI'],timing_s=timing,
        upper_window_censored=best['z_mm']>=70-1e-6,search_bounds_mm=[10,70],global_maximum_proven=False,continuum_exact_point_constraint_proven=False,new_push=False,external_transfer=False,final_checks_completed=True,derivative_validation=deriv,geometry_fixed_during_optimization=True,geometry_changed_from_eight=True,figure_and_report_s=timing['figures_and_PDF_s'])
    summary['height_gain_over_previous_mm']=best['z_mm']-prev['final']['z_mm']
    summary['strengths_at_upper_bound_indices_1based']=[i+1 for i,s in enumerate(best['strengths']) if abs(s-3)<1e-6]
    summary['strengths_at_lower_bound_indices_1based']=[i+1 for i,s in enumerate(best['strengths']) if abs(s)<1e-6]
    summary['steel_checks']={name:v['steel'] for name,v in val.items()}
    summary['initial_branch_diagnosis']=diag
    summary['previous_A80_eight_steel_checks']=prev['steel_checks']
    summary['native_FD_step_checks']={name:[dict(step_mm=c['step_mm'],gradient_uT_per_mm=(np.array(c['gradient_T_per_mm'])*1e6).tolist(),within_point_tolerance=bool(np.all(abs(np.array(c['gradient_T_per_mm']))<=tol))) for c in v['native_central_differences']] for name,v in val.items()}
    summary['native_FD_interpretation']='Point acceptance uses the preregistered h=0.025 mm diagnostic and independent meshes. Finite-span differences at large h include truncation error; not all widths are asserted to satisfy the point tolerance.'
    summary['ROI_integration_comparison']={name:[dict(nradius=c['nradius'],nangle=c['nangle'],mean_mT=c['ROI_mean_Bmag_T']*1000,CV_ppm=c['ROI_RMS_mean_ppm'],delta_CV_from_100x400_ppm=c['ROI_RMS_mean_ppm']-v['ROI_metrics'][1]['ROI_RMS_mean_ppm']) for c in v['ROI_metrics']] for name,v in val.items()}
    summary['A80_twelve_at_previous_eight_height']=read('results/geometry_only_previous_height.json')
    summary['A80_twelve_at_previous_eight_height_ROI']=read('results/geometry_only_previous_height_ROI.json')
    summary['material_caveat']='The unchanged vacuum_c1 tail is used above 1.91 T. Sample counts are not area fractions or error bounds; this trial does not validate the tail or the purchased steel lot.'
    summary['validation_mesh_provenance']={name:dict(metadata=f'meshes/{name}/mesh_metadata.json',mesh=f'meshes/{name}/mesh.vol',fresh_mesh_prepared_in_this_run=True,geometry_changed_from_previous_eight=True) for name in val}
    summary['raw_mesh_regenerated_flag_note']='The raw final_checks mesh_regenerated=false flag means that final_checks loaded an already prepared mesh. New base/fine/expanded meshes were generated sequentially by prepare_initial.py in this run before the corresponding independent cold check; it does not mean that the previous eight-magnet mesh was reused.'
    summary['timing_totals']=dict(nonoverlapping_measured_sections_s=accounted_time,included_sections=top_level_time_keys,preparation_orchestration_and_unmeasured_startup_included=False,created_to_summary_wall_s=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(trial['created_utc'])).total_seconds())
    save('results/summary.json',summary)
    with (R/'results/optimal_magnets.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['index','x_mm','z_mm','size_mm','body_deg','magnetization_deg','strength_N40_ratio'])
        for i,(xz,a,s) in enumerate(zip(case['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1):w.writerow([i,*xz,3,0,a,s])
    compare=[]
    for label,rec,roi in [('previous_A80_eight_upper70',prev['final'],prev['final_reference_ROI']),('A80_twelve_initial_at_previous_height',read('results/geometry_only_previous_height.json'),read('results/geometry_only_previous_height_ROI.json')),('A80_twelve_initial_stationary_root',init,figures['initial_reference_ROI']),('final_base_cold',val['base']['cold'],val['base']['ROI_metrics'][1]),('final_mesh_refined',val['mesh_refined']['cold'],val['mesh_refined']['ROI_metrics'][1]),('final_boundary_expanded',val['boundary_expanded']['cold'],val['boundary_expanded']['ROI_metrics'][1])]:
        compare.append(dict(label=label,z_mm=rec['z_mm'],center_mT=rec['B_native_T']*1000,ROI_mean_mT=roi['ROI_mean_Bmag_T']*1000,ROI_RMS_mean_ppm=roi['ROI_RMS_mean_ppm']))
    with (R/'results/comparison.csv').open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(compare[0]));w.writeheader();w.writerows(compare)
    rows='\n'.join(f"|{i}|{xz[0]:.8f}|{xz[1]:.2f}|{a:.8f}|{s:.9f}|" for i,(xz,a,s) in enumerate(zip(case['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1))
    table='\n'.join(f"|{v['name']}|{v['ndof']:,}|{v['center_mT']:.8f}|{v['gradient_h025_uT_per_mm'][0]:.6f}|{v['gradient_h025_uT_per_mm'][1]:.6f}|{v['local_root_xz_mm'][1]:.8f}|" for v in tests)
    fd='\n'.join(f"|{name}|{c['step_mm']:.3f}|{c['gradient_T_per_mm'][0]*1e6:.6f}|{c['gradient_T_per_mm'][1]*1e6:.6f}|" for name,v in val.items() for c in v['native_central_differences'])
    times='\n'.join(f'|{k}|{v:.3f}|' for k,v in timing.items())
    steel_rows='\n'.join(f"|{n}|{v['steel']['max_sampled_B_T']:.7f}|{round(v['steel']['samples']*v['steel']['fraction_samples_above_table_endpoint'])}/{v['steel']['samples']}|{v['steel']['fraction_samples_above_table_endpoint']*100:.6f}%|" for n,v in val.items())
    signs_rows='\n'.join(f"|{n}|{c['x_mm']:.3f}|{c['z_mm']:.6f}|{c['gradient_T_per_mm'][0]*1e6:.6f}|{c['gradient_T_per_mm'][1]*1e6:.6f}|" for n,v in val.items() for c in v['native_neighborhood'])
    stop=opt['height_optimizer']['message'] if opt['height_optimizer'] else str(opt['failure'])
    text=f'''# A80主磁石20×10mm・12小磁石・停留点高さ25変数：上限70mm

最終候補 z={best['z_mm']:.9f} mm、独立coldの中心|B|={val['base']['cold']['B_native_T']*1000:.8f} mT。
停止理由: {stop}。初期可行化を含むSLSQP反復{opt['total_accepted_callbacks']}、状態評価{opt['state_evaluations']}。
70 mm上限到達={summary['upper_window_censored']}。有限探索範囲の局所解であり、最高停留点や大域最適の証明ではありません。
生FEM h=0.025 mmの全検証通過={native_pass}、近似設定変更の全検証通過={recovered_pass}。

## 原本と変更

原本: `{trial['source']}`。前回A80・8個構成のcheckpoints/best.json（39.403506mm、28.262872mT）を読み取り、既存8個の角度と強度を初期化しました。追加4個は対応上段の磁化を引き継ぎました。上限を超えた丸め差最大1.2e-9だけを3へ投影し原値を保存しています。互換性のない旧メッシュ解はロードしていません。
物理変更は下段に4個の3mm角を追加することのみ。主磁石20×10mmとヨーク幅80mmは不変。評価点x=0、下限10mm、12角度と12強度0..3、平均磁場下限なし、固定本体・固定位置・主磁石固定です。
局所細密領域x±1.6mm,z10..71mmを維持。周囲の空気メッシュ領域x±50mmを維持しました。新メッシュに前回解を直接ロードせず、同じ磁化でcold再計算しました。旧高さと新構成の複数停留点はinitial_diagnosis.jsonに分けて記録しています。

主磁石: 左x[-40,-20],z[0,10]mm,+z磁化、右x[20,40],z[0,10]mm,-z磁化。ヨークx[-40,40],z[-5,0]mm（幅80mm）。
小磁石は全て3×3mm軸平行。N40 Hc969969A/m、recoil μr1.05、ma2015 PCHIP H(B)とvacuum_c1延長。2D Ay無限奥行き近似であり、有限60mmの3D結果ではありません。
主磁石の強度は1固定。小磁石s=0でもμr1.05領域を残します。強度3倍を製造可能なN40と主張しません。左右対称拘束はありません。
最小形状間隔1.5mm。角度0は+x、正角は+xから+z。番号1..8は前回と同一、9..12は今回追加の下段4個を左から並べています。配置は上下6個ずつです。

|番号|x mm|z mm|最終角deg|最終強度|
|---|---:|---:|---:|---:|
{rows}

## 制約・微分と枝の追跡

目的は高さ最大化。gx=∂|B|/∂xとgz=∂|B|/∂zの独立等式を使います。勾配ノルム=0は使いません。
内部座標mx=s cosθ,mz=s sinθ、12個の円板mx²+mz²≤9とz/10。25物理変数と同じ可行集合で、s=0時の角度退化を避けます。
収束した非線形残差のAD接線を因数分解し、24本の直接陰的感度を解きます。随伴1本ではなく、全Newton履歴のADでもありません。
|B|近似はx±0.8mm9点4次多項式、z9..71mmを0.05mm間隔で評価し5次B-splineへ投影。節点間隔0.5mm、位置微分は解析的。新構成の初期候補高さと69mmでCartesian25方向と物理角度・強度方向を中央差分/Taylor照合しました。
最大方向相対差{max(x['relative_error'] for x in deriv['checks'])*100:.8f}%、Taylor次数={[x['Taylor_order'] for x in deriv['Taylor']]}。
最適化前の拡張領域較正はresults/preoptimization_calibration.jsonに保存。後の結果に合わせて許容値を緩めていません。
生FEM物理許容値はgx={tol[0]*1e6:.9f},gz={tol[1]*1e6:.9f}µT/mm。内部近似等式許容1e-9T/mm、SLSQP ftol1e-10、制約尺度1e-3T/mm。
非線形相対残差2e-14、最大55Newton。ゼロ磁場の数値非微分性を検出し、無言の分母クリップや物理的磁場下限は追加していません。
各SLSQP候補の根・Hessian・角度・強度・時間・可行性を保存。新構成で前回39.404mmに最も近い非零の縦極大を初期候補として、負の縦曲率の局所枝を追跡しました。形状変更前後の枝の一意性は証明していません。遠方の単なる低勾配を停留点と認定していません。
SLSQP途中には円板強度制約を超える候補が含まれますが、最良保存には強度・勾配の両方の可行性を要求しています。途中反復数と可行解数は同義ではありません。branch_history_audit.jsonに区別を残しました。

## 独立検証

最適化本体はorder3、全域h_factor0.65、境界±960mm、局所最大h0.143mm。
mesh_refinedは全域0.50、局所h0.110mm、境界±960mm。boundary_expandedは本体と同じh_factor0.65で境界だけ±1920mmへ変更した独立固定候補です。全てゼロからcold再求解、最適化再実行はしていません。
境界拡大は独立再メッシュを伴うため、差には離散化差も含まれ、純粋な境界誤差の厳密上限ではありません。基準に対する中心場差{tests[2]['center_delta_uT']:.6f}µT、近似局所根の高さ差{tests[2]['local_root_dz_mm']:.9f}mm。最適化本体の条件や解を境界検証結果で置き換えていません。

|検証|DOF|中心mT|生FEM gx µT/mm|生FEM gz µT/mm|近似2D根z mm|
|---|---:|---:|---:|---:|---:|
{table}

|検証|差分半幅mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|
{fd}

大きな差分半幅には打切り誤差が含まれます。点制約の判定幅は事前指定の0.025mmであり、全差分幅が点制約許容値内とは主張しません。回復半幅/次数/節点0.25/標本0.025mmの比較、局所2D根、Hessianはfinal_validation_*.json参照。

|生FEM検証|x mm|z mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|---:|
{signs_rows}

上下の縦勾配と左右の横勾配の符号反転を確認します。中央線の70..71mm部分は固定解の診断用です。70mmを超える最適化は行っていません。

|鋼の標本|最大T|B-H表上限1.91T超過数/総数|超過標本率|
|---|---:|---:|---:|
{steel_rows}

鋼三角形ごと7個の内部重心座標標本です。標本最大値は角部の厳密上限ではなく、超過標本率は面積重み付き割合ではありません。既存の表外延長則は変更していません。
原FEMと近似場は区別して表示しています。局所点制約が離散検証を通過しても、連続体で厳密ゼロと数学的に証明したものではありません。

## 参考ROIと時間

最終候補中心の10×2mm楕円は面積重み付き、一次傾斜未除去。平均{val['base']['ROI_metrics'][1]['ROI_mean_Bmag_T']*1000:.8f}mT、平均基準RMS{val['base']['ROI_metrics'][1]['ROI_RMS_mean_ppm']:.5f}ppm、標本p2p{val['base']['ROI_metrics'][1]['p2p_mean_ppm']:.5f}ppm。
ROI均一度は今回の目的ではありません。50×200、100×400、160×640の面積積分を比較しました。図のppmは中心場正規化、RMSは平均場正規化です。
1 NGSolve/BLASスレッド、BELOW_NORMALをAGENTSの既定資源方針から継承しました。別条件での8スレッド改善はこの計測と混同しません。

|計時範囲|秒|
|---|---:|
{times}

initial_totalにはmesh/初期cold/準備を含みます。optimizer_totalには下位のnonlinear/sensitivity/otherを含み、これらを二重加算しません。接続待ち・実装作業時間は含みません。検証・図は別計時です。
重複しない主要計測区間の合計は{accounted_time:.3f}秒です。スクリプト準備・対話・未計測の起動時間は含みません。各区間と合計対象はsummary.jsonのtiming_totalsに明記しています。

## 保存と再現

原本全ファイルSHA256を開始時と終了時に照合。元結果/リポジトリは不変、push/外部転送/GPU/インストールなし。新成果のハッシュはartifact_manifest.json。Gitにバックアップしたという意味ではありません。
再実行は必ず新フォルダへコピーし、config/optimization.jsonのmesh_fileとinitial_solutionをコピー先に更新してください。メッシュ生成時はinitial_solution=null。旧メッシュの解は読込禁止です。
手順: prepare_initial.py → validate_extended_height25.py → optimize_height.py → prepare_initial.py --case mesh_refined / boundary_expanded → final_checks.py --case base / mesh_refined / boundary_expanded → make_trial_report.py → finalize_report.py。
今回の実行は逐次で、反復上限30を超えていません。最適化終了後に同じ実験フォルダで再開すると履歴を混在させるので、再開も別ケースにします。

- [前回・初期・最終比較](results/comparison.csv)
- [前回8個と今回12個の中央線・高さ比較](figures/previous_eight_vs_twelve.png)
- [最終角度と強度](results/optimal_magnets.csv)
- [条件図](figures/configuration_initial_final.png)
- [絶対磁束密度分布](figures/Bnorm_initial_final.png)
- [空間勾配分布](figures/spatial_gradient_initial_final.png)
- [中央線の生FEMと近似](figures/central_line_comparison.png)
- [停留点近傍の縦方向拡大](figures/stationary_local_profiles.png)
- [参考ROI ppm](figures/final_ROI_center_ppm.png)
- [反復履歴](figures/optimization_history.png)
- [図付きPDF](stationary_height_trial_report.pdf)

PNGの実表示結果とPDF独立再表示の可否はresults/visual_QA.jsonに記録します。診断曲線は両側確認用に71mmまで描き、70..71mmは探索外と明示しています。
'''
    text += '''
### Numerical grading and material limits

The source-free local air strip extends to z=71 mm. The near-air half-width is 50 mm, containing the extended magnets and yoke. Its surrounding near-air
grading region extends to z=85 mm so that the strip remains contained. Both are
air with the same permeability; these are mesh subdivisions, not new physical
objects or a change to the outer boundary at +/-960 mm.

The inherited steel table ends at B=1.91 T and H=15000 A/m. Its vacuum_c1 extension
preserves the endpoint value and slope and approaches vacuum differential
reluctivity with a 0.05 T transition. The sampled counts in the table above are
not area fractions. A small number of samples outside the table does not prove
that the extrapolation has negligible effect. No alternate material-tail
optimization or measured-lot validation was performed in this trial.

The original files remain in place; their before/after hashes are recorded in
results/source_preservation_audit.json. Owned process completion is recorded in
results/execution_sessions.json. Saved-record branch checks are in
results/branch_history_audit.json. Local files are not backed up by a new Git push.
'''
    text += '\nFinal bound handling: any numerical source-disk overshoot was projected back inside3 before saved final validation; intermediate infeasible SLSQP trials are not accepted final designs.\n'
    text += '\nPrevious A80 eight-magnet refined steel reference:13513/93429 samples above1.91 T; maximum2.5684468201 T. Counts are sample fractions, not area fractions.\n'
    text += '\nMesh provenance: all three meshes were generated for this twelve-magnet case before final_checks.py loaded them. The raw mesh_regenerated=false flag refers only to generation inside the final_checks invocation; see each meshes/*/mesh_metadata.json. No previous eight-magnet mesh or solution was reused.\n'
    text += '\nInitial A80 native central-line sign-change candidates (grid dz=0.025mm, linear-interpolation estimates; low branches are not point-certified):\n' + json.dumps(diag.get('native_line_sign_change_candidates',[]),indent=2) + '\n'
    (R/'README.md').write_text(text,encoding='utf-8')
    copies=read('config/copied_source_manifest.json')
    for item in copies:
        item['hash_stage']='sha256 records the byte-identical initial copy, before adaptation'
        item['current_destination_sha256']=hashlib.sha256(Path(item['destination']).read_bytes()).hexdigest()
        item['adapted_after_copy']=item['current_destination_sha256']!=item['sha256']
    save('config/copied_source_manifest.json',copies)
    preservation=read('config/source_preservation_manifest.json');source=Path(preservation['source']);fail=[]
    for x in preservation['files']:
        p=source/x['path']
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=x['sha256']:fail.append(x['path'])
    save('results/source_preservation_audit.json',dict(files_checked=len(preservation['files']),changed=fail,passed=not fail));assert not fail
    issues=[];counts=dict(json=0,jsonl=0,python=0)
    for p in R.rglob('*'):
        if not p.is_file() or any(t in p.parts for t in ['.mplconfig','__pycache__']):continue
        try:
            if p.suffix=='.json':json.loads(p.read_text(encoding='utf-8'));counts['json']+=1
            elif p.suffix=='.jsonl':
                for line in p.read_text(encoding='utf-8').splitlines():
                    if line.strip():json.loads(line)
                counts['jsonl']+=1
            elif p.suffix=='.py':ast.parse(p.read_text(encoding='utf-8'));counts['python']+=1
        except Exception as ex:issues.append(dict(path=str(p),error=str(ex)))
    assert opt['total_accepted_callbacks']<=30 and max(best['strengths'])<=3.
    save('results/final_static_checks.json',dict(counts=counts,issues=issues,passed=not issues,iteration_cap_passed=True,strength_bounds_passed=True));assert not issues
    status=read('results/status.json');status.update(stage='complete',complete=True,updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),final_z_mm=best['z_mm'],final_center_mT=val['base']['cold']['B_native_T']*1000,total_iterations=opt['total_accepted_callbacks'],optimizer_state_evaluations=opt['state_evaluations'],final_checks_pending=False,active_numerical_sessions=0,native_h025_all_passed=native_pass);save('results/status.json',status)
    manifest=[]
    for p in sorted(R.rglob('*')):
        if p.is_file() and not any(t in p.parts for t in ['.mplconfig','__pycache__']) and p.name!='artifact_manifest.json':
            b=p.read_bytes();manifest.append(dict(path=p.relative_to(R).as_posix(),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    save('artifact_manifest.json',dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),files=manifest))
    print(json.dumps(dict(event='report_complete',z_mm=best['z_mm'],native_all_passed=native_pass,recovery_all_passed=recovered_pass,files=len(manifest),bytes=sum(v['bytes'] for v in manifest),source_unchanged=not fail)))
if __name__=='__main__':main()
