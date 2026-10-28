"""Package final depth60 and preserved user-stopped depth80; no new solve."""
from pathlib import Path
import json,hashlib,zipfile,shutil
R=Path(__file__).resolve().parent;S=R/'remote_snapshot';D=R/'light_reproduction'
assert json.loads((R/'transfer/backup_verified.json').read_text())['all_files_verified']
assert json.loads((R/'output/numerical_QA.json').read_text())['passed']
D.mkdir(exist_ok=False)
def copy(src,dst):
 dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
 assert hashlib.sha256(src.read_bytes()).digest()==hashlib.sha256(dst.read_bytes()).digest()
for folder in ['code','config','source','baseline','validation','inputs_2d','results']:
 for p in (S/folder).rglob('*'):
  if not p.is_file() or '__pycache__' in p.parts:continue
  if folder=='validation' and (p.suffix not in ['.json','.csv'] or p.stat().st_size>1_000_000):continue
  copy(p,D/p.relative_to(S))
for n in ['guard_depth.py','guard3d.py','source_files_sha256.json']:copy(S/n,D/n)
for depth in [60,80]:
 P=S/f'depth{depth}'
 for p in (P/'results').rglob('*.json'):copy(p,D/p.relative_to(S))
 for p in (P/'evaluations').glob('*/fit_result.json'):copy(p,D/p.relative_to(S))
 if depth==80:
  stop=json.loads((P/'results/user_stopped.json').read_text());assert stop['status']=='USER_STOPPED_OPTIONAL_DEPTH80'
  folder=Path(stop['selected']['source_folder']).name
  copy(P/'evaluations'/folder/'config/case3d.json',D/'depth80/stopped_candidate_config.json')
  continue
 V=P/'final_checks'
 for n in ['config/case3d.json','output/summary3d.json','output/axis_3d.npz','output/axis_3d_z10_40.csv','output/ROI_height_scan.csv','output/ROI_height_scan.json','runs/p4/ROI.npz']:
  copy(V/n,D/(V/n).relative_to(S))
 for tag in ['base','p4','outer']:
  for n in ['result.json','Newton_history.json']:copy(V/'runs'/tag/n,D/(V/'runs'/tag/n).relative_to(S))
for p in (R/'output').glob('*'):
 if p.suffix in ['.csv','.json']:copy(p,D/'output'/p.name)
