from pathlib import Path
import json,hashlib,shutil,zipfile,datetime
import numpy as np
R=Path(__file__).resolve().parent;S=R/'remote_snapshot';D=R/'light_reproduction'
backup=json.loads((R/'transfer/backup_verified.json').read_text());assert backup['all_files_verified']
c=json.loads((R/'figures/comparison.json').read_text());assert c['fixed_design'] and not c['reoptimization']
for tag in ['base','p4','outer']:
    g=json.loads((R/f'runs/{tag}/geometry.json').read_text());assert g['maximum_relative_volume_error']<1e-7 and g['total_domain_volume_relative_error']<1e-7
    r=json.loads((R/f'runs/{tag}/result.json').read_text());assert r['complete'] and r['nonlinear_relative_residual']<1e-12
p=np.load(R/'runs/p4/ROI.npz');q=np.load(R/'baseline/runs/p4/ROI.npz')
assert np.array_equal(p['points_mm'],q['points_mm']) and np.array_equal(p['weights'],q['weights'])
assert np.isclose(np.linalg.norm(p['B_T'],axis=1)@p['weights']*1000,c['new_yoke12']['mean_mT'],rtol=0,atol=1e-10)
assert json.loads((R/'config/case3d.json').read_text())['magnets']==json.loads((R/'baseline/config/case3d.json').read_text())['magnets']
qa={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'passed':True,'same_ROI_points_and_area_weights':True,'all_solver_residuals_below_original_1e_12':True,'all_material_and_domain_volumes_match':True,'magnet_vertices_and_Br_identical':True,'no_reoptimization':True,'effect_precision':c['effect_precision_checks'],'old_minimum_thickness_guard':{'required_mm':3,'actual_mm':2,'satisfied':False,'scope':'Authorized fixed-angle thickness-sensitivity comparison; geometry remains valid.'}}
(R/'figures/QA.json').write_text(json.dumps(qa,indent=2))
D.mkdir(exist_ok=False)
def cp(p,n):
    t=D/n;t.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,t);assert hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256(t.read_bytes()).digest()
for folder in ['code','config','source','validation','inputs_2d','results']:
    for p in (S/folder).rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts:cp(p,p.relative_to(S))
for folder in ['baseline','runs','output']:
    for p in (R/folder).rglob('*'):
        if not p.is_file():continue
        if p.suffix in ['.json','.csv'] or p.name in ['ROI.npz','axis_3d.npz']:cp(p,p.relative_to(R))
for p in (R/'figures').iterdir():
    if p.suffix in ['.json','.csv']:cp(p,Path('comparison')/p.name)
for n in ['guard3d.py','render_comparison.py','package_results.py']:cp(R/n,n)
cp(R/'source/originals_sha256.json','originals_sha256.json');cp(S/'result_manifest.json','all_saved_files_sha256.json');cp(R/'transfer/backup_verified.json','backup_verified.json')
text=f'''# ヨーク厚13→12 mm：固定磁石3D比較

奥行60 mm、ROI中心z25 mm・15×3 mm中央断面楕円。最新13 mm最適解の磁石頂点、body角、位置、Brベクトルとstrength1を完全固定。ヨーク底面のみ−13→−12 mm。上面と主磁石接触面は不変。再最適化はしていない。
外角30°のままなので外端残厚3→2 mm。旧最適化ガード3 mm以上は満たさないが、今回承認された感度比較モデルとして正の厚さを保持する。最小非接触隙間1.1256934 mm。加工強度の保証ではない。

13 mm基準は保存済み収束場・検証値を再利用。12 mmを同じNGSolve6.2.2608、材料、cold初期状態、p3/p4、メッシュscale1.3、外境界480/960 mmで評価。検証済みavoid_magnet_cuts_v1の空気分割を継承し、非線形残差目標1e−12を維持。1求解16スレッド・BLAS1、独立条件最大2並列。最適化の差分検査は実施していない。

比較値と百分率は comparison/comparison.csv/json。変化量の次数依存・外境界依存は effect_precision_checks。小さいgxの百分率は意味が乏しいため未記入。符号付きgzと勾配ノルムを区別。
RMSは各モデルの実際のROI平均で正規化。除去前でも定数平均は差し引く。除去後は面積重み付き一次平面を引く。目的RMSは残差分散+.4×傾斜分散であり、前後RMSとは別の量。絶対RMS mTも保存。
中心軸x=y0、z10..40 mmの局所d|B|/dzは中心差分h=.1 mm。ROI平面フィットgzとは別物。h=.025/.05/.2 mm比較を保存。低高度の局所微分には差分間隔依存性あり。高さ走査は各高さで平均・一次フィットを再計算、磁石交差ROIは無効。最適化走査ではない。
既存の45#鋼暫定B-H則とvacuum_c1外挿を保持。1.91 Tは入力表の端であり硬い飽和上限ではない。

再現：新規フォルダにcode/config/inputs_2d/guard3d.pyを置き、logs/results/runs/output/tmp/cacheを用意する。既存同版NGSolve環境で python code/run_comparison.py を実行。既存結果へ上書き再実行しないこと。
全mesh/fieldとログ：Deer {R/'remote_snapshot'}
EC2 {backup['remote_root']}
全ファイルのSHA256はall_saved_files_sha256.json。軽量ZIPに大きいmesh/fieldは含めない。元13mm場は元ケースに保持。
EC2は停止せず稼働維持。Git操作なし。今回の結論は固定角感度であり12mmの最適設計を意味しない。
'''
(D/'README_ja.md').write_text(text,encoding='utf8')
manifest={p.relative_to(D).as_posix():{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in D.rglob('*') if p.is_file()}
(D/'sha256.json').write_text(json.dumps(manifest,indent=2))
z=R/'figures/yoke13_to12_fixed60_light.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as f:
    for p in D.rglob('*'):
        if p.is_file():f.write(p,p.relative_to(D).as_posix())
with zipfile.ZipFile(z) as f:assert f.testzip() is None
assert z.stat().st_size<10_000_000
rec={'file_count':len(manifest)+1,'bytes':z.stat().st_size,'sha256':hashlib.sha256(z.read_bytes()).hexdigest()}
(R/'transfer/light_zip_receipt.json').write_text(json.dumps(rec,indent=2));print(json.dumps(rec))
