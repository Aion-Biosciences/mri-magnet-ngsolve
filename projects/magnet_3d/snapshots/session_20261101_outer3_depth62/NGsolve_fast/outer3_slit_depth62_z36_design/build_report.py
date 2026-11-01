"""Write the scientific report only from completed numerical and visual evidence."""
import csv,hashlib,json,math
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z36_20261101_v1';O=R/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
s=read(O/'FINAL_SUMMARY.json');assert s['complete']
assert read(R/'validation/deliverables_QA.json')['passed'] and read(R/'validation/job_completion.json')['all_execution_jobs_finished']
i=s['initial'];f=s['final_p4'];checks=s['independent_checks'];term=s['termination'];cfg=read(R/'results/endpoint_cold/case3d.json')
g=read(R/'validation/segmented_gradient_validation.json');audit=read(R/'validation/final_slit_geometry.json')
assert read(R/'validation/contact_face_geometry.json')['passed']
selected=read(R/'results/selected_candidate.json');old=P/'runs/opt_outer3_depth62_z36_20261101_v2'
angles=list(csv.DictReader((O/'angles.csv').open(encoding='utf8')))
stopped=term.get('optimization_ended_with_error',False)
status='数値失敗で停止。最適化未収束の暫定設計' if stopped else ('SLSQPの終了条件を満たした設計' if term['optimizer_success'] else '終了条件に達した暫定設計（収束成功ではない）')
L=['# 奥行62 mm・外側3独立角・底部連続スリット案 計算報告書','',
 f'作成UTC: {datetime.now(timezone.utc).isoformat()}  ',f'対象: `{R.name}` / Deer RTX 5090。','',
 '## 結果と採用範囲','',f'**{status}**。停止理由は `{term["reason"]}`、反復数は{s["iterations"]}。大域最適性と厳密なKKT条件は未認証。',
 f'採用元: `{selected["source_folder"]}`。採用場はcold、p5、外境界拡大、ROI積分、最終形状の独立検証に合格した。',
 f'初期対採用解のJ低下率は{s["improvement_percent"]["J"]:.3f}%、傾斜込みraw RMS低下率は{s["improvement_percent"]["total_RMS_ppm"]:.3f}%。raw RMSを主指標として示すが、最適化した目的関数は下記の固定重み付きJである。','',
 '| 指標 | 初期 p4 | 採用 cold p4 |','|---|---:|---:|']
for title,key in [('raw RMS（傾斜込み）[ppm]','total_RMS_ppm'),('raw RMS [mT]','total_RMS_mT'),('detrended RMS [ppm]','residual_RMS_ppm'),('体積平均 &#124;B&#124; [mT]','mean_mT'),('gx [T/m]','gx_T_m'),('gy [T/m]','gy_T_m'),('gz [T/m]','gz_T_m'),('傾斜ノルム [T/m]','gradient_norm_T_m'),('J','J')]:
 L.append(f'| {title} | {i[key]:.10g} | {f[key]:.10g} |')
