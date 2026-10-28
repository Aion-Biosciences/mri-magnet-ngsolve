"""Geometry-only draft from the parent's verified image reading; no FEM imports."""
from pathlib import Path
import json,csv,math,hashlib,zipfile,datetime,itertools
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse,Arc
from matplotlib.font_manager import FontProperties

R=Path(__file__).resolve().parent
O=R/'preview';O.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name(),'axes.unicode_minus':False,'font.size':10})
blue='#17659c';orange='#ae5708';ink='#18303d';pink='#cd3980'
alpha=math.radians(15);c=math.cos(alpha);s=math.sin(alpha)
inner_contact=40-20*c;drop=20*s
left=np.array([[-40,-drop],[-inner_contact,0],[-inner_contact-20*s,20*c],[-40-20*s,-drop+20*c]])
right=left*np.array([-1,1]);right=right[::-1]
yoke=np.array([[-40,-10],[40,-10],[40,-drop],[inner_contact,0],[-inner_contact,0],[-40,-drop]])
xs=[-17.5,-10.5,-3.5,3.5,10.5,17.5];sizes=[5,5,3,3,5,5]
solids=[{'id':'主L','kind':'main','vertices_mm':left.tolist(),'magnetization_direction_deg':105},
        {'id':'主R','kind':'main','vertices_mm':right.tolist(),'magnetization_direction_deg':255},
        {'id':'ヨーク','kind':'steel','vertices_mm':yoke.tolist()}]
for row,bottom5 in enumerate([2.5,9.,15.5]):
    for col,(x,size) in enumerate(zip(xs,sizes)):
        bottom=bottom5+5-size;z=bottom+size/2
        p=np.array([[x-size/2,bottom],[x+size/2,bottom],[x+size/2,bottom+size],[x-size/2,bottom+size]])
        solids.append({'id':f'M{row*6+col+1:02d}','kind':'inner','row_from_bottom':row+1,'column_from_left':col+1,'side_mm':size,'center_mm':[x,z],'bottom_z_mm':bottom,'top_z_mm':bottom+size,'vertices_mm':p.tolist(),'magnetization_direction_deg':180,'magnetization_scale':None})

def cross(a,b):return float(a[0]*b[1]-a[1]*b[0])
def signed_area(p):return sum(cross(p[i],p[(i+1)%len(p)]) for i in range(len(p)))/2
def intersect_area(a,b):
    q=[np.array(v,float) for v in a]
    b=np.array(b,float)
    if signed_area(b)<0:b=b[::-1]
    for i,u in enumerate(b):
        v=b[(i+1)%len(b)];old=q;q=[]
        if not old:break
        for j,e in enumerate(old):
            st=old[j-1];ds=cross(v-u,st-u);de=cross(v-u,e-u)
            ins=ds>=-1e-10;ine=de>=-1e-10
            if ins!=ine:
                q.append(st+(e-st)*(ds/(ds-de)))
            if ine:q.append(e)
    return abs(signed_area(q)) if len(q)>=3 else 0.
def pointsegment(p,a,b):
    d=b-a;t=np.clip(np.dot(p-a,d)/np.dot(d,d),0,1)
    return float(np.linalg.norm(p-a-t*d))
def polydistance(a,b):
    a=np.asarray(a);b=np.asarray(b)
    if intersect_area(a,b)>1e-9:return 0.
    return min([pointsegment(p,b[i],b[(i+1)%len(b)]) for p in a for i in range(len(b))]+[pointsegment(p,a[i],a[(i+1)%len(a)]) for p in b for i in range(len(a))])

checks=[]
for a,b in itertools.combinations(solids,2):
    ar=intersect_area(a['vertices_mm'],b['vertices_mm']);d=polydistance(a['vertices_mm'],b['vertices_mm'])
    intended={a['kind'],b['kind']}=={'main','steel'}
    assert ar<1e-8,(a['id'],b['id'],ar)
    if not intended:assert d>1e-6,(a['id'],b['id'],d)
    checks.append({'a':a['id'],'b':b['id'],'intersection_area_mm2':ar,'minimum_distance_mm':d,'intended_contact':intended})
for k in [0,1]:
    p=np.array(solids[k]['vertices_mm'])
    assert np.allclose(np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1),20)
    assert abs(abs(signed_area(p))-400)<1e-8
