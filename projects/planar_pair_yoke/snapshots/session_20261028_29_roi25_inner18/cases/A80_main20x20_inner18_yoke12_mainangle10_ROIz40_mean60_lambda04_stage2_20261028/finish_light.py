from pathlib import Path
import json,csv,hashlib,zipfile,math,sys,datetime
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.colors import LogNorm
R=Path(__file__).resolve().parent;D=R/'delivery'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
c=read(R/'config/case.json');initial=read(R/'results/initial.json');old=read(R/'config/source_yoke10_validation.json')
opt=read(R/'results/optimization_result.json');sel=read(R/'results/selected_candidate.json');vs=read(R/'results/independent_validation.json');m=vs['cold'];alpha=m['outer_angle_deg']
for n,v in vs.items():
 assert v['mean_B_T']>=.06
 assert v['layout']['minimum_inner_clearance_mm']>=.5-1e-8
 assert max(abs(np.array(v['angles_rad'])-np.array(sel['record']['angles_rad'])))<1e-12
 assert abs(v['outer_angle_deg']-sel['outer_angle_deg'])<1e-12
 assert v['state']['strict_residual_target_met'] or v['state']['roundoff_limited_accepted']
 assert v['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-10
data=np.load(R/'output/field_map.npz');x,z,v=data['x_mm'],data['z_mm'],data['vectors'];mag=np.linalg.norm(v,axis=-1)*1000
plt.rcParams.update({'font.family':'Meiryo','axes.unicode_minus':False})
fig,ax=plt.subplots(figsize=(13.2,10));fig.subplots_adjust(left=.075,right=.9,bottom=.2,top=.76)
im=ax.pcolormesh(x,z,mag,cmap='turbo',norm=LogNorm(1,3000),shading='auto',rasterized=True)
ax.streamplot(x[0,:],z[:,0],v[...,0],v[...,1],density=3.5,color=(1,1,1,.78),linewidth=.35,arrowsize=.43)
for i,s in enumerate(m['layout']['solids']):
 p=np.array(s['vertices_mm']);ax.add_patch(Polygon(p,fill=False,ec='#102435',lw=1.12,zorder=5))
 if i:
  angle=([90+alpha,270-alpha][i-1] if i<3 else m['angles_deg'][i-3]);u=np.array([math.cos(math.radians(angle)),math.sin(math.radians(angle))]);q=p.mean(0);L=7 if i<3 else 1.8
  ax.annotate('',xy=q+u*L/2,xytext=q-u*L/2,arrowprops=dict(arrowstyle='-|>',color='#102435',lw=1.1,mutation_scale=10),zorder=6)
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec='#ff4ba0',lw=2,zorder=8));ax.plot(0,40,'+',color='#ff4ba0');ax.axhline(0,color='white',ls=':',lw=.8)
ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面基準）',xlim=(-52,52),ylim=(-14,60),aspect='equal')
cb=fig.colorbar(im,ax=ax,pad=.023,fraction=.035,extend='both');cb.set_label('|B| [mT]（対数1–3000、範囲外は端色）');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
fig.suptitle('中央ヨーク厚12 mm・主磁石20×20 mm：内側9対＋外側角の最適化',fontsize=16,y=.975)
fig.text(.08,.925,f'外角 {alpha:.5f}° / 外端残厚 {m["geometry_guard"]["outer_remaining_thickness_mm"]:.4f} mm / 全幅 {m["geometry_guard"]["whole_width_mm"]:.4f} mm',fontsize=11.3)
fig.text(.08,.872,f'ROI中心 |B| {m["center_Bmag_T"]*1000:.5f} mT　平均 {m["mean_B_T"]*1000:.5f} mT（下限60）\n面積一次フィット gx {m["gx_T_per_m"]:.3g}、gz {m["gz_T_per_m"]:.6f} T/m',fontsize=11.2)
fig.text(.08,.803,f'傾斜除去後 RMS {m["residual_RMS_ppm"]:.2f} ppm / 除去前 {m["RMS_ppm"]:.2f} ppm\nλ0.4目的RMS {m["weighted_RMS_ppm"]:.2f} ppm（増厚後・外角15°初期 {initial["weighted_RMS_ppm"]:.2f} ppm）',fontsize=11)
fig.text(.08,.098,'ROIは中心z40・全幅15×全高3 mmの楕円。RMSは実際の面積平均 |B| で規格化。\n全磁石強度1固定、内側中心固定、主磁石と切削ヨークは外角に連動。2D奥行無限。',fontsize=10)
fig.text(.08,.035,f'独立cold・細分・外境界で最小平均 {min(r["mean_B_T"] for r in vs.values())*1000:.5f} mT。\n実形状最小間隙 {m["layout"]["minimum_inner_clearance_mm"]:.6f} mm。実用終了・厳密KKT未認定。',fontsize=9.4,color='#485565')
png=D/'inner18_yoke12_mainangle_ROIz40_mean60.png';fig.savefig(png,dpi=185,facecolor='white');plt.close(fig)
rows=[]
for n,r in [('source_yoke10_outer15',old),('initial_yoke12_outer15',initial)]+list(vs.items()):
 rows.append(dict(case=n,outer_deg=r.get('outer_angle_deg',15.),center_mT=r['center_Bmag_T']*1000,mean_mT=r['mean_B_T']*1000,margin_mT=(r['mean_B_T']-.06)*1000,gx_T_m=r['gx_T_per_m'],gz_T_m=r['gz_T_per_m'],residual_RMS_ppm=r['residual_RMS_ppm'],total_RMS_ppm=r['RMS_ppm'],weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_mT=r['mean_B_T']*r['residual_RMS_ppm']/1000,total_RMS_mT=r['mean_B_T']*r['RMS_ppm']/1000,relative_residual=r['state']['final_relative_residual'],strict_residual_met=r['state']['strict_residual_target_met'],roundoff_accepted=r['state']['roundoff_limited_accepted']))
