"""Dimensioned cross-sections from proposal geometry, no field calculation."""
from pathlib import Path
import json,math,csv,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse,Arc
from matplotlib.font_manager import FontProperties

R=Path(__file__).resolve().parents[1];O=R/'output'
cfg=json.loads((R/'config/proposal_case3d.json').read_text(encoding='utf8'))
old=json.loads((R/'source/baseline_case3d.json').read_text(encoding='utf8'))
checks=json.loads((R/'validation/analytic_geometry.json').read_text())
font=Path('C:/Windows/Fonts/meiryo.ttc')
if font.exists():plt.rcParams['font.family']=FontProperties(fname=str(font)).get_name()
plt.rcParams.update({'font.size':12,'axes.unicode_minus':False,'savefig.facecolor':'#f7f9fc'})
colors={'steel':'#91a7bd','outer':'#de7670','inner':'#f3be6b','inner3':'#91cfaa'}

def yoke_poly(case):
    steel=next(s for s in case['layout']['solids'] if s['name']=='steel')
    parts=steel['parts'];a=parts[1]['alpha_rad'];t=parts[1]['thickness_mm'];beta=np.arcsin(t/30)
    arc=np.linspace(a,beta,100)
    right=np.c_[20+30*np.cos(arc),-30*np.sin(arc)]
    return np.vstack([[-20,0],[20,0],right,[[-20-30*np.cos(beta),-t]],right[::-1]*[-1,1]])

def visible(case,y):return [s for s in case['layout']['solids'] if s['name']!='steel' and s['y_interval_mm'][0]<=y<=s['y_interval_mm'][1]]

def draw(ax,y,full=False):
    ax.set_facecolor('white')
    ax.add_patch(Polygon(yoke_poly(cfg),closed=True,facecolor=colors['steel'],edgecolor='#243951',lw=1.5,zorder=1))
    if full:
        ax.plot([-20,20],[-10,-10],ls='--',color='#5d6876',lw=1.2,zorder=3)
        ax.fill_between([-20,20],-11.5,-10,color='#c5d2df',hatch='////',edgecolor='#879aac',lw=0,zorder=2)
        for d in visible(old,y):
            if d['name'].startswith('outer'):
                ax.add_patch(Polygon(d['vertices_mm'],closed=True,fill=False,edgecolor='#606b78',lw=1.3,ls='--',zorder=5))
    for d in visible(cfg,y):
        n=d['name'];p=np.asarray(d['vertices_mm']);isouter=n.startswith('outer')
        color=colors['outer'] if isouter else colors['inner3'] if n.startswith('inner3') else colors['inner']
        ax.add_patch(Polygon(p,closed=True,facecolor=color,edgecolor='#263c52',lw=1.35,zorder=4))
        B=np.asarray(cfg['magnets'][n]['Br_xyz_T'])[[0,2]];u=B/np.linalg.norm(B)
        center=p.mean(axis=0);length=7 if isouter else (2.0 if n.startswith('inner3') else 3.2)
        start=center-u*length/2
        ax.annotate('',xy=start+u*length,xytext=start,arrowprops=dict(arrowstyle='-|>',mutation_scale=17 if isouter else 11,color='#152333',lw=1.6),zorder=6)
    ax.axvline(0,color='#71869a',lw=.8,ls=':');ax.axhline(0,color='#63798c',lw=.7)
    ax.grid(alpha=.15);ax.set_aspect('equal');ax.set_xlabel('x [mm]');ax.set_ylabel('z [mm]')
    if full:
        ax.set_xlim(-59,59);ax.set_ylim(-15,43)
        ax.add_patch(Ellipse((0,36),15,3,facecolor='#b7e4ec',edgecolor='#087e94',lw=2,zorder=7))
        ax.text(0,39.7,'ROI：15 × 15 × 3 mm 楕円体体積',ha='center',color='#006f86',fontsize=13)
        ax.annotate('',xy=(0,36),xytext=(0,0),arrowprops=dict(arrowstyle='<->',color='#3d586c',lw=1),zorder=8)
        ax.plot(0,36,'o',ms=3,color='#087e94',zorder=9)
        ax.text(1,29.5,'中心 z = 36 mm',color='#3d586c',fontsize=11)
        ax.text(-42,23.5,'外側：13° → 16°（案）',ha='center',fontsize=13,color='#8c3335')
        ax.text(40,23.5,'N35H\n30 × 20 × 70 mm',ha='center',fontsize=12,color='#8c3335')
        ax.annotate('',xy=(-7,0),xytext=(-7,-11.5),arrowprops=dict(arrowstyle='<->',lw=1.1,color='#233d54'))
        ax.text(-5.7,-7.2,'厚さ 11.5 mm',fontsize=11,color='#233d54')
        ax.text(-19,-13.5,'下面のみ −10 → −11.5 mm',fontsize=10,color='#233d54')
        ax.annotate('全内側磁石：上へ 0.5 mm\n横位置・磁化角は前回採用解を維持',
                    xy=(-11.8091965,19.75),xytext=(-28,31),ha='center',fontsize=10,
                    arrowprops=dict(arrowstyle='->',color='#46637a'),color='#233d54')
        x=20+30*np.cos(np.deg2rad(16));z=-30*np.sin(np.deg2rad(16))
        ax.annotate('端部残厚 3.231 mm',xy=(x,-9.8),xytext=(40,-13.5),ha='center',fontsize=10,
                    arrowprops=dict(arrowstyle='->',color='#233d54'),color='#233d54',zorder=10)
        for sign in [-1,1]:ax.plot(sign*20,0,'o',ms=4,color='#102b42',zorder=9)
    else:
        ax.set_xlim(-25,25);ax.set_ylim(.1,25)

