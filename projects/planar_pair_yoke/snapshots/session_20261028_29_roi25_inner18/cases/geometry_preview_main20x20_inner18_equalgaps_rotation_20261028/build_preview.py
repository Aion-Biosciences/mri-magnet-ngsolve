"""Geometry-only proposal: equal boundary gaps and free-rotation envelopes. No FEM."""
from pathlib import Path
import json,csv,math,itertools,hashlib,zipfile,datetime,copy
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse,Circle
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent;O=R/'preview';O.mkdir(exist_ok=True)
P=R.parent/'geometry_preview_main20x20_image_20261028'
source=R/'source/previous_geometry_config.json'
if not source.exists():source=P/'preview/geometry_config.json'
source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
old=json.loads(source.read_text(encoding='utf8'));oldsolids=old['solids'];solids=copy.deepcopy(oldsolids)
xs=[-17.,-9.4,-2.8,2.8,9.4,17.];z5=[7.,14.6,22.2];z3=[10.,15.6,21.2];gap=2.6
for m in solids:
    if m['kind']!='inner':continue
    row=m['row_from_bottom']-1;col=m['column_from_left']-1;a=m['side_mm'];x=xs[col];z=(z5 if a==5 else z3)[row]
    m.update(center_mm=[x,z],bottom_z_mm=z-a/2,top_z_mm=z+a/2,vertices_mm=[[x-a/2,z-a/2],[x+a/2,z-a/2],[x+a/2,z+a/2],[x-a/2,z+a/2]])

def cross(a,b):return float(a[0]*b[1]-a[1]*b[0])
def signed_area(p):return sum(cross(p[i],p[(i+1)%len(p)]) for i in range(len(p)))/2
def intersect_area(a,b):
    q=[np.array(v,float) for v in a];b=np.array(b,float)
    if signed_area(b)<0:b=b[::-1]
    for i,u in enumerate(b):
        v=b[(i+1)%len(b)];prev=q;q=[]
        if not prev:break
        for j,e in enumerate(prev):
            st=prev[j-1];ds=cross(v-u,st-u);de=cross(v-u,e-u);ins=ds>=-1e-10;ine=de>=-1e-10
            if ins!=ine:q.append(st+(e-st)*(ds/(ds-de)))
            if ine:q.append(e)
    return abs(signed_area(q)) if len(q)>=3 else 0.
def point_segment(p,a,b):
    d=b-a;t=np.clip(np.dot(p-a,d)/np.dot(d,d),0,1);v=a+t*d
    return float(np.linalg.norm(p-v)),v
def point_poly(p,b):
    b=np.array(b);return min((point_segment(p,b[i],b[(i+1)%len(b)]) for i in range(len(b))),key=lambda t:t[0])
def distance(a,b):
    a=np.array(a);b=np.array(b)
    if intersect_area(a,b)>1e-9:return 0.
    return min([point_poly(p,b)[0] for p in a]+[point_poly(p,a)[0] for p in b])
def rotated(m,theta):
    c=np.array(m['center_mm']);a=math.radians(theta);Q=np.array([[math.cos(a),-math.sin(a)],[math.sin(a),math.cos(a)]])
    return (np.array(m['vertices_mm'])-c)@Q.T+c
def initial_checks(items):
    records=[]
    for a,b in itertools.combinations(items,2):
        overlap=intersect_area(a['vertices_mm'],b['vertices_mm']);d=distance(a['vertices_mm'],b['vertices_mm']);contact={a['kind'],b['kind']}=={'main','steel'}
        assert overlap<1e-8,(a['id'],b['id'],overlap)
        if not contact:assert d>0
        records.append({'a':a['id'],'b':b['id'],'gap_mm':d,'overlap_area_mm2':overlap,'intentional_contact':contact})
    maininner=[r for r in records if r['a'].startswith('主') and r['b'].startswith('M')]
    return records,min(maininner,key=lambda t:t['gap_mm'])
