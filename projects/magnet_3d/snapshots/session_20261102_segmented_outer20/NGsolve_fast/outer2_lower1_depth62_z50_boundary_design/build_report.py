"""Write the verified local z50 report after actual figure QA; no solves."""
import hashlib,json,math,sys
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z50_20261102_v2';O=R/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
s=read(O/'FINAL_SUMMARY.json');assert s['complete'] and read(R/'validation/deliverables_QA.json')['passed']
assert read(R/'validation/job_completion.json')['all_execution_jobs_finished']
i=s['initial'];f=s['final_p4'];term=s['termination'];cfg=read(R/'results/endpoint_cold/case3d.json');spec=read(R/'config/experiment.json')
selected=read(R/'results/selected_candidate.json');source=Path(selected['source_folder']).name
clock=read(R/'task_timing.json');stages=clock['stages'];now=datetime.now(timezone.utc);start=datetime.fromisoformat(clock['task_started_utc'])
def elapsed(*labels):return sum(q['wall_s'] for q in stages if q['stage'] in labels)
first_field=datetime.fromisoformat(next(q for q in stages if q['stage']=='initial')['started_utc'])
numerical_end=datetime.fromisoformat(next(q for q in stages if q['stage']=='job_completion')['finished_utc'])
independent=s['timing_windows_host']['independent_checks_s']
evaluation_records=[]
for stage in stages:
 if stage['stage']!='optimize':continue
 for line in Path(stage['log']).read_text(encoding='utf8').splitlines():
  try:record=json.loads(line)
  except (ValueError,TypeError):continue
  if isinstance(record,dict) and record.get('stage')=='evaluation_complete':evaluation_records.append(record)
boundary_records=[q for q in evaluation_records if q.get('label','').startswith('boundary_fd')]
timing=dict(started_utc=start.isoformat(),numerical_and_figures_completed_utc=numerical_end.isoformat(),report_completed_utc=now.isoformat(),
 overall_elapsed_s=(now-start).total_seconds(),through_numerical_validation_s=(numerical_end-start).total_seconds(),
 preparation_including_image_retrieval_s=(first_field-start).total_seconds(),initial_field_s=elapsed('initial'),initial_ROI_s=elapsed('baseline'),
 gradient_validation_s=elapsed('gradient'),optimization_s=elapsed('optimize'),
 optimization_v1_failed_s=sum(q['wall_s'] for q in stages if q['stage']=='optimize' and q['attempt']==1),
 optimization_v2_s=sum(q['wall_s'] for q in stages if q['stage']=='optimize' and q['attempt']==2),
 boundary_recovery_validation_s=elapsed('boundary_fd_validation','boundary_recovery_regression'),independent_checks_s=independent,
 final_geometry_and_contacts_s=elapsed('final_geometry','contacts'),
 plots_and_launch_overhead_s=max(0,elapsed('independent_and_field_plots')-independent)+elapsed('surface','render_3d','render_detail','render_final_detail','render_lower_row'),
 host_audit_s=elapsed('host_audit'),postprocessing_QA_report_s=(now-numerical_end).total_seconds(),
 boundary_stencil_fields_during_optimization=len(boundary_records),
 boundary_stencil_worker_wall_s_during_optimization=sum(q['wall_s'] for q in boundary_records),
 stages=stages,note=clock['scope'],failed_stages=[q for q in stages if q['exit_code']])
timing['job_completion_check_s']=elapsed('job_completion')
accounted=('preparation_including_image_retrieval_s','initial_field_s','initial_ROI_s','gradient_validation_s','optimization_s',
 'boundary_recovery_validation_s','independent_checks_s','final_geometry_and_contacts_s','plots_and_launch_overhead_s',
 'host_audit_s','postprocessing_QA_report_s','job_completion_check_s')
timing['other_elapsed_s']=timing['overall_elapsed_s']-sum(timing[k] for k in accounted)
assert timing['other_elapsed_s']>=0
write(O/'timing_summary.json',timing);s.update(ROI_center_xyz_mm=[0,0,50],variables=29,selected_source=source,elapsed_time=timing)
write(O/'FINAL_SUMMARY.json',s)
status=('数値ガード停止：最適化未収束の最良可行候補' if s['optimization_ended_with_error'] else
        '反復上限：最適化の収束は未認証' if term['reason']=='Iteration limit reached' else
        'SLSQP終了基準を満たした設計（大域最適性は未認証）' if term['optimizer_success'] else '実用停止基準による最良可行候補')
