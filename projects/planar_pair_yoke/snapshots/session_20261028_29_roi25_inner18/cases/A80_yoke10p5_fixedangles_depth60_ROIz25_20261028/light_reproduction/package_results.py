from pathlib import Path
import json,hashlib,shutil,zipfile,datetime
import numpy as np
R=Path(__file__).resolve().parent;S=R/'remote_snapshot';D=R/'light_reproduction'
backup=json.loads((R/'transfer/backup_verified.json').read_text());assert backup['all_files_verified']
c=json.loads((R/'figures/comparison.json').read_text());diag=json.loads((R/'figures/yoke_diagnostics.json').read_text())
cfg=json.loads((R/'config/case3d.json').read_text())
for base in ['baseline12','baseline13']:
 old=json.loads((R/base/'config/case3d.json').read_text());assert old['magnets']==cfg['magnets']
 assert [p for p in old['layout']['solids'] if p['name']!='steel']==[p for p in cfg['layout']['solids'] if p['name']!='steel']
for tag in ['base','coarse_p4','p4','outer']:
 r=json.loads((R/f'runs/{tag}/result.json').read_text());g=json.loads((R/f'runs/{tag}/geometry.json').read_text())
 assert r['complete'] and r['nonlinear_relative_residual']<1e-12
 assert g['maximum_relative_volume_error']<1e-7 and g['total_domain_volume_relative_error']<1e-7
fine=diag['yoke10p5_fine'];coarse=diag['yoke10p5_coarse'];probes=[r for r in fine['mesh_vertical_probe'] if r['x_mm']==39.95]
assert len(probes)==2 and all(r['distinct_intersected_tetrahedra']>=8 and r['max_sampled_segment_mm']<.125 for r in probes)
p=np.load(R/'runs/p4/ROI.npz');q=np.load(R/'baseline12/runs/p4/ROI.npz');assert np.array_equal(p['points_mm'],q['points_mm']) and np.array_equal(p['weights'],q['weights'])
qa={'passed':True,'all_residuals_original_1e_12_pass':True,'all_material_and_total_volumes_verified':True,'all_magnets_fixed':True,'same_ROI_quadrature':True,'near_thinnest_edge_probes':probes,'thin_mesh_refinement':c['mesh_and_boundary_sensitivity'],'yoke_volume_statistics_refinement':{'mean_B_T_fine_minus_coarse':fine['volume_statistics']['weighted_mean_B_T']-coarse['volume_statistics']['weighted_mean_B_T'],'fraction_above1p91_fine':fine['volume_statistics']['fraction_above']['1.91'],'fraction_above1p91_coarse':coarse['volume_statistics']['fraction_above']['1.91'],'sampled_max_fine_T':fine['volume_statistics']['sampled_max_B_T'],'sampled_max_coarse_T':coarse['volume_statistics']['sampled_max_B_T']},'scope':'Sampling maxima and tiny above-table fractions are mesh dependent; not certified extrema. Local0.5mm remaining thickness is an authorized comparison exception, not a modified future optimization guard.'}
(R/'figures/QA.json').write_text(json.dumps(qa,indent=2))
sat=[]
for label,v in diag.items():
 for region in ['volume_statistics','thin_region_volume_statistics','central_plane_area_statistics','thin_region_central_area_statistics']:
  s=v[region];sat.append({'case':label,'region':region,'mean_B_T':s['weighted_mean_B_T'],**s['percentiles_B_T'],'max_sample_B_T':s['sampled_max_B_T'],'above1p67_fraction':s['fraction_above']['1.67'],'above1p91_fraction':s['fraction_above']['1.91'],'above2_fraction':s['fraction_above']['2.0']})
import csv
with (R/'figures/yoke_statistics.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(sat[0]));w.writeheader();w.writerows(sat)
D.mkdir(exist_ok=False)
def cp(p,n):
 t=D/n;t.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,t);assert hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256(t.read_bytes()).digest()
for folder in ['code','config','source','validation','inputs_2d','results']:
 for p in (S/folder).rglob('*'):
  if p.is_file() and '__pycache__' not in p.parts:cp(p,p.relative_to(S))
for folder in ['baseline12','baseline13','runs','output']:
 for p in (R/folder).rglob('*'):
  if p.is_file() and (p.suffix in ['.json','.csv'] or p.name=='axis_3d.npz' or p==R/'runs/p4/ROI.npz'):cp(p,p.relative_to(R))
