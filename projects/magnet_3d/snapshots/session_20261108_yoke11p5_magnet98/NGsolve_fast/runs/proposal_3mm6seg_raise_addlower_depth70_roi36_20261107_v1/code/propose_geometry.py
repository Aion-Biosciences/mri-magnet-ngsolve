"""Geometry-only proposal. No meshing, field solution, remote access or optimization."""
from pathlib import Path
import copy,csv,datetime,hashlib,json,math,os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Polygon,Circle,Ellipse,Patch
from matplotlib.font_manager import FontProperties

R=Path(__file__).resolve().parents[1];ROOT=R.parents[1];O=R/'output'
S=ROOT/'runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1'
SRC=S/'results/final_p5/case3d.json';cfg=json.loads(SRC.read_text())
sections=copy.deepcopy(cfg['geometry_contract']['fixed_inner_section_groups'])
old=copy.deepcopy(sections)
for g in sections:
    if g['name']=='3mm_middle':g['z']=15.0
sections.append(dict(name='3mm_lower',xabs=3.8,z=10.25,side=3.))
seg5=[[-35.,-23.],[-20.5,-8.5],[-6.,6.],[8.5,20.5],[23.,35.]]
seg3=[[-35.+12*i,-25.+12*i] for i in range(6)]
gap_target=.5;r3=3/math.sqrt(2)
top=next(g for g in sections if g['name']=='3mm_top')
mid=next(g for g in sections if g['name']=='3mm_middle')
lower=next(g for g in sections if g['name']=='3mm_lower')
mid_exact=top['z']-math.sqrt((2*r3+gap_target)**2-(top['xabs']-mid['xabs'])**2)
lower_exact_for_mid15=mid['z']-(2*r3+gap_target)
outer=[d for d in cfg['layout']['solids'] if d['name'].startswith('outer')]

def seg_dist(p,a,b):
    v=b-a;t=np.clip(np.dot(p-a,v)/np.dot(v,v),0.,1.)
    return float(np.linalg.norm(p-a-t*v))

def point_poly_distance(p,poly):
    poly=np.asarray(poly,float);v=np.roll(poly,-1,axis=0)-poly;w=p-poly;cross=v[:,0]*w[:,1]-v[:,1]*w[:,0]
    if np.all(cross>=-1e-12) or np.all(cross<=1e-12):return 0.
    return min(seg_dist(p,a,b) for a,b in zip(poly,np.roll(poly,-1,axis=0)))

def interval_gap(a,b):return max(a[0]-b[1],b[0]-a[1],0.)

inner=[]
for g in sections:
    for side in (-1,1):
        for i,interval in enumerate(seg3 if g['side']==3 else seg5):
            inner.append(dict(name=f"{g['name']}_{'L' if side<0 else 'R'}_s{i}",group=g['name'],
                              side_mm=g['side'],center_xz_mm=[side*g['xabs'],g['z']],
                              y_interval_mm=interval,radius_mm=g['side']/math.sqrt(2)))
pairs=[]
for i,a in enumerate(inner):
    for b in inner[i+1:]:
        gxz=max(float(np.linalg.norm(np.array(a['center_xz_mm'])-b['center_xz_mm']))-a['radius_mm']-b['radius_mm'],0.)
        gy=interval_gap(a['y_interval_mm'],b['y_interval_mm'])
        pairs.append(dict(a=a['name'],b=b['name'],gap_lower_bound_mm=math.hypot(gxz,gy),y_gap_mm=gy))
outerchecks=[]
for a in inner:
    for b in outer:
        dxz=point_poly_distance(np.array(a['center_xz_mm']),b['vertices_mm'])-a['radius_mm']
        outerchecks.append(dict(a=a['name'],b=b['name'],gap_lower_bound_mm=dxz))
yokechecks=[dict(a=a['name'],gap_lower_bound_mm=a['center_xz_mm'][1]-a['radius_mm']) for a in inner]
minimum=min(pairs,key=lambda p:p['gap_lower_bound_mm']);minouter=min(outerchecks,key=lambda p:p['gap_lower_bound_mm']);minyoke=min(yokechecks,key=lambda p:p['gap_lower_bound_mm'])
assert len(inner)==96 and sum(a['side_mm']==3 for a in inner)==36
assert minimum['gap_lower_bound_mm']>=.5 and minouter['gap_lower_bound_mm']>=.5 and minyoke['gap_lower_bound_mm']>=.5
assert seg3[0][0]==-35 and seg3[-1][1]==35 and all(b[0]-a[1]==2 for a,b in zip(seg3,seg3[1:]))
cross_checks=[]
for sgn in (-1,1):
    groups=[dict(g,px=sgn*g['xabs']) for g in sections]
    for i,a in enumerate(groups):
        for b in groups[i+1:]:
            if a['side']==3 or b['side']==3:
                gap=math.hypot(a['px']-b['px'],a['z']-b['z'])-(a['side']+b['side'])/math.sqrt(2)
                cross_checks.append(dict(a=a['name'],b=b['name'],gap_mm=gap))
