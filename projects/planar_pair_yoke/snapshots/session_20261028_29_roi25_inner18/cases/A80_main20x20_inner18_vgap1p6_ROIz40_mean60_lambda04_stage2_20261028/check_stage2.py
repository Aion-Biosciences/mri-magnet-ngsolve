from pathlib import Path
import sys,json,math,datetime
import numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from case_spec import *
c=read_case();a=c['angles']['initial_deg_left_to_right'];plan=layout(c,a)
assert abs(signed_gap(rectangle(0,0,1,1),rectangle(1.5,0,2.5,1))-.5)<1e-12
assert signed_gap(rectangle(0,0,1,1),rectangle(.5,0,1.5,1))<0
bad=[45.]*18
for p in c['symmetry']['pairs']:bad[p['left_index_0based']]=-45.
assert min(r['distance_mm'] for r in gap_records(c,bad))<0
try:layout(c,bad)
except ValueError:pass
else:raise AssertionError('FEM gate must reject overlapping squares')
from monitor import State
st=State(R,'initial','smoke',60)
st.ingest(dict(event='evaluation_complete',utc='2026-10-28T00:00:00+00:00',current={'mean_mT':66},best_feasible={'mean_mT':66}))
st.ingest(dict(event='evaluation_started',evaluation=2));assert st.data['measurements']['current'] is None
st.ingest(dict(event='solver_iteration',Newton_iteration=3,relative_residual=1e-6));assert st.data['progress']['Newton_iteration']==3
out=dict(passed=True,checks=['signed gap separated/overlap','mirror mapping','initial gap0.5','invalid squares rejected before FEM','progress clears stale metrics','Newton progress independent heartbeat'],minimum_gap_mm=plan['minimum_inner_clearance_mm'],UTC=datetime.datetime.now(datetime.timezone.utc).isoformat())
(R/'results/small_tests.json').write_text(json.dumps(out,indent=2))
(R/'results/initial_geometry.json').write_text(json.dumps(plan,indent=2))
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
plt.rcParams['font.family']='Meiryo'
fig,axs=plt.subplots(1,2,figsize=(15,7),gridspec_kw={'width_ratios':[1,1]})
for ax in axs:
 for i,s in enumerate(plan['solids']):
  p=np.array(s['vertices_mm']);ax.add_patch(Polygon(p,fc='#d8dce0' if i==0 else '#ffdc9c',ec='#283b4b'))
  if i:
   theta=math.radians([105,255][i-1] if i<3 else a[i-3]);u=np.array([math.cos(theta),math.sin(theta)]);center=p.mean(0);L=7 if i<3 else 1.8
   ax.annotate('',xy=center+u*L/2,xytext=center-u*L/2,arrowprops=dict(arrowstyle='-|>',color='#233a4a'))
   if i>=3:ax.text(*center,f'M{i-2}',fontsize=7,ha='center',va='bottom')
 ax.add_patch(Ellipse((0,40),15,3,fill=False,ec='#ed439b',lw=2));ax.axhline(0,ls=':',color='gray');ax.set_aspect('equal');ax.set_xlabel('x [mm]');ax.set_ylabel('z [mm]');ax.grid(alpha=.15)
axs[0].set(xlim=(-48,48),ylim=(-12,48),title='第二段階 初期配置 / ROI 15×3 mm・中心z40')
axs[1].set(xlim=(-23,23),ylim=(0,24),title='内側18個・中心固定 / 最小実間隙0.50001 mm')
fig.suptitle('磁石本体＋磁化を一体回転・内側強度1固定 / 主磁石20×20 mm・15°固定',fontsize=15)
fig.text(.05,.04,'第一段階からの移行：M3/M4は強度0→1、保存角0°を採用。M2/M5・M8/M11の角度を0.809°・3.814°可行化。\n位置・ヨーク・ROIは不変。確認図は第二段階の計算前初期条件であり最適化結果ではありません。',fontsize=11)
fig.tight_layout(rect=(0,.13,1,.95));fig.savefig(R/'output/initial_geometry.png',dpi=165);plt.close(fig)
print(json.dumps(out))