for n in ['render_final.py','quality_check.py','check_preparation.py','check_air_partition.py','finish_delivery60.py']:copy(R/n,D/n)
for n in ['backup_receipt.json','transfer/backup_verified.json','transfer/originals_verified.json']:copy(R/n,D/Path(n).name)
copy(S/'result_manifest.json',D/'heavy_and_all_files_sha256.json')
opt=json.loads((S/'depth60/results/optimization_result.json').read_text())
stop=json.loads((S/'depth80/results/user_stopped.json').read_text())
m=json.loads((R/'output/comparison.json').read_text())['rows'][0]
qa=json.loads((R/'output/numerical_QA.json').read_text())
text=f'''# ROI中心z25 mm・奥行き60 mmの3D局所探索結果

60 mmが最終検証対象。80 mmはユーザー指示により04:24:07 UTCに停止要求、04:25:45 UTCに投入済み評価を保存して終了。80 mm最適化は未完了で最終独立検証は行っていない。中断記録・最良の収束済み候補・全履歴を保持している。80 mmを再開しないこと。

## 物理条件と初期値
各奥行きの直前z35最終3D角度から開始。物理変更はROI中心35→25 mmのみ。内側6個の中心、切り下げヨーク中央厚13 mm、全磁石強度1、材料則を維持。外角7〜30°、外端残厚3 mm以上、全幅90 mm以下、非接触間隙0.5 mm以上。主磁石外側下角x±40・内側下角z0とヨーク切削面が角度に追従。

J=(面積加重一次平面除去残差分散+0.4×一次傾斜分散)/実際の平均|B|²。ROIは中央断面y0の全幅15×全高3 mm楕円。体積ROIではない。3D50 mT下限は設けていない。平均場と絶対残差RMSも併記し、低場化を隠さない。

## 結果・終了理由
60 mm: {opt['termination']['reason']}。{opt['iterations']}受理反復、現メッシュ方針で{opt['unique_FEM_evaluations']} FEM評価。選択点は差分ステンシルも含む全収束済み評価の最良点。初期より悪い点を採用していない。局所候補であり厳密KKT達成や大域最適の証明ではない。
独立p4冷開始で中心{m['final_center_mT']:.9f} mT、平均{m['final_mean_mT']:.9f} mT、重み付きRMS{m['final_weighted_RMS_ppm']:.6f} ppm。初期平均{m['initial_mean_mT']:.9f} mT、初期目的RMS{m['initial_weighted_RMS_ppm']:.6f} ppm。残差・総RMSと絶対量はoutput/comparison.csv。
80 mm中断候補: 平均{stop['selected']['mean_mT']:.9f} mT、目的RMS{stop['selected']['weighted_RMS_ppm']:.6f} ppm。これは未完了候補で60 mmの最終検証解と同格ではない。

60 mmのみ独立zero-state p3/p4と外境界480/960 mmを比較しp4採用。非線形残差目標1e-12を保持。次数・外境界の差はoutput/numerical_QA.jsonに実測値を記録し、誤差ゼロとは扱わない。材料の1.91 TはB-H表上端であり物理的な硬い飽和上限ではない。既存の外挿モデルは変えていない。

## 図と走査
中心軸x=y0、z10〜40 mmの|B|と符号付きd|B|/dz。微分はh=.1 mm中心差分で.025/.05/.2 mmとの比較も保存。局所微分とROIの一次フィットgzは異なる量。
ROI高さ走査は10〜40 mm・1 mm刻み、各高さで実平均と一次フィットを再計算。最適化した高さは25 mmのみ。磁石と交差するROIは無効として統計を空欄にし、空気ROIと混ぜない。残差RMS・未除去RMSはppmとmT双方を保存。

## 数値回復と再現
初期の空気メッシュ分割で80 mmの1評価が長時間化し15分ガードで未収束終了。未収束値は採用していない。精度目標を変えずCG継続を試した後、磁石を横切っていた空気細分領域の分割を修正した。column下端z12 mm、中心軸細分半幅0.25 mm、空気領域の重複分割を排除。磁石・ヨーク・磁化・材料・外境界・ROIは不変。各材料体積と全領域体積を照合済み。
80 mm初期点の平均差0.000241 mT・目的RMS差1.058 ppm、問題点は新分割で103秒・残差1.24e-15に回復。60 mm途中点の平均差0.000880 mT・目的RMS差0.335 ppmを確認した。旧分割60 mmの45評価と3反復を保存し、最良点からL-BFGS履歴をリセットして継続。旧新分割を同じ差分勾配に混ぜていない。詳細はresults/air_partition_recovery*.jsonとvalidation/。
1評価16 NGS threads・BLAS1、全体最大5評価同時。80 mm中止後は60 mmのみ。状態依存の接線行列を別状態に無条件流用していない。
最終検証の再現はdepth60/final_checks/config/case3d.json、code、inputs_2dを新規フォルダに配置しforward3d.pyをcoldで実行する。既存結果上へ再実行しない。途中再開はconfig/experiment.jsonのresume_x_rad_by_depthと各checkpointを参照し、元のz35初期点と継続点を混同しない。80 mm再開には新たな指示が必要。

全mesh/field・全評価ログのDeer保存先: {S}
EBS保存先: {json.loads((S/'result_manifest.json').read_text())['remote_root']}
全ファイルのSHA256はheavy_and_all_files_sha256.json。軽量ZIPは生FEMデータ全体の代替ではない。コピー・原本不変を照合済み。EC2は稼働維持、新ケースのGit pushは行っていない。
'''
(D/'README_ja.md').write_text(text,encoding='utf8')
manifest={p.relative_to(D).as_posix():{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in D.rglob('*') if p.is_file()}
(D/'sha256.json').write_text(json.dumps(manifest,indent=2))
z=R/'output/ROI25_depth60_final_depth80_stopped_light.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as f:
 for p in D.rglob('*'):
  if p.is_file():f.write(p,p.relative_to(D).as_posix())
with zipfile.ZipFile(z) as f:assert f.testzip() is None
assert z.stat().st_size<10_000_000,z.stat().st_size
print(json.dumps({'file_count':len(manifest)+1,'bytes':z.stat().st_size,'sha256':hashlib.sha256(z.read_bytes()).hexdigest()}))
