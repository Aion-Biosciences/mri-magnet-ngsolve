"""Self-contained final report, built on Deer only after final acceptance."""
import csv,hashlib,json,time
from datetime import datetime,timezone
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from PIL import Image as PILImage
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1';O=R/'output';A=P/'artifacts/axis_depth104_z40_a100_20261103_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'));now=datetime.now(timezone.utc)
result=read(R/'results/optimization_result.json');initial=read(R/'output/initial_evaluation_fixed_weight.json')['initial_metrics'];checks=read(R/'independent_checks/results.json');assert checks['accepted']
initial_solver=read(R/'initial_evaluation/fit_result.json')
f=checks['checks']['cold'];p5=checks['checks']['p5'];spec=read(R/'config/experiment.json');geom=read(R/'validation/final_slit_geometry.json');assert geom['passed']
runtime=read(R/'validation/a100_runtime_verified.json');assert runtime['passed'];grad=read(R/'validation/segmented_gradient_validation.json');assert grad['passed']
persistent=read(R/'validation/a100_persistent_reuse_verified.json');assert persistent['passed']
all_runtime=read(R/'validation/a100_all_execution_metadata.json');assert all_runtime['passed']
performance=read(O/'performance_summary.json');elapsed=read(O/'timing_summary.json')
timing=read(R/'task_timing.json');axis=read(A/'axis_evaluation.json');term=result['termination'];selected=result['selected'];rows=[json.loads(s) for s in (R/'logs/iterations.jsonl').read_text().splitlines()]
status=('数値ガードによる停止。最良可行候補であり、最適化の収束成功ではありません。' if term.get('optimization_ended_with_error') else ('SLSQPの終了基準を満たしました。大域最適性と厳密なKKT条件は未認証です。' if term.get('optimizer_success') else '実用停止または反復上限で終了した最良可行候補です。最適性は未認証です。'))
summary={'complete':True,'source_run':R.name,'initial':initial,'final_p4':f,'final_p5':p5,'termination':term,'iterations':result['iterations'],'selected_evaluation':Path(selected['source_folder']).name,'independent_checks':checks,'geometry':geom,'timing':timing,'GPU_runtime_verified':True,'global_optimality_certified':False,'improvement_percent':{k:100*(1-f[k]/initial[k]) for k in ('total_RMS_ppm','residual_RMS_ppm','J')}}
summary.update(initial_solver=initial_solver,performance=performance,elapsed_time_summary=elapsed,job_completion=read(R/'validation/job_completion.json'),all_runtime_audit=all_runtime)
summary.update(complete=False,artifact_QA_pending=True,numerical_validation_complete=True)
(O/'FINAL_SUMMARY.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
pdfmetrics.registerFont(TTFont('Yu','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0));pdfmetrics.registerFont(TTFont('YuB','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
styles={n:ParagraphStyle(n,fontName='YuB' if n in ('title','head') else 'Yu',fontSize=size,leading=lead,wordWrap='CJK',spaceAfter=5,textColor=colors.HexColor('#193647')) for n,size,lead in [('body',9.2,14),('small',7.5,11),('head',16,23),('title',23,32)]}
story=[];W=174*mm
def para(s,style='body'):return Paragraph(escape(str(s)).replace('\n','<br/>'),styles[style])
def add(s,style='body'):story.append(para(s,style))
def page(title):
 if story:story.append(PageBreak())
 add(title,'head')
def table(data,widths=None,small=False):
 t=Table([[para(v,'small' if small else 'body') for v in row] for row in data],colWidths=widths,repeatRows=1,hAlign='LEFT')
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e4eef3')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('LINEBELOW',(0,0),(-1,-1),.25,colors.HexColor('#b4c9d4'))]));story.append(t);story.append(Spacer(1,3*mm))
def image(path,height=145*mm):
 w,h=PILImage.open(path).size;s=min(W/w,height/h);story.append(Image(str(path),width=w*s,height=h*s));story.append(Spacer(1,3*mm))
add('外側20 mm磁石・5分割\n奥行104 mm / ROI高さ40 mm','title')
add('Lambda A100-SXM4-40GB | '+now.strftime('%Y-%m-%d %H:%M UTC'));add(status)
add('停止理由: '+term['reason']+'\n採用評価: '+Path(selected['source_folder']).name+f" / 最適化反復 {result['iterations']}（上限30）",'small')
data=[['同一ROI・p4での比較','初期','最終 cold']]
for label,k,fmt in [('傾斜込み raw RMS [ppm]','total_RMS_ppm','.2f'),('傾斜除去 RMS [ppm]','residual_RMS_ppm','.2f'),('平均 |B| [mT]','mean_mT','.6f'),('3D一次傾斜 [T/m]','gradient_norm_T_m','.6f'),('複合目的関数 J','J','.9g')]:data.append([label,format(initial[k],fmt),format(f[k],fmt)])
table(data,[72*mm,51*mm,51*mm]);add(f"raw RMS改善 {summary['improvement_percent']['total_RMS_ppm']:.2f}%、J改善 {summary['improvement_percent']['J']:.2f}%。")
add(f"初期非線形残差 {initial_solver['nonlinear_residual']:.3e}、初期最小間隙 {initial_solver['minimum_gap_mm']:.9f} mm。初期磁場の単独実行時間は {initial_solver['wall_s']:.2f} 秒。",'small')
add('J = 体積平均[(|B| - μ - g・(r-r0))²] / μ² + λ ||g||² / (1 T/m)²\nλ = 4.562227340614752e-5（固定）。μは体積平均、gは3D一次フィット。1 T/mはsoft目標です。','small')
table([['共通条件','設定'],['ROI','楕円体の全径 xyz=15×10×3 mm、中心(0,0,40) mm。z=0は中央ヨーク上面。'],['物理制約','平均磁場28 mT以上、非接触間隙0.5 mm以上、ヨーク残厚3 mm以上。従来角度範囲を維持。'],['初期値','従来60 mm/z36採用角度の内側27変数。外側3変数はすべて13.392341459°。前回未収束最終解には置換していません。']],[30*mm,144*mm],True)
page('実形状 - 100磁石 / 30変数')
image(O/'geometry_3d.png',145*mm)
add('外側10個: 左右各20×20×20 mmを5個、1 mm間隙4箇所。内側90個: 5×5 mm断面60個と3×3 mm断面30個、各片19.6 mm、間隙1.5 mmを4箇所。全長104 mm。')
add('内側は左右・前後の対称性で27変数。外側は左右鏡映、奥行の最外ペア・隣接ペア・中央の3変数。形状・磁化・位置・接触面が同じ角度に連動します。')
image(O/'lower_row_detail.png',62*mm)
add('最下段5 mm角4本×5分割の20個は1 mm下降済み。3 mm角磁石の既存+z2 mm移動も保持。磁石体積は内側34,692 mm³、外側80,000 mm³。62 mm版との違いは奥行と外側分割数を含むため、自由度だけの比較ではありません。','small')
page('スリット・ヨーク・幾何検証')
image(O/'yoke_connection_detail.png',150*mm)
table([['確認項目','採用形状'],['連続ヨーク','幅80 mm、中央厚12 mm、奥行104 mm。4箇所の上側スリットは幅1 mm、床z=-9 mm、底z=-12 mm。底側3 mmと中央部を連続。'],['非接触の最小間隙',f"{f['minimum_gap_mm']:.9f} mm / 余裕 {f['minimum_gap_mm']-.5:.9f} mm"],['残厚',f"{geom['minimum_remaining_thickness_mm']:.9f} mm"],['検証','単一閉ソリッド、左右・前後鏡映、体積、重複なし、外側10個の接触、スリット空気と底部鋼、共有面変位、ROI固定を確認。端点8組合せは初期検証済み。'],['材質','N40: Br=1.279843943536132 T、μr=1.05。鋼: 非線形ma2015 / vacuum_c1（暫定45#鋼）。']],[42*mm,132*mm],True)
add('工具径・角R・加工公差・接着・支持強度、実物B-H曲線は未認証です。','small')
page('全体磁場 - 中央断面の磁束線')
image(O/'global_field_streamlines_v2.png',185*mm)
add('中央断面y=0の実測Bベクトルの面内成分(Bx,Bz)から流線を積分。色は3D |B|の対数スケール。矢印は磁束方向、輪郭は実磁石・ヨーク、緑はROIです。有限計算領域と周囲の空気を含む表示で、3D磁束線そのものではありません。','small')
page('ROI内の磁場と残差 - 初期 / 最終')
image(O/'field_sections.png',112*mm);image(O/'residual_sections.png',112*mm)
add('各図は全断面・初期最終で共通色スケール。残差は体積平均と一次傾斜を除いた成分で、傾斜込みraw RMSとは異なります。','small')
page('中心Z軸上の磁場と局所勾配')
image(A/'center_axis_field_gradient.png',171*mm)
c=axis['datasets']['cold']['center'];q=axis['datasets']['p5']['center']
table([['z=40 mmの軸上値','cold p4','p5'],['|B| [mT]',f"{c['B_mT']:.7f}",f"{q['B_mT']:.7f}"],['d|B|/dz [T/m]',f"{c['direct_gradient_T_m']:.7f}",f"{q['direct_gradient_T_m']:.7f}"]],[72*mm,51*mm,51*mm])
add('保存場の空気側x=y=0、z=2-100 mmを評価。主成分Bxと|B|を区別。Hessianから要素内で直接微分し、複数差分刻みとp4/p5を比較。要素境界の飛びを偽のゼロ点として扱いません。近傍2-30 mmのピークと勾配は専用メッシュ収束未認証。軸局所微分はROI体積フィットの3D傾斜とは別です。','small')
if term.get('optimization_ended_with_error'):
 page('数値停止の記録 - 試行34は不採用')
 diagnostic=read(R/'validation/failure_diagnosis.json');localization=read(R/'validation/failed_matrix_localization.json');v=diagnostic['records'][0]
 add('12主反復後、境界角の感度確認に使う追加試行34で、Newton0のBDDC粗行列が数値対称性ガードを超えました。保存済みの収束可行解・試行33を独立検証の対象とし、失敗した場は採用していません。')
 table([['確認事項','保存データによる結果'],['最大非対称差 / 行列尺度',f"{v['diff']:.12g} / {v['scale']:.12g}"],['相対差 / 維持した基準',f"{v['relative_asymmetry']:.9e} / 1e-12"],['保存行列からの再現',f"{v['guard_failure_reproduced_from_saved_values']}、基準超過成分は向き付き {v['asymmetric_oriented_entries']} 件"],['発生段階','GPU要素行列をBDDCへ供給し、粗行列をcuDSSへ渡す前。cuDSS数値分解の前に検出。'],['局所化','下降した5 mm角磁石の下付近、奥行分割間隙の空気要素。最悪共通要素に、品質0.00402・辺Jacobian条件数約1.15e4の薄い四面体を含む。']],[55*mm,119*mm],True)
 add('局所化は因果関係の証明ではありません。要素行列・局所消去前後の行列が保存されていないため、非対称成分を生じた厳密な計算段階は未特定です。閾値緩和、無条件対称化、失敗候補の採用は行っていません。最適化は未収束で、根本原因は未解決です。')
 add('証拠: validation/failure_diagnosis.json、failed_matrix_localization.json、optimization_failure_disposition.json、および試行34のdiagnostics/coarseに保存した元のCSR行列。','small')
 add('安全な再開の検討: GPU要素積分は同じ値を対称位置に書き込み、BDDCのAddMatrix関数は同梱の元実装と完全一致しています。薄い要素の局所逆行列・Schur補での丸め誤差は仮説です。明確な不具合や安全な修正を確認できていないため、最適化は再開していません。次段階には失敗メッシュで局所消去前後の行列を採取する別診断が必要です。','small')
page('独立検証とA100高速化経路')
data=[['検証','平均 [mT]','raw [ppm]','J','残差']]
for name,v in checks['checks'].items():data.append([name,f"{v['mean_mT']:.6f}",f"{v['total_RMS_ppm']:.2f}",f"{v['J']:.6g}",f"{v['nonlinear_residual']:.2e}"])
table(data,[28*mm,37*mm,35*mm,37*mm,37*mm],True)
add('coldはCPU組立て＋GPU求解の独立再計算。p5、外境界960 mm、ROI積分細分化も従来の許容差で合格。すべての採用場は非線形残差1e-12未満。精度・対称性閾値・制約は緩和していません。')
table([['GPU確認','実測/記録'],['FP64経路','A100 CUDA、GPU要素組立て、常駐CSR SpMV、cuDSS粗視化直接解法。FP32化・エミュレーション・CPUへの暗黙fallbackなし。'],['再利用','空気/磁石の定数接線、CSRグラフと値領域、BDDCグラフ/粗行列構造、残差、同一候補のforward/adjoint保持。各数値更新は収束場の正確な接線で更新。'],['CPUに残る処理','メッシュ、非線形残差、BDDC局所ブロックと並べ替え、形状感度・メッシュ変位、ROI積分、SLSQP。'],['変更箇所検証','外側3共有変数の物理寄与和、残差差分4方向、外側3方向＋混合方向のTaylor検証。CPU/GPU接線作用一致。']],[38*mm,136*mm],True)
image(O/'optimization_progress.png',72*mm)
add(f"保存された完了実行 {all_runtime['completed_fast_execution_count']} 件について、FP64・GPU組立て・cuDSS・CSR常駐の実行記録を検査済み。未完の感度記録や失敗試行を合格件数へ含めていません。",'small')
page('反復時間とGPU使用量 - 実測')
image(O/'iteration_timing.png',142*mm)
pair=performance['paired_forward_timing']
if pair['same_saved_mesh']:
 add(f"同一最終形状・同一メッシュの単回比較では、求解内部時間は高速経路 {pair['fast_solver_internal_wall_s']:.2f} 秒、標準CPU組立て経路 {pair['stock_solver_internal_wall_s']:.2f} 秒（比 {pair['ratio_stock_over_fast']:.2f}）。両者とも線形求解はGPUです。メッシュ作成・プロセス起動・随伴計算を含まない参考比較です。",'small')
data=[['区分','回数','中央値 [s]','範囲 [s]']]
for label,key in [('全主反復','all_iterations'),('初回除外・境界差分なし','without_boundary_FD_after_first'),('境界差分あり','with_boundary_FD')]:
 v=performance[key]
 data.append([label,str(v['count']),f"{v['median_s']:.2f}" if v['count'] else '-',f"{v['minimum_s']:.2f}-{v['maximum_s']:.2f}" if v['count'] else '-'])
table(data,[71*mm,22*mm,35*mm,46*mm],True)
add(f"10秒間隔の観測GPUメモリ最大 {performance['sampled_GPU_max_MiB']/1024:.2f} GiB / 40 GiB、利用率最大 {performance['sampled_GPU_max_utilization_percent']:.0f}%。磁場評価 {performance['actual_field_launches']} 回、感度評価 {performance['actual_gradient_launches']} 回。そのうち境界角の追加磁場評価 {performance['boundary_FD_field_launches']} 回です。")
add('主反復の区間時間には、直前のコールバック以降の線探索・感度検証が含まれます。GPU使用量は連続測定の真の最大値ではありません。同一問題のCPU単独ベンチマークは追加しておらず、今回の実測だけから速度倍率は断定しません。','small')
page('所要時間・反復ログ・再現')
add(f"接続確認 {elapsed['started_utc']} から集計時刻 {elapsed['as_of_utc']} まで {elapsed['wall_s_from_verified_login']/60:.2f} 分。これには再試行・待機・後処理・回収を含み、先行する提案図作成と承認待ちは含めません。最終QA終了時刻は timing_summary.json に記録します。",'small')
data=[['工程（サーバーwall time）','秒','分']]
for v in timing['stages']:data.append([v['stage'],f"{v['wall_s']:.2f}",f"{v['wall_s']/60:.2f}"])
table(data,[110*mm,32*mm,32*mm],True)
if rows:
 import statistics
 tt=[v['iteration_wall_s'] for v in rows]
 add(f"主要反復 {len(rows)}件の中央値 {statistics.median(tt):.2f}秒、範囲 {min(tt):.2f}-{max(tt):.2f}秒。線探索・境界片側差分の追加評価は反復内に含め、評価数を別記しています。")
add('ログ: logs/iterations.txt・iterations.csv・iterations.jsonl。worker_stages.jsonlは求解/感度の時間、gpu_samples.jsonlは10秒間隔のGPU使用量です。サンプル最大値は連続測定のピークではありません。')
add('環境導入・初回コンパイル・転送は最適化本体と分離。開始前のログ文字コードエラーによる導入再試行も環境準備記録に保持。数値パイプラインの開始と終了、Deer回収・図生成・QAまでの全体時間は output/timing_summary.json を参照。','small')
add('再現入口: linux_python.sh と outer5_lower1_depth104_z40_a100_design/run_pipeline.py。既存runの各stageは重複実行を拒否します。再現時はtools/manage.pyで新しいrunを準備し、設定と保存済み初期角度を引き継いでください。','small')
add('元資料: config/experiment.json、geometry_template.json、results/optimization_result.json、independent_checks/results.json、validation/*、task_timing.json。コード・結果のハッシュと回収対象はretrieval_manifest.json。既存成果は上書きしていません。','small')
page('最終角度 - 度')
angles=list(csv.reader((O/'angles.csv').open(encoding='utf8')));table([['変数','初期','採用','下限','上限']]+[[r[0]]+[f'{float(v):.6f}' for v in r[1:]] for r in angles[1:]],[62*mm,28*mm,28*mm,28*mm,28*mm],True)
out=O/'pdf';out.mkdir(exist_ok=True);path=out/'magnet_optimization_depth104_ROI40_A100_report.pdf'
def foot(c,doc):
 c.setFont('Yu',8);c.setFillColor(colors.HexColor('#526773'));c.drawString(18*mm,10*mm,'Depth104 / ROI40 / A100');c.drawRightString(192*mm,10*mm,str(doc.page))
SimpleDocTemplate(str(path),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=17*mm,bottomMargin=17*mm,title='外側20 mm磁石5分割・奥行104 mm A100計算報告').build(story,onFirstPage=foot,onLaterPages=foot)
print(json.dumps({'pdf':str(path),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()},ensure_ascii=False))
