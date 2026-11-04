"""Scientific geometry comparison; uses saved exact polygons, no field solves."""
import copy,json,sys
from pathlib import Path
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1';S=P/'runs/opt_outer3_slit_depth62_z32_20261102_v1'
sys.path.insert(0,str(R/'code'))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
initial=read(R/'config/case3d.json');final=read(R/'results/endpoint_cold/case3d.json')
old=copy.deepcopy(initial)
for q in old['layout']['solids'][1:]:
 if q.get('parent_index') in (0,1,4,5):
  q['vertices_mm']=[[x,z+1.] for x,z in q['vertices_mm']]
fig,axs=plt.subplots(1,3,figsize=(15,5),layout='constrained')
for ax,(label,cfg) in zip(axs,[('Original positions / original angles',old),('Lowered1mm / same original angles',initial),('Lowered1mm / adopted angles',final)]):
 ax.axhspan(-2,0,color='#89929a');ax.axhline(0,color='black',lw=1)
 for q in cfg['layout']['solids'][1:]:
  if not q.get('segment')=='center':continue
  chosen=q['parent_index'] in (0,1,4,5)
  ax.add_patch(Polygon(q['vertices_mm'],closed=True,facecolor='#e78042' if chosen else '#bed2e6',edgecolor='black',lw=1.2))
  if chosen:ax.plot(*np.mean(q['vertices_mm'],axis=0),'k.',ms=4)
 ax.set(xlim=(-23,23),ylim=(-2,24),xlabel='x [mm]',ylabel='z [mm]',title=label);ax.set_aspect('equal');ax.grid(alpha=.2)
fig.suptitle('Exact central y=0 section | orange: only four lowest5mm prisms move; all five depth segments share -1mm shift\nOther inner centers unchanged; all-angle guaranteed yoke clearance >=0.964466mm')
fig.savefig(R/'output/lower_row_detail.png',dpi=180);plt.close(fig)