cross_checks.sort(key=lambda p:p['gap_mm'])
proposal=dict(status='geometry_proposal_only_not_approved_for_field_execution',source_run=str(S),source_selected='eval_0036',
             source_case_SHA256=hashlib.sha256(SRC.read_bytes()).hexdigest(),
             requested_server='192.222.53.15',server_access_attempted=False,server_GPU_unverified=True,
             full_depth_mm=70,outer_angle_deg=16,outer_fixed=True,yoke_thickness_mm=11.5,yoke_bottom_z_mm=-11.5,
             slits=False,ROI=cfg['ROI'],objective=cfg['objective'],constraints=cfg['constraints'],
             section_groups=sections,inner5_intervals_mm=seg5,inner3_intervals_mm=seg3,
             inner5_depth_gap_mm=2.5,inner3_depth_gap_mm=2,physical_magnet_count=98,
             counts=dict(inner5=60,inner3=36,outer=2),proposed_variables=dict(inner5=18,inner3=9,total=27,outer=0),
             proposed_symmetry='LR mirrored shapes / magnetic Mx even Mz odd; front-back shared, full 3D domain.',
             initial_angles='Not fixed by this drawing. Shapes shown at 0 deg, arrows left; not adopted optimization angles.',
             previous_total_magnet_count=82,inner_volume_mm3=21240,previous_inner_volume_mm3=20160,
             position_rule='Keep x of existing small magnets. New lower row at the same x=+/-3.8 as middle. Maximize middle height under top, then maximize lower height under middle; round down to 0.05mm.',
             exact_middle_max_z_mm=mid_exact,exact_lower_max_z_given_mid15_mm=lower_exact_for_mid15,
             proposed_middle_z_mm=15.,proposed_lower_z_mm=10.25,new_FEM_solves=0,optimization_started=False)
checks=dict(passed=True,method='Analytic circumscribed-circle / axial-interval enclosure for arbitrary independent xz rotations, including full 360 degrees. No angular sampling approximation.',
            all_inner_pair_count=len(pairs),minimum_inner_inner=minimum,minimum_inner_outer=minouter,minimum_inner_yoke=minyoke,
            minimum_inner_middle_top_gap_mm=math.hypot(top['xabs']-mid['xabs'],top['z']-mid['z'])-2*r3,
            lower_middle_gap_mm=mid['z']-lower['z']-2*r3,section_pairs=cross_checks,
            outer_yoke_contact='Intentional full-bottom contact inherited byte-for-byte, fixed 16 degrees; not a noncontact constraint.',
            end_steel_vertical_mm=cfg['geometry_contract']['outer_remaining_steel_mm'],
            CAD_rebuilt=False,mesh_quality_checked=False,manufacturing_tolerance_certified=False,
            proof_notes=['Every rotating square is contained in its circumcircle extruded along y. Distances between envelopes lower-bound solid distances.',
                         'Steel is entirely at z<=0; inner center height minus circumradius gives a global lower bound.',
                         'Outer prisms are unchanged, point-to-convex-polygon distance minus inner circumradius gives a global lower bound.',
                         'All cross-size y overlap pairs checked, including mismatched 5/6 segmentation.',
                         'Finite-element mesh and actual shape/magnetization sensitivity are not checked by this geometry-only proposal.'])
(R/'source').mkdir(exist_ok=True)
(R/'source/baseline_selected_case3d.json').write_bytes(SRC.read_bytes())
for p,v in [(R/'config/proposal.json',proposal),(R/'validation/clearance_all_angles.json',checks)]:p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
with (O/'magnet_centers.csv').open('w',newline='',encoding='utf8') as f:
    w=csv.writer(f);w.writerow(['name','cross_section_mm','x_mm','z_mm','y_start_mm','y_end_mm','length_mm'])
    for a in inner:w.writerow([a['name'],a['side_mm'],*a['center_xz_mm'],*a['y_interval_mm'],a['y_interval_mm'][1]-a['y_interval_mm'][0]])