oldchecks,oldmin=initial_checks(oldsolids);newchecks,newmin=initial_checks(solids)
inners=[m for m in solids if m['kind']=='inner'];fixed=[m for m in solids if m['kind']!='inner'];rotation=[];witness=[]
for a,b in itertools.combinations(inners,2):
    ca=np.array(a['center_mm']);cb=np.array(b['center_mm']);ra=a['side_mm']/math.sqrt(2);rb=b['side_mm']/math.sqrt(2)
    d=np.linalg.norm(cb-ca);clear=float(d-ra-rb)
    assert clear>0
    angle=math.degrees(math.atan2(*(cb-ca)[::-1]));ta=angle-45;tb=angle+180-45
    actual=distance(rotated(a,ta),rotated(b,tb))
    assert abs(actual-clear)<1e-8,(a['id'],b['id'],actual,clear)
    rotation.append({'a':a['id'],'b':b['id'],'kind':'inner_inner','all_angle_circle_clearance_mm':clear,'attaining_square_angle_a_deg':ta,'attaining_square_angle_b_deg':tb,'actual_polygon_gap_at_attaining_angles_mm':actual})
for a in inners:
    ca=np.array(a['center_mm']);ra=a['side_mm']/math.sqrt(2)
    for b in fixed:
        d,near=point_poly(ca,b['vertices_mm']);clear=d-ra;assert clear>0
        angle=math.degrees(math.atan2(*(near-ca)[::-1]))-45;actual=distance(rotated(a,angle),b['vertices_mm'])
        assert abs(actual-clear)<1e-8,(a['id'],b['id'],actual,clear)
        rotation.append({'a':a['id'],'b':b['id'],'kind':'inner_main' if b['kind']=='main' else 'inner_yoke','all_angle_circle_clearance_mm':clear,'attaining_square_angle_a_deg':angle,'actual_polygon_gap_at_attaining_angles_mm':actual})
rotationmin=min(rotation,key=lambda t:t['all_angle_circle_clearance_mm'])
mainrot=min((q for q in rotation if q['kind']=='inner_main'),key=lambda t:t['all_angle_circle_clearance_mm'])
yokerot=min((q for q in rotation if q['kind']=='inner_yoke'),key=lambda t:t['all_angle_circle_clearance_mm'])
horizontal=[];vertical=[]
for row in range(3):
    for col in range(5):
        a=inners[row*6+col];b=inners[row*6+col+1];d=distance(a['vertices_mm'],b['vertices_mm']);assert abs(d-gap)<1e-8
        horizontal.append({'a':a['id'],'b':b['id'],'gap_mm':d})
for row in range(2):
    for col in range(6):
        a=inners[row*6+col];b=inners[(row+1)*6+col];d=distance(a['vertices_mm'],b['vertices_mm']);assert abs(d-gap)<1e-8
        vertical.append({'a':a['id'],'b':b['id'],'gap_mm':d})
assert oldsolids[:3]==solids[:3]
changes=[]
for a,b in zip(oldsolids,solids):
    if b['kind']=='inner':changes.append({'id':b['id'],'side_mm':b['side_mm'],'old_x_mm':a['center_mm'][0],'old_z_mm':a['center_mm'][1],'new_x_mm':b['center_mm'][0],'new_z_mm':b['center_mm'][1],'delta_x_mm':b['center_mm'][0]-a['center_mm'][0],'delta_z_mm':b['center_mm'][1]-a['center_mm'][1]})
