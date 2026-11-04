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
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v2';O=R/'output';A=P/'artifacts/axis_depth104_z36_a100_20261103_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
result=read(R/'results/optimization_result.json');checks=read(R/'independent_checks/results.json');assert checks['accepted']
geom=read(R/'validation/final_slit_geometry.json');runtime=read(R/'validation/a100_all_execution_metadata.json')
accuracy=read(R/'validation/a100_preflight.json');prior_accuracy=read(P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v1/validation/a100_preflight.json');sens=read(R/'validation/initial_gradient_validation.json')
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
termination_audit=read(R/'validation/termination_audit.json');major_count=termination_audit['major_iterations'];term=termination_audit['termination'];selected=Path(result['selected']['source_folder']).name
add('外側20 mm磁石・5分割\nROI高さ36 mm・追加最適化','title')
add('全長104 mm / 100磁石 / 30角度変数 / Lambda A100\n'+datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))
add('終了理由: CGの実残差検査に失敗。未収束の最良可行候補を保存。' if term.get('failure_category')=='linear_CG_actual_residual' else '終了理由: '+term['reason'])
if term.get('failure_category')=='linear_CG_actual_residual':
 add('試行107はNewton初回のCGで3回の継続後も実残差0.05867となり停止。失敗場は不採用。27・28反復は幾何不適合で、主要反復は計28回、可行コールバックは26回です。基準は維持し、根本原因は未確定です。','small')
