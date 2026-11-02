"""Self-contained Japanese PDF, using validated local results and embedded figures."""
import csv, hashlib, json, math, time
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
from PIL import Image as PILImage

P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z40_20261102_v1';O=R/'output'
A=P/'artifacts/axis_z40_20261102_v1';OUT=O/'pdf';OUT.mkdir(exist_ok=True)
read=lambda p:json.loads(p.read_text(encoding='utf8'))
start=time.perf_counter();now=datetime.now(timezone.utc)
s=read(O/'FINAL_SUMMARY.json');assert s['complete'] and s['independent_checks']['accepted']
spec=read(R/'config/experiment.json');cfg=read(R/'results/endpoint_cold/case3d.json')
axis=read(A/'method_and_source.json');features=read(A/'axis_features.json');clock=read(R/'task_timing.json')
job=read(R/'validation/job_completion.json');assert job['all_execution_jobs_finished']
initial=s['initial'];final=s['final_p4'];p5=s['final_p5'];selected=read(R/'results/selected_candidate.json')
geometry=read(R/'validation/final_slit_geometry.json');gradient=read(R/'validation/segmented_gradient_validation.json')
termination=s['termination'];stages=clock['stages']
seconds=lambda names:sum(x['wall_s'] for x in stages if x['stage'] in names)
timing=dict(task_started_utc=clock['task_started_utc'],report_data_cutoff_utc=now.isoformat(),
 initial_field_s=seconds(['initial']),baseline_ROI_s=seconds(['baseline']),
 geometry_and_gradient_s=seconds(['geometry','gradient']),optimization_s=seconds(['optimize']),
 independent_and_field_plots_s=seconds(['independent_and_field_plots']),
 final_geometry_s=seconds(['final_geometry','contacts']),
 figure_generation_s=seconds(['surface','render_3d','render_detail','render_final_detail','render_lower_row','axis_evaluation','axis_features','axis_plot']),
 audit_and_completion_s=seconds(['host_audit','job_completion']),
 total_to_report_cutoff_s=(now-datetime.fromisoformat(clock['task_started_utc'])).total_seconds(),
 scope='Host wall time from first unique-run preparation; includes stage launches, monitoring, retries, QA and waiting. Earlier instruction reading not precisely timed. Library upload and final PDF QA are recorded separately after completion.')
timing['other_preparation_QA_wait_s']=timing['total_to_report_cutoff_s']-sum(timing[k] for k in ['initial_field_s','baseline_ROI_s','geometry_and_gradient_s','optimization_s','independent_and_field_plots_s','final_geometry_s','figure_generation_s','audit_and_completion_s'])
(O/'timing_summary.json').write_text(json.dumps(timing,indent=2)+'\n',encoding='utf8')