L+=['','## 条件','',
 '| 項目 | 設定 |','|---|---|',
 '| 全体奥行 | 62 mm。内側・外側・ヨークで共通、y=−31～31 mm |',
 '| 内側磁石 | 5×5 mm断面60個、3×3 mm断面30個。各親磁石を11.2 mm×5、隙間1.5 mm×4へ分割 |',
 '| 内側位置 | 3×3 mm親磁石6本の中心のみ既存の+z2 mm移動を維持。今回は全中心位置を固定 |',
 '| 外側磁石 | 左右それぞれ20×20×20 mmを3個、計6個。y=[−31,−11],[−10,10],[11,31] mm |',
 '| 変数 | 内側27＋外側前・中央・後の独立3角度＝30。左右鏡映。内側は前後ペア、外側に前後同角拘束なし |',
 '| 回転 | y軸回転。外側は形状・磁化・位置・ヨーク接触面を連動 |',
 '| ヨーク | 幅80 mm、中央厚12 mm、奥行62 mm。下記の局所スリットを持つ一体の鋼 |',
 '| ROI | 楕円体、全径xyz=15×10×3 mm、中心(0,0,36) mm。中央ヨーク上面z=0 |',
 '| 磁石材料 | N40、Br=1.279843943536132 T、比透磁率1.05、磁力倍率1 |',
 '| 鋼材料 | 非線形ma2015 / vacuum_c1による暫定45#鋼。実材料の測定B-H曲線ではない |',
 '| 制約 | 平均磁場≥28 mT、非接触間隙≥0.5 mm、ヨーク残厚≥3 mm、既存角度範囲を維持 |',
 '| 外側角度範囲 | 各7～26.74368395040301°。全変数の範囲は角度表参照 |',
 '| 数値計算 | 3D H1スカラーポテンシャル、p4、mesh scale1.3、外境界は各軸±480 mm、FP64 GPU再利用経路。1ワーカー・NGSolve8スレッド・BLAS1 |',
 '| 数値基準 | 非線形相対残差<1e-12。既存線形精度と数値対称性ガード1e-12を維持 |','',
 '5×5 mm親磁石中心はx=±17,±9.4 mm、z=5.5,12.1,18.7 mm。3×3 mm親磁石中心はx=±2.8 mm、z=10.5,15.1,19.7 mm。','',
 '### スリットの具体形状','',
 'y=−11～−10 mmと10～11 mmの2区間に、左右それぞれ幅1 mmの切欠きを設けた。計4個の局所切欠きであり、ヨーク全幅を横断する溝や完全3分割ではない。',
 '底面z=−12 mm、スリット床z=−9 mmなので底側3 mmを連続して残す。中央の平坦なヨークは高さz=0まで維持する。切欠きの幅方向範囲は左右の外側接触面の内端 `|x|=xi=40−20 cos(alpha)` から外縁40 mmまで。1 mm区間内のxiは隣接する2つの値を線形補間する。',
 'この床高さは、既存角度上限で接触面外端がz=−9 mmとなることに対応する。角度上限では外縁の切欠き深さがゼロになるが、CADの単一性・残厚は端点ケースでも確認した。角度の異なる上側傾斜面同士をつなぐ旧三角形面は存在しない。',
 f'採用形状の底部残厚は3 mm、外側接触面の下の最小厚さは{f["geometry_guard"]["outer_remaining_thickness_mm"]:.6f} mm、最小非接触間隙は{f["minimum_gap_mm"]:.9f} mm。','',
 '![採用スリット拡大と断面](yoke_connection_detail.png)','',
 '### 目的関数と初期値','',
 '楕円体の一様体積重みで|B|を評価し、3次元一次傾斜をフィットする。μは体積平均、gは一次傾斜、r0はROI中心。','',
 '`J = <(|B| − μ − g·(r−r0))²>/μ² + λ ||g||²/(1 T/m)²`','',
 'λ=4.562227340614752e-5を固定し、再校正していない。1 T/mはsoft目標で、超過だけでは不適格にしない。',
 '初期値は検証済み `opt_shift3mm_depth60_z36_20261101_v1` の採用内側27角を使い、外側13.392341459150723°を3区間へ複製した。可行化のための初期角度変更はない。旧62 mm連続接続案v1/v2の最適化途中角度は使っていない。','',
 '## 形状・感度・独立検証','',
 '形状の初期・非等角・上下限・最大隣接角度差ケースで、左右鏡映、閉じた単一ソリッド/シェル、境界辺の接続数2、Euler標数2、体積、重複・干渉、外側6接触面を確認。スリットの点は空気、底と中央の点は鋼と実メッシュで確認した。採用候補でも再確認し、全ROI節点の変位をゼロとした。',
 '外側接触面は端点一致・実辺長・20 mm奥行から各400 mm²を独立に照合し、スリットが正の面積で接触面へ侵入しないことを6ケースで確認した。記録: [接触矩形検証](../validation/contact_face_geometry.json)。',
 f'採用CAD体積は{audit["yoke_volume_mm3"]:.9f} mm³、独立ソリッドメッシュの相対体積差は{audit["solid_mesh_volume_relative_error"]:.3e}、最終共有面変位の差分検証最大相対差は{audit["geometry_motion_max_relative_error"]:.3e}。',
 f'新しい外側3角度について、6回の独立収束場によるTaylor検証、4方向の残差感度、状態微分、GPU/CPU行列作用を検証。既存の誤差判定基準は緩めていない。記録: [感度検証](../validation/segmented_gradient_validation.json)。','',
 '| 再計算 | p / extent [mm] | 平均[mT] | raw RMS[ppm] | detrended[ppm] | 傾斜[T/m] | 非線形残差 |','|---|---|---:|---:|---:|---:|---:|']