for p in (R/'figures').iterdir():
 if p.suffix in ['.json','.csv']:cp(p,Path('comparison')/p.name)
for n in ['guard3d.py','render_thin_comparison.py','package_results.py']:cp(R/n,n)
cp(S/'result_manifest.json','all_saved_files_sha256.json');cp(R/'transfer/backup_verified.json','backup_verified.json')
text=f'''# ヨーク中央厚10.5 mm・外端0.5 mm：固定磁石3D比較
奥行60 mm、ROI中心z25 mm・15×3 mm中央断面楕円。磁石のbody頂点・角度・位置・Br/強度1は元の確定解から不変。ヨーク底面のみ−12→−10.5 mm。再最適化なし。
今回限りの薄肉評価。外端最小厚3 mmという将来の最適化ガードは変更しない。現在は0.5 mmの正の厚さ、磁石接触上面は同じ。機械的強度や加工可能性の保証ではない。

薄肉端面と辺のmaxhを0.25/0.125 mmで比較。粗p3→粗p4、細p4、粗p3外境界480→960 mmを独立cold求解。採用は細p4。ROI/材料/求解残差1e−12は不変。薄肉部近傍の厚さ方向四面体の通過数と長さも保存。
最大2FEM×16NGSスレッド、BLAS1。BDDCは原則Newton2反復ごと、CGが160回を超えた次回は更新。過去の更新3のベンチマーク設定は未適用。粗p4は粗p3のメッシュだけ再利用し初期場は0。別状態の接線行列を無条件に使い回さない。
各図、軸上微分、ROI高さ走査、ヨーク統計は保存済み解を再利用。独立ヨーク診断2プロセス×8スレッド。実測はresults/applied_acceleration.json。異なるメッシュの時間差を同精度の高速化倍率とは扱わない。

比較値はcomparison/*.csv/json。RMSは各ROI平均で規格化し、除去前も定数平均を差し引く。除去後は面積重み付き一次平面を引く。絶対RMS mTも保存。λ=.4の重み付き目的RMSとは区別。
中心軸x=y0、z10..40 mmの局所d|B|/dzはh=.1 mm中心差分。ROI面積一次フィットgzとは別物。間隔.025/.05/.2 mm比較も保存。低高度の微分にはメッシュ/差分間隔依存性がある。ROI高さ走査は1mm刻み、磁石交差高さ10/11mmは無効表示。

ヨーク3D統計：各鋼四面体の4点内部求積、要素体積加重。中央断面統計：0.05×0.025mmの均一セル中心、境界外を除外。薄肉領域は38≤|x|≤40mm、全奥行。分位値・閾値割合はサンプル近似。角の局所最大値はメッシュ依存であり飽和判定の単独根拠にしない。粗細両方の統計を保存。
B–Hは既存ma2015表とvacuum_c1外挿(遷移0.05T)を保持。1.91Tは入力表上端で硬い飽和上限ではない。微小な外挿域の存在とモデル依存を明記。材料は実ロット同定値ではない。

再現：新規フォルダでcode/config/inputs_2d/guard3d.pyを配置しlogs/results/runs/output/tmp/cacheを作成、同版NGSolve環境でcode/run_comparison.pyを実行。その後code/run_diagnostics.py baseline/current。baseline診断の元場パスは記録のsourceを参照し、再現環境に合わせて設定。既存結果へ上書き再実行しない。
全データDeer：{R/'remote_snapshot'}
EC2：{backup['remote_root']}
全mesh/field、診断サンプル、ログは上記原本とall_saved_files_sha256.json。軽量ZIPには大容量生データは含めない。既存13/12mm原本は保持。EC2停止・Git操作なし。
'''
(D/'README_ja.md').write_text(text,encoding='utf8')
m={p.relative_to(D).as_posix():{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in D.rglob('*') if p.is_file()};(D/'sha256.json').write_text(json.dumps(m,indent=2))
z=R/'figures/yoke10p5_fixed60_light.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as f:
 for p in D.rglob('*'):
  if p.is_file():f.write(p,p.relative_to(D).as_posix())
with zipfile.ZipFile(z) as f:assert f.testzip() is None
assert z.stat().st_size<10_000_000
rec={'files':len(m)+1,'bytes':z.stat().st_size,'sha256':hashlib.sha256(z.read_bytes()).hexdigest()};(R/'transfer/light_zip_receipt.json').write_text(json.dumps(rec,indent=2));print(json.dumps(rec))
