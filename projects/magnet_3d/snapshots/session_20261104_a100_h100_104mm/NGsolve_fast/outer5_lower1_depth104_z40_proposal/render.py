"""Single proposal plate from actual CAD boundary and initial prism data; no fields."""
import ast,csv,hashlib,json
from pathlib import Path
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.patches import Patch,Rectangle
from matplotlib import font_manager
P=Path(__file__).resolve().parents[1];R=P/'runs/proposal_outer5_lower1_depth104_z40_20261103_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
font='C:/Windows/Fonts/meiryo.ttc';font_manager.fontManager.addfont(font)
plt.rcParams.update({'font.family':font_manager.FontProperties(fname=font).get_name(),'font.size':11,'axes.unicode_minus':False})
cfg=read(R/'config/case3d.json');proof=read(R/'validation/geometry_proposal.json');surface=dict(np.load(R/'validation/initial_surface.npz'))
colors={'steel':'#8995a1','outer':'#d06569','center':'#4c91cc','near':'#a281c5','ends':'#e5ad56','ROI':'#32a38b'}
# Reuse the tested orthographic per-pixel depth renderer, without its old driver.
path=P/'outer2_lower1_depth62_z40_design/render_geometry.py'
tree=ast.parse(path.read_text(encoding='utf8'));body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('cap_triangles','prism','render')]
ns=dict(np=np,to_rgb=to_rgb,colors=colors,cfg=cfg,Z=40.,HALF=52.,yoke_surface=surface)
exec(compile(ast.Module(body=body,type_ignores=[]),str(path),'exec'),ns)
solids=cfg['layout']['solids'];assert len(solids)==101
fig=plt.figure(figsize=(18,14),facecolor='white');grid=fig.add_gridspec(3,2,height_ratios=[5.0,4.3,3.0],width_ratios=[1.35,1],hspace=.27,wspace=.12,left=.035,right=.975,bottom=.075,top=.90)
fig.text(.035,.972,'外側20 mm磁石を5個／側に拡張する配置案',fontsize=23,weight='bold',color='#183344')
fig.text(.035,.941,'全長104 mm・ROI中心高さ40 mm  |  初期形状の確認用：磁場求解・最適化は未実施',fontsize=13,color='#476171')
ax=fig.add_subplot(grid[:2,0]);img,project=ns['render'](solids,[1.15,-1.7,1.65]);ax.imshow(img);ax.set_axis_off();ax.set_title('全体配置：内側90個＋外側10個＋一体ヨーク',fontsize=15,loc='left')
q=project([[0,0,40]])[0];ax.annotate('楕円体ROI：15 × 10 × 3 mm\n中心 (x, y, z) = (0, 0, 40) mm',xy=q[:2],xytext=(q[0]-50,q[1]-220),fontsize=11,ha='center',arrowprops=dict(arrowstyle='-',color=colors['ROI']),color='#176e5b')
o=np.array([-40,-57,-13]);base=project([o])[0]
for i,label in enumerate(('x','y','z')):
 end=project([o+np.eye(3)[i]*12])[0];ax.annotate('',xy=end[:2],xytext=base[:2],arrowprops=dict(arrowstyle='->',color='#34434f',lw=1.4));ax.text(end[0],end[1],label,fontsize=11)
lo,hi=project([[47,-52,-11],[47,52,-11]])[:,:2];ax.annotate('',xy=lo,xytext=hi,arrowprops=dict(arrowstyle='<->',color='#364f60',lw=1.1));mid=(lo+hi)/2;ax.text(mid[0]+17,mid[1]+18,'奥行 104 mm',fontsize=11,color='#364f60')
ax.text(.02,.045,'XYZ等縮尺の正投影。隠れた面・稜線は深度判定。\nz = 0 は中央ヨーク上面。ROIのみ半透明。',transform=ax.transAxes,fontsize=10,color='#4f5f6b')
ax=fig.add_subplot(grid[0,1]);img,pj=ns['render']([solids[0]],[1.1,-1.65,1.7],show_roi=False);ax.imshow(img);ax.set_axis_off();ax.set_title('ヨークのみ：4か所の上側スリット',fontsize=15,loc='left')
for y in (-31.5,-10.5,10.5,31.5):
 a=pj([[38,y,-8.4]])[0];ax.plot(a[0],a[1],'o',mfc='none',mec='#be7a13',ms=9,mew=1.4)
