from pathlib import Path
import sys,json,numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from case_spec import layout
c=json.loads((R/'config/case.json').read_text());p=layout(c);plt.rcParams.update({'font.family':'Meiryo','axes.unicode_minus':False})
f,a=plt.subplots(figsize=(12,9));f.subplots_adjust(top=.76,bottom=.12,left=.08,right=.95)
for i,s in enumerate(p['solids']):
 v=np.array(s['vertices_mm']);a.add_patch(Polygon(v,facecolor='#c8cdd2' if i==0 else '#ffd191',edgecolor='#183950',linewidth=1.2))
 if i:
  th=np.deg2rad(c['magnet']['main_magnetization_angles_deg'][i-1] if i<3 else c['angles']['initial_deg_left_to_right'][i-3]);u=np.array([np.cos(th),np.sin(th)]);q=v.mean(0);L=7 if i<3 else 2
  a.annotate('',xy=q+L/2*u,xytext=q-L/2*u,arrowprops=dict(arrowstyle='-|>',color='#183950',lw=1.2))
  if i>=3:a.text(q[0],q[1]+3.8,'M'+str(i-2),ha='center',fontsize=7)
a.plot([-40,40],[-10,-10],ls='--',color='#b44d53',lw=1,label='旧底面 z=−10')
a.axhline(0,color='#768592',lw=.8,ls=':')
a.add_patch(Ellipse((0,40),15,3,fill=False,edgecolor='#ed388b',lw=2));a.text(0,43,'ROI 15×3 mm / 中心 z40',ha='center',color='#b91b66')
a.set(xlim=(-52,52),ylim=(-15,51),aspect='equal',xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面=0）')
a.legend(loc='upper left',fontsize=9)
f.suptitle('第二段階：内側9対称角＋主磁石対称角 / 初期条件',fontsize=17,y=.97)
f.text(.08,.91,'主磁石20×20 mm / 初期外角15° → 変数7～26.743684°\nヨーク中央厚12 mm・上面固定、下面を2 mm下降 / 初期全幅90.352762 mm',fontsize=11)
f.text(.08,.825,'全磁石強度1固定・内側中心固定・前ケース最終角を継承\nROI平均下限60 mT、λ0.4、候補ごとの実形状間隙≥0.5 mm',fontsize=11)
f.text(.08,.035,'配置確認図（新ケースのFEM結果ではありません）。初期最小間隙0.50000028 mm。\n外角上限で外端残厚3 mm・全幅98 mm。新たな全幅制約は追加していません。',fontsize=9)
f.savefig(R/'output/initial_geometry.png',dpi=160);plt.close(f)
print('Initial geometry PNG saved')
