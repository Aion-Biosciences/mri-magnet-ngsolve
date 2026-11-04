"""Japanese self-contained report from actual verified ROI36 results."""
from pathlib import Path
from datetime import datetime,timezone
from xml.sax.saxutils import escape
import json
from PIL import Image as PIL
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v1';O=R/'output';A=P/'artifacts/axis_depth104_z36_a100_20261103_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
result=read(R/'results/optimization_result.json');checks=read(R/'independent_checks/results.json');assert checks['accepted']
geom=read(R/'validation/final_slit_geometry.json');runtime=read(R/'validation/a100_all_execution_metadata.json')
accuracy=read(R/'validation/a100_preflight.json');sens=read(R/'validation/initial_gradient_validation.json')
assert all(v['passed'] for v in (geom,runtime,accuracy,sens))
initial=read(R/'baseline/fit_result.json');final=checks['checks']['cold'];spec=read(R/'config/experiment.json')
axis=read(A/'axis_evaluation.json');timing=read(O/'timing_summary.json');perf=read(O/'performance_summary.json');integrity=read(R/'validation/numerical_guard_audit.json')
pdfmetrics.registerFont(TTFont('Yu','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0));pdfmetrics.registerFont(TTFont('YuB','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
styles={n:ParagraphStyle(n,fontName='YuB' if n in ('title','head') else 'Yu',fontSize=size,leading=lead,wordWrap='CJK',spaceAfter=5,textColor=colors.HexColor('#183749')) for n,size,lead in [('title',22,31),('head',17,24),('body',9.4,14.2),('small',7.8,11.5)]}
story=[];W=174*mm
def para(s,style='body'):return Paragraph(escape(str(s)).replace('\n','<br/>'),styles[style])
def add(s,style='body'):story.append(para(s,style))
def page(s):
 if story:story.append(PageBreak())
 add(s,'head')
def table(rows,widths=None,small=False):
 t=Table([[para(v,'small' if small else 'body') for v in row] for row in rows],colWidths=widths,repeatRows=1)
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5eef3')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('LINEBELOW',(0,0),(-1,-1),.25,colors.HexColor('#b5cad4'))]));story.extend([t,Spacer(1,3*mm)])
def image(p,h=170*mm):
 w0,h0=PIL.open(p).size;k=min(W/w0,h/h0);story.extend([Image(str(p),width=w0*k,height=h0*k),Spacer(1,3*mm)])
term=result['termination'];selected=Path(result['selected']['source_folder']).name
add('外側20 mm磁石・5分割\nROI高さ36 mmの再最適化','title')
add('全長104 mm / 100磁石 / 30角度変数 / Lambda A100\n'+datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))
add('終了理由: '+term['reason'])
add(f"最適化の主要反復は{result['iterations']}回。採用候補: {selected}")
add('SLSQPの停止基準を満たしています。大域最適性と厳密KKTは未認証です。' if term['optimizer_success'] else '独立検証を通過した最良可行候補です。最適化の収束成功とは扱いません。')
rows=[['同じROI36・p4での比較','初期','採用cold']]
for label,key,fmt in [('raw RMS [ppm]','total_RMS_ppm','.2f'),('傾斜除去RMS [ppm]','residual_RMS_ppm','.2f'),('平均 |B| [mT]','mean_mT','.6f'),('3D fit傾斜 [T/m]','gradient_norm_T_m','.6f'),('目的関数 J','J','.8g')]:rows.append([label,format(initial[key],fmt),format(final[key],fmt)])
table(rows,[72*mm,51*mm,51*mm])
add('初期角度は前回104 mm・ROI40 mmの検証済み採用評価126から同じ30角度を移植し、最適化履歴をリセットしました。前回は反復上限で終了しています。今回の物理条件変更はROI中心高さ40 mmから36 mmのみです。','small')
page('配置・共通計算条件')
image(O/'geometry_3d.png',132*mm)
table([['項目','設定'],['磁石・ヨーク','外側:左右各20×20×20 mmを5個、間隙1 mm。内側:90個、19.6 mm×5片、間隙1.5 mm。ヨークを含め全長104 mm。'],['対称性・位置','内側27角度。外側は端ペア・隣接ペア・中央の3角度。左右鏡映と前後共有。最下段20個は1 mm下降、3 mm角磁石の+z2 mm移動を維持。'],['ROI','楕円体全径15×10×3 mm、中心(0,0,36) mm。z=0は中央ヨーク上面。体積平均|B|を評価。'],['材質','N40 Br=1.279843943536132 T、μr=1.05。鉄は非線形ma2015/vacuum_c1、暫定45鋼モデル。'],['制約','平均28 mT以上、非接触間隙0.5 mm以上、ヨーク残厚3 mm以上。従来角度範囲を維持。']],[30*mm,144*mm],True)
page('スリットと接触・干渉の検証')
image(O/'yoke_connection_detail.png',157*mm)
add(f"閉じた単一ヨークソリッド、左右・前後鏡映、接触面、重複・干渉、スリットの空気領域を確認しました。幅1 mmの上側スリットと連続底部3 mmを維持しています。最小非接触隙間: {geom['minimum_all_noncontact_gap_mm']:.9f} mm。")
add(f"数値上の隙間余裕は{1000*(geom['minimum_all_noncontact_gap_mm']-.5):.3f} μmです。加工・組立公差、工具径、鋭角、固定方法、応力についての製造認証ではありません。")
image(O/'lower_row_detail.png',58*mm)
page('全体の磁場分布・磁束線')
image(O/'global_field_streamlines_v2.png',220*mm)
add('中央y=0断面の実ベクトル場を用いた流線です。色は|B|、凡例の対数スケールを使用。有限の計算領域と断面投影を示しており、3D磁束管ではありません。','small')
page('ROI内の磁場と傾斜除去残差')
image(O/'field_sections.png',111*mm);image(O/'residual_sections.png',111*mm)
add('初期と最終は同一ROI・同一p4条件で比較。raw RMSは傾斜を含み、detrended RMSは3D一次傾斜を除去します。色スケールは各図の凡例を参照してください。','small')
page('中心Z軸上の磁場と局所勾配')
image(A/'center_axis_field_gradient.png',206*mm)
c=axis['datasets']['cold']['center']
add(f"x=y=0、z=36 mm: |B|={c['B_mT']:.6f} mT、d|B|/dz={c['direct_gradient_T_m']:.6f} T/m。主成分Bxと|B|を区別し、全成分をCSVへ保存しています。")
add('保存場を評価した図で追加求解はありません。局所微分はROI体積の線形fit傾斜と異なります。要素境界で線を切り、p4/p5と複数差分刻みを比較。特にz=2～30 mmの近傍場は次数依存が大きく、ピーク位置や値を確定値として扱いません。','small')
page('精度・感度・GPU高速化の検証')
rows=[['検証','結果']]
for case in ('cold','p5','outer'):
 q=checks['checks'][case];rows.append([case,f"mean {q['mean_mT']:.6f} mT / raw {q['total_RMS_ppm']:.2f} ppm / J {q['J']:.8g} / 残差 {q['nonlinear_residual']:.3e}"])
rows += [['初期cold一致',f"potential相対差 {accuracy['potential_relative_error']:.3e}; ROI成分最大差 {accuracy['ROI_component_max_error_T']:.3e} T"],['感度','新ROI状態微分、CPU/GPU随伴、混合方向Taylor、上限外角の独立再メッシュ片側差分を合格。既存閾値は変更なし。'],['GPU実行',f"検証済み高速実行記録 {runtime['completed_fast_execution_count']}件。FP64組立て・cuDSS・resident CSRを確認。暗黙CPU fallbackなし。"],['数値対称性',f"本番検査{integrity['production_checks']}件、失敗{integrity['production_failures']}件、最大相対非対称差{integrity['max_relative_asymmetry']:.3e}。基準1e-12を維持。"]]
rows += [['採用解cold一致',f"potential相対差 {final['potential_relative_error']:.3e}; ROI成分最大差 {final['ROI_component_max_error_T']:.3e} T"],['ROI積分の高密度化',f"平均磁場差 {checks['checks']['p5']['ROI_quadrature_difference']['mean_T']:.3e} T、残差分散の相対差 {checks['checks']['p5']['ROI_quadrature_difference']['residual_relative']:.3e}。既存判定基準を通過。"]]
table(rows,[34*mm,140*mm],True)
add(f"同じ初期メッシュ・同じ場の1回比較では、高速経路の求解部 {accuracy['fast_solver_wall_s']:.2f} 秒、独立stock組立経路 {accuracy['stock_solver_wall_s']:.2f} 秒、比 {accuracy['stock_solver_wall_s']/accuracy['fast_solver_wall_s']:.2f} 倍でした。両方とも線形求解はGPUであり、全CPUとの比較や最適化全体の高速化率ではありません。メッシュ生成と随伴感度の時間も別です。",'small')
add('前回検証済みの局所BDDC修正を継承しました。実FP64の局所ブロックをCholesky因子から直接求解し、不安定な明示逆行列との積を避けます。閾値緩和や無条件の対称化はしていません。','small')
add('CPUに残る処理はメッシュ生成、非線形残差、BDDC構築・局所代数、形状感度などです。独立cold/p5/外境界検証で使ったstock組立ては意図した別経路です。','small')
page('実行時間・反復ログ')
image(O/'iteration_timing.png',95*mm)
rows=[['工程','wall time [s]']]+[[q['stage'],f"{q['wall_s']:.2f}"] for q in timing['stages']]
groups={}
for q in timing['stages']:
 key=q['stage']
 if key.startswith('environment_'):key='Environment packages'
 elif key.startswith('build_') or key.startswith('smoke_'):key='Native build and small smokes'
 elif key.startswith('local_'):key='Local audit and saved-field figures'
 groups[key]=groups.get(key,0)+q['wall_s']
rows=[rows[0]]+[[k,f'{v:.2f}'] for k,v in groups.items()]
table(rows,[118*mm,56*mm],True)
add(f"最適化本体 {timing['optimization_wall_s']:.2f}秒。初回ログインから集計時刻 {timing['asof_utc'][:19]} UTCまで {timing['overall_wall_s_from_login']:.2f}秒。準備・検証・転送・監視待ち・成果物生成を含む経過時間であり、GPU稼働時間ではありません。最終QA完了までの総時間はFINAL_SUMMARY.jsonに記録。",'small')
add('主要反復と線探索・感度用の追加場評価は別に記録しました。上限外角の感度には追加の再メッシュ求解が必要です。最後の反復表示後に生じた終端感度評価も最適化時間に含めています。','small')
page('最終角度と再現情報')
import csv
angles=list(csv.DictReader((O/'angles.csv').open(encoding='utf8')))
table([['変数','初期角 [deg]','最終角 [deg]']]+[[q['variable'],f"{float(q['initial_deg']):.6f}",f"{float(q['final_deg']):.6f}"] for q in angles],[76*mm,49*mm,49*mm],True)
page('目的関数・保存先・残る制約')
add('J = 体積平均(傾斜除去残差²) / 平均|B|² + λ ||g||² / (1 T/m)²。λ = 4.562227340614752e-5を固定。1 T/mはsoft目標で、超過を不適格とするhard制約ではありません。')
add('非線形残差1e-12、随伴解一致1e-9、数値対称性1e-12、片側差分の刻み一致3%などの従来基準を維持しました。p4、メッシュscale1.3、外境界480 mmで最適化し、p5と外境界960 mmで検証しています。')
add('ソースrun: '+R.name,'small')
add('config/experiment.json / geometry_template.json / case3d.json に条件、source/initial_depth104_z40_verified.json と initial_angles.csv に初期値、results/selected_candidate.json に採用点を保存。logs/iterations.csv、iterations.jsonl、worker_stages.jsonl に反復と場評価の時間を保存。','small')
add('initial_evaluation、baseline、独立endpoint_cold/p5/outerのmesh.vol・potential.sol・ROI.npzをDeerへ回収し、軽量記録とコードを含むhash manifestを保存します。大きな中間場はmanifestで所在を追跡し、最終回収の範囲をcompletion.jsonに明記します。','small')
add('今回の初期・最終比較はどちらもROI36 mmです。前回ROI40 mmのRMSとの直接順位付けは観測領域が異なるため適切ではありません。前回と今回の設計形状・目的・制約は記録から追跡できます。')
add('本設計は有限要素モデル上の検証結果です。材料の実測同定、製造・組立公差、工具径や応力は別途確認が必要です。最適性の認証は最適化停止理由と区別しています。')
pdf=O/'pdf/magnet_optimization_depth104_ROI36_A100_report.pdf';pdf.parent.mkdir(exist_ok=True)
def footer(canvas,doc):
 canvas.saveState();canvas.setFont('Yu',8);canvas.setFillColor(colors.HexColor('#586d79'));canvas.drawString(18*mm,12*mm,'NGSolve | 104 mm / ROI36 | private design');canvas.drawRightString(192*mm,12*mm,str(doc.page));canvas.restoreState()
SimpleDocTemplate(str(pdf),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=16*mm,bottomMargin=20*mm,title='104 mm segmented magnet optimization - ROI36',author='NGSolve design study').build(story,onFirstPage=footer,onLaterPages=footer)
print(json.dumps(dict(PDF=str(pdf),bytes=pdf.stat().st_size),ensure_ascii=True))