assert len([m for m in solids if m['kind']=='inner'])==18
assert all(abs(m['top_z_mm']-(7.5+6.5*(m['row_from_bottom']-1)))<1e-9 for m in solids if m['kind']=='inner')
gaps=[xs[i+1]-sizes[i+1]/2-(xs[i]+sizes[i]/2) for i in range(5)]
main_inner=min(q['minimum_distance_mm'] for q in checks if ('主' in q['a'] and q['b'].startswith('M')))
min_noncontact=min(q['minimum_distance_mm'] for q in checks if not q['intended_contact'])
geom={'no_overlaps':True,'intended_main_yoke_contact_length_each_mm':20.,'main_inner_minimum_gap_mm':main_inner,'all_unintended_minimum_gap_mm':min_noncontact,
      'horizontal_gaps_left_to_right_mm':gaps,'same_column_vertical_gaps_5mm_magnets_mm':1.5,'same_column_vertical_gaps_3mm_magnets_mm':3.5,
      'lowest_inner_yoke_gap_mm':2.5,'yoke_end_thickness_mm':10-drop,'magnet_outer_width_mm':80+40*s,'yoke_area_mm2':abs(signed_area(yoke)),
      'scope':'Only this proposed initial geometry. No all-angle collision guarantee, structural/manufacturing validation, or FEM.', 'pairwise':checks}
cfg={'name':'main20x20_inner18_geometry_draft_20261028','status':'PREVIEW_ONLY_AWAITING_CONDITIONS','units':'mm; angles deg from +x toward +z',
     'source':{'library_file_id':'libfile_4c3c9c4dd2dc8191817d9dca825d350e','pixel_inspector':'Parent verified pixels in Linux using official materialization; Deer did not retrieve or inspect the original pixels','local_materialization':'Failed because Windows os.setxattr is unavailable; no further retries'},
     'image_explicit':{'main_magnet_size_mm':[20,20],'yoke_bottom_width_mm':80,'yoke_central_thickness_mm':10,'ROI_full_size_mm':[15,3]},
     'image_reading':{'ROI_center_z_from_central_yoke_top_mm':40,'inner_rows':3,'inner_columns':6,'row_square_sizes_mm':sizes,'row_top_edges_aligned':True,'main_yoke_contact':'full lower face, inner lower corner at z=0','initial_inner_direction':'all actual -x; strengths unspecified','initial_main_direction':'left local up, right local down; body follows tilt','left_right_symmetric':True},
     'draft_assumptions':{'main_outward_tilt_deg':15,'outer_lower_contact_x_mm':[-40,40],'outer_contact_reason':'Proposed alignment to the 80mm yoke bottom ends, not a dimension explicitly supplied in the image','inner_centers_x_mm':xs,'five_mm_magnet_bottom_z_by_row_mm':[2.5,9,15.5],'three_mm_magnet_bottom_z_by_row_mm':[4.5,11,17.5],'coordinate_origin':'central yoke top z=0, symmetry axis x=0'},
     'not_yet_specified':{'inner_magnetization_scale_initial':None,'inner_magnetization_scale_bounds':None,'objective_definition_and_linear_slope_weight':None,'ROI_mean_field_lower_bound':None,'materials_BH_and_Br':None,'2D_or_3D_and_depth':None,'first_stage_variables_and_symmetry_rule':'not yet authorized for this new case'},
     'ROI':{'center_mm':[0,40],'full_width_mm':15,'full_height_mm':3},'solids':solids,'geometry_summary':{k:v for k,v in geom.items() if k!='pairwise'},'FEM_or_optimization_run':False}
(O/'geometry_config.json').write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf8')
(O/'geometry_checks.json').write_text(json.dumps(geom,ensure_ascii=False,indent=2),encoding='utf8')
with (O/'magnet_centers.csv').open('w',newline='',encoding='utf-8-sig') as f:
    wr=csv.writer(f);wr.writerow(['ID','center_x_mm','center_z_mm','side_mm','initial_direction_deg','initial_scale','coordinate_status'])
    for m in solids:
        if m['kind']=='steel':continue
        center=m.get('center_mm',np.mean(m['vertices_mm'],axis=0).tolist())
        wr.writerow([m['id'],*center,m.get('side_mm',20),m['magnetization_direction_deg'],'UNSPECIFIED','proposed coordinates'])
with (O/'vertices.csv').open('w',newline='',encoding='utf-8-sig') as f:
    wr=csv.writer(f);wr.writerow(['solid','vertex','x_mm','z_mm'])
    for m in solids:
        for i,p in enumerate(m['vertices_mm']):wr.writerow([m['id'],i+1,*p])

def dim(ax,p,q,label,color=blue,offset=(0,0),textoffset=(0,0),fs=10):
    p=np.array(p);q=np.array(q);d=np.array(offset);pp=p+d;qq=q+d
    ax.plot([p[0],pp[0]],[p[1],pp[1]],color=color,lw=.65)
    ax.plot([q[0],qq[0]],[q[1],qq[1]],color=color,lw=.65)
    ax.annotate('',xy=pp,xytext=qq,arrowprops={'arrowstyle':'<->','color':color,'lw':1,'shrinkA':0,'shrinkB':0})
    center=(pp+qq)/2+np.array(textoffset)
    ax.text(*center,label,color=color,fontsize=fs,ha='center',va='center',bbox={'facecolor':'white','edgecolor':'none','alpha':.92,'pad':1})
