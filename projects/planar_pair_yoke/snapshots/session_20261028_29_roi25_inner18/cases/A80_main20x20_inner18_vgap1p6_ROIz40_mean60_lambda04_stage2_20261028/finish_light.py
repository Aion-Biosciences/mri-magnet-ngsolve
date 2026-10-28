from pathlib import Path
import json,csv,hashlib,zipfile,math,datetime,ast
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.colors import LogNorm
R=Path(__file__).resolve().parent;D=R/'delivery'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
c=read(R/'config/case.json');initial=read(R/'results/initial.json');sel=read(R/'results/selected_candidate.json');opt=read(R/'results/optimization_result.json')
vs={n:read(R/'validation'/n/'evaluations'/('final_'+l)/'result.json') for n,l in [('base','cold'),('refined','fine'),('expanded','outer')]};m=vs['base']
for name,v in vs.items():
 assert v['mean_B_T']>=.060,(name,v['mean_B_T'])
 assert v['layout']['minimum_inner_clearance_mm']>=.5-1e-8
 assert np.max(abs(np.array(v['angles_rad'])-np.array(sel['record']['angles_rad'])))<1e-12
 assert v['state']['strict_residual_target_met'] or v['state']['roundoff_limited_accepted']
a=np.load(R/'output/field_map.npz');x,z,v=a['x_mm'],a['z_mm'],a['vectors'];mag=np.linalg.norm(v,axis=-1)*1e3
plt.rcParams.update({'font.family':'Meiryo','axes.unicode_minus':False})
fig,ax=plt.subplots(figsize=(13.2,10));fig.subplots_adjust(left=.075,right=.90,bottom=.20,top=.76)
im=ax.pcolormesh(x,z,mag,cmap='turbo',norm=LogNorm(1,3000),shading='auto',rasterized=True)
ax.streamplot(x[0,:],z[:,0],v[...,0],v[...,1],density=3.5,color=(1,1,1,.78),linewidth=.35,arrowsize=.43)
for i,s in enumerate(m['layout']['solids']):
 p=np.array(s['vertices_mm']);ax.add_patch(Polygon(p,fill=False,ec='#102435',lw=1.12,zorder=5))
 if not i:continue
 angle=[105,255][i-1] if i<3 else m['angles_deg'][i-3];u=np.array([math.cos(math.radians(angle)),math.sin(math.radians(angle))]);center=p.mean(0);L=7 if i<3 else 1.8
 ax.annotate('',xy=center+u*L/2,xytext=center-u*L/2,arrowprops=dict(arrowstyle='-|>',color='#102435',lw=1.1,mutation_scale=10),zorder=6)
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec='#ff4ba0',lw=2,zorder=8));ax.plot(0,40,'+',color='#ff4ba0');ax.axhline(0,color='white',ls=':',lw=.8)
ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面基準）',xlim=(-48,48),ylim=(-12,60),aspect='equal')
cb=fig.colorbar(im,ax=ax,pad=.023,fraction=.035,extend='both');cb.set_label('|B| [mT]（対数1–3000、範囲外は端色）');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
fig.suptitle('20×20 mm主磁石・内側18個：第二段階 / ROI z40 mm',fontsize=17,y=.975)
fig.text(.08,.925,'内側の本体＋磁化を一体回転・強度1固定 / 中心固定 / 実形状間隙≥0.5 mm',fontsize=11.3)
fig.text(.08,.872,f"ROI中心 |B| {m['center_Bmag_T']*1000:.5f} mT　平均 |B| {m['mean_B_T']*1000:.5f} mT（下限60）\n面積一次フィット gx {m['gx_T_per_m']:.3g}、gz {m['gz_T_per_m']:.6f} T/m",fontsize=11.3)
fig.text(.08,.803,f"傾斜除去後 RMS {m['residual_RMS_ppm']:.2f} ppm / 除去前 {m['RMS_ppm']:.2f} ppm\nλ0.4目的RMS {m['weighted_RMS_ppm']:.2f} ppm（第二段階初期 {initial['weighted_RMS_ppm']:.2f} ppm）",fontsize=11)
fig.text(.08,.098,'ROIは全幅15×全高3 mmの楕円、RMSは面積平均 |B| で規格化。主磁石15°、中央ヨーク厚10 mm。\n2D奥行無限。第一段階のM3/M4は強度0→1へ変更。初期の2ペアを小角度で幾何可行化。',fontsize=10)
fig.text(.08,.035,f"独立cold・細分・外境界で最小平均 {min(r['mean_B_T'] for r in vs.values())*1000:.5f} mT。\n最小実間隙 {m['layout']['minimum_inner_clearance_mm']:.5f} mm。実用停滞終了（厳密KKT未達）。検証詳細は再現データ参照。",fontsize=9.4,color='#485565')
png=D/'inner18_stage2_ROIz40_mean60.png';fig.savefig(png,dpi=185,facecolor='white');plt.close(fig)
rows=[]
for name,r in [('initial_stage2',initial)]+list(vs.items()):
 rows.append(dict(case=name,center_mT=r['center_Bmag_T']*1000,mean_mT=r['mean_B_T']*1000,margin_mT=(r['mean_B_T']-.06)*1000,gx_T_m=r['gx_T_per_m'],gz_T_m=r['gz_T_per_m'],residual_RMS_ppm=r['residual_RMS_ppm'],total_RMS_ppm=r['RMS_ppm'],weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_mT=r['mean_B_T']*r['residual_RMS_ppm']/1000,total_RMS_mT=r['mean_B_T']*r['RMS_ppm']/1000,relative_residual=r['state']['final_relative_residual'],strict_residual_met=r['state']['strict_residual_target_met'],roundoff_accepted=r['state']['roundoff_limited_accepted']))
