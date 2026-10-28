from pathlib import Path
import json,math,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text(encoding='utf8'))
c=load(R/'config/case.json');g=load(R/'preview/geometry_config.json');old=load(R/'reference/source_case.json')
solids=g['solids'];inner=[s for s in solids if s['kind']=='inner'];main=[s for s in solids if s['kind']=='main'];steel=next(s for s in solids if s['kind']=='steel')
def poly(s):return np.array(s['vertices_mm'],float)
def intersects(a,b,tol=1e-10):
 for p in [a,b]:
  e=np.roll(p,-1,axis=0)-p
  for ex,ez in e:
   n=np.array([-ez,ex]);n/=np.linalg.norm(n);aa=a@n;bb=b@n
   if min(aa.max(),bb.max())-max(aa.min(),bb.min())<=tol:return False
 return True
def segment_distance(p,a,b):
 v=b-a;t=np.clip((p-a)@v/(v@v),0,1);return np.linalg.norm(p-a-t*v)
def pd(p,b):return min(segment_distance(p,a,z) for a,z in zip(b,np.roll(b,-1,axis=0)))
def dist(a,b):return 0. if intersects(a,b) else min([pd(p,b) for p in a]+[pd(p,a) for p in b])
records=[]
for i,a in enumerate(solids):
 for j,b in enumerate(solids[:i]):
  intended={a['kind'],b['kind']}=={'steel','main'}
  overlap=intersects(poly(a),poly(b));d=dist(poly(a),poly(b));assert not overlap,(a['id'],b['id'])
  if not intended:assert d>0,(a['id'],b['id'])
  records.append(dict(a=a['id'],b=b['id'],distance_mm=float(d),intended_contact=intended))
vertical=[]
for row in range(2):
 for col in range(6):
  a,b=inner[row*6+col],inner[(row+1)*6+col];gap=dist(poly(a),poly(b));assert abs(gap-1.6)<1e-10
  vertical.append(dict(a=a['id'],b=b['id'],gap_mm=gap))
circles=[]
for i,a in enumerate(inner):
 for j,b in enumerate(inner[:i]):
  circles.append(dict(a=a['id'],b=b['id'],clearance_mm=float(np.linalg.norm(poly(a).mean(0)-poly(b).mean(0))-(a['side_mm']+b['side_mm'])/math.sqrt(2))))
maincircles=[dict(inner=a['id'],main=b['id'],clearance_mm=float(pd(poly(a).mean(0),poly(b))-a['side_mm']/math.sqrt(2))) for a in inner for b in main]
rot=np.array([[math.cos(math.pi/4),-math.sin(math.pi/4)],[math.sin(math.pi/4),math.cos(math.pi/4)]])
aa,bb=poly(inner[0]),poly(inner[6]);ra=(aa-aa.mean(0))@rot.T+aa.mean(0);rb=(bb-bb.mean(0))@rot.T+bb.mean(0)
assert intersects(ra,rb)
report=dict(fixed_shape_overlap=False,fixed_min_noncontact_gap_mm=min(x['distance_mm'] for x in records if not x['intended_contact']),
 min_main_inner_gap_mm=min(dist(poly(a),poly(b)) for a in inner for b in main),min_yoke_inner_gap_mm=min(dist(poly(a),poly(steel)) for a in inner),vertical_gaps=vertical,
 full_independent_rotation_guaranteed=False,circumcircle_min_clearance_mm=min(x['clearance_mm'] for x in circles),main_circumcircle_min_clearance_mm=min(x['clearance_mm'] for x in maincircles),
 explicit_rotation_counterexample=dict(magnet_ids=[inner[0]['id'],inner[6]['id']],angles_deg=[45,45],overlap=True,center_distance_mm=6.6,sum_radii_mm=5*math.sqrt(2)),
 stage2_requirement='Use candidate-specific polygon collision constraints; current stage1 keeps all bodies axis-aligned.',source_initial_parameters_unchanged=True,ROI_air_min_z_mm=38.5,maximum_inner_z_mm=c['geometry_mm']['inner_top_mm'])