lines=['# 最下段1 mm下降・ROI高さ50 mm・外側前後共有角の計算報告書','',f'run `{R.name}` / Deer RTX 5090 / 作成 {now.isoformat()}','',
 '## 結果','',f'**{status}**。停止理由 `{term["reason"]}`、修正後の反復数 {s["iterations"]}（修正前3回を含む総反復数 {s["iterations"]+3}、合計予算30回）。採用 `{source}`。採用した磁場は収束済みで、最適化の収束認証とは区別する。','',
 '| 指標 | 初期 p4 | 採用 cold p4 |','|---|---:|---:|']
for label,key in [('raw RMS（傾斜込み）[ppm]','total_RMS_ppm'),('raw RMS [mT]','total_RMS_mT'),('detrended RMS [ppm]','residual_RMS_ppm'),('平均磁場 [mT]','mean_mT'),('gx [T/m]','gx_T_m'),('gy [T/m]','gy_T_m'),('gz [T/m]','gz_T_m'),('傾斜ノルム [T/m]','gradient_norm_T_m'),('目的関数J','J')]:lines.append(f'| {label} | {i[key]:.10g} | {f[key]:.10g} |')
lines+=['',f'raw RMS改善 {s["improvement_percent"]["total_RMS_ppm"]:.3f}%、J改善 {s["improvement_percent"]["J"]:.3f}%。初期・最終とも同じz50 ROI・p4評価。raw RMSを主指標として報告し、最適化は指定の固定重み付きJを用いた。','',
 '## 対象画像と配置変更','',
 'ユーザー添付 `REDACTED_LIBRARY_IDENTIFIER`、元ファイル名 `image(20261102-021756).png` をDeerの既存WSLへ現行Library手順で取得し、実画素を確認。中央y=0断面の赤印4か所を保存済みz32 trial30形状と照合した。Windowsの属性API非対応と一時パス不備を正規のWSL転送で解消し、画像転送時の属性も保存。Libraryへの書き込みは行っていない。',
 '対象は5×5 mm断面の最下段4本、親番号0・1・4・5（0始まり）、左右ペア1・2。x=−17.0,−9.4,+9.4,+17.0 mm、元中心z=5.5 mmを4.5 mmへ1.0 mm下降した。奥行5分割すべて、計20個へ同じ移動を適用。3 mm角の磁石や上段、他の内側磁石の中心は動かしていない。',
 '正方形の全角度での鉛直半径は2.5√2 mm。下降後のヨーク隙間下限は4.5−2.5√2=0.964466094 mmで、要求0.5 mmを超える。同列上段との中心距離も7.6 mmとなり、両方の5 mm角磁石が任意角度でも鉛直隙間の下限は7.6−5√2=0.528932188 mm。両条件を保証する下降量の区間は約0.971～1.464 mmであり、1.0 mmはその範囲内。角度範囲は変更していない。他の磁石同士の隙間は各候補の3D制約で判定する。','',
 '| 同じ角度で比較する対象 | 下降前 [mm] | 下降後 [mm] |','|---|---:|---:|']
clear=read(R/'validation/lower_row_clearances.json')
sys.path.insert(0,str(R/'code'))
from case_spec import signed_gap
solidmap={p['name']:p for p in cfg['layout']['solids']}
final_rows=[]
for index in (0,1,4,5):
 for layer in ('front_outer','front_near','center','back_near','back_outer'):
  name=f'mag_inner_{index}_{layer}';upper=f'mag_inner_{index+6}_{layer}'
  low=solidmap[name]['vertices_mm'];high=solidmap[upper]['vertices_mm']
  restored=[[x,z+1.] for x,z in low]
  final_rows.append(dict(magnet=name,upper=upper,yoke_gap_before_mm=min(z for x,z in restored),
    yoke_gap_after_mm=min(z for x,z in low),upper_gap_before_mm=signed_gap(restored,high),upper_gap_after_mm=signed_gap(low,high)))