with (D/'metrics.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with (D/'final_magnets.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['ID','center_x_mm','center_z_mm','side_mm','body_and_magnetization_angle_deg','fixed_strength'])
 for i,(p,s,t) in enumerate(zip(c['geometry_mm']['inner_centers_xz_mm'],c['geometry_mm']['inner_sizes_mm'],m['angles_deg'])):w.writerow([i+1,*p,s,t,1])
summary=dict(initial=rows[0],final=rows[1],validation=rows[2:],termination=opt['termination'],iterations=opt['iterations'],evaluations=opt['evaluations'],epochs=opt['epochs'],minimum_gap_mm=m['layout']['minimum_inner_clearance_mm'],geometry_transition=read(R/'results/initial_geometry_projection.json'),mean_constraint_all_validations_passed=True,completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
summary['iteration_scope']='Final corrected continuation; earlier attempts are preserved separately in attempts/ and .progress/'
summary['source_stage1_metrics']={k:read(R/'config/stage1_adopted_source.json')['record'].get(k) for k in ['mean_B_T','center_Bmag_T','weighted_RMS_ppm','residual_RMS_ppm','RMS_ppm','gx_T_per_m','gz_T_per_m']}
write(D/'summary.json',summary)
sources=read(R/'config/source_hashes.json');assert all(sha(Path(q['path']))==q['sha256'] for q in sources);write(D/'source_integrity.json',dict(unchanged=True,count=len(sources)))
heavy=[dict(path=str(p),relative_path=p.relative_to(R).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in R.rglob('*') if p.is_file() and p.suffix in ['.vol','.sol','.npz']];write(D/'heavy_local_files.json',heavy)
(D/'README.txt').write_text('NGSolve6.2.2608 / Python3.11.9. Infinite-depth planar2D. Run code/run_stage2.py initial, optimize; prepare_validations.py then isolated validation run_stage2.py validate --label cold|fine|outer. All permanent magnets strength1; nine mirror-pair body and magnetization angles. Geometry checked before FEM; gap>=0.5mm. Main15deg and fixed centers. ROI z40 full15x3 ellipse, mean>=0.060T, lambda0.4. Mesh deformation is a reference-coordinate pullback; optimization checkpoint coefficients require F inverse-transpose. Final independent validation fields use actual physical meshes and can be loaded normally. Heavy meshes/fields indexed by path/SHA256. read_live.py reports5s heartbeat separately from numerical progress. Never overwrite this frozen result. No routine PDE finite-difference test; algebraic adjoint/tangent test and geometry/telemetry smoke tests recorded. Original target2e-14; roundoff acceptance below5e-14 requires negligible correction/ROI drift and is explicitly recorded.\n',encoding='utf8')
files=[]
for d in ['code','config','results','checkpoints','attempts','output','delivery']:
 files += [p for p in (R/d).rglob('*') if p.is_file() and p.suffix in ['.py','.json','.jsonl','.csv','.txt','.png'] and p.stat().st_size<8_000_000 and p.name!='bundle_manifest.json']
files += list(R.glob('*.py'))
files += [p for p in (R/'validation').glob('*.json') if p.is_file()]
for name,l in [('base','cold'),('refined','fine'),('expanded','outer')]:files.append(R/'validation'/name/'evaluations'/('final_'+l)/'result.json')
files=sorted(set(files));manifest=[dict(path=p.relative_to(R).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in files];write(D/'bundle_manifest.json',manifest)
archive=D/'inner18_stage2_ROIz40_mean60_repro.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,6) as zf:
 for p in files+[D/'bundle_manifest.json']:zf.write(p,p.relative_to(R).as_posix())
with zipfile.ZipFile(archive) as zf:assert zf.testzip() is None and all(hashlib.sha256(zf.read(r['path'])).hexdigest()==r['sha256'] for r in manifest)
assert archive.stat().st_size<10_000_000
print(json.dumps(dict(png=str(png),zip=str(archive),zip_bytes=archive.stat().st_size,zip_sha256=sha(archive),summary={k:v for k,v in summary.items() if k!='geometry_transition'})))
