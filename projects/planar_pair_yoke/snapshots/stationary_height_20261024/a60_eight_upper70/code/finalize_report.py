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
    begin=opt['initial']['source_state_record']['utc'];end=opt['latest']['utc']
    measured=[x for x in events if x['event']=='height_state_ready' and begin<=x['utc']<=end]
    timing=dict(initial_total_s=diag['total_s'],initial_mesh_s=diag['mesh_s'],initial_nonlinear_s=diag['initial']['source_state_record']['state_solve']['wall_s'],gradient_validation_and_calibration_s=deriv['elapsed_s'],optimizer_total_s=opt['elapsed_s'],optimizer_nonlinear_s=sum(x['nonlinear_s'] for x in measured),optimizer_sensitivity_s=sum(x['sensitivity_s'] for x in measured))
    timing['optimizer_other_s']=timing['optimizer_total_s']-timing['optimizer_nonlinear_s']-timing['optimizer_sensitivity_s']
    for name,v in val.items():timing[f'final_{name}_checks_s']=v['total_s']
    for name in ['mesh_refined','boundary_expanded']:timing[f'{name}_generation_s']=read(f'meshes/{name}/mesh_metadata.json')['mesh_s']
    figures=read('results/summary.json');timing['figures_and_PDF_s']=figures['figure_and_report_s'];timing['local_profile_PNG_from_CSV_s']=read('results/local_plot_timing.json')['elapsed_s']
    opt['independent_final_validation_pending']=False;save('results/optimizer_result.json',opt)
    summary=dict(previous_verified_45mm=prev['final'],initial=init,final=best,optimizer=opt,total_SLSQP_iterations=opt['total_accepted_callbacks'],independent_validations=tests,
        native_h025_all_passed=native_pass,recovery_variations_all_passed=recovered_pass,physical_gradient_tolerance_T_per_mm=tol.tolist(),final_reference_ROI=val['base']['ROI_metrics'][1],refined_reference_ROI=val['mesh_refined']['ROI_metrics'][1],expanded_boundary_reference_ROI=val['boundary_expanded']['ROI_metrics'][1],initial_reference_ROI=figures['initial_reference_ROI'],timing_s=timing,
        upper_window_censored=best['z_mm']>=70-1e-6,search_bounds_mm=[10,70],global_maximum_proven=False,continuum_exact_point_constraint_proven=False,new_push=False,external_transfer=False,final_checks_completed=True,derivative_validation=deriv,geometry_unchanged=True,figure_and_report_s=timing['figures_and_PDF_s'])
    summary['height_gain_over_previous_mm']=best['z_mm']-prev['final']['z_mm']
    summary['strengths_at_upper_bound_indices_1based']=[i+1 for i,s in enumerate(best['strengths']) if abs(s-3)<1e-6]
    summary['strengths_at_lower_bound_indices_1based']=[i+1 for i,s in enumerate(best['strengths']) if abs(s)<1e-6]
    summary['steel_checks']={name:v['steel'] for name,v in val.items()}
    summary['material_caveat']='The unchanged vacuum_c1 tail is used above 1.91 T. Sample counts are not area fractions or error bounds; this trial does not validate the tail or the purchased steel lot.'
    save('results/summary.json',summary)
    with (R/'results/optimal_magnets.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['index','x_mm','z_mm','size_mm','body_deg','magnetization_deg','strength_N40_ratio'])
        for i,(xz,a,s) in enumerate(zip(case['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1):w.writerow([i,*xz,3,0,a,s])
    compare=[]
    for label,rec,roi in [('previous_verified45',prev['final'],prev['final_reference_ROI']),('initial_new_mesh',init,figures['initial_reference_ROI']),('final_base_cold',val['base']['cold'],val['base']['ROI_metrics'][1]),('final_mesh_refined',val['mesh_refined']['cold'],val['mesh_refined']['ROI_metrics'][1]),('final_boundary_expanded',val['boundary_expanded']['cold'],val['boundary_expanded']['ROI_metrics'][1])]:
        compare.append(dict(label=label,z_mm=rec['z_mm'],center_mT=rec['B_native_T']*1000,ROI_mean_mT=roi['ROI_mean_Bmag_T']*1000,ROI_RMS_mean_ppm=roi['ROI_RMS_mean_ppm']))
    with (R/'results/comparison.csv').open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(compare[0]));w.writeheader();w.writerows(compare)
    rows='\n'.join(f"|{i}|{xz[0]:.8f}|{xz[1]:.2f}|{a:.8f}|{s:.9f}|" for i,(xz,a,s) in enumerate(zip(case['geometry_mm']['inner_centers_xz_mm'],best['angles_deg'],best['strengths']),1))
    table='\n'.join(f"|{v['name']}|{v['ndof']:,}|{v['center_mT']:.8f}|{v['gradient_h025_uT_per_mm'][0]:.6f}|{v['gradient_h025_uT_per_mm'][1]:.6f}|{v['local_root_xz_mm'][1]:.8f}|" for v in tests)
    fd='\n'.join(f"|{name}|{c['step_mm']:.3f}|{c['gradient_T_per_mm'][0]*1e6:.6f}|{c['gradient_T_per_mm'][1]*1e6:.6f}|" for name,v in val.items() for c in v['native_central_differences'])
    times='\n'.join(f'|{k}|{v:.3f}|' for k,v in timing.items())
    steel_rows='\n'.join(f"|{n}|{v['steel']['max_sampled_B_T']:.7f}|{round(v['steel']['samples']*v['steel']['fraction_samples_above_table_endpoint'])}/{v['steel']['samples']}|{v['steel']['fraction_samples_above_table_endpoint']*100:.6f}%|" for n,v in val.items())
    signs_rows='\n'.join(f"|{n}|{c['x_mm']:.3f}|{c['z_mm']:.6f}|{c['gradient_T_per_mm'][0]*1e6:.6f}|{c['gradient_T_per_mm'][1]*1e6:.6f}|" for n,v in val.items() for c in v['native_neighborhood'])
    stop=opt['height_optimizer']['message'] if opt['height_optimizer'] else str(opt['failure'])
    text=f'''# 8小磁石・停留点高さ17変数：上限70 mmの継続試行

最終候補 z={best['z_mm']:.9f} mm、独立coldの中心|B|={val['base']['cold']['B_native_T']*1000:.8f} mT。
停止理由: {stop}。初期可行化を含むSLSQP反復{opt['total_accepted_callbacks']}、状態評価{opt['state_evaluations']}。
70 mm上限到達={summary['upper_window_censored']}。有限探索範囲の局所解であり、最高停留点や大域最適の証明ではありません。
生FEM h=0.025 mmの全検証通過={native_pass}、近似設定変更の全検証通過={recovered_pass}。

## 原本と変更

原本: `{trial['source']}`。修正後のcheckpoints/best.json（45mm、10.669869649mT）を正確に読み込みました。失敗した1mm節点近似の解は初期値に使っていません。
物理変更は評価点高さ上限45→70mmのみ。評価点x=0、下限10mm、8角度と8強度0..3、平均磁場下限なし、固定本体・固定位置・主磁石固定です。
前回と同じ局所細密幅x±1.6mmをz10..71mmへ延長。新メッシュに前回解を直接ロードせず、同じ磁化でcold再計算しました。前回best.solのコピーは由来保全専用です。

主磁石: 左x[-30,-20],z[0,10]mm,+z磁化、右x[20,30],z[0,10]mm,-z磁化。ヨークx[-30,30],z[-5,0]mm。
小磁石は全て3×3mm軸平行。N40 Hc969969A/m、recoil μr1.05、ma2015 PCHIP H(B)とvacuum_c1延長。2D Ay無限奥行き近似であり、有限60mmの3D結果ではありません。
主磁石の強度は1固定。小磁石s=0でもμr1.05領域を残します。強度3倍を製造可能なN40と主張しません。左右対称拘束はありません。
最小形状間隔1.5mm。角度0は+x、正角は+xから+z。順序1..4は既存、5/6は追加上段、7/8は追加下段です。

|番号|x mm|z mm|最終角deg|最終強度|
|---|---:|---:|---:|---:|
{rows}

## 制約・微分と枝の追跡

目的は高さ最大化。gx=∂|B|/∂xとgz=∂|B|/∂zの独立等式を使います。勾配ノルム=0は使いません。
内部座標mx=s cosθ,mz=s sinθ、8個の円板mx²+mz²≤9とz/10。17物理変数と同じ可行集合で、s=0時の角度退化を避けます。
収束した非線形残差のAD接線を因数分解し、16本の直接陰的感度を解きます。随伴1本ではなく、全Newton履歴のADでもありません。
|B|近似はx±0.8mm9点4次多項式、z9..71mmを0.05mm間隔で評価し5次B-splineへ投影。節点間隔0.5mm、位置微分は解析的。45mmと69mmでCartesian17方向と物理角度・強度方向を中央差分/Taylor照合しました。
最大方向相対差{max(x['relative_error'] for x in deriv['checks'])*100:.8f}%、Taylor次数={[x['Taylor_order'] for x in deriv['Taylor']]}。
最適化前の拡張領域較正はresults/preoptimization_calibration.jsonに保存。後の結果に合わせて許容値を緩めていません。
生FEM物理許容値はgx={tol[0]*1e6:.9f},gz={tol[1]*1e6:.9f}µT/mm。内部近似等式許容1e-9T/mm、SLSQP ftol1e-10、制約尺度1e-3T/mm。
非線形相対残差2e-14、最大55Newton。ゼロ磁場の数値非微分性を検出し、無言の分母クリップや物理的磁場下限は追加していません。
各SLSQP候補の根・Hessian・角度・強度・時間・可行性を保存。負の縦曲率の前回45mm枝を継続しました。遠方の単なる低勾配を停留点と認定していません。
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

大きな差分半幅には打切り誤差が含まれます。回復半幅/次数/節点0.25/標本0.025mmの比較、局所2D根、Hessianはfinal_validation_*.json参照。

|生FEM検証|x mm|z mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|---:|
{signs_rows}

上下の縦勾配と左右の横勾配の符号反転を確認します。70mmを越える近傍点は固定候補の局所診断であり、探索上限を拡大した最適化ではありません。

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

## 保存と再現

原本全ファイルSHA256を開始時と終了時に照合。元結果/リポジトリは不変、push/外部転送/GPU/インストールなし。新成果のハッシュはartifact_manifest.json。Gitにバックアップしたという意味ではありません。
再実行は必ず新フォルダへコピーし、config/optimization.jsonのmesh_fileとinitial_solutionをコピー先に更新してください。メッシュ生成時はinitial_solution=null。旧メッシュの解は読込禁止です。
手順: prepare_initial.py → validate_extended_height17.py → optimize_height.py → prepare_initial.py --case mesh_refined / boundary_expanded → final_checks.py --case base / mesh_refined / boundary_expanded → make_trial_report.py → finalize_report.py。
今回の実行は逐次で、反復上限30を超えていません。最適化終了後に同じ実験フォルダで再開すると履歴を混在させるので、再開も別ケースにします。

- [前回・初期・最終比較](results/comparison.csv)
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

The source-free local air strip extends to z=71 mm. Its surrounding near-air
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
    (R/'README.md').write_text(text,encoding='utf-8')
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
    assert opt['total_accepted_callbacks']<=30 and max(best['strengths'])<=3+1e-8
    save('results/final_static_checks.json',dict(counts=counts,issues=issues,passed=not issues,iteration_cap_passed=True,strength_bounds_passed=True));assert not issues
    status=read('results/status.json');status.update(stage='complete',complete=True,updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),final_z_mm=best['z_mm'],final_center_mT=val['base']['cold']['B_native_T']*1000,total_iterations=opt['total_accepted_callbacks'],optimizer_state_evaluations=opt['state_evaluations'],final_checks_pending=False,active_numerical_sessions=0,native_h025_all_passed=native_pass);save('results/status.json',status)
    manifest=[]
    for p in sorted(R.rglob('*')):
        if p.is_file() and not any(t in p.parts for t in ['.mplconfig','__pycache__']) and p.name!='artifact_manifest.json':
            b=p.read_bytes();manifest.append(dict(path=p.relative_to(R).as_posix(),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    save('artifact_manifest.json',dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),files=manifest))
    print(json.dumps(dict(event='report_complete',z_mm=best['z_mm'],native_all_passed=native_pass,recovery_all_passed=recovered_pass,files=len(manifest),bytes=sum(v['bytes'] for v in manifest),source_unchanged=not fail)))
if __name__=='__main__':main()