for name,row in checks['checks'].items():L.append(f'| {name} | {row["order"]} / {row["extent_mm"]:g} | {row["mean_mT"]:.8f} | {row["total_RMS_ppm"]:.4f} | {row["residual_RMS_ppm"]:.4f} | {row["gradient_norm_T_m"]:.8f} | {row["nonlinear_residual"]:.3e} |')
L+=['','独立再計算はCPU stock組立て＋GPU線形求解で残差再利用を無効化。初期／採用比較は同じp4・同じROIで行い、p5結果を混ぜていない。','',
 '| 比較 | J相対差 | 平均差[mT] | 傾斜ノルム差[T/m] | raw RMS差[ppm] | 判定 |','|---|---:|---:|---:|---:|---|']
for name,row in checks['discretization_comparisons'].items():
 d=row['differences'];r=checks['checks'][name]
 L.append(f'| {name} vs cold | {d["relative_J"]:.3e} | {d["mean_mT"]:.3e} | {d["gradient_norm_T_m"]:.3e} | {abs(r["total_RMS_ppm"]-f["total_RMS_ppm"]):.5f} | 合格 |')
L+=['',f'ROI積分細分化の差: `{checks["checks"]["p5"]["ROI_quadrature_difference"]}`。','',
 '## 旧案との区別と数値対称性','',
 '旧連続接続v1は、角度が異なる間隙部の非平面四角形を分割した対角線が左右鏡映にならない不具合があり不採用。途中の改善数値も承認形状の性能として使わない。',
 '旧v2は鏡映を修正したが試行13で数値対称性ガード停止。採用候補12のcold/p5は完了したものの、新スリット案への切替指示により外境界検証を15:27:54 UTCに停止した。旧案の全面的な独立検証完了とは扱わない。保存ファイルのハッシュは停止前後で一致。',
 '旧v2の保存行列を読み直すと、分解前BDDC粗行列の差4.4668013732263034e-10、スケール262.436434274879、相対差1.7020507787221813e-12でガード失敗が再現した。上流の根本原因は未解決。閾値緩和・無条件対称化はしていない。',
 f'新スリットrunのガード記録: {s["diagnostics"]["checks"]}件、失敗{s["diagnostics"]["failures"]}件、最大相対差{s["diagnostics"]["maximum_relative_asymmetry"]:.6e}。スリット案でもガード失敗が再現し、形状変更だけでは問題は解消しなかった。','',
 '## 図と角度','',
 '![実形状・等縮尺の配置図](geometry_3d.png)','',
 '![初期と採用の磁束密度分布、共通スケール](field_sections.png)','',
 '![一次傾斜除去残差、共通スケール](residual_sections.png)','',
 '![形状断面](geometry_sections.png)','',
 '![最良可行Jの推移](optimization_progress.png)','',
 '| 変数 | 初期[deg] | 採用[deg] | 下限[deg] | 上限[deg] |','|---|---:|---:|---:|---:|']