def draw(ax,detail=False):
    for m in solids:
        p=np.array(m['vertices_mm']);kind=m['kind']
        if detail and kind=='main':color='#ece5f4'
        else:color={'steel':'#dadde1','main':'#d5c6eb','inner':'#f9d787'}[kind]
        ax.add_patch(Polygon(p,closed=True,facecolor=color,edgecolor=ink,lw=1.1,zorder=2))
        if kind!='steel':
            center=np.mean(p,axis=0);a=math.radians(m['magnetization_direction_deg']);v=np.array([math.cos(a),math.sin(a)])
            length=8 if kind=='main' else (.9 if m['side_mm']==3 else 1.6)
            ax.annotate('',xy=center+v*length/2,xytext=center-v*length/2,arrowprops={'arrowstyle':'-|>','lw':1.3,'color':ink,'mutation_scale':10 if kind=='inner' else 15},zorder=4)
            if detail and kind=='inner':ax.text(center[0],p[:,1].max()-.5,m['id'],ha='center',va='top',fontsize=8.1,color=ink,zorder=5)
    ax.axhline(0,color=ink,lw=.9,ls='--',zorder=1)
    ax.axvline(0,color='#8e999f',lw=.6,ls=':')
    ax.set_aspect('equal');ax.set_xlabel('x [mm]');ax.set_ylabel('z [mm]');ax.grid(alpha=.12,zorder=0)
fig=plt.figure(figsize=(16,12.3),facecolor='white')
ax=fig.add_axes([.055,.23,.50,.64]);detail=fig.add_axes([.61,.49,.35,.38]);tabax=fig.add_axes([.61,.235,.35,.22]);tabax.axis('off')
fig.suptitle('20 × 20 mm 主磁石・内側18個：第一段階の計算条件案',fontsize=21,x=.50,y=.976,color=ink)
fig.text(.055,.927,'配置確認用 — FEM求解・最適化は未実施',fontsize=13.5,color=ink)
fig.text(.61,.927,'青：画像の明記値／読取　　橙：確認用の仮定値',fontsize=11.5,color=ink)
draw(ax);ax.set(xlim=(-58,58),ylim=(-19,49));ax.set_title('全体配置（正確な寸法で再描画）',fontsize=13,pad=13)
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec=pink,lw=2,zorder=5))
ax.plot(0,40,'+',color=pink,ms=8);ax.text(0,44.7,'ROI：15 × 3 mm',ha='center',color=blue,fontsize=12)
dim(ax,(-7.5,40),(7.5,40),'15',blue,offset=(0,3),textoffset=(0,1.1))
dim(ax,(7.5,38.5),(7.5,41.5),'3',blue,offset=(5,0),textoffset=(2,0))
dim(ax,(0,0),(0,40),'40\nmm',blue,offset=(52,0),textoffset=(3,0),fs=10)
dim(ax,(-40,-10),(40,-10),'底面幅 80 mm',blue,offset=(0,-5),textoffset=(0,-1.7))
dim(ax,(-50,-10),(-50,0),'10',blue,textoffset=(-3,0))
ax.plot([-50,-40],[-10,-10],color=blue,lw=.65);ax.plot([-50,-inner_contact],[0,0],color=blue,lw=.65)
dim(ax,left[3],left[2],'20 mm',blue,offset=(-s*4,c*4),textoffset=(0,1.7))
dim(ax,left[0],left[3],'20 mm',blue,offset=(-c*5,-s*5),textoffset=(-3,0))
ax.text(-43,27,'主L：局所上向き\n角度 105°',ha='center',fontsize=10,color=ink)
ax.text(38,27,'主R：局所下向き\n角度 255°',ha='center',fontsize=10,color=ink)
ax.plot([inner_contact,inner_contact+9],[0,0],color=orange,lw=.7,ls=':')
ax.add_patch(Arc((inner_contact,0),16,16,theta1=345,theta2=360,color=orange,lw=1))
ax.annotate('外傾15°（仮定）',xy=(inner_contact+8,-.9),xytext=(32,11),ha='center',color=orange,fontsize=11,arrowprops={'arrowstyle':'->','color':orange})
ax.plot([-inner_contact,inner_contact],[0,0],'o',ms=4,color=orange,zorder=6)
ax.text(0,-5.4,'中央上面 z = 0 ／ 底面 z = −10',ha='center',fontsize=10,color=ink)
ax.text(0,-8.6,f'仮配置からの外端残厚：{10-drop:.3f} mm',ha='center',fontsize=9.5,color=orange)
draw(detail,True);detail.set(xlim=(-25,25),ylim=(-.8,24.5));detail.set_title('内側18個：位置と間隙の確認用案',fontsize=13,pad=13)
for z in [7.5,14,20.5]:detail.plot([-22,22],[z,z],ls=':',lw=.7,color=orange,zorder=1)
for i,g in enumerate(gaps):
    l=xs[i]+sizes[i]/2;r=xs[i+1]-sizes[i+1]/2
    dim(detail,(l,20.5),(r,20.5),f'{g:g}',orange,offset=(0,2.1),textoffset=(0,.7),fs=9)