summary={'all_initial_overlaps_absent':True,'main_yoke_and_ROI_unchanged':True,'old_main_inner_minimum':oldmin,'new_main_inner_minimum':newmin,'main_inner_gap_gain_mm':newmin['gap_mm']-oldmin['gap_mm'],
         'initial_horizontal_gaps_mm':gap,'initial_vertical_same_column_gaps_mm':gap,'horizontal_pairs':len(horizontal),'vertical_pairs':len(vertical),
         'all_independent_inner_rotations_minimum':rotationmin,'all_independent_inner_rotations_main_minimum':mainrot,'all_independent_inner_rotations_yoke_minimum':yokerot,
         'row_tops_5mm': [v+2.5 for v in z5],'row_tops_3mm':[v+1.5 for v in z3],
         'rotation_guarantee_scope':'All independent in-plane angles for 18 squares about fixed proposed centers, with fixed main magnets/yoke. Circumcircle lower bounds and actual polygon witnesses coincide. No manufacture/assembly tolerance or structural guarantee.',
         'candidate_options':[{'initial_gap_mm':2.3,'lowest_5mm_center_z_mm':5,'initial_main_gap_mm':2.5127173835546164,'free_rotation_inner_gap_mm':.22893218813452432}, {'initial_gap_mm':2.6,'lowest_5mm_center_z_mm':7,'initial_main_gap_mm':newmin['gap_mm'],'free_rotation_inner_gap_mm':rotationmin['all_angle_circle_clearance_mm']}],
         'selection_reason':'2.6mm gives about0.53mm free-rotation gap rather than0.23mm of the lower-movement2.3mm alternative. This is a geometric proposal, not an imposed manufacturing tolerance.',
         'source_sha256':source_hash}
cfg=copy.deepcopy(old);cfg['name']=R.name;cfg['status']='REVISED_GEOMETRY_PREVIEW_ONLY';cfg['solids']=solids
cfg['source']['prior_geometry_file']=str(source);cfg['source']['prior_geometry_sha256']=source_hash
cfg['image_reading']['row_top_edges_aligned_original_image']=cfg['image_reading'].pop('row_top_edges_aligned')
cfg['draft_assumptions'].update(inner_centers_x_mm=xs,five_mm_magnet_bottom_z_by_row_mm=[v-2.5 for v in z5],three_mm_magnet_bottom_z_by_row_mm=[v-1.5 for v in z3],equal_initial_boundary_gap_mm=gap,
    top_alignment_change='Only middle row remains top-aligned. Small magnets top+2mm on bottom row, top-2mm on top row, to equalize vertical surface gaps while retaining3rows.')