plt.rcParams.update({'font.family':'sans-serif','font.size':12,'axes.unicode_minus':False})
font=FontProperties(fname='C:/Windows/Fonts/msgothic.ttc')
plt.rcParams['font.family']=font.get_name()
fig=plt.figure(figsize=(18,12),facecolor='#f6f8fc')
gs=fig.add_gridspec(2,2,width_ratios=[1.75,1],height_ratios=[1.55,1],left=.055,right=.965,top=.87,bottom=.16,hspace=.30,wspace=.20)
ax=fig.add_subplot(gs[0,0]);zoom=fig.add_subplot(gs[0,1]);depth=fig.add_subplot(gs[1,:])
colors={5:'#e4aa53',3:'#37ad99'};outline='#253a52'
for a in [ax,zoom]:
    a.set_facecolor('white');a.grid(alpha=.16);a.set_aspect('equal');a.set_xlabel('x [mm]');a.set_ylabel('z [mm]')
    for g in sections:
        if a is zoom and g['side']!=3:continue
        for sign in (-1,1):
            x=sign*g['xabs'];z=g['z'];h=g['side']/2
            a.add_patch(Circle((x,z),g['side']/math.sqrt(2),fill=False,ec=colors[g['side']],ls=(0,(3,2)),lw=1.2,alpha=.75))
            a.add_patch(Rectangle((x-h,z-h),g['side'],g['side'],fc=colors[g['side']],ec=outline,lw=1.4))
            a.annotate('',(x-.32*g['side'],z),(x+.32*g['side'],z),arrowprops=dict(arrowstyle='-|>',color=outline,lw=1.2))
    a.axvline(0,color='#8798ab',ls=':',lw=1)
alpha=math.radians(16);beta=math.asin(11.5/30)
arc=np.c_[20+30*np.cos(np.linspace(alpha,beta,150)),-30*np.sin(np.linspace(alpha,beta,150))]
right=np.vstack([[20,0],arc,[20,-11.5]])
left=right.copy();left[:,0]*=-1
continuous=np.vstack([[-20,0],[20,0],arc,np.c_[-arc[::-1,0],arc[::-1,1]],[-20,0]])
ax.add_patch(Polygon(continuous,fc='#899caf',ec=outline,lw=1.4))
for d in outer:
    poly=np.array(d['vertices_mm']);ax.add_patch(Polygon(poly,fc='#cb6864',ec=outline,lw=1.6))
    c=poly.mean(axis=0);mag=np.array(cfg['magnets'][d['name']]['Br_xyz_T'])[[0,2]];mag=mag/np.linalg.norm(mag)*5
    ax.annotate('',c+mag,c-mag,arrowprops=dict(arrowstyle='-|>',color=outline,lw=2.0))
    ax.text(c[0],c[1]+8,'N35H / 16°',ha='center',fontsize=11)
yslice=3.;factor=math.sqrt(1-(yslice/7.5)**2)
ax.add_patch(Ellipse((0,36),15*factor,3*factor,fc='#b6cbe5',ec='#426283',lw=1.7))
ax.annotate('ROI中心 z = 36 mm\n楕円体 15 × 15 × 3 mm',xy=(7,36),xytext=(18,32),fontsize=11,
            arrowprops=dict(arrowstyle='-',color=outline),color=outline)
ax.set_xlim(-58,58);ax.set_ylim(-15,42)
ax.set_title('断面 y = 3 mm：内側は形状角0°で表示（最適化初期角は未指定）',fontsize=13,pad=10)
ax.text(-54,-8,'ヨーク厚 11.5 mm / スリットなし',fontsize=11,color=outline)
zoom.set_xlim(-8.7,8.7);zoom.set_ylim(7.4,23.)
zoom.set_title('3 mm角：左右対称の3段配置',fontsize=14,pad=10)
for z,label in [(19.75,'上段 19.75'),(15,'中段 15.00'),(10.25,'追加 10.25')]:
    zoom.text(0,z+.12,label,ha='center',va='center',fontsize=9.5,bbox=dict(fc='white',ec='none',alpha=.9,pad=1.0))
for sgn in (-1,1):
    zoom.add_patch(Rectangle((sgn*3.8-1.5,12.15-1.5),3,3,fill=False,ec='#687d95',ls=':',lw=1.5))
zoom.annotate('旧中段 z=12.15',xy=(-3.8,12.15),xytext=(-8.4,7.7),fontsize=9.5,arrowprops=dict(arrowstyle='-',color='#687d95'))
zoom.text(0,22.5,'点線円＝任意角度での回転包絡',ha='center',fontsize=10)
depth.set_xlim(-38,38);depth.set_ylim(-.8,4.2);depth.set_yticks([.35,1.45,2.55,3.65],['3 mm角：追加下段','3 mm角：移動中段','3 mm角：上段','5 mm角：全3段'])
depth.set_xlabel('奥行 y [mm]（全長70 mm）');depth.grid(axis='x',alpha=.18);depth.axvline(0,color='#8798ab',ls=':')
for z,ints,size in [(3.65,seg5,5),(2.55,seg3,3),(1.45,seg3,3),(.35,seg3,3)]:
    for lo,hi in ints:
        depth.add_patch(Rectangle((lo,z-.32),hi-lo,.64,fc=colors[size],ec=outline,lw=1.2))
        depth.text((lo+hi)/2,z,f'{hi-lo:g}',ha='center',va='center',fontsize=11)
