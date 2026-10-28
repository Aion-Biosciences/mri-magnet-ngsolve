"""Render the independently verified field and retain a small reproducible bundle."""
from pathlib import Path
import json,csv,math,hashlib,zipfile,datetime,ast
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent;D=R/'delivery';D.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
c=read(R/'config/case.json');sel=read(R/'results/selected_candidate.json');opt=read(R/'results/optimizer_result.json');initial=read(R/'results/initial_metrics.json')
labels=['base','refined','expanded'];vs={label:read(R/'validation'/label/'results/validation.json') for label in labels};m=vs['base']
assert all(v['mean_B_T']>=.06 and v['strength_constraints_passed'] for v in vs.values())
assert all(np.max(abs(np.array(v['parameters'])-sel['parameters']))<1e-15 for v in vs.values())
g=read(R/'preview/geometry_config.json');a=np.load(R/'validation/base/results/field_map.npz');x,z,v=a['x_mm'],a['z_mm'],a['vectors'];mag=np.linalg.norm(v,axis=-1)*1e3
plt.rcParams.update({'font.family':FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name(),'axes.unicode_minus':False})
fig,ax=plt.subplots(figsize=(13.2,10));fig.subplots_adjust(left=.075,right=.90,bottom=.17,top=.76)
im=ax.pcolormesh(x,z,mag,cmap='turbo',norm=LogNorm(1,3000),shading='auto',rasterized=True)
ax.streamplot(x[0,:],z[:,0],v[...,0],v[...,1],density=3.5,color=(1,1,1,.78),linewidth=.35,arrowsize=.43)
ii=0
for solid in g['solids']:
 p=np.array(solid['vertices_mm']);ax.add_patch(Polygon(p,closed=True,fill=False,ec='#101b24',lw=1.12,zorder=5))
 if solid['kind']=='steel':continue
 if solid['kind']=='main':angle=solid['magnetization_direction_deg'];strength=1.;length=7.
 else:
  angle=m['angles_deg'][ii];strength=m['strengths'][ii];length=2.1 if solid['side_mm']==5 else 1.3;ii+=1
 if strength<1e-8:continue
 u=np.array([math.cos(math.radians(angle)),math.sin(math.radians(angle))]);center=p.mean(0);length*=max(.25,strength)
 ax.annotate('',xy=center+u*length/2,xytext=center-u*length/2,arrowprops={'arrowstyle':'-|>','color':'#101b24','lw':1.15,'mutation_scale':11},zorder=6)
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec='#ff4ba0',lw=2,zorder=8));ax.plot(0,40,'+',color='#ff4ba0',ms=7,zorder=8)
ax.axhline(0,color='white',lw=.8,ls=':');ax.text(44,1.1,'ヨーク上面 z = 0',color='white',ha='right',fontsize=9)
ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面基準）',xlim=(-48,48),ylim=(-12,60),aspect='equal')
cb=fig.colorbar(im,ax=ax,pad=.023,fraction=.035,extend='both');cb.set_label('|B| [mT]（対数1〜3000、範囲外は端色）');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
fig.suptitle('20 × 20 mm主磁石・内側18個：ROI z40 mm・縦間隙1.6 mm',fontsize=17,y=.975)
fig.text(.08,.928,'形状・位置固定／内側の磁化方向と強度 0〜1／平均 |B| ≥ 60 mT／λ = 0.4',fontsize=11.3)
fig.text(.08,.878,f"ROI中心 |B| = {m['center_Bmag_T']*1e3:.5f} mT　 ROI平均 |B| = {m['mean_B_T']*1e3:.5f} mT\n面積一次フィット gx = {m['gx_T_per_m']:.3g}、gz = {m['gz_T_per_m']:.6f} T/m（局所微分とは別）",fontsize=11.3)
fig.text(.08,.806,f"傾斜除去後 RMS {m['residual_RMS_ppm']:.2f} ppm ／ 除去前 {m['RMS_ppm']:.2f} ppm\n重み付き目的 RMS {m['weighted_RMS_ppm']:.2f} ppm　初期 {initial['weighted_RMS_ppm']:.2f} ppm",fontsize=11)
fig.text(.08,.099,'ROI：全幅15 × 全高3 mmの楕円、中心z40 mm。RMSは面積平均 |B| で規格化。\n主磁石15°、ヨーク中央厚10 mm。2D奥行無限。検証済みz40・60 mT解から開始。縦間隙1.6 mm。',fontsize=10)
minmean=min(v['mean_B_T'] for v in vs.values())*1e3
stop='実用的な停滞判定で終了' if opt['practical_termination'] else 'SLSQP終了・厳密KKTは別評価'
fig.text(.08,.037,f"{stop}。cold／細分／外境界拡大の最小平均 {minmean:.5f} mT。厳密KKT未達。\n本体形状は固定。縦間隙1.6 mmは全角度回転の干渉回避を保証しません。B–H則は従来どおり。",fontsize=9.1,color='#485565')
png=D/'main20x20_inner18_vgap1p6_ROIz40_mean60_stage1.png';fig.savefig(png,dpi=185,facecolor='white');plt.close(fig)
rows=[]
previous=read(R/'reference/source_validation.json')
for label,r in [('initial',initial)]+list(vs.items()):
 rows.append(dict(case=label,center_mT=r['center_Bmag_T']*1e3,mean_mT=r['mean_B_T']*1e3,mean_margin_mT=(r['mean_B_T']-.06)*1e3,gx_T_per_m=r['gx_T_per_m'],gz_T_per_m=r['gz_T_per_m'],gradient_norm_T_per_m=math.hypot(r['gx_T_per_m'],r['gz_T_per_m']),residual_RMS_ppm=r['residual_RMS_ppm'],total_RMS_ppm=r['RMS_ppm'],weighted_RMS_lambda04_ppm=r['weighted_RMS_ppm'],residual_RMS_mT=r['residual_RMS_ppm']*r['mean_B_T']/1e3,total_RMS_mT=r['RMS_ppm']*r['mean_B_T']/1e3,nonlinear_relative_residual=r['state_solve']['final_relative_residual']))
