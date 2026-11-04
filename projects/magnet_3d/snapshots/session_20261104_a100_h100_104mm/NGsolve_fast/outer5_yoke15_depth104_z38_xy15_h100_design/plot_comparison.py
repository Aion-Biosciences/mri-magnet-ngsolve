"""Compare independently verified endpoints and the new geometry's initial field."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

P = Path(__file__).resolve().parents[1]
R = P / 'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1'
S = json.loads((R / 'output/FINAL_SUMMARY.json').read_text(encoding='utf8'))
rows = S['comparison']
labels = ['12 mm yoke\nPrevious verified', '15 mm yoke\nSame-angle initial', '15 mm yoke\nNew verified']
items = [
    ('total_RMS_ppm', 'Raw RMS (including gradient)', 'ppm'),
    ('residual_RMS_ppm', 'Detrended RMS', 'ppm'),
    ('gradient_norm_T_m', 'Volume-ROI 3D fitted gradient', 'T/m'),
    ('mean_mT', 'Volume mean |B|', 'mT'),
    ('J', 'Composite objective J', 'dimensionless'),
    ('minimum_gap_mm', 'Minimum noncontact gap', 'mm'),
]
fig, axs = plt.subplots(2, 3, figsize=(14, 8.2), layout='constrained')
for ax, (key, title, unit) in zip(axs.flat, items):
    vals = [q[key] for q in rows]
    bars = ax.bar(labels, vals, color=['#6c8198', '#dfb565', '#167e7b'], width=.6)
    ax.bar_label(bars, labels=[f'{v:.4g}' for v in vals], padding=4, fontsize=10)
    upper = max(vals) * 1.23
    if key == 'mean_mT':
        ax.axhline(28, color='#8b3445', ls='--', lw=1, label='Constraint: 28 mT')
        ax.legend(frameon=False, fontsize=9)
    if key == 'minimum_gap_mm':
        ax.axhline(.5, color='#8b3445', ls='--', lw=1, label='Constraint: 0.5 mm')
        ax.legend(frameon=False, fontsize=9)
    ax.set(title=title, ylabel=unit, ylim=(0, upper))
    ax.grid(axis='y', alpha=.2)
    ax.set_axisbelow(True)
    ax.tick_params(axis='x', labelsize=9)
fig.suptitle('Yoke thickness and angle-range extension | matched p4 accuracy and ROI\n'
             '104 mm assembly; ROI center z = 38 mm; ellipsoid 15 x 15 x 3 mm', fontsize=15)
fig.supxlabel('Old -> initial: yoke/slit geometry effect at identical angles.  Initial -> final: optimization.\n'
              'Final improvement includes expanded angle bounds and additional search; strict optimality is not certified.', fontsize=10)
fig.savefig(R / 'output/yoke_thickness_comparison.png', dpi=180)
plt.close(fig)
print(json.dumps({'comparison_plot': str(R / 'output/yoke_thickness_comparison.png'), 'new_solves': 0}))
