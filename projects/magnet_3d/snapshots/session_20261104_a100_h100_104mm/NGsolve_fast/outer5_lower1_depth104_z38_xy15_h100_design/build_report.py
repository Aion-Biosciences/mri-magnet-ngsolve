"""Self-contained Japanese PDF from verified H100 outputs; never solve fields."""
import csv,json
from pathlib import Path
from datetime import datetime,timezone
from xml.sax.saxutils import escape
from PIL import Image as PIL
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
P=Path(__file__).resolve().parents[1];N='opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';R=P/'runs'/N;O=R/'output';A=P/'artifacts/axis_depth104_z38_xy15_h100_20261104_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
result=read(R/'results/optimization_result.json');checks=read(R/'independent_checks/results.json');assert checks['accepted']
geom=read(R/'validation/final_slit_geometry.json');runtime=read(R/'validation/gpu_all_execution_metadata.json');accuracy=read(R/'validation/gpu_preflight.json');sens=read(R/'validation/initial_gradient_validation.json')
assert all(q['passed'] for q in (geom,runtime,accuracy,sens))
initial=read(R/'baseline/fit_result.json');final=checks['checks']['cold'];spec=read(R/'config/experiment.json')
axis=read(A/'axis_evaluation.json');timing=read(O/'timing_summary.json');perf=read(O/'performance_summary.json');guard=read(R/'validation/numerical_guard_audit.json')
pdfmetrics.registerFont(TTFont('Yu','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0));pdfmetrics.registerFont(TTFont('YuB','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
styles={n:ParagraphStyle(n,fontName='YuB' if n in ('title','head') else 'Yu',fontSize=s,leading=l,wordWrap='CJK',spaceAfter=5,textColor=colors.HexColor('#17384b')) for n,s,l in [('title',22,31),('head',17,24),('body',9.4,14.2),('small',8,11.8)]}
story=[];W=174*mm
def para(s,style='body'):return Paragraph(escape(str(s)).replace('\n','<br/>'),styles[style])
def add(s,style='body'):story.append(para(s,style))
def page(s):
 if story:story.append(PageBreak())
 add(s,'head')
def table(rows,widths=None):
 t=Table([[para(v,'small') for v in row] for row in rows],colWidths=widths,repeatRows=1)
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e6f0f3')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('LINEBELOW',(0,0),(-1,-1),.25,colors.HexColor('#b4c9d4'))]));story.extend([t,Spacer(1,3*mm)])
def image(p,h=170*mm):
 w0,h0=PIL.open(p).size;k=min(W/w0,h/h0);story.extend([Image(str(p),width=w0*k,height=h0*k),Spacer(1,3*mm)])
term=result['termination'];selected=Path(result['selected']['source_folder']).name
add('H100による磁石設計\nROI高さ38 mm・奥行径15 mm','title')
add('全長104 mm / 外側20 mm角×左右各5個 / 100磁石 / 30角度\n'+datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))
add('終了理由: '+('反復上限到達（Iteration limit reached）' if term['reason']=='Iteration limit reached' else term['reason']))
add(f"主反復 {perf['major_iterations']}回。採用候補: {selected}")
add('独立検証を通過した最良可行候補です。大域最適性・厳密KKTは未認証です。'+('SLSQPの停止条件に達しました。' if term['optimizer_success'] else '最適化の収束成功とは扱いません。'))
rows=[['同一ROI38・p4で比較','初期','採用cold']]
for label,key,fmt in [('raw RMS [ppm]','total_RMS_ppm','.2f'),('傾斜除去RMS [ppm]','residual_RMS_ppm','.2f'),('平均 |B| [mT]','mean_mT','.6f'),('ROI 3D fit傾斜 [T/m]','gradient_norm_T_m','.6f'),('目的関数 J','J','.8g')]:rows.append([label,format(initial[key],fmt),format(final[key],fmt)])
table(rows,[72*mm,51*mm,51*mm])
add('初期角度は前回104 mm・ROI36 mmの独立検証済み候補106を30角度そのまま移植しました。前回の最適化は未収束です。今回は最適化履歴をリセットし、新ROIで初期と最終を評価しています。','small')
page('配置と計算条件')
image(O/'geometry_3d.png',125*mm)
table([['項目','設定'],['外側・内側','外側20×20×20 mmを左右各5個、間隙1 mm×4。内側90個、奥行19.6 mm×5片、間隙1.5 mm×4。ヨークと合わせ全長104 mm。'],['位置・角度','最下段5 mm角の20個を1 mm下降。3 mm角内側の+z2 mmを維持。内側27角度、外側は端ペア・隣接ペア・中央の3角度。左右鏡映・前後共有。'],['ROI','楕円体全径x15×y15×z3 mm、中心(0,0,38) mm。中央ヨーク上面がz=0。体積353.429 mm³。'],['ヨーク','中央厚12 mm・幅80 mm。外側磁石間の上側スリット幅1 mm、底側連続厚3 mm。'],['材料','N40: Br=1.279843943536132 T、μr=1.05。非線形鉄ma2015/vacuum_c1を暫定45鋼に使用。実測材料同定は未実施。'],['精度','p4、mesh scale1.3、外境界±480 mm。p5・±960 mm・ROI積分高密度化で独立確認。非線形残差1e-12、対称性ガード1e-12を維持。']],[31*mm,143*mm])
page('目的関数と物理制約')
add('J = Var(|B| - 3D一次fit) / mean(|B|)² + λ × ||g||² / (1 T/m)²')
add('λ = 4.562227340614752×10^-5 を固定。gは楕円体内の体積重み付き線形fit。1 T/mはsoft目標であり、超過を不適格にしません。')
table([['制約','設定','採用値'],['平均磁場','28 mT以上',f"{final['mean_mT']:.6f} mT"],['非接触最小間隙','0.5 mm以上',f"{final['minimum_gap_mm']:.9f} mm"],['ヨーク残厚','3 mm以上',f"{geom['minimum_remaining_thickness_mm']:.9f} mm"],['外角範囲','7〜26.74368395040301度','元範囲維持。最終角度は後掲。'],['反復上限','今回の初回計算として最大30主反復','収束・停滞・数値失敗なら先に停止。自動延長なし。']],[38*mm,64*mm,72*mm])
add(f"採用候補の制約余裕: 平均磁場 +{final['mean_mT']-28.:.6f} mT、非接触隙間 {final['minimum_gap_mm']-.5:+.9f} mm、ヨーク残厚 {geom['minimum_remaining_thickness_mm']-3.:+.9f} mm。これは数値モデル上の余裕で、加工公差を含みません。",'small')
if final['minimum_gap_mm']-.5<.01:
 add('最小間隙は制約下限の近傍です。寸法・角度・組立の製造公差に対する余裕は確保されておらず、製作時の0.5 mm間隙を保証する設計ではありません。','small')
image(O/'optimization_progress.png',110*mm)
add('磁石の初期配置は前回採用候補と同じです。ROIの高さと奥行径が変わるため、前回A100のRMSや全体時間との直接順位付け・純粋なGPU速度比は示しません。','small')
page('ROI磁場と傾斜除去残差')
image(O/'field_sections.png',110*mm);image(O/'residual_sections.png',110*mm)
add('初期・最終を同じ新ROIとp4で評価。各画像内は共通色スケールです。raw RMSには傾斜が含まれ、detrended RMSでは体積3D一次傾斜を除去します。','small')
page('全体磁場分布と磁束線')
image(O/'global_field_streamlines_v2.png',218*mm)
add('保存済み独立cold場の中央y=0断面。|B|は対数色表示、流線は実際の(Bx,Bz)から生成した断面投影です。流線密度は描画設定であり校正された磁束量ではありません。','small')
page('中心Z軸の磁場と局所勾配')
image(A/'center_axis_field_gradient.png',202*mm)
c=axis['datasets']['cold']['center']
add(f"x=y=0、z=38 mm: |B|={c['B_mT']:.6f} mT、d|B|/dz={c['direct_gradient_T_m']:.6f} T/m。")
add('軸の空気判定を実施し、直接微分と複数刻み差分、p4/p5を比較。局所微分はROI体積fit傾斜と異なります。近傍z2〜30 mmでは次数・要素への依存が大きく、ピーク位置と値は確定扱いしません。全成分Bx/By/BzもCSVに保存。','small')
page('独立検証と高速化経路')
quad=checks['checks']['p5']['ROI_quadrature_difference']
rows=[['検証','結果']]
for case in ['cold','p5','outer']:
 q=checks['checks'][case];rows.append([case,f"平均 {q['mean_mT']:.6f} mT / raw {q['total_RMS_ppm']:.2f} ppm / J {q['J']:.8g} / 残差 {q['nonlinear_residual']:.3e}"])
rows += [['初期cold照合',f"potential相対差 {accuracy['potential_relative_error']:.3e}、ROI成分最大差 {accuracy['ROI_component_max_error_T']:.3e} T"],['感度','CPU/GPU随伴一致、新ROI観測微分、混合方向Taylorを検証。上限外角は必要時のみ独立再メッシュ片側差分とh/h2一致を確認。'],['GPU実行',f"FP64高速化実行記録{runtime['completed_fast_execution_count']}件を確認。cuDSS、resident CSR、BDDC再利用。暗黙CPU fallbackを観測せず。"],['数値対称性',f"本番検査{guard['production_checks']}件、失敗{guard['production_failures']}件、最大相対差{guard['max_relative_asymmetry']:.3e}。基準1e-12維持。"],['ROI積分',f"平均磁場差{quad['mean_T']:.3e} T、傾斜除去分散の相対差{quad['residual_relative']:.3e}、3D傾斜差{quad['gradient_vector_T_m']:.3e} T/m"]]
rows.insert(5,['最終cold照合',f"potential相対差{final['potential_relative_error']:.3e}、ROI成分最大差{final['ROI_component_max_error_T']:.3e} T"])
table(rows,[33*mm,141*mm])
add(f"同一初期メッシュ・同じ精度の比較: 高速経路{accuracy['fast_solver_wall_s']:.2f}秒、stock組立経路{accuracy['stock_solver_wall_s']:.2f}秒、比{accuracy['stock_solver_wall_s']/accuracy['fast_solver_wall_s']:.2f}倍。両方とも線形求解はGPUであり、全CPU比較や最適化全体の高速化率ではありません。",'small')
fast_result=read(R/'initial_evaluation/results/field/result.json');stock_result=read(R/'results/initial_stock_cold/result.json')
add(f"このcold比較のNewton更新数は高速経路{fast_result['Newton_updates']}回、stock経路{stock_result['Newton_updates']}回です。丸め・反復経路の差を含む一回の実測であり、同じ行列を同じ回数処理した純粋なカーネル速度比ではありません。",'small')
add('今回H100固有の精度変更や独自カーネル変更は行わず、既存FP64経路を対象環境で再ビルド。ROI拡大に合わせ空気領域の分割箱と表示を更新しました。CPUにはメッシュ生成、非線形残差、BDDC構築・局所代数、形状感度などが残ります。','small')
page('実測時間')
image(O/'iteration_timing.png',115*mm)
boundary_s=perf['successful_worker_wall_time']['boundary_FD_field'].get('sum_s',0.)
add(f"上限角の独立再メッシュ差分に要した場求解の合計は{boundary_s/60:.2f}分、最適化本体の{100*boundary_s/timing['optimization_wall_s']:.1f}%です。必要な差分点や検証基準は減らしていません。",'small')
rows=[['項目','wall time']]
rows.append(['最適化本体',f"{timing['optimization_wall_s']/60:.2f} 分"])
steady=perf['steady_after_first']
if steady['count']:rows.append(['最初を除く記録済み反復間隔',f"中央値{steady['median_s']:.1f}秒、範囲{steady['minimum_s']:.1f}〜{steady['maximum_s']:.1f}秒"])
stage_labels={'initial':'初期場','accuracy':'初期独立照合','sensitivity':'初期感度検証','independent_validation_and_ROI_plots':'最終独立検証・ROI図','Deer_full_recovery':'Deerへ回収・全ファイル照合','remote_recovery_packaging':'回収データの梱包'}
for q in timing['stages']:
 if q['stage'] in ['initial','accuracy','sensitivity','independent_validation_and_ROI_plots','Deer_full_recovery','remote_recovery_packaging']:rows.append([stage_labels[q['stage']],f"{q['wall_s']/60:.2f} 分"])
rows.append(['ローカル成果物の自動処理',f"{sum(q['wall_s'] for q in timing['stages'] if q['stage'].startswith('local_'))/60:.2f} 分"])
rows.append(['ログインから集計時点 '+timing['asof_utc'][11:16]+' UTC',f"{timing['overall_wall_s_from_login']/60:.2f} 分（承認待ち・回収・成果物生成を含む）"])
table(rows,[92*mm,82*mm])
add(f"GPU使用メモリの10秒間隔標本最大: {perf['sampled_GPU_max_MiB']} MiB。GPU使用率標本最大: {perf['sampled_GPU_max_utilization_percent']}%。連続的なピーク測定ではありません。")
usage=perf['sampled_GPU_utilization']
if usage['count']:add(f"使用率の標本平均{usage['mean_percent']:.1f}%、中央値{usage['median_percent']:.1f}%（{usage['count']}標本）。CPU処理やメッシュ生成を含む最適化中の標本統計で、カーネル占有率や正確なGPU稼働時間ではありません。",'small')
add(f"場ワーカー{perf['actual_field_launches']}回、勾配ワーカー{perf['actual_gradient_worker_launches']}回、うち境界差分用場{perf['boundary_FD_field_launches']}回。主反復と線探索・追加感度評価を区別しています。",'small')
page('スリットと最下段配置の確認')
image(O/'yoke_connection_detail.png',137*mm)
image(O/'lower_row_detail.png',83*mm)
add(f"閉じた単一ヨーク、左右・前後鏡映、磁石との干渉なし、接触面、スリット内空気、底部連続を確認。最小内側磁石-ヨーク距離{geom['minimum_inner_yoke_distance_mm']:.6f} mm。工具径、鋭角、組立公差など加工性は未認証。",'small')
page('最終角度と再現資料')
with (O/'angles.csv').open(encoding='utf8') as f:angles=list(csv.DictReader(f))
table([['変数','初期 [deg]','最終 [deg]']]+[[r['variable'],f"{float(r['initial_deg']):.6f}",f"{float(r['final_deg']):.6f}"] for r in angles],[74*mm,50*mm,50*mm])
page('保存・再現・残る制約')
add('全体磁場図の作成で、旧ROI高さ36 mmの確認式が残っていたため一度停止しました。38 mm・15×15×3 mmへ確認式を修正し、保存場から再描画しました。場・角度・数値結果は変更していません。再試行の時間も記録しています。','small')
add('性能調査では、境界角の感度処理後にキャッシュキーが上書きされる軽微な不具合を確認しました。保存済みの感度が再利用されるため、場・随伴の重複求解は発生していません。修正案は合成回帰テスト済みですが、本計算には未適用です。重い追加求解の削減効果はありません。詳細はreproduction/performance_review/を参照してください。','small')
add('Run: '+N,'small')
add('コード、材料、設定、初期角度、ソースハッシュ、ログ、反復CSV、独立検証、メッシュとポテンシャルをDeerへ回収。回収マニフェストとSHA256を照合し、サーバー側原本は削除していません。')
add('config/experiment.json と geometry_template.json が実行条件、source/initial_ROI36_phase2_verified_candidate106.json が初期角度の根拠です。code/以下とlinux_python.sh、reproduction/remote_driver_source/が実行ソースです。再実行ではtools/manage.pyで別runを作成し、対象環境でネイティブ拡張を再ビルドしてください。','small')
add('図の元データ: output/metrics.csv、angles.csv、initial_final_comparison.csv、各slice NPZ、中心軸CSV。中心軸の定義・直接微分・次数差はaxis_evaluation.jsonとmethod_and_source.jsonに記録しています。','small')
add('残る制約: 最適性・加工性は未認証。磁性材料は暫定モデル。ROI外近傍のピーク精度は独立に保証していません。数値失敗の候補は採用せず、失敗・停止理由をログと結果に保持します。サーバーの停止・削除は今回行っていません。')
def footer(c,doc):
 c.setFont('Yu',8);c.setFillColor(colors.HexColor('#527080'));c.drawString(18*mm,12*mm,'NGSolve | H100 | depth104 / ROI38 15x15x3');c.drawRightString(192*mm,12*mm,str(doc.page))
out=O/'pdf';out.mkdir(exist_ok=True)
target=out/'H100_ROI38_magnet_optimization_report.pdf'
doc=SimpleDocTemplate(str(target),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=17*mm,bottomMargin=19*mm,title='H100 ROI38 magnet design',author='NGSolve design study')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(json.dumps(dict(pdf=str(target),bytes=target.stat().st_size)))
