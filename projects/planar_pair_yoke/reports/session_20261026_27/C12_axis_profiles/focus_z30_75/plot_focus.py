"""Additional display of existing C12 axis data; no field evaluation or solve."""
from pathlib import Path
import hashlib,json
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(__file__).resolve().parent
sources=[ROOT/n for n in ['plot_axis.py','axis_data.npz','verification.json','C12_axis_profile_full.png','C12_axis_profile_ROI.png','C12_axis_profiles.pdf','focus_pm15/C12_axis_profile_ROI_pm15mm.png','focus_pm15/C12_axis_profile_ROI_pm15mm.pdf']]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before={str(p):sha(p) for p in sources}
# Load only definitions from the already verified plotting script, excluding its output-writing block.
code=(ROOT/'plot_axis.py').read_text(encoding='utf-8').split('\nwith PdfPages(')[0]
ns={'__file__':str(ROOT/'plot_axis.py'),'__name__':'c12_plot_definitions'}
exec(compile(code,str(ROOT/'plot_axis.py'),'exec'),ns)
fig=ns['plot'](True);ax,dx=fig.axes
for a in [ax,dx]:
    for t in list(a.texts):t.remove()
    a.set_xlim(30,75);a.set_xticks(np.arange(30,76,5))
ax.set_ylim(20,155);ax.set_yticks(np.arange(20,151,20))
dx.set_ylim(-25,2);dx.set_yticks(np.arange(-25,3,5))
h,l=dx.get_legend_handles_labels();dx.legend([h[i] for i in [1,2,3]],[l[i] for i in [1,2,3]],loc='lower right',fontsize=9,framealpha=.93,edgecolor='#d5dce3')
center=ns['center'];dcenter=ns['der_center'];z=ns['z'];mask=(z>=30)&(z<=75)
ax.annotate(f'ROI中心 {center:.6f} mT',xy=(60,center),xytext=(61.0,73),fontsize=11,arrowprops={'arrowstyle':'-','color':ns['colors']['B']})
dx.annotate(f'中心の局所微分 {dcenter:.6f} T/m',xy=(60,dcenter),xytext=(49,-8),fontsize=10.5,arrowprops={'arrowstyle':'-','color':ns['colors']['B']})
fig._suptitle.set_text('C12 | z = 30-75 mm の軸上プロファイル')
diff=float(np.max(abs(ns['der'][1,mask]-ns['der'][2,mask])))
for t in fig.texts:
    if '保存解の読出し' in t.get_text():t.set_text('表示範囲30-75 mm（ROI中心60 mm）。標本間隔0.025 mm、既存保存データを使用。')
    if 'ヨーク近傍' in t.get_text():t.set_text(f'表示範囲内の差分幅変更による最大差：{diff:.3g} T/m。空気中のみ、外挿・再求解なし。')
png=OUT/'C12_axis_profile_z30_75mm.png';pdf=OUT/'C12_axis_profile_z30_75mm.pdf'
fig.savefig(png,dpi=220);fig.savefig(pdf)
assert list(ax.get_xlim())==[30.0,75.0] and list(dx.get_xlim())==[30.0,75.0]
assert all(sha(Path(p))==h for p,h in before.items())
assert png.stat().st_size<10000000 and pdf.stat().st_size<10000000
verification={'case':'C12','ROI_center_z_mm':60,'x_range_mm':[30,75],'B_plot_limits_mT':list(ax.get_ylim()),'gradient_plot_limits_T_per_m':list(dx.get_ylim()),'displayed_B_range_mT':[float(ns['mag'][mask].min()),float(ns['mag'][mask].max())],'displayed_gradient_range_T_per_m':[float(ns['der'][2,mask].min()),float(ns['der'][2,mask].max())],'difference_half_steps_compared_mm':[.1,.05],'max_gradient_difference_in_view_T_per_m':diff,'source_sha256':before,'original_files_unchanged':True,'method':'Additional view only of existing numerical arrays; no field evaluation, FEM solve, optimization, or EC2 action.'}
(OUT/'verification_focus.json').write_text(json.dumps(verification,indent=2),encoding='utf-8')
print(json.dumps(verification,indent=2))
ns['plt'].close(fig)
