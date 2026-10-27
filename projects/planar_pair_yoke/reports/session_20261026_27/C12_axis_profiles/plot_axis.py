"""Replot independent PNGs and a two-page PDF from axis_data.npz, without NGSolve."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.backends.backend_pdf import PdfPages
OUT=Path(__file__).resolve().parent
font=FontProperties(fname='C:/Windows/Fonts/YuGothM.ttc')
plt.rcParams.update({'font.family':font.get_name(),'font.size':12,'axes.labelsize':13,'axes.titlesize':15,'axes.linewidth':.7,'pdf.fonttype':42,'axes.unicode_minus':False})
q=np.load(OUT/'axis_data.npz');z=q['z_mm'];mag=q['magnitude_T']*1000;der=q['derivative_T_per_m'];beta=q['fit_coefficients_SI']
v=json.loads((OUT/'verification.json').read_text(encoding='utf-8'))
center=v['center_B_mT'];gz=beta[2];der_center=v['center_derivatives_T_per_m']['0.05']
colors={'B':'#176a9b','d':'#176a9b','fit':'#d86d24','roi':'#ee3a99','comparison':'#8c96a2'}
roi=(z>=59)&(z<=61)
def plot(zoom):
    fig,axes=plt.subplots(2,1,figsize=(9.0,10.0),sharex=True,gridspec_kw={'height_ratios':[1,1]})
    fig.subplots_adjust(left=.13,right=.96,bottom=.25,top=.83,hspace=.36)
    ax,dx=axes
    for a in axes:
        a.axvspan(59,61,color=colors['roi'],alpha=.12,lw=0,label='ROI の z 範囲：59-61 mm')
        a.axvline(60,color=colors['roi'],lw=.9,alpha=.7,linestyle=':')
        a.grid(True,color='#dde3e9',linewidth=.7);a.set_axisbelow(True)
        a.spines[['top','right']].set_visible(False)
    ax.plot(z,mag,color=colors['B'],lw=1.8,label='中心軸 x=0 の |B|')
    ax.plot(z[roi],1000*(beta[0]+beta[2]*(z[roi]-60)*.001),color=colors['fit'],ls='--',lw=2,label='ROI 面積重み付き一次フィット（x=0）')
    ax.scatter([60],[center],s=28,color=colors['B'],zorder=5)
    ax.set_ylabel('磁束密度 |B| [mT]')
    ax.set_title('磁束密度の軸上分布',loc='left',pad=12)
    dx.plot(z,der[2],color=colors['d'],lw=1.7,label='局所微分 d|B|/dz（中央差分 ±0.05 mm）')
    dx.plot(z,der[1],color=colors['comparison'],ls=':',lw=1.1,alpha=.85,label='差分幅の比較：±0.10 mm')
    dx.axhline(gz,color=colors['fit'],ls='--',lw=1.7,label=f'ROI 全体の一次フィット gz = {gz:.6f} T/m')
    dx.scatter([60],[der_center],s=28,color=colors['d'],zorder=5)
    dx.set_ylabel('符号付き傾斜 d|B|/dz [T/m]')
    dx.set_xlabel('鉄ヨーク上面からの z [mm]（中心軸 x=0）')
    dx.set_title('局所的な z 微分と ROI 全体の一次傾斜',loc='left',pad=12)
    for a in axes:
        handles,labels=a.get_legend_handles_labels()
        if a is ax: order=[1,2,0]
        else: order=[1,2,3]
        a.legend([handles[i] for i in order],[labels[i] for i in order],loc='upper right',fontsize=9,framealpha=.93,edgecolor='#d5dce3')
    if zoom:
        ax.set_xlim(58,62);ax.set_ylim(38.2,42.9)
        dx.set_ylim(-.8005,-.763)
        ax.annotate(f'中心値 {center:.6f} mT',xy=(60,center),xytext=(60.35,40.55),fontsize=11,arrowprops={'arrowstyle':'-','color':colors['B']})
        dx.annotate(f'中心の局所微分 {der_center:.6f} T/m',xy=(60,der_center),xytext=(58.12,-.779),fontsize=10.5,arrowprops={'arrowstyle':'-','color':colors['B']})
        title='C12 | ROI 近傍の中心軸プロファイル'
    else:
        ax.set_xlim(0,76);ax.set_ylim(0,405);dx.set_ylim(-43,72)
        ax.annotate(f'ROI 中心\n{center:.6f} mT',xy=(60,center),xytext=(60,110),ha='center',fontsize=11,arrowprops={'arrowstyle':'-','color':colors['B']})
        title='C12 | 中心軸の磁束密度と z 方向の傾斜'
    fig.suptitle(title,x=.13,y=.97,ha='left',fontsize=18,fontweight='bold')
    fig.text(.13,.916,'内側32個 / 主磁石20×20 mm・外向き10° / ROI：高さ60 mm、全幅10×全高2 mm',fontsize=10.5)
    fig.text(.13,.884,'一次傾斜重み0.1 / ROI平均40 mT以上 / 最終検証済み・平均磁場補正後の解',fontsize=10.5)
    fig.text(.13,.16,f'ROI平均 {v["ROI_mean_B_mT"]:.6f} mT  |  中心局所微分 {der_center:.6f} T/m  |  面積フィット gz {gz:.6f} T/m',fontsize=10)
    fig.text(.13,.125,'青：中心軸の局所値。橙：ROI全体で求めた一次平面をx=0で評価。両者は別の量です。',fontsize=10)
    fig.text(.13,.095,'±0.10→±0.05 mmの差分幅変更によるROI内の最大差：5.55e-6 T/m。材料を跨ぐ差分は不使用。',fontsize=9.6)
    fig.text(.13,.065,'保存解の読出し：範囲0.25-76 mm、標本間隔0.025 mm。外挿・平滑化・再最適化なし。',fontsize=9.5)
    fig.text(.13,.035,'ヨーク近傍 z≈3.6 mmでは差分幅依存が残ります（上記幅変更の最大差0.311 T/m）。',fontsize=9.5)
    return fig
with PdfPages(OUT/'C12_axis_profiles.pdf') as pdf:
    for zoom,name in [(False,'C12_axis_profile_full'),(True,'C12_axis_profile_ROI')]:
        f=plot(zoom);f.savefig(OUT/(name+'.png'),dpi=220);pdf.savefig(f);plt.close(f)
print('Created 2 PNGs and two-page PDF')
