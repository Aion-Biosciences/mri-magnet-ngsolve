"""Local plots and lightweight reproducibility bundle from verified EC2 return."""
from pathlib import Path
import json,csv,hashlib,zipfile,math,datetime
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.colors import LogNorm
R=Path(__file__).resolve().parent;E=R/'ec2_return';D=R/'delivery_ec2';D.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
c=read(E/'config/case.json');initial=read(E/'results/initial.json');old=read(E/'config/source_yoke10_validation.json')
opt=read(E/'results/optimization_result.json');sel=read(E/'results/selected_candidate.json');vs=read(E/'results/independent_validation.json');m=vs['cold'];alpha=m['outer_angle_deg']
assert read(E/'results/ec2_consistency.json')['passed']
for label,v in vs.items():
 assert v['mean_B_T']>=.06,(label,v['mean_B_T'])
 assert v['layout']['minimum_inner_clearance_mm']>=.5-1e-8
 assert max(abs(np.array(v['angles_rad'])-np.array(sel['record']['angles_rad'])))<1e-12
 assert abs(v['outer_angle_deg']-sel['outer_angle_deg'])<1e-12
 assert v['state']['strict_residual_target_met'] or v['state']['roundoff_limited_accepted']
 assert v['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-10
data=np.load(E/'output/field_map.npz');x,z,v=data['x_mm'],data['z_mm'],data['vectors'];mag=np.linalg.norm(v,axis=-1)*1000
plt.rcParams.update({'font.family':'Meiryo','axes.unicode_minus':False})
fig,ax=plt.subplots(figsize=(13.2,10));fig.subplots_adjust(left=.075,right=.9,bottom=.19,top=.75)
im=ax.pcolormesh(x,z,mag,cmap='turbo',norm=LogNorm(1,3000),shading='auto',rasterized=True)
ax.streamplot(x[0,:],z[:,0],v[...,0],v[...,1],density=3.5,color=(1,1,1,.78),linewidth=.35,arrowsize=.43)
for i,s in enumerate(m['layout']['solids']):
 p=np.array(s['vertices_mm']);ax.add_patch(Polygon(p,fill=False,ec='#102435',lw=1.12,zorder=5))
 if i:
  angle=([90+alpha,270-alpha][i-1] if i<3 else m['angles_deg'][i-3]);u=np.array([math.cos(math.radians(angle)),math.sin(math.radians(angle))]);q=p.mean(0);L=7 if i<3 else 1.8
  ax.annotate('',xy=q+u*L/2,xytext=q-u*L/2,arrowprops=dict(arrowstyle='-|>',color='#102435',lw=1.1,mutation_scale=10),zorder=6)
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec='#ff4ba0',lw=2,zorder=8));ax.plot(0,40,'+',color='#ff4ba0');ax.axhline(0,color='white',ls=':',lw=.8)
ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面基準）',xlim=(-52,52),ylim=(-14,60),aspect='equal')
cb=fig.colorbar(im,ax=ax,pad=.023,fraction=.035,extend='both');cb.set_label('|B| [mT]（対数 1–3000、範囲外は端色）');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
restoration=sel.get('feasibility_restoration')
if restoration:fig.text(.08,.910,f'検証余裕の補正：外角 {restoration["outer_delta_deg"]:+.6f}°／内側角度は変更なし',fontsize=9,color='#485565')
fig.suptitle('中央ヨーク厚12 mm・主磁石20×20 mm：内側9対＋外側角の最適化',fontsize=16,y=.975)
fig.text(.08,.934,f'外角 {alpha:.5f}° / 外端残厚 {m["geometry_guard"]["outer_remaining_thickness_mm"]:.4f} mm / 全幅 {m["geometry_guard"]["whole_width_mm"]:.4f} mm',fontsize=11.3)
fig.text(.08,.872,f'ROI中心 |B| {m["center_Bmag_T"]*1000:.5f} mT　平均 {m["mean_B_T"]*1000:.5f} mT（下限60）\n面積一次フィット gx {m["gx_T_per_m"]:.3g}、gz {m["gz_T_per_m"]:.6f} T/m',fontsize=11.2)
fig.text(.08,.803,f'傾斜除去後 RMS {m["residual_RMS_ppm"]:.2f} ppm / 除去前 {m["RMS_ppm"]:.2f} ppm\nλ0.4 目的RMS {m["weighted_RMS_ppm"]:.2f} ppm（増厚後・外角15°初期 {initial["weighted_RMS_ppm"]:.2f} ppm）',fontsize=11)
fig.text(.08,.09,'ROI：中心z40、全幅15×全高3 mmの楕円。RMSは面積平均 |B| で規格化。\n全磁石強度1固定、内側中心固定。主磁石と切削ヨークは外角に連動。2D奥行無限。',fontsize=10)
fig.text(.08,.035,f'独立cold・細分・外境界の最小平均 {min(r["mean_B_T"] for r in vs.values())*1000:.5f} mT。\n実形状の最小間隙 {m["layout"]["minimum_inner_clearance_mm"]:.6f} mm。実用終了、厳密KKT未認証。',fontsize=9.4,color='#485565')
png=D/'inner18_yoke12_mainangle_ROIz40_mean60.png';fig.savefig(png,dpi=185,facecolor='white');plt.close(fig)
rows=[]
seed=read(E/'migration/local_best_checkpoint.json')['record']
for name,r in [('source_yoke10_outer15',old),('initial_yoke12_outer15',initial),('EC2_migration_checkpoint',seed)]+list(vs.items()):
 rows.append(dict(case=name,outer_deg=r.get('outer_angle_deg',15.),center_mT=r['center_Bmag_T']*1000,mean_mT=r['mean_B_T']*1000,margin_mT=(r['mean_B_T']-.06)*1000,gx_T_m=r['gx_T_per_m'],gz_T_m=r['gz_T_per_m'],residual_RMS_ppm=r['residual_RMS_ppm'],total_RMS_ppm=r['RMS_ppm'],weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_mT=r['mean_B_T']*r['residual_RMS_ppm']/1000,total_RMS_mT=r['mean_B_T']*r['RMS_ppm']/1000,relative_residual=r['state']['final_relative_residual'],strict_residual_met=r['state']['strict_residual_target_met'],roundoff_accepted=r['state']['roundoff_limited_accepted']))