ax.text(.02,.01,'磁石を非表示にした補助図。中央と底側は連続。\n幅80 mm、底 z = −12 mm、スリット床 z = −9 mm。',transform=ax.transAxes,fontsize=10,color='#4f5f6b')
ax=fig.add_subplot(grid[1,1]);a=np.deg2rad(cfg['outer_angles_deg'][0]);xi=40-20*np.cos(a);za=-20*np.sin(a);top=za*(30-xi)/(40-xi)
yy=np.linspace(-38,-25,1301);zz=np.where((yy>-32)&(yy<-31),-9,top)
ax.fill_between(yy,-12,zz,color=colors['steel'],alpha=.85);ax.plot(yy,zz,color='#334654');ax.plot([-38,-25],[-12,-12],color='#334654')
ax.fill_between([-32,-31],[-9,-9],[1,1],color='#f7d979',alpha=.38)
ax.annotate('',xy=(-32,.15),xytext=(-31,.15),arrowprops=dict(arrowstyle='<->',color='#b07418'));ax.text(-31.5,.6,'1 mm',ha='center',fontsize=11,color='#a56b13')
ax.annotate('',xy=(-31.5,-9),xytext=(-31.5,-12),arrowprops=dict(arrowstyle='<->',color='#243b4c'));ax.text(-30.6,-10.7,'底部 3 mm\n連続した鋼材',fontsize=11)
ax.text(-36.5,-5.8,'鋼材',fontsize=12,color='#243b4c');ax.text(-30,-5.8,'鋼材',fontsize=12,color='#243b4c')
ax.set(xlim=(-38,-25),ylim=(-12.8,1.7),xlabel='奥行 y [mm]',ylabel='高さ z [mm]',title='スリット拡大：x = 30 mm の実形状断面');ax.set_aspect('equal',adjustable='box');ax.grid(alpha=.15)
ax=fig.add_subplot(grid[2,:]);ax.set_xlim(-60,60);ax.set_ylim(-.8,8.2);ax.axis('off')
outer=[(-52,-32),(-31,-11),(-10,10),(11,31),(32,52)];inner=[(-52+i*21.1,-52+i*21.1+19.6) for i in range(5)]
groups=['ends','near','center','near','ends'];alphas=['端ペア α1','隣接ペア α2','中央 α3','隣接ペア α2','端ペア α1']
for i,((lo,hi),(il,ih)) in enumerate(zip(outer,inner)):
 ax.add_patch(Rectangle((lo,4),hi-lo,1.45,facecolor=colors['outer'],edgecolor='#7c3437',lw=.8));ax.text((lo+hi)/2,4.73,alphas[i]+'\n20 mm',ha='center',va='center',fontsize=10,color='white')
 ax.add_patch(Rectangle((il,1),ih-il,1.45,facecolor=colors[groups[i]],edgecolor='#526575',lw=.8));ax.text((il+ih)/2,1.73,'19.6 mm',ha='center',va='center',fontsize=11)
ax.annotate('',xy=(-52,7),xytext=(52,7),arrowprops=dict(arrowstyle='<->',color='#294657'));ax.text(0,7.25,'104 mm',ha='center',fontsize=12)
ax.text(-59,4.7,'外側\n各側5個',va='center',fontsize=10);ax.text(-59,1.7,'内側\n各列5個',va='center',fontsize=10)
for i in range(4):
 lo=outer[i][1];hi=outer[i+1][0];ax.annotate('1',xy=((lo+hi)/2,4),xytext=((lo+hi)/2,3.1),ha='center',fontsize=9,arrowprops=dict(arrowstyle='-',color='#777'))
 lo=inner[i][1];hi=inner[i+1][0];ax.annotate('1.5',xy=((lo+hi)/2,1),xytext=((lo+hi)/2,-.25),ha='center',fontsize=9,arrowprops=dict(arrowstyle='-',color='#777'))
ax.text(59,6.0,'寸法：mm\n奥行方向の寸法図\n断面寸法は模式',ha='right',va='center',fontsize=10,color='#526575')
legend=[Patch(facecolor=colors[k],label=v) for k,v in [('outer','外側20 mm角'),('ends','内側：端ペア'),('near','内側：隣接ペア'),('center','内側：中央'),('steel','ヨーク'),('ROI','ROI')]]
fig.legend(handles=legend,loc='lower center',ncol=6,frameon=False,bbox_to_anchor=(.5,.047),fontsize=11)
fig.text(.035,.025,'初期外角：α1 = α2 = α3 = 13.392341459°（左右鏡映・前後共有）  |  内側27角＋外側3角＝30変数',fontsize=11)
fig.text(.035,.007,f'初期最小非接触間隙 {proof["initial_minimum_all_noncontact_certificate_mm"]:.6f} mm（下限0.5 mm）。下段20個は1 mm下降済み。加工性・磁場性能は未認証。',fontsize=10,color='#526575')
target=R/'output/geometry_proposal_104mm.png';fig.savefig(target,dpi=190);plt.close(fig)
with (R/'output/initial_angles.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['variable_0based','name','angle_rad','angle_deg'])
 for i,value in enumerate(cfg['angles_rad']):w.writerow([i,f'inner_pair{i//3+1}_{("center","near","end")[i%3]}' if i<27 else ('outer_end_pair','outer_near_pair','outer_center')[i-27],value,np.rad2deg(value)])
meta=dict(source='config/case3d.json',source_sha256=hashlib.sha256((R/'config/case3d.json').read_bytes()).hexdigest(),actual_CAD_yoke_surface=True,projection='orthographic equal XYZ scale with per-pixel depth test',magnet_count=100,variables=30,outer_initial_angles_deg=cfg['outer_angles_deg'],status='proposal_only_awaiting_user_review',new_field_solves=0,output=str(target))
(R/'output/geometry_proposal_metadata.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8');print(json.dumps(meta))