cfg['geometry_summary']=summary;cfg['FEM_or_optimization_run']=False
(O/'geometry_config.json').write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf8')
(O/'geometry_validation.json').write_text(json.dumps({'summary':summary,'initial_pairwise':newchecks,'rotation_exact_bounds_and_witnesses':rotation,'horizontal_gaps':horizontal,'vertical_gaps':vertical},ensure_ascii=False,indent=2),encoding='utf8')
with (O/'centers_before_after.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=list(changes[0]));w.writeheader();w.writerows(changes)
with (O/'vertices.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['solid','vertex','x_mm','z_mm'])
    for m in solids:
        for i,p in enumerate(m['vertices_mm']):w.writerow([m['id'],i+1,*p])

plt.rcParams.update({'font.family':FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name(),'axes.unicode_minus':False,'font.size':10})
blue='#17659c';orange='#ad5307';ink='#18303d';pink='#cd3980';green='#287b60'
def dim(ax,p,q,label,offset=(0,0),to=(0,0),fs=9):
    p=np.array(p);q=np.array(q);off=np.array(offset)
    for r in [p,q]:ax.plot([r[0],r[0]+off[0]],[r[1],r[1]+off[1]],color=orange,lw=.6)
    ax.annotate('',xy=p+off,xytext=q+off,arrowprops={'arrowstyle':'<->','color':orange,'lw':.9,'shrinkA':0,'shrinkB':0})
    ax.text(*((p+q)/2+off+np.array(to)),label,ha='center',va='center',fontsize=fs,color=orange,bbox={'facecolor':'white','edgecolor':'none','alpha':.95,'pad':.7})
def draw(ax,detail=False):
    for m in oldsolids:
        if m['kind']=='inner':ax.add_patch(Polygon(m['vertices_mm'],fill=False,ec='#929ca6',lw=.8,ls=(0,(3,3)),alpha=.65,zorder=3))
    for m in solids:
        kind=m['kind'];p=np.array(m['vertices_mm']);ax.add_patch(Polygon(p,facecolor={'steel':'#dbdee2','main':'#d9cdee','inner':'#f8d48a'}[kind],ec=ink,lw=1,zorder=2))
        if kind!='steel':
            center=p.mean(0);a=math.radians(m['magnetization_direction_deg']);v=np.array([math.cos(a),math.sin(a)]);L=7 if kind=='main' else (1.7 if m['side_mm']==5 else 1.)
            ax.annotate('',xy=center+v*L/2,xytext=center-v*L/2,arrowprops={'arrowstyle':'-|>','lw':1.1,'color':ink,'mutation_scale':10 if kind=='inner' else 15},zorder=5)
            if detail and kind=='inner':ax.text(center[0],p[:,1].max()-.45,m['id'],ha='center',va='top',fontsize=7.6,zorder=6,color=ink)
    ax.axhline(0,color=ink,ls='--',lw=.8);ax.axvline(0,color='#8d989f',ls=':',lw=.6)
    ax.grid(alpha=.1);ax.set_aspect('equal');ax.set_xlabel('x [mm]');ax.set_ylabel('z [mm]')
fig=plt.figure(figsize=(16,12.8),facecolor='white');ax=fig.add_axes([.055,.245,.49,.62]);de=fig.add_axes([.605,.485,.36,.39]);ta=fig.add_axes([.605,.255,.36,.18]);ta.axis('off')
fig.suptitle('20 × 20 mm主磁石・内側18個：等間隙と回転余裕を考慮した配置案',fontsize=20.5,color=ink,y=.975)
fig.text(.055,.928,'条件図のみ／FEM・最適化は未実施　　灰破線：前案　　橙：今回の配置案',fontsize=12.5,color=ink)
draw(ax);ax.set(xlim=(-56,56),ylim=(-18,48));ax.set_title('主磁石・ヨーク・ROIは変更なし',fontsize=13)
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec=pink,lw=2));ax.text(0,44.5,'ROI 15 × 3 mm ／ 中心 z = 40 mm',color=blue,ha='center',fontsize=11)
ax.plot([0,50],[40,40],color=blue,lw=.7);ax.annotate('',xy=(50,0),xytext=(50,40),arrowprops={'arrowstyle':'<->','color':blue});ax.text(53,20,'40\nmm',ha='center',color=blue)
ax.text(-36,28,'主磁石\n20 × 20 mm',ha='center',color=blue,fontsize=10.5);ax.text(37,28,'外傾15°\n（前案の仮定を維持）',ha='center',color=orange,fontsize=9.5)
dim(ax,(-40,-10),(40,-10),'底面幅 80 mm',offset=(0,-4),to=(0,-1.5),fs=10)
ax.text(0,-5,'中央上面 z = 0 ／ 中央厚 10 mm',ha='center',fontsize=10,color=ink)
ax.text(0,-8.4,'外端残厚 4.824 mm（不変）',ha='center',fontsize=9.5,color=ink)
ax.annotate(f'最小隙間 {newmin["gap_mm"]:.3f} mm\n前案より +{summary["main_inner_gap_gain_mm"]:.3f} mm',xy=(-20.2,5),xytext=(-35,33),fontsize=10,color=orange,ha='center',arrowprops={'arrowstyle':'->','color':orange})
draw(de,True);de.set(xlim=(-25.5,25.5),ylim=(0,29.5));de.set_title('初期の横15箇所・縦12箇所：すべて 2.6 mm',fontsize=12.4)
top=inners[12:18]
for a,b in zip(top[:-1],top[1:]):
    x1=a['center_mm'][0]+a['side_mm']/2;x2=b['center_mm'][0]-b['side_mm']/2
    dim(de,(x1,24.7),(x2,24.7),'2.6',offset=(0,2.8),to=(0,.65),fs=8.6)
