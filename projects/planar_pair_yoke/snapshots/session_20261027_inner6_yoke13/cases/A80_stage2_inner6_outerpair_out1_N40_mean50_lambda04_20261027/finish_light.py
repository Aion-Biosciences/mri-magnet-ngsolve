from pathlib import Path
import json,hashlib,zipfile,csv,shutil,math,datetime,ast
import numpy as np
R=Path(__file__).resolve().parent;D=R/'remote_snapshot';O=R/'output'
load=lambda p:json.loads(p.read_text(encoding='utf8'))
m2=load(O/'field2d_summary.json')['metrics'];s3=load(R/'verification3d/output/summary3d.json');m3=s3['cases']['p4'];opt=load(D/'results/optimization_result.json');initial=load(D/'results/initial.json');selected=load(D/'results/selected_candidate.json')
rows=[]
for name in ['cold','fine','outer']:
 m=load(D/'independent_checks'/name/'evaluations'/('final_'+name)/'result.json')
 rows.append(dict(case='2D_'+name,center_mT=m['center_Bmag_T']*1000,mean_mT=m['mean_B_T']*1000,gx_T_m=m['gx_T_per_m'],gz_T_m=m['gz_T_per_m'],residual_RMS_ppm=m['residual_RMS_ppm'],total_RMS_ppm=m['RMS_ppm'],slope_RMS_ppm=m['slope_RMS_ppm'],weighted_RMS_ppm=m['weighted_RMS_ppm'],mean_margin_mT=m['mean_margin_T']*1000,relative_residual=m['state']['final_relative_residual'],DOF=m['ndof']))