assert len(final_rows)==20 and min(q['yoke_gap_after_mm'] for q in final_rows)>=.5 and min(q['upper_gap_after_mm'] for q in final_rows)>=.5
write(R/'validation/final_lower_row_clearances.json',dict(passed=True,new_field_solves=0,rows=final_rows,
 note='At adopted final angles; before is the hypothetical original z position at those same angles.'))
for label,field in [('最下段とヨークの最小間隙','yoke_gap'),('最下段と直上段の最小間隙','upper_gap')]:
 lines.append(f'| 採用最終角度（下降前は同角度の仮想配置）：{label} | {min(q[field+"_before_mm"] for q in final_rows):.9f} | {min(q[field+"_after_mm"] for q in final_rows):.9f} |')
for source_label,title in [('original_initial','元の初期角度'),('previous_z32_final','前回z32最終角度（今回の開始点ではない）')]:
 rows=[q for q in clear['rows'] if q['angle_source']==source_label]
 for label,field in [('最下段−ヨーク最小','yoke_gap'),('最下段−同列上段最小','upper_gap')]:lines.append(f'| {title}：{label} | {min(q[field+"_before_mm"] for q in rows):.9f} | {min(q[field+"_after_mm"] for q in rows):.9f} |')
lines+=['','## 数値障害と限定修正','',
 'v1は3反復後、中央外角26.74368395040301°で接触端がスリット床z=−9 mmと一致し停止した。磁石の鉛直感度−0.0178605711 m/radと、固定床に分類されたヨークの0が共有点で不整合だった。この角度では上側の細い領域が開閉し、既存メッシュ上の連続ALE変形による微分を定義できない。磁場自体は収束している。',
 'v1のコード・失敗・場を保持し、v2で境界に達した外角の列だけを内向き2次片側差分へ変更した。h=0.25°とh/2で独立再メッシュ場を比較し、既存の勾配検証と同じ3%ゲートを満たす場合だけ採用する。それ以外の列は従来の随伴感度。初回の相対刻み差はJで0.0823%、平均磁場で0.0637%。求解精度・角度範囲・幾何・対称性ガードは変更していない。',
 '元の初期評価との比較は保ち、回帰検証後にv1 trial3の可行場から明示的に再開した。残り予算は27反復。初期場・3点の境界検証場は物理条件一致とハッシュを確認して再利用し、同じ場を計算し直していない。詳細はvalidation/recovery_from_v1.json・boundary_recovery_regression.json・field_reuse_provenance.json。','',
 '## 継承条件と変数','',
 '- 全奥行62 mm。内側90個：11.2 mm×5＋隙間1.5 mm×4。外側は左右各20×20×20 mmを3個、隙間1 mm×2、計6個。合計96個。',
 '- 内側27変数は既存の左右・前後共有を維持。外側は左右鏡映、手前と奥で1変数を共有、中央1変数。合計29変数。物理30角への写像は `q[:27]=x[:27],q[27]=x[27],q[28]=x[28],q[29]=x[27]`。形状・磁化・接触面・ヨーク変位を同じ写像で生成し、縮約感度は両端寄与の和。',
 '- 初期値は従来の60 mm/z36検証済み角度を明示写像。外側は共有端角・中央角とも13.392341459150723°。前回z32最終角度へ変更していない。',
 '- ROIは中央ヨーク上面z=0基準、中心(0,0,50) mm、全径xyz=15×10×3 mmの一様体積楕円体。',
 '- ヨーク幅80 mm、中央厚12 mm。外側間隙に対応する局所1 mmスリット、床z=−9 mm、底z=−12 mmで底厚3 mmを連続保持。中央ヨークは切らない。',
 '- N40、Br=1.279843943536132 T、比透磁率1.05、強度倍率1。非線形ma2015/vacuum_c1の暫定45#鋼を継承。',
 '- 平均磁場≥28 mT、非接触隙間≥0.5 mm、ヨーク残厚≥3 mm。外側角度7～26.74368395040301°、内側範囲も変更なし。',
 '- FP64 GPU再利用、1 worker、NGSolve8/BLAS1、p4、scale1.3、外境界±480 mm。非線形残差1e-12、対称性ガード1e-12を維持。',
 '', '`J = <(|B|−μ−g·(r−r0))²>/μ² + λ||g||²/(1 T/m)²`',
 '', 'λ=4.562227340614752e-5を固定。μは体積平均、gは3D一次傾斜。1 T/mはsoft目標で、超過を不適格としない。','',
 '## 検証と制約','']
