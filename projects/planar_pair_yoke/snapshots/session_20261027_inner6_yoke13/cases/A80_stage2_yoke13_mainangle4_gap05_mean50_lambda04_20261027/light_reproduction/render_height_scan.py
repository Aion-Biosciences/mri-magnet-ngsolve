from pathlib import Path
import json,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent
plt.rcParams['font.family']=FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name();plt.rcParams['axes.unicode_minus']=False
fig,axs=plt.subplots(3,1,sharex=True,figsize=(11,10.5));fig.subplots_adjust(left=.13,right=.96,bottom=.13,top=.90,hspace=.12)
for mode,color,label in [('2d','#333333','2D'),('60','#175b9a','3D 奥行60 mm'),('80','#d55b25','3D 奥行80 mm')]:
 d=json.loads((R/f'output/ROI_height_scan_{mode}.json').read_text());rows=d['rows'];x=[r['z_mm'] for r in rows]
 axs[0].plot(x,[r['mean_mT'] for r in rows],color=color,label=label)
 for ax,unit in zip(axs[1:],['ppm','mT']):
  ax.plot(x,[r['residual_RMS_'+unit] for r in rows],color=color,label=label+' 傾斜除去後')
  ax.plot(x,[r['total_RMS_'+unit] for r in rows],color=color,ls='--',alpha=.8,label=label+' 除去前')
for ax in axs:ax.axvline(35,color='#cc4488',ls=':',lw=1.4);ax.grid(alpha=.25);ax.set_xlim(20,50)
axs[0].set_ylabel('ROI 平均 |B| [mT]');axs[0].legend(fontsize=9)
axs[1].set_ylabel('ROI RMS [ppm]');axs[1].legend(fontsize=8,ncol=2)
axs[2].set(ylabel='ROI RMS [mT]',xlabel='ROI 中心高さ z [mm]（中央ヨーク上面＝0）')
fig.suptitle('ヨーク厚13 mmの確定設計：ROI高さを変えた磁場と不均一度',fontsize=15,y=.965)
fig.text(.13,.035,'全幅15×全高3 mm楕円を1 mm刻みで移動し、各高さで平均と一次平面を再計算。\n設計の最適化高さは35 mmのみ。3Dはy=0断面。点線は最適化高さ、破線は一次傾斜を除かないRMS。\nz35近傍以外は局所メッシュが粗い。p3/p4（2Dは基本/細分）の比較値は同梱JSONに保存。',fontsize=9)
fig.savefig(R/'output/ROI_height_scan_comparison.png',dpi=185);plt.close(fig)