with (D/'metrics.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with (D/'final_magnets.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['ID','center_x_mm','center_z_mm','width_mm','height_mm','body_rotation_deg','magnetization_deg','fixed_strength'])
 for i,s in enumerate(m['layout']['solids'][1:]):
  p=np.array(s['vertices_mm']);q=p.mean(0)
  if i<2:w.writerow([['main_left','main_right'][i],*q,20,20,[alpha,-alpha][i],[90+alpha,270-alpha][i],1])
  else:
   j=i-2;t=m['angles_deg'][j];sz=c['geometry_mm']['inner_sizes_mm'][j];w.writerow(['M'+str(j+1),*q,sz,sz,t,t,1])
summary={'source_yoke10':rows[0],'initial_yoke12':rows[1],'final':rows[2],'validation':rows[3:],'termination':opt['termination'],'iterations':opt['iterations'],'evaluations':opt['evaluations'],'geometry_guard':m['geometry_guard'],'minimum_gap_mm':m['layout']['minimum_inner_clearance_mm'],'mean_constraint_all_validations_passed':True,'completed_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
write(D/'summary.json',summary)
sources=read(R/'config/source_hashes.json');assert all(sha(Path(q['path']))==q['sha256'] for q in sources);write(D/'source_integrity.json',{'unchanged':True,'count':len(sources)})
heavy=[dict(path=str(p),relative_path=p.relative_to(R).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in R.rglob('*') if p.is_file() and p.suffix in ['.vol','.sol','.npz']];write(D/'heavy_local_files.json',heavy)
(D/'README.txt').write_text('Infinite-depth planar2D; NGSolve6.2.2608 Python3.11.9. In a NEW clean case with config, run code/run_ten.py initial then code/run_scaled.py; see REPRODUCE.txt. Nine mirror-pair inner body/magnetization rotations plus symmetric main20x20 outer angle7..asin(.45). Central yoke12mm; inner centers fixed. All strength1; mean>=.060T, ROI z40 full15x3, lambda.4. Main outer bottom x+-40, inner bottomz0; wholewidth80+40sin(alpha) has no additional upper constraint; yoke edge>=3mm; exact polygon clearance>=.5mm. Inner gradients use unchanged shape adjoints, outer derivative uses remeshed feasible three-point stencil. Never reuse state-dependent tangent between states. 3parallel workers x4NGthreads; BLAS1. read_live.py separates5s heartbeat from numerical progress. Independent final fields are on their physical mesh. Heavy field/mesh data remain local with SHA256 in heavy_local_files.json. Original residual target2e-14; documented roundoff fallback ceiling5e-14 only if state/ROI/objective stable. No routine PDE gradient-check run, 3D, Git, EC2 action. Never overwrite frozen results.\n',encoding='utf8')
files=[]
for d in ['code','config','results','checkpoints','validation','output','delivery']:
 files += [p for p in (R/d).rglob('*') if p.is_file() and p.suffix in ['.py','.json','.jsonl','.csv','.txt','.png'] and p.stat().st_size<8_000_000 and p.name!='bundle_manifest.json']
files += [R/n for n in ['read_live.py','monitor.py','test_geometry.py','check_driver.py','draw_initial.py','export_final.py','finish_light.py','prepare_scaled_recovery.py','test_scaled_recovery.py','audit_final.py','test_atomic_progress.py','resume_after_disconnect.py']]
files += list((R/'batches').glob('*/batch_result.json'))
for n in vs:files.append(R/'final_checks'/n/'state/result.json')
files=sorted(set(files));manifest=[dict(path=p.relative_to(R).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in files];write(D/'bundle_manifest.json',manifest)
archive=D/'inner18_yoke12_mainangle_ROIz40_mean60_repro.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,6) as zf:
 for p in files+[D/'bundle_manifest.json']:zf.write(p,p.relative_to(R).as_posix())
with zipfile.ZipFile(archive) as zf:assert zf.testzip() is None and all(hashlib.sha256(zf.read(r['path'])).hexdigest()==r['sha256'] for r in manifest)
assert archive.stat().st_size<10_000_000
print(json.dumps({'png':str(png),'zip':str(archive),'zip_bytes':archive.stat().st_size,'zip_sha256':sha(archive),'summary':summary}))