grad=read(R/'validation/segmented_gradient_validation.json');geo=read(R/'validation/final_slit_geometry.json')
closest=min(cfg['layout']['gaps'],key=lambda q:q['distance_mm'])
lines += [f'前後共有角の残差微分と物理的な手前＋奥の寄与の相対差は {grad["shared_outer_residual_equals_front_plus_back_relative_error"]:.3e}。共有外角・中央外角・全29変数混合方向のTaylor検証（6収束場）、下降した内側角を含む3方向の残差差分、体積観測/状態微分、GPU/CPU行列作用が元の閾値で合格。',
 f'最小非接触隙間 {f["minimum_gap_mm"]:.9f} mm、余裕 {f["minimum_gap_mm"]-.5:.9f} mm。該当対は `{closest["a"]}` / `{closest["b"]}`（exact={closest["exact"]}）。平均磁場余裕 {f["mean_mT"]-28:.6f} mT、角度最小余裕 {math.degrees(s["angle_bound_min_margin_rad"]):.8f}°。底厚3 mm。',
 '最終ヨークは閉じた単一ソリッド/シェル。左右・前後の面集合鏡映、スリット空気、底部鋼、重複・干渉なし、外側6個の400 mm²接触面を確認。共有面変位は境界以外の列で確認し、CAD位相境界の外角には上記片側差分を使用した。変更していない外側スリット形状の既存端点検証を再利用し、今回も縮約角の端点と最終候補で接触・鏡映を確認。',
 '', '| 独立検証 | 平均[mT] | raw RMS[ppm] | detrended[ppm] | 傾斜[T/m] | 非線形残差 |','|---|---:|---:|---:|---:|---:|']
for label,row in s['independent_checks']['checks'].items():lines.append(f'| {label} | {row["mean_mT"]:.8f} | {row["total_RMS_ppm"]:.5f} | {row["residual_RMS_ppm"]:.5f} | {row["gradient_norm_T_m"]:.8f} | {row["nonlinear_residual"]:.3e} |')
lines += ['', 'cold/p5/外境界±960 mmはstock CPU組立て＋GPU線形求解、残差再利用なし。p5 ROI細分化も実施。基準は既存と同じ。',
 f'数値対称性診断{s["diagnostics"]["checks"]}件、失敗{s["diagnostics"]["failures"]}件、最大相対非対称差{s["diagnostics"]["maximum_relative_asymmetry"]:.6e}。過去の問題の根本原因は未解決。閾値緩和・無条件対称化は行っていない。',
 '', '## 図','']
for caption,name in [('最下段変更の実形状比較','lower_row_detail.png'),('XYZ等縮尺3D配置とROI50','geometry_3d.png'),('スリット拡大・断面','yoke_connection_detail.png'),('最終磁場・残差断面','field_final_detail.png'),('初期対最終の磁場','field_sections.png'),('初期対最終の残差','residual_sections.png'),('5奥行位置の形状断面','geometry_sections.png'),('最良可行目的関数','optimization_progress.png')]:lines += [f'![{caption}]({name})','']
lines += ['## 最終角度','', '| 変数 | 初期[deg] | 採用[deg] | 下限[deg] | 上限[deg] |','|---|---:|---:|---:|---:|']
for j,(a,b,bounds) in enumerate(zip(spec['initial_x_rad'],cfg['angles_rad'],spec['angle_bounds_rad'])):
 name=f'pair_{j//3+1}_{("center","near","end")[j%3]}' if j<27 else ('outer_front_back_shared','outer_center')[j-27]
 lines.append('| '+name+' | '+' | '.join(f'{math.degrees(v):.9f}' for v in (a,b,*bounds))+' |')