(R/'results/geometry_checks.json').write_text(json.dumps(report,indent=2),encoding='utf8')
with (R/'preview/pairwise_gaps.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)
plt.rcParams.update({'font.family':FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name(),'axes.unicode_minus':False})
fig,(ax,zoom)=plt.subplots(1,2,figsize=(15,8));fig.subplots_adjust(left=.055,right=.98,bottom=.19,top=.84,wspace=.19)
for a in [ax,zoom]:
 for s in solids:
  p=poly(s);a.add_patch(Polygon(p,closed=True,fc='#ced4d8' if s['kind']=='steel' else '#f9bf7c',ec='#253540',lw=1))
  if s['kind']=='steel':continue
  if s['kind']=='main':theta=s['magnetization_direction_deg'];strength=1;length=7
  else:theta=s['magnetization_direction_deg'];strength=s['strength'];length=s['side_mm']*.55
  if strength>1e-8:
   u=np.array([math.cos(math.radians(theta)),math.sin(math.radians(theta))]);cc=p.mean(0)
   a.annotate('',xy=cc+u*length/2,xytext=cc-u*length/2,arrowprops=dict(arrowstyle='-|>',color='#243c4c',lw=1))
 for (x,z),s in zip(old['geometry_mm']['inner_centers_xz_mm'],c['geometry_mm']['inner_sizes_mm']):
  a.add_patch(Polygon([[x-s/2,z-s/2],[x+s/2,z-s/2],[x+s/2,z+s/2],[x-s/2,z+s/2]],closed=True,fill=False,ec='#748899',ls='--',lw=.8,alpha=.7))
 a.axhline(0,color='#667780',lw=.8,ls=':');a.set_aspect('equal');a.grid(alpha=.15);a.set(xlabel='x [mm]',ylabel='z [mm]（ヨーク上面 = 0）')
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec='#ed3997',lw=2));ax.text(0,43.2,'ROI 15 × 3 mm / z40',ha='center',color='#ad246f',fontsize=10)
ax.set(xlim=(-48,48),ylim=(-12,49),title='全体配置：主磁石・ヨーク・ROIは固定')
zoom.set(xlim=(-21,21),ylim=(1,24),title='内側18個：横位置固定／縦間隙1.6 mm')
for i,s in enumerate(inner):
 x,z=poly(s).mean(0);zoom.text(x,z+s['side_mm']/2+.27,f'M{i+1}',ha='center',fontsize=7)
for lo,hi in [(8,9.6),(14.6,16.2)]:
 zoom.annotate('',xy=(-20,lo),xytext=(-20,hi),arrowprops=dict(arrowstyle='<->',color='#c64428'))
 zoom.text(-19.7,(lo+hi)/2,'1.6',va='center',fontsize=8,color='#c64428')
fig.suptitle('第一段階の初期条件：下段固定・中段 −1 mm・上段 −2 mm',fontsize=17,y=.96)
fig.text(.06,.885,'磁化は直前の検証済みz40採用解を継承。矢印は初期磁化で、新配置の最適化結果ではありません。',fontsize=11)
fig.text(.06,.11,'5 mm角中心z = 5.5 / 12.1 / 18.7 mm、3 mm角中心z = 8.5 / 13.1 / 17.7 mm\nx = ±17 / ±9.4 / ±2.8 mm。薄い破線は移動前。強度0〜1、平均場≥60 mT、λ=.4。',fontsize=11)
fig.text(.06,.035,f'固定形状：重なりなし。主磁石−内側最小 {report["min_main_inner_gap_mm"]:.6f} mm、内側同士最小1.6 mm。\n将来の独立全角度回転は不可：5 mm角の縦隣接2個が各45°で重なるため、第二段階には実形状の干渉制約が必要。',fontsize=10,color='#8a382d')
fig.savefig(R/'preview/initial_geometry.png',dpi=170);plt.close(fig)
print(json.dumps(report))