dim(de,(-19.5,9.5),(-19.5,12.1),'2.6',offset=(-2.7,0),to=(-.8,0),fs=8.5)
dim(de,(-19.5,17.1),(-19.5,19.7),'2.6',offset=(-2.7,0),to=(-.8,0),fs=8.5)
dim(de,(1.3,11.5),(1.3,14.1),'2.6',offset=(-1.3,0),to=(0,0),fs=8.3)
for m in inners[:2]:de.add_patch(Circle(m['center_mm'],m['side_mm']/math.sqrt(2),fill=False,ec=green,lw=.9,ls=':',zorder=4))
de.text(0,1.2,'緑点線：代表2個の回転包絡円（全18個で確認）',ha='center',color=green,fontsize=8.5)
table=[['列／辺長 [mm]','1／5','2／5','3／3','4／3','5／5','6／5'],['旧 中心 x','−17.5','−10.5','−3.5','3.5','10.5','17.5'],['新 中心 x','−17.0','−9.4','−2.8','2.8','9.4','17.0'],['下段 新中心 z','7.0','7.0','10.0','10.0','7.0','7.0'],['中段 新中心 z','14.6','14.6','15.6','15.6','14.6','14.6'],['上段 新中心 z','22.2','22.2','21.2','21.2','22.2','22.2']]
t=ta.table(cellText=table,cellLoc='center',colWidths=[.24]+[.126]*6,bbox=[0,0,1,1]);t.auto_set_font_size(False);t.set_fontsize(9)
for(i,j),cell in t.get_celld().items():
    cell.set_edgecolor('#cad3d9');cell.set_linewidth(.6)
    if i==0 or j==0:cell.set_facecolor('#eef2f5')
    if i>=2:cell.get_text().set_color(orange)
fig.text(.605,.230,'旧z：5 mm角＝5／11.5／18、3 mm角＝6／12.5／19 mm（下→上）。',fontsize=9,color=ink)
fig.text(.055,.192,'配置変更の意図',fontsize=12,color=orange,weight='bold')
fig.text(.055,.159,'列全体の左右端を ±20 → ±19.5 mmへ縮小し、段間を拡大。\n5 mm角と3 mm角の縦隙間を一致させるため、中段のみ上辺揃えを維持。',fontsize=10.8,color=ink)
fig.text(.055,.128,'3 mm角の上辺は5 mm角に対し、下段 +2 mm／中段 0／上段 −2 mm。\n前案の「各段の上辺揃え」からの意図的な変更です。',fontsize=10.3,color=ink)
fig.text(.605,.192,'固定中心での全回転角の幾何余裕',fontsize=12,color=green,weight='bold')
fig.text(.605,.158,f'内側同士：最小 {rotationmin["all_angle_circle_clearance_mm"]:.3f} mm\n内側―主磁石：最小 {mainrot["all_angle_circle_clearance_mm"]:.3f} mm ／ 内側―ヨーク：{yokerot["all_angle_circle_clearance_mm"]:.3f} mm',fontsize=11,color=green)
fig.text(.605,.127,'外接円による全角度の下限を確認し、最小となる正方形の実角度でも検証。\n主磁石15°・中心固定での理想形状の値。製造公差や強度保証ではありません。',fontsize=9.5,color=ink)
fig.text(.055,.079,'未指定：磁化強度の初期値・探索範囲、目的関数／傾斜重み、平均磁場下限。材料・解析次元／奥行きの継承も未確定。',fontsize=10.8,color='#a13b37')
fig.text(.055,.047,'矢印は初期方向（内側は全て左）で、長さは強度を表しません。新しい配置の承認までFEM・最適化を行いません。',fontsize=10,color='#596976')
fig.savefig(O/'main20x20_inner18_equalgaps_rotation_preview.png',dpi=190,facecolor='white');fig.savefig(O/'main20x20_inner18_equalgaps_rotation_preview.svg',facecolor='white');plt.close(fig)
assert hashlib.sha256(source.read_bytes()).hexdigest()==source_hash
(O/'README.txt').write_text('条件図のみ。FEM・最適化・EC2・Git操作なし。\n親側で画素確認された前案の18磁石を基準に改訂。主磁石・ヨーク・ROI不変。\n初期横15間隙と縦12間隙を2.6mmへ統一。各段上辺揃えは中段のみ維持。\n固定中心で内側磁石を独立に全角度回転した場合の外接円下限と、その下限を達成する実正方形の頂点角度を検証。\nこれらは理想幾何であり製造・組付け公差や構造安全の保証ではない。\n',encoding='utf8')
print(json.dumps({k:v for k,v in summary.items() if k not in ['candidate_options']},ensure_ascii=False))
