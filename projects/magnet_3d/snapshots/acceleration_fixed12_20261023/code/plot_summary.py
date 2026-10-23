"""Plot existing timing results only; no numerical solve."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json,time
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];t=time.perf_counter()
r=json.loads((ROOT/'results/summary.json').read_text());out=ROOT/'figures';out.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,axes=plt.subplots(1,3,figsize=(16,5.8),gridspec_kw={'width_ratios':[1.3,1.05,1]})
f=r['forward'];left=np.zeros(3);colors=['#318b9a','#6455a4','#d4912d']
for j,(key,label) in enumerate([('residual_s','Residual'),('tangent_and_preconditioner_s','Tangent + preconditioner'),('linear_CG_s','Krylov solve')]):
    values=[d[key] for d in f];axes[0].barh(np.arange(3),values,left=left,color=colors[j],label=label);left+=values
for i,v in enumerate(left):axes[0].text(v+3,i,f'{v:.2f} s',va='center',fontsize=10)
axes[0].set_yticks(range(3),['Original saved cold','Split, strict cold','Split + reuse + inexact']);axes[0].invert_yaxis();axes[0].set_xlim(0,290)
axes[0].set_xlabel('Common computation time [s]');axes[0].set_title('A  Cold FP64 forward solve',loc='left',weight='bold');axes[0].legend(loc='lower right',fontsize=8)
names=['Split residual','Split tangent\n(matrix only)','Split tangent\n+ BDDC','State adjoint']
selected=[r['threads'][i] for i in [1,3,4,6]];yy=np.arange(4)
axes[1].barh(yy-.17,[v['threads1_s'] for v in selected],height=.32,label='1 thread',color='#a9b7c7')
axes[1].barh(yy+.17,[v['threads8_s'] for v in selected],height=.32,label='8 threads',color='#31566f')
axes[1].set_yticks(yy,names);axes[1].invert_yaxis();axes[1].set_xlabel('One kernel / solve [s]');axes[1].set_title('B  Same saved state and RHS',loc='left',weight='bold');axes[1].legend(fontsize=8)
axes[2].axis('off');axes[2].set_title('C  Accuracy and scope',loc='left',weight='bold')
txt=(f"498,093 DOF / H1 p4 / 46,462 tets\n8 threads; same fixed 60 mm geometry\n\n"
     f"Best cold: 8 Newton, 317 CG iterations\nBDDC rebuilds: 8 → 4\nOriginal residual: 1.63 × 10⁻¹⁵\nMaximum ROI component difference:\n1.68 × 10⁻¹⁵ T\nCV difference: 6.36 × 10⁻¹⁰ ppm\n\n"
     f"Compute-only improvement: {r['best_new_common_compute_speedup_vs_saved']:.2f}×\nNew Python total: 67.88 s\nPeak RSS / private: 3.16 / 9.40 GiB\n\n"
     "No optimization or GPU execution.\nCentral-section objective only.\nTotals have different diagnostics/setup;\nchart compares common computation.\nSingle trials with background CPU load.")
axes[2].text(0,.97,txt,va='top',ha='left',transform=axes[2].transAxes,fontsize=10,linespacing=1.45)
fig.suptitle('Fixed 3D magnetic evaluator — local CPU acceleration',fontsize=17,weight='bold',x=.04,ha='left')
fig.subplots_adjust(top=.84,left=.13,right=.97,bottom=.13,wspace=.65)
fig.savefig(out/'acceleration_summary.png',dpi=160,facecolor='white')
fig.savefig(out/'acceleration_summary.pdf',facecolor='white')
plt.close(fig)
(ROOT/'results/figure_timing.json').write_text(json.dumps({'plot_and_save_s':time.perf_counter()-t,'scope':'Read existing results and plot; no field solve or field resampling'},indent=2)+'\n')
print('Saved timing PNG and PDF.')