fig=plt.figure(figsize=(16,12.6),facecolor='#f7f9fc')
gs=fig.add_gridspec(2,2,height_ratios=[2.25,1.15],left=.065,right=.975,bottom=.13,top=.87,hspace=.25,wspace=.17)
ax=fig.add_subplot(gs[0,:]);draw(ax,0,True);ax.set_title('中央断面  y = 0 mm（全体）',loc='left',fontsize=14,pad=9)
for slot,y,label in [(gs[1,0],14.5,'隣接ペア'),(gs[1,1],29.,'端ペア')]:
    ax=fig.add_subplot(slot);draw(ax,y);ax.set_title(f'内側拡大：{label}  y = {y:g} mm',loc='left',fontsize=13,pad=8)
fig.text(.065,.962,'ヨーク増厚・外側傾斜・内側上方シフト案',fontsize=24,weight='bold',color='#182f46')
fig.text(.065,.918,'厚さ 10 → 11.5 mm ｜ 外側 13 → 16°（仮案）｜ 内側全80個 +z 0.5 mm ｜ 奥行70 mm',fontsize=13,color='#466079')
fig.text(.065,.080,'橙：5 mm角 N40　緑：3 mm角 N40　赤：外側 N35H　矢印：磁化方向　灰破線：変更前外側形状',fontsize=11,color='#344f67')
fig.text(.065,.051,'全回転角での隙間下限：内側同士 0.529 mm ／ 内側–ヨーク 1.014 mm ／ 内側–外側 1.660 mm',fontsize=11,color='#344f67')
fig.text(.065,.022,'形状検討図：磁場求解・再最適化は未実施。外側16°固定を提案。内側の横位置は13°傾斜相当の前回配置を維持。',fontsize=10,color='#5c6e7e')
png=O/'cross_section_proposal.png';pdf=O/'cross_section_proposal.pdf'
fig.savefig(png,dpi=180);fig.savefig(pdf);plt.close(fig)
rows=[]
oldmap={s['name']:s for s in old['layout']['solids']}
for d in cfg['layout']['solids']:
    if d['name'].startswith('inner'):
        n=d['name'];m=cfg['magnets'][n];rows.append(dict(name=n,side_mm=d['section_side_mm'],x_mm=d['center_xz_mm'][0],
            old_z_mm=oldmap[n]['center_xz_mm'][1],new_z_mm=d['center_xz_mm'][1],y_lo_mm=d['y_interval_mm'][0],y_hi_mm=d['y_interval_mm'][1],
            angle_deg=float(np.rad2deg(d['actual_angle_rad'])),Br_x_T=m['Br_xyz_T'][0],Br_z_T=m['Br_xyz_T'][2]))
with (O/'proposed_inner_positions.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print(json.dumps(dict(PNG=str(png),PDF=str(pdf),new_FEM_solves=0,visual_QA_pending=True)))