for name,m in s3['cases'].items():rows.append({k:v for k,v in dict(case='3D_'+name,**m,mean_margin_mT=m['mean_mT']-50,relative_residual=m['nonlinear_residual']).items() if k in rows[0]})
with (O/'comparison_metrics.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
cfg=load(D/'config/case.json');angles=selected['record']['angles_deg']
with (O/'final_magnets.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['label','center_x_mm','center_z_mm','side_mm','body_angle_deg','magnetization_angle_deg','strength_multiplier','remanence_x_T','remanence_z_T'])
 br=4*math.pi*1e-7*cfg['magnet']['mur']*cfg['magnet']['Hc_A_m']
 for i,(x,z,side,ang) in enumerate(zip([-17,-8.8,-2.6,2.6,8.8,17],[7.527036446661393]*2+[8.527036446661393]*2+[7.527036446661393]*2,[5,5,3,3,5,5],angles)):
  w.writerow([f'M{i+1}',x,z,side,ang,ang,1,br*math.cos(math.radians(ang)),br*math.sin(math.radians(ang))])
axis=np.load(R/'verification3d/output/axis_3d.npz');i=int(np.argmin(abs(axis['z_mm']-35)))
summary={'two_dimensional':rows[:3],'three_dimensional':s3,'initial_weighted_RMS_ppm':initial['weighted_RMS_ppm'],'final_2D_weighted_RMS_ppm':m2['weighted_RMS_ppm'],'objective_RMS_reduction_percent':100*(1-m2['weighted_RMS_ppm']/initial['weighted_RMS_ppm']),'termination':opt['termination'],'selected_scaled_gradient_inf':float(np.max(np.abs(selected['gradient']))/initial['weighted_objective']),'iterations':opt['iterations'],'evaluations':opt['evaluations'],'axis_center_local_dBdz_T_m':axis['derivatives_T_m'][:,i].tolist(),'axis_center_half_steps_mm':axis['half_steps_mm'].tolist(),'3D_mean_change_from_2D_percent':100*(m3['mean_mT']/(m2['mean_B_T']*1000)-1),'mean_constraint_2D_pass':True,'mean_constraint_3D_pass':False,'final_minimum_inner_clearance_mm':m2['layout']['minimum_inner_clearance_mm'],'backup':load(R/'backup_verification.json'),'closure':load(R/'closure_check.json')}
(O/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
readme=f'''第二段階（磁石本体と磁化を同時回転、内側N40強度1固定）
中心位置を固定した左右対称3ペアの角度を最適化。M1/M6のみx=±17 mmへ移動。
ROIは中央ヨーク上面基準z35 mm、全幅15×全高3 mmの楕円。
目的 J=(面積重み付き傾斜除去残差分散+0.4×一次傾斜分散)/実際の平均|B|²。
2D制約はROI平均|B|>=0.050 T、3D検証では制約成立を仮定しない。
2D cold: 中心{m2['center_Bmag_T']*1000:.6f} mT、平均{m2['mean_B_T']*1000:.6f} mT。
3D p4: 中心{m3['center_mT']:.6f} mT、中央断面平均{m3['mean_mT']:.6f} mT。50 mT未達。
3Dは奥行き80 mmへ同じ形状・磁化を押出し、y=0の参照楕円のみ評価。体積ROIなし、3D最適化なし。
{opt['iterations']}反復/{opt['evaluations']}評価で実用終了。SLSQP成功、厳密KKT未達。全終了点と採用点は別途保存。
採用点は最小の実行可能Jを保持したもの。メッシュ更新の微小差により最終反復点と異なる。
2D cold/fine/outerは全て50 mTを満たす。有限境界/要素次数の誤差はcomparison_metrics.csv参照。
fineは残差2.3155e-14で元の2e-14基準未達。既存の厳格な停滞・微小補正・ROI変動確認付き5e-14丸め誤差ゲートにより受容（roundoff-limited acceptance）。cold/outerは元の基準を通過。全詳細は独立検証result.jsonのstate。
3D p4-p3平均差{s3['p4_minus_p3_mean_mT']:.6f} mT。p3外境界拡大差{s3['outer_minus_base_p3_mean_mT']:.6f} mT（再メッシュ差も含む）。
中心軸勾配は符号付き局所中心差分。ROI一次フィットgzとは別物。h=.05/.1 mmの最大差{s3['gradient_step_comparison']['h0p05_vs_h0p1_max_abs_T_m']:.6f} T/m。
鋼B-Hは既存MA2015近似、末尾1.91 T以後の規定外挿を保持。N40はHc×μ0×μr={br:.9f} Tの既存モデル。実物ロットの保証値ではない。
定例有限差分勾配検査は行っていない。新しい形状感度の代数的随伴/接線整合確認のみ。
EC2 i-0db84507d8949bf28 / ap-northeast-1 は停止せず稼働継続。Git操作なし。
重いメッシュ・場・全履歴はDeer remote_snapshot/ とEBS同名ケースに保持し、result_manifest.jsonのSHA256で照合済み。
再実行: Python3.11/NGSolve6.2.2608、numpy/scipy/shapely等はenvironment.json参照。既存フォルダに上書きせず新しいケースへ展開。
2D: code/run_stage2.py initial; optimize; validate --label cold/fine/outer （各検証は別ケースディレクトリ）。NGS_THREADS=24/8、BLAS=1。
3D: verification3d/code/forward3d.py --tag NEW --order 3 --scale 1.3 --extent 480 --threads 8。
高次確認: --order 4 --mesh-from base。外境界確認: --order 3 --extent 960。
render_maps.py/render_3d.pyが図の再現スクリプト。元の場の再サンプリングは各exportコード。
'''
(O/'README_REPRODUCE.txt').write_text(readme,encoding='utf8')
(O/'environment.json').write_text(json.dumps(summary['closure'],indent=2),encoding='utf8')
files={}
for sub in ['code','config','source','results','validation','verification3d/code','verification3d/config','verification3d/inputs_2d']:
 for p in (D/sub).rglob('*'):
  if p.is_file() and p.suffix in ['.py','.json','.md','.txt','.csv']:files[str(p.relative_to(D))]=p
for p in D.glob('independent_checks/*/evaluations/final_*/result.json'):files[str(p.relative_to(D))]=p
for p in D.glob('verification3d/runs/*/*.json'):files[str(p.relative_to(D))]=p
for p in [D/'guard.py',D/'verification3d/guard3d.py',D/'result_manifest.json',R/'backup_verification.json',R/'backup_receipt.json',R/'render_maps.py',R/'render_3d.py',O/'summary.json',O/'comparison_metrics.csv',O/'final_magnets.csv',O/'README_REPRODUCE.txt',O/'environment.json',R/'verification3d/output/axis_3d_z20_50.csv']:files[str(p.relative_to(R) if not p.is_relative_to(D) else p.relative_to(D))]=p
for p in files.values():
 if p.suffix=='.py':ast.parse(p.read_text(encoding='utf8'))
z=O/'stage2_light_reproducible.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as f:
 for n,p in sorted(files.items()):f.write(p,n)
 f.writestr('light_files_sha256.json',json.dumps({n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in files.items()},indent=2))
with zipfile.ZipFile(z) as f:assert f.testzip() is None
print(json.dumps({'light_files':len(files),'zip_bytes':z.stat().st_size,'summary':summary},indent=2))