add(f"追加の主要反復は{major_count}回、ROI36の通算{30+major_count}回。採用候補: {selected}")
add('SLSQPの停止基準を満たしています。大域最適性と厳密KKTは未認証です。' if term['optimizer_success'] else '独立検証を通過した最良可行候補です。最適化の収束成功とは扱いません。')
rows=[['同じROI36・p4での比較','初期','採用cold']]
for label,key,fmt in [('raw RMS [ppm]','total_RMS_ppm','.2f'),('傾斜除去RMS [ppm]','residual_RMS_ppm','.2f'),('平均 |B| [mT]','mean_mT','.6f'),('3D fit傾斜 [T/m]','gradient_norm_T_m','.6f'),('目的関数 J','J','.8g')]:rows.append([label,format(initial[key],fmt),format(final[key],fmt)])
table(rows,[72*mm,51*mm,51*mm])
add('初期角度は直前の同じ104 mm・ROI36 mm採用評価52から30角度をそのまま移植。前回30反復の後、SLSQP履歴をリセットして追加上限30反復で実行しました。物理条件・目的・制約・数値基準の変更はありません。初期保存場と同一点の検証済み感度を再利用しました。','small')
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
rows += [['再利用初期場の既存cold一致',f"potential相対差 {accuracy['potential_relative_error']:.3e}; ROI成分最大差 {accuracy['ROI_component_max_error_T']:.3e} T"],['感度','同一コード・ROI・初期角度・場を確認し、前回のCPU/GPU随伴・Taylor検証と採用点の感度を再利用。探索中の上限外角は独立再メッシュ片側差分の刻み一致を確認。今回Taylor再実行はなし。'],['GPU実行',f"今回の高速実行記録 {runtime['new_fast_execution_count']}件、前回から継承した初期場記録 {runtime['reused_initial_execution_records']}件。FP64組立て・cuDSS・resident CSRを確認。暗黙CPU fallbackなし。"],['数値対称性',f"今回の検査{integrity['new_production_checks']}件、初期状態から継承した検査{integrity['inherited_seed_checks']}件、失敗{integrity['production_failures']}件、最大相対非対称差{integrity['max_relative_asymmetry']:.3e}。基準1e-12を維持。"]]
rows += [['採用解cold一致',f"potential相対差 {final['potential_relative_error']:.3e}; ROI成分最大差 {final['ROI_component_max_error_T']:.3e} T"],['ROI積分の高密度化',f"平均磁場差 {checks['checks']['p5']['ROI_quadrature_difference']['mean_T']:.3e} T、残差分散の相対差 {checks['checks']['p5']['ROI_quadrature_difference']['residual_relative']:.3e}。既存判定基準を通過。"]]
table(rows,[34*mm,140*mm],True)
add(f"参考として前回run初期場の同一メッシュ比較では、高速経路の求解部 {prior_accuracy['fast_solver_wall_s']:.2f} 秒、独立stock組立経路 {prior_accuracy['stock_solver_wall_s']:.2f} 秒、比 {prior_accuracy['stock_solver_wall_s']/prior_accuracy['fast_solver_wall_s']:.2f} 倍でした。両方とも線形求解はGPUであり、全CPUとの比較や最適化全体の高速化率ではありません。メッシュ生成と随伴感度の時間も別です。",'small')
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
add(f"最適化本体 {timing['optimization_wall_s']:.2f}秒。今回の再接続から集計時刻 {timing['asof_utc'][:19]} UTCまで {timing['overall_wall_s_from_login']:.2f}秒。準備・検証・転送・監視待ち・成果物生成を含む経過時間であり、GPU稼働時間ではありません。最終QA完了までの総時間はFINAL_SUMMARY.jsonに記録。",'small')
add('主要反復と線探索・感度用の追加場評価は別に記録しました。上限外角の感度には追加の再メッシュ求解が必要です。最後の可行コールバック後の390.20秒には、幾何不適合点27・28、後続の線探索、試行107のCG失敗を含みます。','small')
page('最終角度と再現情報')
import csv
angles=list(csv.DictReader((O/'angles.csv').open(encoding='utf8')))
table([['変数','初期角 [deg]','最終角 [deg]']]+[[q['variable'],f"{float(q['initial_deg']):.6f}",f"{float(q['final_deg']):.6f}"] for q in angles],[76*mm,49*mm,49*mm],True)
page('目的関数・保存先・残る制約')
add('J = 体積平均(傾斜除去残差²) / 平均|B|² + λ ||g||² / (1 T/m)²。λ = 4.562227340614752e-5を固定。1 T/mはsoft目標で、超過を不適格とするhard制約ではありません。')
add('非線形残差1e-12、随伴解一致1e-9、数値対称性1e-12、片側差分の刻み一致3%などの従来基準を維持しました。p4、メッシュscale1.3、外境界480 mmで最適化し、p5と外境界960 mmで検証しています。')
add('ソースrun: '+R.name,'small')
add('config/experiment.json / geometry_template.json / case3d.json に条件、source/initial_ROI36_phase1_verified.json と source/initial_angles.csv に初期値、results/selected_candidate.json に採用点を保存。logs/iterations.csv、iterations.jsonl、worker_stages.jsonl に反復と場評価の時間を保存。','small')
add('initial_evaluation、baseline、独立endpoint_cold/p5/outerのmesh.vol・potential.sol・ROI.npzをDeerへ回収し、軽量記録とコードを含むhash manifestを保存します。大きな中間場はmanifestで所在を追跡し、最終回収の範囲をcompletion.jsonに明記します。','small')
add('今回の初期・最終比較はどちらもROI36 mmです。前回ROI36の採用点を今回初期値として同一条件で比較しています。ROI40との比較は観測領域が異なります。前回と今回の設計形状・目的・制約は記録から追跡できます。')
add('本設計は有限要素モデル上の検証結果です。材料の実測同定、製造・組立公差、工具径や応力は別途確認が必要です。最適性の認証は最適化停止理由と区別しています。')
page('今回の数値停止と未解決事項')
diagnosis=termination_audit['diagnosis'];meshdiag=read(R/'validation/failed_mesh_geometry_diagnostic.json')
add('主要28反復の後、試行107の最初のNewtonステップでCG実残差検査が不合格となりました。試行107の場は採用せず、最良可行評価106を独立検証しました。追加上限30回への到達や最適化収束成功ではありません。')
table([['記録','値'],['CG継続後の実相対残差','0.1863716 → 0.0884710 → 0.0586672'],['このステップのCG検査上限',f"{diagnosis['actual_linear_residual_limit']:.3g}（既定ルールから算出）"],['非線形場の最終収束基準','1e-12。CG途中の実残差基準とは異なる。'],['数値対称性','今回のCG停止とは別の検査。基準1e-12を維持。'],['候補の採否','試行107は未収束で不採用。評価106のcold/p5/外境界/ROI積分は合格。']],[65*mm,109*mm],True)
table([['保存メッシュの幾何指標','採用106','失敗107'],['最小四面体高さ [μm]',f"{meshdiag['selected']['min_altitude_mm']*1000:.6f}",f"{meshdiag['failed']['min_altitude_mm']*1000:.6f}"],['最大Jacobian特異値比',f"{meshdiag['selected']['max_Jacobian_singular_condition']:.2f}",f"{meshdiag['failed']['max_Jacobian_singular_condition']:.2f}"]],[80*mm,47*mm,47*mm],True)
add('失敗メッシュでは、内側磁石と空気領域（x≈±10 mm、z≈21〜24 mm）付近に細長い要素が見つかりました。幾何指標はCG停止との関連を疑う材料ですが、FEM行列の条件数を直接測ったものではなく、根本原因を確定する証拠ではありません。')
add('保存メッシュだけを読み取り比較しました。追加の失敗点求解、閾値緩和、無条件対称化、物理形状変更、最適化の再開は行っていません。修正は未検証です。','small')
add('追跡記録: validation/termination_audit.json、validation/failed_mesh_geometry_diagnostic.json、evaluations/eval_0107_0f5bb731a3f466e7_linesearch/results/field/failure.json。元のoptimization_result.jsonは可行コールバック26回を記録しており、主要反復28回との差は監査記録で補足しています。','small')

pdf=O/'pdf/magnet_optimization_depth104_ROI36_A100_report.pdf';pdf.parent.mkdir(exist_ok=True)
def footer(canvas,doc):
 canvas.saveState();canvas.setFont('Yu',8);canvas.setFillColor(colors.HexColor('#586d79'));canvas.drawString(18*mm,12*mm,'NGSolve | 104 mm / ROI36 | private design');canvas.drawRightString(192*mm,12*mm,str(doc.page));canvas.restoreState()
SimpleDocTemplate(str(pdf),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=16*mm,bottomMargin=20*mm,title='104 mm segmented magnet optimization - ROI36',author='NGSolve design study').build(story,onFirstPage=footer,onLaterPages=footer)
print(json.dumps(dict(PDF=str(pdf),bytes=pdf.stat().st_size),ensure_ascii=True))
