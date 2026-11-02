"""Plot saved axis samples only. No NGSolve import and no new field solve."""
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
evaluation = json.loads((ROOT / 'axis_evaluation.json').read_text(encoding='utf-8'))
features = json.loads((ROOT / 'axis_features.json').read_text(encoding='utf-8'))
data = {k: dict(np.load(ROOT / f'{k}_axis_samples.npz')) for k in ('cold', 'p5')}
elements = {k: np.load(ROOT / f'{k}_axis_elements.npz')['element'] for k in data}
z = data['cold']['z_mm']
assert np.array_equal(z, data['p5']['z_mm'])
center = {k: evaluation['datasets'][k]['center'] for k in data}
steps = ('0p025', '0p05', '0p1', '0p2')

columns = ['z_mm', 'material', 'near_field_accuracy_caution']
for k in data:
    columns += [f'{k}_element', f'{k}_Bx_mT', f'{k}_By_mT', f'{k}_Bz_mT',
                f'{k}_Bmag_mT', f'{k}_dBmag_dz_direct_T_per_m']
    columns += [f'{k}_dBmag_dz_FD5_h{s.replace("p", ".")}_mm_T_per_m' for s in steps]
with (ROOT / 'center_axis_field_gradient.csv').open('w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(columns)
    for i, zz in enumerate(z):
        row = [float(zz), 'air', bool(zz < 30)]
        for k, a in data.items():
            row += [int(elements[k][i]), *map(float, a['B_T'][i] * 1000),
                    float(a['magnitude_T'][i] * 1000), float(a['direct_gradient_T_m'][i])]
            row += [float(a[f'gradient_h{s}'][i]) for s in steps]
        writer.writerow(row)

with (ROOT / 'stationary_candidates.csv').open('w', encoding='utf-8', newline='') as f:
    columns = ['dataset', 'z_mm', 'B_mT', 'gradient_T_m', 'element', 'kind', 'status']
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    for k, roots in features['element_local_roots'].items():
        for r in roots:
            writer.writerow({'dataset': k, **r})

comparisons = []
for lo, hi in ((2, 30), (30, 100), (48.5, 51.5)):
    m = (z >= lo) & (z <= hi)
    comparisons.append({
        'z_range_mm': [lo, hi],
        'p4_p5_max_abs_delta_B_mT': float(np.max(abs(data['cold']['magnitude_T'][m] - data['p5']['magnitude_T'][m])) * 1000),
        'p4_p5_max_abs_delta_direct_gradient_T_m': float(np.max(abs(data['cold']['direct_gradient_T_m'][m] - data['p5']['direct_gradient_T_m'][m]))),
        'p5_max_abs_delta_direct_vs_FD_h01_T_m': float(np.max(abs(data['p5']['direct_gradient_T_m'][m] - data['p5']['gradient_h0p1'][m]))),
        'p5_max_abs_delta_FD_h005_h01_T_m': float(np.max(abs(data['p5']['gradient_h0p05'][m] - data['p5']['gradient_h0p1'][m]))),
    })

plt.rcParams.update({'font.family': 'Yu Gothic', 'font.size': 11,
                     'axes.titlesize': 13, 'axes.labelsize': 12,
                     'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.unicode_minus': False, 'savefig.facecolor': 'white'})
fig, axes = plt.subplots(2, 2, figsize=(15.5, 10.0), gridspec_kw={'width_ratios': [1.16, 1]})
fig.subplots_adjust(left=.075, right=.975, bottom=.155, top=.83, hspace=.29, wspace=.24)
fig.suptitle('中心 Z 軸の磁場分布と磁場勾配', fontsize=23, fontweight='bold', y=.976)
fig.text(.5, .923, 'x = y = 0  /  z = 0：中央ヨーク上面  /  奥行 62 mm・最下段 1 mm 下降・ROI 中心 50 mm', ha='center', fontsize=12)
colors = {'cold': '#006ca5', 'p5': '#df6c20'}
labels = {'cold': '採用設計の独立 cold 場 (p4)', 'p5': '同じ設計の精度確認場 (p5)'}

def plot_piecewise(ax, zz, values, elem, color, style, label):
    # Insert NaN between FE pieces rather than invent a continuous interface trace.
    x, y = [], []
    for i in range(len(zz)):
        if i and elem[i] != elem[i-1]:
            x.append(np.nan)
            y.append(np.nan)
        x.append(zz[i])
        y.append(values[i])
    return ax.plot(x, y, color=color, linestyle=style, lw=1.45, label=label)[0]

for col, limits in enumerate(((2, 100), (30, 100))):
    for row in range(2):
        ax = axes[row, col]
        if col == 0:
            ax.axvspan(2, 30, color='#f1dfba', alpha=.6, zorder=-10)
        ax.axvspan(48.5, 51.5, color='#91cf9c', alpha=.34, zorder=-8)
        ax.axvline(50, color='#237540', lw=1.05, ls=':')
        for k in data:
            vals = data[k]['magnitude_T'] * 1000 if row == 0 else data[k]['direct_gradient_T_m']
            plot_piecewise(ax, z, vals, elements[k], colors[k], '-' if k == 'cold' else '--', labels[k])
        ax.set_xlim(*limits)
        ax.grid(alpha=.22)
        ax.set_xlabel('高さ z (mm)')
        ax.set_ylabel('|B| (mT)' if row == 0 else 'd|B|/dz (T/m)')
        if row == 1:
            ax.axhline(0, color='#4b5660', lw=.7)
        if col == 0:
            ax.set_ylim((0, 560) if row == 0 else (-600, 750))
        else:
            ax.set_ylim((0, 83) if row == 0 else (-6.8, .2))
            v = center['cold']['B_mT'] if row == 0 else center['cold']['direct_gradient_T_m']
            ax.plot(50, v, 'o', color=colors['cold'], ms=5, zorder=10)

axes[0, 0].set_title('全範囲：2–100 mm（全区間 空気）', loc='left', pad=11)
axes[0, 1].set_title('高さ 30–100 mm の拡大', loc='left', pad=11)
axes[0, 0].text(.03, .95, '2–30 mm：要素・次数への依存が大きい\n近傍のピーク／零点は参考値', transform=axes[0, 0].transAxes,
                va='top', fontsize=10, color='#79511b', bbox=dict(facecolor='white', edgecolor='none', alpha=.85, pad=5))
axes[0, 1].annotate('z = 50 mm\n|B| = 30.77118 mT\n主成分は Bx', xy=(50, center['cold']['B_mT']), xytext=(66, 49),
                    arrowprops=dict(arrowstyle='-', color='#425764'), fontsize=11,
                    bbox=dict(facecolor='white', edgecolor='#c2ced3', boxstyle='round,pad=.5'))
axes[1, 1].annotate('z = 50 mm\nd|B|/dz = −0.857966 T/m', xy=(50, center['cold']['direct_gradient_T_m']), xytext=(62, -3.3),
                    arrowprops=dict(arrowstyle='-', color='#425764'), fontsize=11,
                    bbox=dict(facecolor='white', edgecolor='#c2ced3', boxstyle='round,pad=.5'))
axes[1, 1].text(.96, .08, '30–100 mm：確認点で勾配はすべて負\nROI の軸上範囲：48.5–51.5 mm（緑）',
                transform=axes[1, 1].transAxes, ha='right', va='bottom', fontsize=10)
handles, names = axes[0, 0].get_legend_handles_labels()
fig.legend(handles, names, loc='upper center', bbox_to_anchor=(.5, .904), ncol=2, frameon=False, fontsize=11)
fig.text(.075, .085, '勾配は保存ポテンシャルの Hessian から要素内で直接微分。要素境界は線を接続していません。新規の磁場求解は実施していません。', fontsize=10)
fig.text(.075, .052, 'ROI 付近は複数の差分刻みと整合。軸上の局所勾配であり、ROI 体積全体の一次フィットによる 3D 傾斜とは異なります。', fontsize=10)
fig.savefig(ROOT / 'center_axis_field_gradient.png', dpi=200)
plt.close(fig)

record = {
    'created_utc': datetime.now(timezone.utc).isoformat(),
    'source_run': evaluation['source_run'], 'selected_candidate': evaluation['selected_candidate'],
    'geometry_check': evaluation['geometry'],
    'sources': {k: {x: v for x, v in evaluation['datasets'][k].items() if x in ('source', 'source_hashes', 'order', 'DOF', 'nonlinear_residual')} for k in data},
    'sampling': {'z_range_mm': [2, 100], 'step_mm': .05, 'count': len(z)},
    'center': center, 'comparisons': comparisons,
    'derivative_method': 'In air B=-mu0 grad(phi); dB/dz=-mu0 Hessian(phi)[:,z]; d|B|/dz=B dot dB/dz / |B|. Derivative is element-local.',
    'FD_validation': 'Centered 5-point FD at h=0.025,0.05,0.1,0.2 mm. Additional same-element h=0.0001 mm probes validate native Hessian evaluation.',
    'root_method': features['root_rule'],
    'root_caution': 'Use stationary_candidates.csv only. Exploratory FD zero_crossings in axis_evaluation.json may cross element jumps and are not validated roots. All element-local roots occur below 30 mm where near-field mesh/order accuracy is not certified.',
    'gradient_sign_above_30': {k: {'minimum_T_m': float(np.min(data[k]['direct_gradient_T_m'][z >= 30])), 'maximum_T_m': float(np.max(data[k]['direct_gradient_T_m'][z >= 30]))} for k in data},
    'volume_fit_gradient': {k: evaluation['datasets'][k]['volume_ROI_fit_gradient_T_m'] for k in data},
    'new_FEM_solves': 0, 'new_meshes': 0, 'new_optimization_iterations': 0,
    'original_sources_unchanged': True,
}
(ROOT / 'method_and_source.json').write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

readme = '''# 中心 Z 軸の磁場・勾配（保存場の後処理）

最新の `opt_outer2_lower1_depth62_z50_20261102_v2` 採用候補について、独立 cold p4 場を主結果、同じ角度の p5 場を精度比較に使用した。最適化は反復上限で停止した設計であり、最適性を認証した設計ではない。保存場の非線形収束と最適化の収束は区別する。

## 図とデータ
- `center_axis_field_gradient.png`：上段 |B|、下段 d|B|/dz。左は2–100 mm、右は30–100 mm。緑は楕円体ROIの軸上範囲48.5–51.5 mm、点線は中心50 mm。
- `center_axis_field_gradient.csv`：0.05 mm刻み、1961点。Bx/By/Bz、|B|、直接微分、4つの刻みの5点差分、要素番号、近傍の注意フラグ。磁場はmT、勾配はT/m。
- `stationary_candidates.csv`：要素内部で直接微分の零点を探索した候補。いずれも30 mm未満で精度未認証。
- `method_and_source.json`：ソース、SHA256、中心値、次数・刻み比較、手法。
- 評価・作図スクリプトとNPZは再現用。既存runや保存場は変更していない。

## 中心50 mmの値
|量|採用 cold p4|独立 p5|
|---|---:|---:|
| |B| (mT)|30.7711763835|30.7735218500|
| Bx (mT)|30.7711763813|30.7735218495|
| By (mT)|-0.0001536214|-0.0000798886|
| Bz (mT)|0.0003302721|0.0001581921|
| d|B|/dz (T/m)|-0.85796611355|-0.85803000866|

主成分は **Bx**。Z軸上で評価することと、Bzを評価することは異なる。符号付き勾配が負なので、この点では高さを増すと磁場強度が減少する。1 mT/mm = 1 T/m。

## 形状と微分
中央ヨーク上面をz=0、x=y=0とする。実形状の軸交差はヨークのz=-12〜0 mmのみ。最寄り磁石から軸への水平方向の距離は0.701027 mm。差分用余白1.5〜100.5 mmを含め7921点で材料を調べ、空気のみを確認した。物質境界を跨ぐ差分は行っていない。

空気中で B=-mu0 grad(phi)。保存H1ポテンシャルの物理Hessianから dB/dz を得て、Bとの内積を|B|で割る。H1のBとHessianは要素境界で跳び得るため、図では要素境界を接続しない。局所微分と有限要素場の空間精度は別に確認する。

50 mmではh=0.025/0.05/0.1 mmの5点中心差分と直接微分が約1e-12 T/m以内で整合。6つの同一要素内検査点でh=0.0001 mm差分との最大差はp4で7.83e-10、p5で2.86e-10 T/m。ROI軸上範囲でp4/p5の最大差は|B|が0.002446 mT、直接勾配が0.0000982 T/m。

## 低い位置の精度と勾配零点
2〜30 mmは磁石に近く、p4/p5の最大差は|B|が59.33 mT、直接勾配が748.96 T/m。要素境界を跨ぐ差分のスパイクも認められる。したがって近傍曲線、ピーク、零点を精度保証付きの値として扱わない。滑らかに補間してこの差を隠していない。近傍を確定するには専用メッシュ精度検証が必要だが、この依頼では追加求解を実施していない。

要素内の直接微分零点のうち、比較的よく一致する候補例はp4でz=3.929808 mm・50.45926 mT、p5でz=3.976994 mm・50.43758 mT。これも物理的な零点位置の認証ではない。他の候補はCSVに保存した。30〜100 mmの確認点ではp4/p5とも勾配は負で、零点を検出していない。

`axis_evaluation.json`内の最初の探索的FD零点リストは、要素境界の跳びを拾った項目を含むため結果として使わない。採用する候補リストは同一要素内に限定した`stationary_candidates.csv`のみ。

## ROI体積評価との違い
以前の平均磁場30.861850633 mTは楕円体全体の体積平均。今回の30.771176383 mTは中心軸上の一点の値。体積一次フィットの3D傾斜norm=0.8567330643 T/m（gz=-0.8567330643 T/m）に対し、今回の軸上局所微分は-0.8579661135 T/mであり定義が異なる。

## 再現と変更範囲
元runのlinux_python.shでevaluate_axis.py、axis_features.pyを実行して保存場を読む。NumThreads=1、BLAS1。make_deliverables.pyはNumPy/Matplotlibのみで作図する。新規FEM求解0、メッシュ生成0、最適化0、Git操作0。
'''
# Escape magnitude bars in Markdown table cells.
readme = readme.replace('| |B| (mT)|', '| 磁場強度 (mT)|').replace('| d|B|/dz (T/m)|', '| 磁場強度のz微分 (T/m)|')
(ROOT / 'README_ja.md').write_text(readme, encoding='utf-8')
manifest = []
for name in ('center_axis_field_gradient.png', 'center_axis_field_gradient.csv', 'stationary_candidates.csv', 'method_and_source.json', 'README_ja.md', 'evaluate_axis.py', 'axis_features.py', 'make_deliverables.py'):
    p = ROOT / name
    manifest.append({'name': name, 'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
(ROOT / 'deliverable_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'outputs': manifest[:5], 'center': center, 'comparisons': comparisons}, indent=2))
