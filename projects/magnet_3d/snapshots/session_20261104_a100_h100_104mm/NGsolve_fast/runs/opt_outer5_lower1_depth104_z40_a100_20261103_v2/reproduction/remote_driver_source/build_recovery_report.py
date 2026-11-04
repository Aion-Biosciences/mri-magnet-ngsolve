"""Self-contained recovery report generated only after independent verification."""
from pathlib import Path
from datetime import datetime,timezone
import json,csv,hashlib
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from PIL import Image as PIL
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v2';O=R/'output';OLD=R.with_name(R.name.replace('_v2','_v1'));A=P/'artifacts/axis_depth104_z40_a100_20261103_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
result=read(R/'results/optimization_result.json');checks=read(R/'independent_checks/results.json');assert checks['accepted']
geom=read(R/'validation/final_slit_geometry.json');assert geom['passed']
runtime=read(R/'validation/a100_all_execution_metadata.json');assert runtime['passed']
trace=read(R/'validation/exact_CUDA_local_trace.json');cold=read(R/'validation/recovery_cold.json');sens=read(R/'validation/recovery_sensitivity.json')
assert trace['passed'] and cold['passed'] and sens['passed']
f=checks['checks']['cold'];initial=read(OLD/'initial_evaluation/fit_result.json');restart=read(R/'baseline/fit_result.json');spec=read(R/'config/experiment.json');axis=read(A/'axis_evaluation.json');timing=read(R/'recovery_timing.json');term=result['termination']
pdfmetrics.registerFont(TTFont('Yu','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0));pdfmetrics.registerFont(TTFont('YuB','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
styles={n:ParagraphStyle(n,fontName='YuB' if n in ('title','head') else 'Yu',fontSize=size,leading=lead,wordWrap='CJK',spaceAfter=5,textColor=colors.HexColor('#183749')) for n,size,lead in [('title',23,33),('head',17,24),('body',9.2,14),('small',7.6,11.3)]}
story=[];W=174*mm
def para(s,style='body'):return Paragraph(escape(str(s)).replace('\n','<br/>'),styles[style])
def add(s,style='body'):story.append(para(s,style))
def page(title):
 if story:story.append(PageBreak())
 add(title,'head')
def table(rows,widths=None,small=False):
 t=Table([[para(v,'small' if small else 'body') for v in row] for row in rows],colWidths=widths,repeatRows=1)
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5eef3')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('LINEBELOW',(0,0),(-1,-1),.25,colors.HexColor('#b5cad4'))]));story.append(t);story.append(Spacer(1,3*mm))
def image(p,h=155*mm):
 w0,h0=PIL.open(p).size;s=min(W/w0,h/h0);story.append(Image(str(p),width=w0*s,height=h0*s));story.append(Spacer(1,3*mm))
add('外側20 mm磁石・5分割\nA100 数値修正と再最適化','title')
add('全長104 mm / ROI高さ40 mm / 30変数\n'+datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))
status='SLSQPの停止基準を満たしました。厳密KKT・大域最適性は未認証です。' if term['optimizer_success'] else '最良可行候補の独立検証結果です。最適性の収束成功とは扱いません。'
add(status);add('終了理由: '+term['reason'])
add(f"旧工程12反復 + 再開工程{result['iterations']}反復。採用: {Path(result['selected']['source_folder']).name}",'small')
rows=[['同一ROI・p4での比較','元の初期','再開点','採用cold']]
for label,key,fmt in [('raw RMS [ppm]','total_RMS_ppm','.2f'),('傾斜除去RMS [ppm]','residual_RMS_ppm','.2f'),('平均 |B| [mT]','mean_mT','.6f'),('3D fit傾斜 [T/m]','gradient_norm_T_m','.6f'),('目的関数 J','J','.8g')]:rows.append([label,*[format(v[key],fmt) for v in (initial,restart,f)]])
table(rows,[57*mm,39*mm,39*mm,39*mm],True)
add('元の初期値は従来の内側27角と外側3角13.392341459度。再開は独立検証済み旧trial33から行い、SLSQPの内部履歴は引き継いでいません。目的関数のスケーリング基準・精度・制約は元の値を維持しました。','small')
page('数値停止の原因と修正の検証')
add('細長い空気要素の局所界面ブロックが悪条件となり、明示的な逆行列の誤差がSchur補行列へ増幅されていました。GPU組立て入力は厳密に対称です。分離版ではCholesky因子から直接解を求め、逆行列との積を避けます。粗行列の平均化・無条件対称化は行っていません。')
table([['実GPU局所要素68046','値'],['局所Dの条件数',f"{trace['local_D_condition']:.6g}"],['旧方式 / 70桁基準最大誤差',f"{trace['methods']['legacy']['max_error_vs_70digit']:.6e}"],['修正版 / 同基準最大誤差',f"{trace['methods']['stable']['max_error_vs_70digit']:.6e}"],['修正版 / 生の非対称差',f"{trace['methods']['stable']['asymmetry']:.6e}"],['coldポテンシャル相対差',f"{cold['potential_relative_error']:.6e}"],['cold ROI成分最大差 [T]',f"{cold['ROI_component_max_error_T']:.6e}"]],[98*mm,76*mm])
add('同一の保存失敗メッシュで旧方式の1e-12対称性ガード停止を再現し、修正版は同じ基準を通過しました。再現値は元の実行とビット単位では一致しませんが、同一GPU入力に対する局所誤差の原因と改善を確認しました。','small')
add('随伴は独立CPU解との相対差1e-9未満、上限境界角は独立再メッシュの片側2次差分でhとh/2の差3%未満を確認。変更していない形状・縮約のTaylor検証は旧104 mm検証を再利用しています。','small')
page('採用形状と共通計算条件')
image(O/'geometry_3d.png',135*mm)
table([['項目','維持した条件'],['磁石','外側:左右各20×20×20 mmを5個、間隙1 mm。内側:90個、19.6 mm×5片、間隙1.5 mm。計100個。'],['対称性・位置','内側27変数、外側端ペア・隣接ペア・中央の3変数。左右鏡映・前後共有。最下段20個は1 mm下降、3 mm角磁石は+z2 mmを維持。'],['ROI・目的','全径15×10×3 mmの楕円体、中心(0,0,40) mm。J=傾斜除去相対分散+λ||g||²/(1 T/m)²、λ=4.562227340614752e-5固定。'],['材料・制約','N40 Br=1.279843943536132 T、μr=1.05、非線形ma2015/vacuum_c1。平均28 mT以上、非接触間隙0.5 mm以上、残厚3 mm以上、従来角度範囲。']],[30*mm,144*mm],True)
page('スリット・接触・形状検証')
image(O/'yoke_connection_detail.png',175*mm)
add(f"一体の閉じたヨーク、左右/前後鏡映、磁石との接触・非重複、スリット内空気を確認。全非接触最小間隙 {geom['minimum_all_noncontact_gap_mm']:.9f} mm。幅1 mmスリット、連続底厚3 mmを維持。")
add('工具径、鋭角、応力、固定方法、組立公差など実加工性は未認証です。数値形状が成立することと製造可能性は区別しています。','small')
page('全体磁場と磁束線')
image(O/'global_field_streamlines_v2.png',213*mm)
add('保存済み収束場の中央断面 y=0。色は3次元 |B|、流線は断面内(Bx,Bz)の投影です。有限計算領域、対数色尺度・単位を図中に明示しています。','small')
page('ROI磁場・傾斜除去残差')
image(O/'field_sections.png',106*mm);image(O/'residual_sections.png',106*mm)
add('上段Initialは再開点、下段Finalは採用cold場。各図の全パネルで共通色尺度。raw RMSは傾斜込みであり、残差RMSとは異なります。','small')
page('中心Z軸上の磁場と局所勾配')
image(A/'center_axis_field_gradient.png',195*mm)
add('x=y=0、z=2〜100 mm。ROI中心40 mmと軸上範囲38.5〜41.5 mmを表示。主成分Bxと |B| を区別し、全成分はCSVへ保存しています。局所 d|B|/dz はROI体積の3D一次fit傾斜と別の量です。')
add('p4/p5、複数差分刻み、要素内直接微分を照合。近傍2〜30 mmは次数依存が大きく、ピーク・零点の位置を確定値として扱いません。詳細はaxis_evaluation.jsonとaxis_features.json。','small')
page('独立検証と計算時間')
rows=[['独立求解','平均 [mT]','raw [ppm]','g [T/m]','非線形残差']]
for k,v in checks['checks'].items():rows.append([k,f"{v['mean_mT']:.6f}",f"{v['total_RMS_ppm']:.3f}",f"{v['gradient_norm_T_m']:.6f}",f"{v['nonlinear_residual']:.3e}"])
table(rows,[31*mm,37*mm,36*mm,33*mm,37*mm],True)
add('独立cold/p5/外境界960 mmでは従来のstock組立てを使用。次数・境界・ROI積分の既存閾値を維持して合格。意図的な独立検証であり、GPU高速経路の暗黙fallbackではありません。','small')
rows=[['今回工程','実測 wall time [s]']]+[[r['stage'],f"{r['wall_s']:.2f}"] for r in timing]
table(rows,[120*mm,54*mm],True)
add('分離ビルド14.26秒、失敗メッシュ旧/修正照合23.55/30.95秒。検証ログに出力先修正前の未求解失敗も保全。最適化本体の時間はpreflightと独立検証を含まず、全体UTC範囲はcompletion.jsonへ記録します。','small')
add(f"高速経路検証済み実行記録: {runtime['completed_fast_execution_count']} 件。GPU FP64組立て・cuDSS・resident CSRを確認。CPUにはメッシュ・非線形残差・BDDC構築/局所消去・形状感度が残ります。",'small')
page('最終角度と再現資料')
angles=list(csv.DictReader((O/'angles.csv').open()))
table([['変数','再開角 [deg]','採用角 [deg]']]+[[v['variable'],f"{float(v['initial_deg']):.6f}",f"{float(v['final_deg']):.6f}"] for v in angles],[80*mm,47*mm,47*mm],True)
page('再現手順・判定の範囲')
add('修正は専用runのlibcache_bddc.soだけへ適用しました。元のrun、インストール済みNGSolve、旧結果は保存しています。新しい起動でのみ分離ライブラリを読み込みます。')
add('1. config/experiment.jsonとgeometry_template.jsonを照合。\n2. code/cache_bddc_build.pyで分離ビルド。\n3. replay_failed_mesh.py legacy / stableを別プロセスで実行し、analyze_exact_trace.pyで局所行列を高精度照合。\n4. recovery_cold.py、recovery_sensitivity.pyの合格を確認。\n5. observed_search.pyで再開、finalize.pyで独立検証。')
add('再実行は新runを作成し、既存ディレクトリへ書き込まないでください。保存場から図を再生成する手順と実行ソースはreproduction/へ保全しています。元12反復と今回最大18反復を区別し、線探索・境界差分のFEM評価数を反復数と混同しません。')
add('主要根拠: validation/exact_CUDA_local_trace.json、recovery_cold.json、recovery_sensitivity.json、final_slit_geometry.json、a100_all_execution_metadata.json、independent_checks/results.json、logs/iterations.csv、results/optimization_result.json。','small')
add('採用設計は有限要素モデル上の可行候補です。製造公差・材料ばらつき・実測磁場・厳密KKT・大域最適性は未認証です。サーバーは停止・削除していません。','small')
out=O/'pdf/magnet_optimization_depth104_ROI40_A100_recovery_report.pdf';out.parent.mkdir(exist_ok=True)
def footer(c,d):c.setFont('Yu',8);c.setFillColor(colors.HexColor('#657e8b'));c.drawString(18*mm,10*mm,'NGSolve | depth104 / ROI40 | isolated BDDC recovery');c.drawRightString(192*mm,10*mm,str(d.page))
SimpleDocTemplate(str(out),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=17*mm,bottomMargin=18*mm).build(story,onFirstPage=footer,onLaterPages=footer)
summary=dict(source_run=R.name,initial_original=initial,initial_restart=restart,final_p4=f,termination=term,prior_major_iterations=12,restart_major_iterations=result['iterations'],overall_major_iterations=12+result['iterations'],selected=Path(result['selected']['source_folder']).name,independent_checks=checks,geometry=geom,trace=trace,cold_regression=cold,sensitivity_regression=sens,runtime=runtime,timing=timing,artifact_QA_pending=True,complete=False,PDF=str(out))
(O/'FINAL_SUMMARY.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
print(json.dumps(dict(pdf=str(out),bytes=out.stat().st_size,sha256=hashlib.sha256(out.read_bytes()).hexdigest())))