lines += ['','## 時間','',f'計時開始 {start.isoformat()}（最初に記録された画像転送用ローカル成果物の作成時刻。それ以前の会話処理は未計時）。数値検証・図完成 {numerical_end.isoformat()}、報告書 {now.isoformat()}。',
 f'最適化本体 **{timing["optimization_s"]/60:.2f}分**、準備から数値検証・図完成まで **{timing["through_numerical_validation_s"]/60:.2f}分**、報告書までの全体経過 **{timing["overall_elapsed_s"]/60:.2f}分**。','', '| 工程 | wall time[秒] |','|---|---:|']
for name,key in [('画像取得・準備・初期形状','preparation_including_image_retrieval_s'),('初期場','initial_field_s'),('初期ROI評価','initial_ROI_s'),('初期感度検証','gradient_validation_s'),('境界感度・回帰検証','boundary_recovery_validation_s'),('最適化v1（停止まで）','optimization_v1_failed_s'),('最適化v2（修正後）','optimization_v2_s'),('独立検証','independent_checks_s'),('最終形状・接触','final_geometry_and_contacts_s'),('図生成・起動差分','plots_and_launch_overhead_s'),('保存済み成果物監査','host_audit_s'),('計算ジョブ終了確認','job_completion_check_s'),('終了確認後の図表仕上げ・報告書','postprocessing_QA_report_s'),('その他（回復実装・監視・途中QA等）','other_elapsed_s')]:lines.append(f'| {name} | {timing[key]:.3f} |')
lines += ['',f'最適化本体には境界感度用の追加求解{timing["boundary_stencil_fields_during_optimization"]}件を含む。そのworker計測の合計は{timing["boundary_stencil_worker_wall_s_during_optimization"]/60:.2f}分（上表の最適化時間の内数、別加算しない）。']
lines += ['', '工程別はWindows wall timeで起動時間を含む。全体経過には画像取得の再試行・監視・工程間の待ち時間・QA・報告書を含み、すべてを求解時間とは数えない。数値工程の失敗・再試行はtiming_summary.jsonの全stage記録を参照。',
 '', '## 再現・保存物・残る制約','', '[結果JSON](FINAL_SUMMARY.json)・[比較CSV](comparison.csv)・[角度CSV](angles.csv)・[時間JSON](timing_summary.json)・[ヨークSTEP mm](yoke_final.step)。',
 '条件正本はconfig/experiment.json・geometry_template.json。29→30写像はcode/design3d.py、物理形状核はdesign3d_full30.py。新規runはtools/manage.py経由で作成し、原始角度の写像はvalidation/initial_mapping.json、上下隙間はvalidation/lower_row_clearances.jsonに記録。実行順序はouter2_lower1_depth62_z50_boundary_design/run_pipeline.py、既存環境はlinux_python.shを参照。再実行は一意な新runで行い、今回や過去のrun/referenceを上書きしない。',
 '旧成果のハッシュ監査、収束場・随伴残差、workerソース一致を確認。計算ジョブ終了。今回Git操作・Space出力保存なし。',
 '加工工具径・角部R・公差・接着剤厚・組立精度・機械強度・実材B-H特性は未認証。数値可行性は製造承認ではない。厳密な最適性・大域最適性は未認証。','']
lines += ['再利用場の最初の監査は、Windows/Linuxのmath.cosによる派生磁化成分の1 ULP差を完全一致比較で検出して停止した。4ケース・16成分の最大差は1.1102230246251565e-16 T。両環境で同じ式を再評価し、それぞれの保存値に厳密一致することを確認した。角度・形状・材質・ROIは厳密一致し、mesh/potential/ROIの18ハッシュも一致。元の設定と保存場は変更せず、実証された1 ULP差だけを明示的に記録する監査へ修正した。失敗時記録はvalidation/host_audit_attempt1に保持。数値対称性ガードと場の収束基準の変更はない。','']
(O/'REPORT_ja.md').write_text('\n'.join(lines),encoding='utf8')
write(O/'artifact_manifest.json',{p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in O.iterdir() if p.is_file() and p.name!='artifact_manifest.json'})
print(json.dumps(dict(report=str(O/'REPORT_ja.md'),selected=source,status=status,timing={k:v for k,v in timing.items() if k.endswith('_s')}),ensure_ascii=False))