for a in angles:L.append('| '+a['variable']+' | '+' | '.join(f'{float(a[k]):.8f}' for k in ('initial_deg','final_deg','lower_bound_deg','upper_bound_deg'))+' |')
if (R/'validation/failure_diagnosis.json').exists():
 diagnosis=read(R/'validation/failure_diagnosis.json');lines=['','### 新スリット案の保存行列診断','']
 for q in diagnosis['records']:
  lines.append(f'保存CSRから同じガード判定を再現。差={q["diff"]:.16g}、スケール={q["scale"]:.16g}、相対差={q["relative_asymmetry"]:.16g}、絶対閾値={q["absolute_threshold"]:.16g}。閾値超過の有向成分は{q["asymmetric_oriented_entries"]}個、非有限値は{q["nonfinite_values"]}個。cuDSS数値分解前の入力BDDC粗行列に非対称差が存在する。')
  worst=q['worst_entries'][0];lines.append(f'最大差の添字は({worst["full_row"]},{worst["full_col"]})。追加の場求解・再分解・値変更なし。上流の発生源はこの保存行列だけでは確定できず、修復済みとはしない。')
 lines+=['','[診断JSON](../validation/failure_diagnosis.json)。大容量の元CSR配列はローカル保全し、Gitのsource inventoryにハッシュを記録する。','']
 if (R/'validation/failed_matrix_localization.json').exists():
  loc=read(R/'validation/failed_matrix_localization.json');pair=diagnosis['records'][0]['worst_entries'][0]
  entity={q['dof']:q for q in loc['entities']};pa=entity[pair['full_row']]['center_mm'];pb=entity[pair['full_col']]['center_mm']
  distance=math.sqrt(sum((a-b)**2 for a,b in zip(pa,pb)))
  lines+=['保存した失敗メッシュへ自由度を対応付けた。最大差の2頂点は `'+str(pa)+'` と `'+str(pb)+'` mmで、距離は'+f'{distance:.9g} mm。共通支持要素は`mag_inner_15_center`と`air_column`であり、スリット部ではない。z=19 mmの人工的な細分領域境界付近に細長い要素がある。',
   f'共通支持要素の最大辺Jacobian条件数は{max(q["edge_jacobian_condition"] for q in loc["worst_pair_common_elements"]):.6g}。これらは数値条件悪化の調査箇所を示すが、BDDC局所消去の前後行列が保存されていないため、非対称差を生んだ要素寄与を確定したものではない。根拠のないメッシュ変更や対称化は行っていない。',
   '[位置・材料・要素の診断](../validation/failed_matrix_localization.json)。この追加調査は保存データの読み取りであり、新規行列組立・分解・場求解は0回。','']
 where=L.index('## 図と角度');L[where:where]=lines
L+=['','## 保存物・再現・計時','',
 '[比較CSV](comparison.csv)、[計測CSV](metrics.csv)、[角度CSV](angles.csv)、[完全な結果JSON](FINAL_SUMMARY.json)、[ヨークSTEP（mm）](yoke_final.step)、[成果物ハッシュ](artifact_manifest.json)。',
 '再現時はこのアーカイブを別ワークスペースへコピーし、`tools/manage.py` / `tools/prepare_setup_optimization.py`で一意のrunを準備する。保存済みrunやGit内の凍結snapshotを上書き実行しない。',
 '実行条件の正本はrunの`config/geometry_template.json`、`config/experiment.json`、`validation/initial_mapping.json`。run内の`code/`は実際に検証・使用したコード。既存WSL Ubuntu-24.04環境と依存情報は`validation/dependencies.json`、`GPU_HANDOFF.md`、`linux_python.sh`に記録されている。',
 '順序は初期形状検証、`run_study.py --stage initial`、同`baseline`、`validate_gradient.py`、同`optimize`、`finalize.py`、最終CAD監査・図化・QA。各数値ドライバーには`--name <新run名>`を指定する。幾何補助スクリプトの固定run名も新しい隔離先へ合わせてから実行する。',
 '独立再計算のexact geometryは`results/endpoint_cold/case3d.json`、採用角度は`results/selected_candidate.json`に保存。大容量mesh.vol、potential.sol、ROI配列、失敗行列、コンパイル済みライブラリはローカル保持し、Gitには軽量成果とパス・サイズ・SHA256のmanifestを保存する。Gitだけで生データ全体をバックアップしたものではない。','',
 '| 段階 | Windowsホスト経過秒 |','|---|---:|']
for name,value in s['timing_windows_host'].items():L.append(f'| {name} | {value:.3f} |')
L+=['','対象ジョブの終了は`validation/job_completion.json`で確認。旧成果と参照ファイルはハッシュ監査で変更なし。','',
 '## 未確認事項','',
 '加工工具径・工具到達性・角部R、1 mm溝の加工公差、塗膜・接着剤厚、組立公差、機械強度、実材の磁気特性は未認証。ここで合格したのは数値幾何・場の収束・離散化・感度の検証であり、製造承認ではない。最適化の停止理由は冒頭とJSONに明示し、大域最適性を主張しない。','']
(O/'REPORT_ja.md').write_text('\n'.join(L),encoding='utf8')
(O/'artifact_manifest.json').write_text(json.dumps({p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in O.iterdir() if p.is_file() and p.name!='artifact_manifest.json'},indent=2)+'\n')
print(json.dumps(dict(report=str(O/'REPORT_ja.md'),status=status,report_bytes=(O/'REPORT_ja.md').stat().st_size),ensure_ascii=True))
