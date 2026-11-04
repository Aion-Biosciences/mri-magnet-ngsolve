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
for lo, hi in ((2, 30), (30, 100), (36.5, 39.5)):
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
fig.text(.5, .923, 'x = y = 0  /  z = 0：中央ヨーク上面  /  奥行 104 mm・最下段 1 mm 下降・ROI 中心 38 mm', ha='center', fontsize=12)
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
        ax.axvspan(36.5, 39.5, color='#91cf9c', alpha=.34, zorder=-8)
        ax.axvline(38, color='#237540', lw=1.05, ls=':')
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
            ax.set_ylim((0, max(float(a['magnitude_T'].max()*1000) for a in data.values())*1.08) if row == 0 else (min(float(a['direct_gradient_T_m'].min()) for a in data.values())*1.1,max(float(a['direct_gradient_T_m'].max()) for a in data.values())*1.1))
        else:
            ax.set_ylim((0, max(float(a['magnitude_T'][z>=30].max()*1000) for a in data.values())*1.15) if row == 0 else (min(float(a['direct_gradient_T_m'][z>=30].min()) for a in data.values())*1.15,max(.2,max(float(a['direct_gradient_T_m'][z>=30].max()) for a in data.values())*1.15)))
            v = center['cold']['B_mT'] if row == 0 else center['cold']['direct_gradient_T_m']
            ax.plot(38, v, 'o', color=colors['cold'], ms=5, zorder=10)

axes[0, 0].set_title('全範囲：2-100 mm（全区間 空気）', loc='left', pad=11)
axes[0, 1].set_title('高さ 30-100 mm の拡大', loc='left', pad=11)
axes[0, 0].text(.03, .95, '2-30 mm：要素・次数への依存が大きい\n近傍のピーク／零点は参考値', transform=axes[0, 0].transAxes,
                va='top', fontsize=10, color='#79511b', bbox=dict(facecolor='white', edgecolor='none', alpha=.85, pad=5))
axes[0, 1].annotate(f"z = 38 mm\n|B| = {center['cold']['B_mT']:.5f} mT\n主成分は Bx", xy=(38, center['cold']['B_mT']), xytext=(.57,.64), textcoords='axes fraction',
                    arrowprops=dict(arrowstyle='-', color='#425764'), fontsize=11,
                    bbox=dict(facecolor='white', edgecolor='#c2ced3', boxstyle='round,pad=.5'))
axes[1, 1].annotate(f"z = 38 mm\nd|B|/dz = {center['cold']['direct_gradient_T_m']:.6f} T/m", xy=(38, center['cold']['direct_gradient_T_m']), xytext=(.49,.45), textcoords='axes fraction',
                    arrowprops=dict(arrowstyle='-', color='#425764'), fontsize=11,
                    bbox=dict(facecolor='white', edgecolor='#c2ced3', boxstyle='round,pad=.5'))
axes[1, 1].text(.96, .08, ('30-100 mm：確認点で勾配はすべて負' if all(np.all(a['direct_gradient_T_m'][z>=30]<0) for a in data.values()) else '勾配零点候補は CSV を参照')+'\nROI の軸上範囲：36.5-39.5 mm（緑）',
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
    'root_caution': 'Use stationary_candidates.csv only. Roots are searched within one finite element and exclude jumps. Candidates below30mm have uncertified near-field mesh/order accuracy. Inspect actual candidate locations and p4/p5 agreement before interpreting them.',
    'gradient_sign_above_30': {k: {'minimum_T_m': float(np.min(data[k]['direct_gradient_T_m'][z >= 30])), 'maximum_T_m': float(np.max(data[k]['direct_gradient_T_m'][z >= 30]))} for k in data},
    'volume_fit_gradient': {k: evaluation['datasets'][k]['volume_ROI_fit_gradient_T_m'] for k in data},
    'new_FEM_solves': 0, 'new_meshes': 0, 'new_optimization_iterations': 0,
    'original_sources_unchanged': True,
}
(ROOT / 'method_and_source.json').write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

readme = f"""# ROI38設計の中心Z軸磁場・勾配

source: `{evaluation['source_run']}` / 採用候補 `{evaluation['selected_candidate']}`
保存された独立cold p4場を主結果、同設計のp5場を精度比較に使用。新規求解なし。

## 中心z=38 mm
|指標|cold p4|p5|
|---|---:|---:|
|磁場強度 mT|{center['cold']['B_mT']:.10f}|{center['p5']['B_mT']:.10f}|
|磁場強度のz微分 T/m|{center['cold']['direct_gradient_T_m']:.10f}|{center['p5']['direct_gradient_T_m']:.10f}|
|Bx mT|{center['cold']['Bxyz_mT'][0]:.10f}|{center['p5']['Bxyz_mT'][0]:.10f}|
|By mT|{center['cold']['Bxyz_mT'][1]:.10f}|{center['p5']['Bxyz_mT'][1]:.10f}|
|Bz mT|{center['cold']['Bxyz_mT'][2]:.10f}|{center['p5']['Bxyz_mT'][2]:.10f}|

主成分Bxと磁場強度を区別。Z軸上で評価することはBzを評価することではない。
ROI体積フィットの3D傾斜とは別の局所微分。

## 手法と精度
z=0は中央ヨーク上面、x=y=0。z=2-100 mmを0.05 mm刻みで評価。
形状および7921点の材料検査で、差分余白1.5-100.5 mmまで空気であることを確認。
空気中のB=-mu0 grad(phi)、dB/dz=-mu0 Hessian(phi)[:,z]から要素内で直接微分。
5点中心差分のh=0.025/0.05/0.1/0.2 mmと比較。同一要素内の6点でh=0.0001 mmも比較。
H1有限要素場のBとHessianは要素境界で跳び得るため、図では要素境界を接続しない。
2-30 mmの最大p4/p5差は磁場{comparisons[0]['p4_p5_max_abs_delta_B_mT']:.6g} mT、勾配{comparisons[0]['p4_p5_max_abs_delta_direct_gradient_T_m']:.6g} T/m。
30-100 mmの最大差は磁場{comparisons[1]['p4_p5_max_abs_delta_B_mT']:.6g} mT、勾配{comparisons[1]['p4_p5_max_abs_delta_direct_gradient_T_m']:.6g} T/m。
ROI軸上36.5-39.5 mmの最大差は磁場{comparisons[2]['p4_p5_max_abs_delta_B_mT']:.6g} mT、勾配{comparisons[2]['p4_p5_max_abs_delta_direct_gradient_T_m']:.6g} T/m。
近傍の曲線・ピーク・零点候補は専用メッシュ精度検証を行っておらず、確定値と扱わない。
零点は同一要素内の直接微分に限定し、跳びを跨ぐ符号反転を除外。候補はstationary_candidates.csvに保存。

## 成果物
center_axis_field_gradient.png: 2段グラフ、全範囲と30-100 mm拡大。
center_axis_field_gradient.csv: 全成分、磁場強度、直接微分、複数刻み差分、要素番号。
method_and_source.json: ソースのSHA256、数値、手法、比較の詳細。
"""
(ROOT / 'README_ja.md').write_text(readme, encoding='utf-8')
manifest = []
for name in ('center_axis_field_gradient.png', 'center_axis_field_gradient.csv', 'stationary_candidates.csv', 'method_and_source.json', 'README_ja.md', 'evaluate_axis.py', 'axis_features.py', 'make_deliverables.py'):
    p = ROOT / name
    manifest.append({'name': name, 'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
(ROOT / 'deliverable_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'outputs': manifest[:5], 'center': center, 'comparisons': comparisons}, indent=2))