pdfmetrics.registerFont(TTFont('Yu','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0))
pdfmetrics.registerFont(TTFont('YuBold','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
pdfmetrics.registerFontFamily('Yu',normal='Yu',bold='YuBold',italic='Yu',boldItalic='YuBold')
ss=getSampleStyleSheet()
ss.add(ParagraphStyle(name='JP',fontName='Yu',fontSize=9.3,leading=15,wordWrap='CJK',spaceAfter=6))
ss.add(ParagraphStyle(name='SmallJP',parent=ss['JP'],fontSize=7.5,leading=11,spaceAfter=3))
ss.add(ParagraphStyle(name='TitleJP',parent=ss['JP'],fontName='YuBold',fontSize=21,leading=29,spaceAfter=12,textColor=colors.HexColor('#123e5a')))
ss.add(ParagraphStyle(name='HJP',parent=ss['JP'],fontName='YuBold',fontSize=14,leading=20,spaceBefore=7,spaceAfter=9,textColor=colors.HexColor('#123e5a')))
story=[];W=174*mm
def p(txt,style='JP'):return Paragraph(escape(str(txt)).replace('\n','<br/>'),ss[style])
def add(txt,style='JP'):story.append(p(txt,style))
def table(rows,widths=None,small=False):
 st='SmallJP' if small else 'JP'
 t=Table([[p(v,st) for v in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e7eff3')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('LINEBELOW',(0,0),(-1,0),.6,colors.HexColor('#91acbc')),('LINEBELOW',(0,1),(-1,-1),.25,colors.HexColor('#d6dfe4'))]))
 story.append(t);story.append(Spacer(1,5*mm))
def img(path,maxheight=170*mm):
 width,height=PILImage.open(path).size
 scale=min(W/width,maxheight/height)
 story.append(Image(str(path),width=width*scale,height=height*scale,hAlign='CENTER'));story.append(Spacer(1,3*mm))
def page(title):
 if story:story.append(PageBreak())
 add(title,'HJP')
stop=termination.get('reason',termination.get('message',str(termination)))
if termination.get('optimization_ended_with_error'):state='数値停止後の最良可行候補。最適化の収束成功ではありません。'
elif termination.get('optimizer_success',termination.get('success',False)):state='最適化手続きの終了基準を満たしました。大域最適性・厳密KKTは未認証です。'
elif 'stagnation' in stop.lower():state='既存の実用停滞基準で停止した最良可行候補。厳密KKT・最適性は未認証です。'
else:state='最良可行候補を採用。反復上限等の停止であり、最適化の収束は未認証です。'

add('ROI高さ40 mm\n矩形磁石の再最適化報告','TitleJP')
add('Deer / RTX 5090 | '+now.strftime('%Y-%m-%d %H:%M UTC'))
add(state)
if termination.get('stop_kind')=='boundary_gradient_stability_failure':
 add('28反復目の外側共有角の境界差分で、h=0.25度とh/2の二次片側微分が5.633%異なり、従来の3%基準で停止しました。不合格の勾配は採用していません。採用候補は差分評価153の収束済み・制約適合場で、以下の独立検証を通過した暫定設計です。','SmallJP')
add(f'停止理由: {stop}\n反復数: {s["iterations"]} / 上限30。採用: {Path(selected["source_folder"]).name}','SmallJP')
rows=[['指標','同じROIでの初期p4','採用cold p4']]
for label,key,fmt in [('傾斜込み raw RMS [ppm]','total_RMS_ppm','.2f'),('傾斜除去 RMS [ppm]','residual_RMS_ppm','.2f'),('平均磁場 [mT]','mean_mT','.6f'),('3Dフィット傾斜 [T/m]','gradient_norm_T_m','.6f'),('目的関数 J','J','.10g')]:
 rows.append([label,format(initial[key],fmt),format(final[key],fmt)])
table(rows,[72*mm,51*mm,51*mm])
add(f'raw RMSの改善率 {s["improvement_percent"]["total_RMS_ppm"]:.2f}%、Jの改善率 {s["improvement_percent"]["J"]:.2f}%。最適化はraw RMS単独ではなく、以下の固定重みの目的関数を最小化しています。')
add('J = 〈(|B| - μ - g・(r - r0))²〉 / μ² + λ ||g||² / (1 T/m)²\nλ = 4.562227340614752e-5。μは体積平均、gは3D一次フィット。1 T/mはsoft目標です。','SmallJP')
table([['条件','今回の値'],['変更','ROI中心 z=50 → 40 mmのみ。基準z=0は中央ヨーク上面。'],['初期角度','従来の60 mm/z36採用角の明示写像。直近z50の最終角度は不使用。外側2変数はいずれも13.392341459°。'],['ROI','全径xyz=15 × 10 × 3 mmの一様体積楕円体、中心(0,0,40) mm。'],['物理拘束','平均磁場 ≥ 28 mT、非接触間隙 ≥ 0.5 mm、ヨーク残厚 ≥ 3 mm。元の角度範囲を維持。']],[29*mm,145*mm],True)

page('配置と変数 - 96磁石・29角度')
img(O/'geometry_3d.png',143*mm)
add('内側90個: 長さ11.2 mm × 5、間隙1.5 mm × 4で全長62 mm。最下段5 mm角4本 × 5分割の20個は1 mm下降済み。3 mm角の既存+z2 mm移動を保持。外側6個: 左右各20 × 20 × 20 mmを3個、間隙1 mm。')
add('内側27変数は左右鏡映・前後共有。外側は手前と奥の共通1角＋中央1角、左右鏡映で2変数。合計29変数。共有角の感度は手前・奥の寄与を合算。形状・位置・磁化・ヨーク接触面を一貫して回転。')
img(O/'lower_row_detail.png',53*mm)
add('下降後も全角度での最下段とヨークの間隙下限は0.964466 mm。上段や他の内側中心位置は今回変更していません。','SmallJP')

page('スリット・接触面・材質')
img(O/'yoke_connection_detail.png',143*mm)
table([['項目','値・確認'],['ヨーク','幅80 mm、中央厚12 mm、奥行62 mm。一体の連結ソリッド。'],['スリット','外側磁石間の1 mmに一致する上側切欠き。床z=-9 mm、底z=-12 mmで底側3 mm連続。中央ヨークは切り込まない。'],['採用解の最小非接触間隙',f'{final["minimum_gap_mm"]:.9f} mm / 余裕 {final["minimum_gap_mm"]-.5:.9f} mm'],['最小残厚',f'{geometry["minimum_remaining_thickness_mm"]:.9f} mm'],['磁石','N40、Br=1.279843943536132 T、相対透磁率1.05、磁力倍率1。'],['鉄材','非線形ma2015 / vacuum_c1（暫定45#鋼）。実材B-Hの認証ではない。']],[43*mm,131*mm],True)
add('最終形状で左右・前後鏡映、閉じた単一ソリッド、体積整合、重複なし、スリット空気・底部鋼、6外側磁石の接触を確認。工具径、隅R、加工公差、接着・支持強度は未認証。','SmallJP')

page('ROI内の磁場・傾斜除去残差')
img(O/'field_final_detail.png',145*mm)
add('上段は絶対磁場強度、下段は体積一次傾斜を除いた残差です。xy・xz・yz断面の位置と単位を図内に明示。raw RMSには一次傾斜も含まれます。')
img(O/'optimization_progress.png',67*mm)

page('中心 Z 軸の磁場と局所勾配')
img(A/'center_axis_field_gradient.png',160*mm)
ac=axis['center']['cold'];ap=axis['center']['p5'];comp=axis['comparisons']
add(f'中心(0,0,40) mm: |B|={ac["B_mT"]:.6f} mT、d|B|/dz={ac["direct_gradient_T_m"]:.8f} T/m。主成分Bx={ac["Bxyz_mT"][0]:.6f} mT。p5では |B|={ap["B_mT"]:.6f} mT、勾配={ap["direct_gradient_T_m"]:.8f} T/m。')
add('z=2-100 mmと差分余白は空気。B=-mu0 grad(phi)と保存ポテンシャルのHessianから要素内の直接微分を評価し、0.025/0.05/0.1/0.2 mm刻みの5点差分で照合。物質境界を跨がず、有限要素境界の跳びは線で接続しません。','SmallJP')
add(f'2-30 mmの最大p4/p5差: 磁場 {comp[0]["p4_p5_max_abs_delta_B_mT"]:.4g} mT、勾配 {comp[0]["p4_p5_max_abs_delta_direct_gradient_T_m"]:.4g} T/m。近傍のピーク・零点位置は専用メッシュ精度検証未実施のため未確定。ROI軸上の最大差: {comp[2]["p4_p5_max_abs_delta_B_mT"]:.5g} mT、{comp[2]["p4_p5_max_abs_delta_direct_gradient_T_m"]:.5g} T/m。','SmallJP')
add(f'軸上局所微分は、楕円体全体を一次フィットした3D傾斜norm {final["gradient_norm_T_m"]:.8f} T/mとは異なる量です。全成分CSVと同一要素内の零点候補CSVをローカル保存。図の作成に新規全場求解は使用していません。','SmallJP')

page('独立検証と計算時間')
rows=[['検証','平均 [mT]','raw [ppm]','detrended [ppm]','傾斜 [T/m]','非線形残差']]
for tag,q in s['independent_checks']['checks'].items():rows.append([tag,f'{q["mean_mT"]:.5f}',f'{q["total_RMS_ppm"]:.2f}',f'{q["residual_RMS_ppm"]:.2f}',f'{q["gradient_norm_T_m"]:.6f}',f'{q["nonlinear_residual"]:.2e}'])
table(rows,[18*mm,29*mm,31*mm,35*mm,30*mm,31*mm],True)
add('cold: 残差再利用なし・stock CPU組立＋GPU線形解法。p5: 要素次数5。outer: 外境界±960 mm（通常±480 mm）。p5でROI体積積分を細分化。既存の精度基準と全物理拘束を維持。初期Taylor検証・共有角の合算感度・GPU/CPU行列作用の整合を確認。')
add(f'数値対称性ガード: {s["diagnostics"]["checks"]}検査、失敗{s["diagnostics"]["failures"]}、最大相対非対称差 {s["diagnostics"]["maximum_relative_asymmetry"]:.3e}。閾値1e-12を維持。過去のガード失敗原因を解決したとは扱いません。','SmallJP')
add('外側角がCAD形状の境界に到達した列だけ、前回検証済みの独立再メッシュ片側2次差分を使用。使用した境界勾配はh=0.25度とh/2の差が従来3%以内。不合格の最終勾配は除外し、停止診断を保存しました。その他は随伴感度。閾値の緩和・無条件対称化なし。','SmallJP')
rows=[['工程','wall time [分]']]
for title,key in [('初期場','initial_field_s'),('初期ROI積分','baseline_ROI_s'),('形状・初期感度検証','geometry_and_gradient_s'),('最適化本体','optimization_s'),('独立精度検証・場断面出力','independent_and_field_plots_s'),('最終形状・接触確認','final_geometry_s'),('3D・詳細・中心軸図','figure_generation_s'),('監査・ジョブ終了確認','audit_and_completion_s'),('その他準備・QA・待機','other_preparation_QA_wait_s'),('報告書データ確定までの全体','total_to_report_cutoff_s')]:rows.append([title,f'{timing[key]/60:.3f}'])
table(rows,[124*mm,50*mm],True)
add(f'開始 {clock["task_started_utc"]}\n報告書データ確定 {now.isoformat()}。起動・監視・待機・再試行を含む実時間。PDFレンダリングQAとSpace保存までの最終経過はdelivery_completion.jsonに追記します。','SmallJP')

page('採用角度・再現情報')
rows=[['角度変数','初期 [deg]','採用 [deg]','範囲 [deg]']]
for j,(a,b,bounds) in enumerate(zip(spec['initial_x_rad'],final['angles_rad'],spec['angle_bounds_rad'])):
 name=('outer_front_back' if j==27 else 'outer_center') if j>=27 else f'inner pair {j//3+1} / '+('center','near','end')[j%3]
 rows.append([name,f'{math.degrees(a):.6f}',f'{math.degrees(b):.6f}',f'{math.degrees(bounds[0]):.3f} .. {math.degrees(bounds[1]):.3f}'])
table(rows,[65*mm,34*mm,34*mm,41*mm],True)
add('同一run内にconfig、code、source、validation、保存場、角度CSVを保持。run_pipeline.pyとlinux_python.shが再現手順。再実行は別の一意runに準備し、既存結果を上書きしない。Git操作は今回行っていません。','SmallJP')
add('保存先: C:/dev/NGsolve_fast/runs/'+R.name+'\n中心軸: artifacts/axis_z40_20261102_v1。設定・ソース・結果のSHA256は各manifestに保存。以前のz50設計とROI位置が異なるため、そのRMS値と今回の値は同一評価領域の比較ではありません。','SmallJP')

def footer(canvas,doc):
 canvas.saveState();canvas.setFont('Yu',7.3);canvas.setFillColor(colors.HexColor('#536777'))
 canvas.drawString(18*mm,13*mm,'ROI40 / depth62 / lowered1 / outer2 - Local verified study')
 canvas.drawRightString(192*mm,13*mm,str(doc.page));canvas.restoreState()
filename=OUT/'magnet_optimization_ROI40_report.pdf'
doc=SimpleDocTemplate(str(filename),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=15*mm,bottomMargin=20*mm,
 title='ROI高さ40 mm 矩形磁石再最適化報告',author='NGsolve_fast / Deer')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
record=dict(pdf=str(filename),bytes=filename.stat().st_size,sha256=hashlib.sha256(filename.read_bytes()).hexdigest(),created_utc=datetime.now(timezone.utc).isoformat(),generation_wall_s=time.perf_counter()-start,embedded_figures=True,render_QA_pending=True)
(O/'pdf_creation.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8');print(json.dumps(record))