with (D/'metrics_comparison.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with (D/'final_inner_parameters.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['magnet_id','center_x_mm','center_z_mm','side_mm','angle_deg_from_plus_x','strength','Mx_relative','Mz_relative'])
 for i,((cx,cz),s,t,b) in enumerate(zip(c['geometry_mm']['inner_centers_xz_mm'],c['geometry_mm']['inner_sizes_mm'],m['angles_deg'],m['strengths'])):w.writerow([i+1,cx,cz,s,t,b,b*math.cos(math.radians(t)),b*math.sin(math.radians(t))])
checks=dict(same_selected_parameters_all_validations=True,all_mean_constraints_passed=True,mean_floor_T=.06,min_validated_mean_T=minmean/1e3,validation_mean_difference_from_base_T={k:v['mean_B_T']-m['mean_B_T'] for k,v in vs.items()},validation_weighted_RMS_difference_ppm={k:v['weighted_RMS_ppm']-m['weighted_RMS_ppm'] for k,v in vs.items()},strict_solver_success=opt['solver_success'],practical_termination=opt['practical_termination'],stop_reason=opt['stop_reason'],callback_iterations=opt['callback_iterations'],evaluations=opt['objective_evaluations'],raw_optimization_KKT=opt['KKT'],final_KKT=m['KKT'],initial=rows[0],final=rows[1],mesh_validation=rows[2:],ROIz_mm=40,formulation='2D infinite depth',field_map_shape=list(v.shape),completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
checks['previous_geometry_final']={k:previous[k] for k in ['center_Bmag_T','mean_B_T','residual_RMS_ppm','RMS_ppm','weighted_RMS_ppm','gx_T_per_m','gz_T_per_m']}
checks['geometry_checks']=read(R/'results/geometry_checks.json')
if (R/'results/feasibility_restoration.json').exists():
 correction=read(R/'results/feasibility_restoration.json');checks['feasibility_correction']=dict(reason=correction['reason'],unchanged_physical_floor_T=.06,numerical_base_target_T=correction['numerical_target_mean_T'],total_angle_change_deg=correction['total_angle_change_deg'],strengths_unchanged=correction['strengths_unchanged'],optimizer_selected_weighted_RMS_ppm=opt['best_feasible']['weighted_RMS_ppm'],corrected_weighted_RMS_ppm=m['weighted_RMS_ppm'])
write(D/'summary.json',checks)
source=read(R/'reference/source_hashes.json');assert all(sha(Path(q['path']))==q['sha256'] for q in source)
write(D/'original_source_integrity.json',dict(checked=len(source),unchanged=True))
heavy=[]
for p in R.rglob('*'):
 if p.is_file() and p.suffix in ['.vol','.sol','.npz']:heavy.append(dict(relative_path=str(p.relative_to(R)),absolute_local_path=str(p),size_bytes=p.stat().st_size,sha256=sha(p)))
write(D/'heavy_local_files.json',heavy)
readme='''再現手順（Deerの既存NGSolve環境）
Python3.11 / NGSolve6.2.2608。2D奥行無限、N40、既存ma2015 B-H / vacuum_c1外挿。
configに全形状、ROI40mm、平均下限0.060T、強度0..1、初期は検証済みz40・60mT採用磁化を保存。
重量データ索引からmeshes/base/mesh.volとresults/initial_savedmesh.solを組で新規フォルダへコピーする。
今回の初期磁化は検証済みz40採用解。縦間隙1.6mmの新メッシュ上でbaselineをcold求解し、その保存場からoptimizeを実行。
進捗出力付きの実行はphase_driver.py baseline / optimizeを使用。NGSolve8threads、BLAS1。
初期メッシュを再生成した場合は旧メッシュの場を読まず、baselineをcoldで評価するよう明示変更が必要。
prepare_validations.py の後、refined/expanded各フォルダでmeshを生成。
最終候補確定後prepare_validations.py --sync、各validationフォルダでrunner.py validate --label <label> --threads 4。
必要な場合のみrestoreで同じ60mT下限に対する微小な実行可能性余裕を設け、補正量を記録し再検証。
既存結果に書き込まず別フォルダで実行すること。重量mesh/fieldはheavy_local_files.jsonの所在とSHA256を参照。
previewに今回の初期形状図・移動前後座標・境界距離を保存。物理条件・初期磁化はconfig/case.jsonとconfig/optimization.jsonが正。
最下段固定、中段−1mm、上段−2mm。縦の表面間隙1.6mm。磁石本体は固定、磁化のみ変数。
将来の第二段階では実形状の干渉制約が必要。5mm角の縦隣接2個は各45°回転で重なる。
進捗はpython read_live.pyで読取。heartbeatは監視生存で、progress.updated_utcが数値進展時刻。
このケースではFEM worker自己報告とprocess-tree計測を使用し、計測範囲と時刻も記録。
数値解法・収束基準は進捗機能により変更していない。開始時チェック記録の不足はverify_reuse.pyで確認して修復。
最適化の実用終了と厳密KKT、離散化誤差は別。ルーチンのPDE数値勾配検査はユーザー方針により未実施。
'''
(D/'README_再現.txt').write_text(readme,encoding='utf8')
files=[]
for dirname in ['code','config','preview','reference','results','checkpoints']:
 for p in (R/dirname).rglob('*'):
  if p.is_file() and p.suffix in ['.py','.json','.csv','.jsonl','.txt'] and p.stat().st_size<8_000_000:files.append(p)
for name in ['runner.py','phase_driver.py','prepare_validations.py','finish_light.py','prepare_reserve.py','verify_reuse.py','check_geometry_and_preview.py','finalize_case.py','continue_validation.py','monitor.py','run_with_progress.py','read_live.py','collect_progress_evidence.py']:
 if (R/name).exists():files.append(R/name)
for label in labels:
 files.append(R/'validation'/label/'results/validation.json')
 old=R/'validation'/label/'results_before_reserve/validation.json'
 if old.exists():files.append(old)
 meta=R/'meshes/base/metadata.json' if label=='base' else R/'validation'/label/'meshes'/label/'metadata.json';files.append(meta)
files.append(R/'preview/initial_geometry.png')
files.extend(p for p in D.iterdir() if p.suffix in ['.csv','.json','.txt','.png'] and p.name!='bundle_manifest.json')
files=sorted(set(files));manifest=[dict(path=p.relative_to(R).as_posix(),sha256=sha(p),bytes=p.stat().st_size) for p in files];write(D/'bundle_manifest.json',manifest)
archive=D/'main20x20_inner18_vgap1p6_ROIz40_mean60_repro.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as zf:
 for p in files+[D/'bundle_manifest.json']:zf.write(p,p.relative_to(R).as_posix())
with zipfile.ZipFile(archive) as zf:
 assert zf.testzip() is None
 assert all(hashlib.sha256(zf.read(t['path'])).hexdigest()==t['sha256'] for t in manifest)
assert archive.stat().st_size<10_000_000
print(json.dumps(dict(png=str(png),zip=str(archive),zip_bytes=archive.stat().st_size,zip_sha256=sha(archive),summary=checks),ensure_ascii=False))