with (D/'metrics.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with (D/'final_magnets.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['ID','center_x_mm','center_z_mm','width_mm','height_mm','body_rotation_deg','magnetization_deg','fixed_strength'])
 for i,s in enumerate(m['layout']['solids'][1:]):
  p=np.array(s['vertices_mm']);q=p.mean(0)
  if i<2:w.writerow([['main_left','main_right'][i],*q,20,20,[alpha,-alpha][i],[90+alpha,270-alpha][i],1])
  else:
   j=i-2;t=m['angles_deg'][j];sz=c['geometry_mm']['inner_sizes_mm'][j];w.writerow(['M'+str(j+1),*q,sz,sz,t,t,1])
summary={'source_yoke10':rows[0],'initial_yoke12':rows[1],'migration_checkpoint':rows[2],'final':rows[3],'validation':rows[4:],'termination':opt['termination'],'iterations':opt['iterations'],'evaluations':opt['evaluations'],'geometry_guard':m['geometry_guard'],'minimum_gap_mm':m['layout']['minimum_inner_clearance_mm'],'mean_constraint_all_validations_passed':True,'feasibility_restoration':sel.get('feasibility_restoration'),'completed_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
raw=opt['selected']['record']
summary['raw_optimizer_endpoint']={k:raw[k] for k in ['mean_B_T','center_Bmag_T','weighted_RMS_ppm','residual_RMS_ppm','RMS_ppm','gx_T_per_m','gz_T_per_m','outer_angle_deg']}
summary['raw_optimizer_endpoint_note']='Pre-margin optimizer selection. Use final and validation for delivered map and adopted design.'
write(D/'summary.json',summary)
sources=read(R/'config/source_hashes.json');assert all(sha(Path(q['path']))==q['sha256'] for q in sources);write(D/'source_integrity.json',{'unchanged':True,'count':len(sources)})
heavy=[dict(path=str(p),relative_path=p.relative_to(E).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in E.rglob('*') if p.is_file() and p.suffix in ['.vol','.sol','.npz']];write(D/'heavy_local_files.json',heavy)
(D/'REPRODUCE.txt').write_text('Python3.11.17 / NGSolve6.2.2608, NumPy2.4.6, SciPy1.17.1. EC2 case source was transferred from the latest local feasible checkpoint, not reset to15deg. Check results/ec2_consistency.json for same-mesh cold Windows/Linux agreement. New clean case: restore code/config, migration reference meshes and original checkpoint (heavy files indexed separately), results/initial_candidate.json and local history, create required output directories, then run code/run_ec2.py under monitor.py. Resume from a completed EC2 checkpoint only after inspecting existing jobs and logs; do not duplicate. NG24 x3independent FEM, BLAS1. Physical constraints mean>=60mT, exact noncontact gap>=.5mm, yoke edge>=3mm are unchanged. SLSQP Hessian resets on migration. Original Newton target2e-14, gated roundoff ceiling5e-14 requires negligible state/ROI changes. Practical termination is not strict KKT or global convergence. Final field: final_checks/cold/state. All dense fields/meshes remain on Deer and EBS with SHA256 records. export_final.py creates field_map.npz; finish_ec2.py creates this figure and tables. No3D, Git or EC2 lifecycle changes.\n',encoding='utf8')
files=[]
for folder in ['code','config','results','checkpoints','migration']:
 files += [(p,p.relative_to(E).as_posix()) for p in (E/folder).rglob('*') if p.is_file() and p.suffix in ['.py','.json','.jsonl','.csv','.txt'] and p.stat().st_size<8_000_000]
files += [(p,p.relative_to(E).as_posix()) for p in (E/'batches').glob('*/batch_result.json')]
files += [(p,p.relative_to(E).as_posix()) for p in (E/'.progress').glob('*/events.jsonl')]
for label in vs:files.append((E/'final_checks'/label/'state/result.json',f'final_checks/{label}/state/result.json'))
for name in ['monitor.py','read_live.py','export_final.py']:files.append((E/name,name))
files += [(p,'delivery/'+p.name) for p in D.iterdir() if p.is_file() and p.suffix in ['.png','.json','.csv','.txt'] and p.name!='bundle_manifest.json']
files.append((Path(__file__),'finish_ec2.py'))
manifest=[dict(path=n,bytes=p.stat().st_size,sha256=sha(p)) for p,n in files];write(D/'bundle_manifest.json',manifest)
archive=D/'inner18_yoke12_mainangle_ROIz40_mean60_repro.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,6) as zf:
 for p,name in files:zf.write(p,name)
 zf.write(D/'bundle_manifest.json','delivery/bundle_manifest.json')
with zipfile.ZipFile(archive) as zf:assert zf.testzip() is None and all(hashlib.sha256(zf.read(r['path'])).hexdigest()==r['sha256'] for r in manifest)
assert archive.stat().st_size<10_000_000
print(json.dumps({'png':str(png),'zip':str(archive),'zip_bytes':archive.stat().st_size,'zip_sha256':sha(archive),'summary':summary}))