depth.text(0,-.55,'3 mm角の中心 y = ±6, ±18, ±30 mm ／ y=0は2 mmの間隙',ha='center',fontsize=11)
depth.set_xticks([-35,-30,-18,-6,0,6,18,30,35])
depth.set_title('奥行配置：5 mm角は12 mm×5・隙間2.5 mm、3 mm角は10 mm×6・隙間2 mm',fontsize=13,pad=14)
box=depth.get_position();depth.set_position([.14,box.y0,.825,box.height])
fig.text(.055,.955,'3 mm角磁石の6分割・中段上昇・下段追加案',fontsize=26,color=outline,weight='bold')
fig.text(.055,.915,'奥行70 mm / 全98磁石 / 左右・前後対称を継承した27角度の案 / 外側16°固定',fontsize=15,color=outline)
fig.text(.055,.105,f'全回転角での最小隙間：{minimum["gap_lower_bound_mm"]:.6f} mm（必要値0.5 mm以上）  |  中段−上段：{checks["minimum_inner_middle_top_gap_mm"]:.6f} mm',fontsize=13,color=outline)
fig.text(.055,.072,'5 mm角の位置は変更なし。新下段は x=±3.8 mm。図の左向き矢印は配置説明用で、最適化初期値の指定ではありません。',fontsize=12,color=outline)
fig.text(.055,.043,'形状包絡による非接触確認のみ。製造公差は未評価。磁場・メッシュ・感度検証およびGPUサーバー接続・最適化は未実行。',fontsize=12,color=outline)
fig.savefig(O/'proposed_geometry.png',dpi=200,facecolor=fig.get_facecolor())
fig.savefig(O/'proposed_geometry.svg',facecolor=fig.get_facecolor());plt.close(fig)
text=f'''3 mm角磁石 6分割・中段上昇・下段追加案（磁場計算なし）
元: {S.name} / eval_0036
全長70 mm、外側16度固定、ヨーク11.5 mm、スリットなし、ROI全径15x15x3中心z36を継承。
5 mm角: 12 mm x5、奥行隙間2.5 mm、60個。配置は変更なし。
3 mm角: 10 mm x6、奥行隙間2 mm。左右それぞれ上・中・追加下段、36個。
上段中心 x=+-4,z19.75 mmは維持。中段 x=+-3.8,z12.15 ->15.00 mm。追加下段 x=+-3.8,z10.25 mm。
上段を固定した中段高さの厳密上限（0.5mm隙間）は {mid_exact:.9f} mm。
中段15 mm固定で新下段高さの厳密上限は {lower_exact_for_mid15:.9f} mm。
各高さは上限を超えない0.05 mm単位の値を提案。全回転角で少なくとも {minimum['gap_lower_bound_mm']:.9f} mm。
5 mm角と3 mm角の奥行分割面は一致しないが、重なる区間すべてを含む4560組の内側磁石間を解析的に検査。
外側2個を含み計98個。左右/前後対称維持なら内側27角度（5 mm角18 +3 mm角9）。外側は固定。
3 mm角群は前後3ペア（|y|=6,18,30）。中央y0に磁石はない。
材料は内側N40, Br={cfg['Br_full_T']}, mur=1.05、外側N35H。強度1。
目的・平均28mT・非接触0.5mm・ヨーク鉛直残厚3mmの制約は継承。数値精度変更なし。
初期角度はこの図で確定していない。図は全内側角0度の形状と左向き磁化を表示。
製造公差未評価。最小余裕 {minimum['gap_lower_bound_mm']-.5:.9f} mmは名目値で、組立精度の保証ではない。
新規磁場計算/最適化/サーバー接続なし。指定計算先192.222.53.15のGPU・環境・ホスト鍵は未確認。
'''
(O/'conditions.txt').write_text(text,encoding='utf8')
(R/'ACTIVE_WORKFLOW.txt').write_text('GEOMETRY PROPOSAL ONLY. Active script code/propose_geometry.py. Inherited D05 template scripts are not valid for execution of this proposed model. No solver authorization in this step.\n')
(R/'config/experiment.json').write_text(json.dumps(dict(stage='geometry_proposal',execution_enabled=False,threads=1,BLAS_threads=1,new_FEM_solves=0,proposal='proposal.json'),indent=2)+'\n')
print(json.dumps(dict(output=str(O),counts=proposal['counts'],variables=proposal['proposed_variables'],mid_exact=mid_exact,lower_exact=lower_exact_for_mid15,minimum=minimum,minouter=minouter,minyoke=minyoke,passed=checks['passed']),indent=2))
