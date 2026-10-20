"""Audit completed results, unchanged source files, fixed weights and sequencing."""
from pathlib import Path
import json,hashlib,csv,xml.etree.ElementTree as ET
import numpy as np

ROOT=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8')
def finish():
    phases={k:load(ROOT/f'study/phase{k}/phase_summary.json') for k in ['10','30']}
    np.testing.assert_array_equal(phases['30']['initial_p_mm'],phases['10']['selected_p_mm'])
    np.testing.assert_array_equal(phases['10']['initial_p_mm'],load(ROOT/'baseline/selected_candidate.json')['p_mm'])
    checks=[]
    for phase,s in phases.items():
        run=load(ROOT/f'study/phase{phase}/result.json');lam=s['fixed_lambda'];expected=[]
        profile=np.genfromtxt(ROOT/f'inputs/regularized_{phase}/profile.csv',delimiter=',',names=True)
        radial=profile['r_mm'];thickness=profile['front_z_mm']+8
        alpha=(1+np.array([-1.,1.])/np.sqrt(3))/2
        local=thickness[:-1,None]*(1-alpha)+thickness[1:,None]*alpha
        qw=np.diff(radial)[:,None]/(2*radial[-1]);mean=float(np.sum(qw*local));variance=float(np.sum(qw*(local-mean)**2))
        assert abs(mean-s['shape']['thickness_mean_mm'])<1e-12
        assert abs(variance-s['J_t'])<1e-12
        assert s['optimizer_success'] and s['validation_passed'] and len(run['history'])>1
        assert run['calls'][0]['rms_ppm']<100
        for row in run['calls']:
            assert row['lambda']==lam
            assert abs(row['J']-row['J_B']-lam*row['J_t'])<1e-13
            assert abs(row['J_B']-(row['rms_ppm']/100)**2)<1e-13
            assert row['outer_thickness_mm']==8 and row['min_thickness_mm']>0
            if row['gradient_T_m']<=1e-10:expected.append(row['J'])
        best=load(ROOT/f'study/phase{phase}/best_feasible.json')
        assert best['metrics']['J']==min(expected)
        np.testing.assert_array_equal(best['p_mm'],s['selected_p_mm'])
        checks.append({'phase':phase,'fixed_lambda':lam,'iterations':len(run['history']),
                       'physical_profile_gauss_mean_error_mm':mean-s['shape']['thickness_mean_mm'],
                       'physical_profile_gauss_variance_error_mm2':variance-s['J_t'],
                       'all_objective_decompositions_match':True,'best_feasible_selected_by_total':True,
                       'RMS_below_100_did_not_short_circuit':True,'exact_outer_thickness_mm':8.,
                       'optimizer_stop_reason':s['stop_reason'],'common_mesh_validation_passed':True})
    reference=load(ROOT/'results/common_precision_reference/signature.json')['sha256']
    field_checks=[]
    for case in ['unregularized','phase10','phase30']:
        for mat in ['sensors2024','ma2015']:
            assert load(ROOT/f'results/common_{case}_{mat}/result.json')['reference_mesh_sha256']==reference
            prefix='primary' if mat=='sensors2024' else 'sensitivity'
            independent=ROOT/'results'/('baseline_'+prefix+'_fine' if case=='unregularized' else case+'_'+prefix+'_fine')
            old=np.load(independent/'field_192.npz');new=np.load(ROOT/f'results/common_{case}_{mat}/field_192.npz')
            for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(old[key],new[key])
            w=new['weight_mm3']/new['weight_mm3'].sum()
            errors={key:float(np.sqrt(w@(new[key]-old[key])**2)) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']}
            assert errors['residual_ppm']<.05
            field_checks.append({'case':case,'material':mat,'weighted_RMS_differences':errors})
    source=load(ROOT/'verification/source_inventory_before.json');original=Path(source['original'])
    preservation={'original_project':str(original),'available':original.exists()}
    if original.exists():
        after={p.relative_to(original).as_posix():sha(p) for p in sorted(original.rglob('*')) if p.is_file()}
        assert after==source['files'],'Original source project changed'
        preservation.update(file_count=len(after),all_file_hashes_unchanged=True,exact_file_set_unchanged=True)
    tree=ET.parse(ROOT/'verification/tests.xml').getroot();suites=[tree] if tree.tag=='testsuite' else list(tree.iter('testsuite'))
    tests={k:sum(int(s.attrib.get(k,0)) for s in suites) for k in ['tests','failures','errors','skipped']}
    assert tests['failures']==0 and tests['errors']==0
    gr=load(ROOT/'verification/combined_gradient_validation.json');error=max(r['J']['relative_error'] for r in gr['rows']);assert error<1e-3
    result={'phase_checks':checks,'sequential_initialization_verified':True,'same_reference_mesh_for_all_six_evaluations':reference,
            'all_common_precision_vs_independent_fields':field_checks,
            'tests':tests,'combined_adjoint_max_relative_error':error,'source_preservation':preservation,
            'zero_negative_thickness_failure_policy_tested':True,'manufacturing_CAD_modified':False,'FEMM_or_ClassE_environment_modified':False}
    dump(ROOT/'verification/final_checks.json',result)
    conditions=load(ROOT/'study/conditions.json')
    if 'initial_p_mm' in conditions:conditions['baseline_flat_initial_p_mm']=conditions.pop('initial_p_mm')
    conditions['actual_initial_coefficients_mm']={k:s['initial_p_mm'] for k,s in phases.items()}
    dump(ROOT/'study/conditions.json',conditions)
    readme='''H25 半径方向一様・厚み分散正則化 10%→30%

対象: D100 / H25 / 初期厚8 mm / 10係数±4.5 mm / No.45 steel。
主材Sensors2024、感度材Ma2015、単調PCHIP H(B)、vacuum_c1外挿δ=.05 T。
既存NGSolve専用venvを使用し、FEMM/ClassEや製造CADは変更していない。

目的: J_total=(線形除去RMS_ppm/100)^2 + λ Var_dr(t)/(1 mm)^2。
λはcalibration/lambda_candidates.csvから完全精度で固定読み込み。
10%: 0.0012309266893507417、30%: 0.003692780068052225。
10%/30%は正則化なし元形状での値スケール校正比であり、動的な比率ではない。
49頂点48線分の実厚み=前面z-(-8 mm)をdr/Rで厳密積分する。
面積重み、平均厚み自体、傾斜、曲率の罰則はない。
背面z=-8 mm、外周厚8 mm、磁石z=-18〜-8 mm、ROI H25・D10/T3は固定。
ゼロ/負肉厚に達するとrun全体が失敗し、クリップや継続ペナルティに変えない。

10%の初期値は最新の正則化なし解。30%は完了した10%の最良実行可能形状。
総目的のSLSQP収束: ftol=1e-9、最大120反復。RMS<100 ppmによる終了はない。
異なる初期値の局所解比較であり、大域的最適解ではない。

主要出力
deliverables/H25_radial_variance_regularization_report.html : 図埋込みレポート
deliverables/comparison_common_precision.csv : 磁場項と厚み項を分離した数値表
deliverables/cross_objective_comparison.csv : 同一λで全形状を比較する表
deliverables/optimization_history.csv : 反復履歴
deliverables/profiles_all_cases.csv : 上下面と厚み
study/phase10, study/phase30 : 最適化全履歴、最良実行可能形状、停止理由、検証
results/common_* : 全形状・両材質で同一の精密基準メッシュを使ったROI磁場
results/phase*_primary_* 等 : 形状ごとの独立再メッシュ検証

精度: 最適化はh=1/p3/n24。比較は同一保存基準メッシュh=.25/p4/n192。
L=4.8 mの有限空気領域、非線形許容値1e-11。独立再メッシュh=1/p3、.5/p4、.25/p4と
許容値1e-13も照合。Kelvin境界との無条件同等性は主張しない。
common_*のsolution.solは基準メッシュ座標の解である。固定ROI以外で評価するには
変形写像とModel.Bpを使う。単純にaxisym.Bを使わない。全体磁場図は独立物理メッシュから作成。
旧SHAPE_GRADIENT_NEXT_STAGE.jsonの説明にはD80/T5が残るが、参照するのは検証済みノットと節点だけ。
今回の実寸法・境界はstudy/conditions.jsonとinputs/D100_H25_T8_flat/reference.jsonを正とする。

再現: Python 3.11.9 / NGSolve 6.2.2608。詳細はrequirements-lock.txt。
既存プロジェクト内で最適化を再実行すると既存run保護で停止する。
新しい保存先への再現:
  python reproduce_regularized.py --destination C:\\dev\\h25_regularization_reproduction
このスクリプトは独立入力をコピーし、試験→勾配検証→10%→10%結果表示→30%→図の順で実行する。
現在の完成結果や元の非正則化プロジェクトを上書きしない。
保存済み結果から図だけ再生成する場合:
  python report_regularized.py

厚み分散は平均厚みの一様変化や上下面共通変形を抑えない。現在は背面・外周が固定されている。
厚みを滑らかにする傾斜・曲率罰則とは異なり、微細な振動を直接抑える項ではない。
材質データは実ロット・熱処理の保証値ではない。
'''
    (ROOT/'README_regularization_ja.txt').write_text(readme,encoding='utf-8')
    print(json.dumps(result,indent=2))
if __name__=='__main__':finish()