dim(detail,(-20,7.5),(-20,9),'1.5',orange,offset=(-2.4,0),textoffset=(-1.1,0),fs=9)
dim(detail,(-20,14),(-20,15.5),'1.5',orange,offset=(-2.4,0),textoffset=(-1.1,0),fs=9)
dim(detail,(5,7.5),(5,11),'3.5',orange,offset=(1.3,0),textoffset=(1.2,0),fs=8.5)
detail.text(0,1.25,'各段上辺を整列／全18個の初期方向は左（−x）',fontsize=9,ha='center',color=ink)
table=[['列（左→右）','1','2','3','4','5','6'],['辺長 [mm]','5','5','3','3','5','5'],['中心 x [mm]','−17.5','−10.5','−3.5','3.5','10.5','17.5'],['下段 中心 z','5.0','5.0','6.0','6.0','5.0','5.0'],['中段 中心 z','11.5','11.5','12.5','12.5','11.5','11.5'],['上段 中心 z','18.0','18.0','19.0','19.0','18.0','18.0']]
t=tabax.table(cellText=table,cellLoc='center',colWidths=[.24]+[.126]*6,bbox=[0,.18,1,.82]);t.auto_set_font_size(False);t.set_fontsize(9.1)
for (i,j),cell in t.get_celld().items():
    cell.set_edgecolor('#cad3d9');cell.set_linewidth(.6)
    if i==0 or j==0:cell.set_facecolor('#edf2f5')
    if i>=2:cell.get_text().set_color(orange)
tabax.text(0,.05,'中心座標はすべて仮定 [mm]。番号は下段M01–06、中段M07–12、上段M13–18。',fontsize=8.4)
fig.text(.055,.177,'幾何確認',color=ink,fontsize=12,weight='bold')
fig.text(.055,.145,f'重なりなし／主磁石下面はヨーク斜面へ全面接触。主磁石と内側磁石の最小距離 {main_inner:.3f} mm。\n横隙間（左→右）2・3・4・3・2 mm。縦隙間：5 mm角の列は1.5 mm、3 mm角の列は3.5 mm。',fontsize=10.8,color=ink)
fig.text(.61,.177,'この図で追加した仮定',color=orange,fontsize=12,weight='bold')
fig.text(.61,.143,f'主磁石の外側下面角を x = ±40 mm に配置。\n内側接触角は (±{inner_contact:.3f}, 0) mm、磁石を含む全幅は {80+40*s:.3f} mm。',fontsize=10.3,color=orange)
fig.text(.055,.085,'未指定：磁化強度の初期値・探索範囲、目的関数／傾斜重み、平均磁場下限。材料・解析次元／奥行きも継承未確定。',fontsize=11.2,color='#a63a3a')
fig.text(.055,.053,'元画像は親側で画素確認済み。本図はその読取に基づく寸法モデル。画素の描画比率を精密座標には使用していません。',fontsize=9.5,color='#586a76')
fig.text(.055,.029,'磁化矢印は初期方向のみを示し、長さは強度を表しません。構造・製造検証や全回転域の干渉保証は未実施です。',fontsize=9.5,color='#586a76')
fig.savefig(O/'main20x20_inner18_conditions_preview.png',dpi=190,facecolor='white')
fig.savefig(O/'main20x20_inner18_conditions_preview.svg',facecolor='white')
plt.close(fig)
(O/'README.txt').write_text('計算条件確認用。FEM・最適化未実施。\n画像の画素は親側で確認。Deerは親の確定読取を使用。\n画像明記値、読取、仮定、未指定をgeometry_config.jsonで分離。\n主磁石15度、外側下面角x±40、内側中心座標は仮配置。\n寸法・座標・間隙の承認と、磁化強度・目的・平均磁場制約の確定が計算開始前に必要。\n新規ケース。過去の20x10mm結果や設定は変更していない。\n',encoding='utf8')
print(json.dumps({k:v for k,v in geom.items() if k!='pairwise'},ensure_ascii=False))
