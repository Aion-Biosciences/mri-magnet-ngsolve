from pathlib import Path
import json
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
F=Path(__file__).resolve().parents[1];s=json.loads((F/'FINAL_SUMMARY.json').read_text());b=json.loads((F/'results/validation_base.json').read_text())
pdfmetrics.registerFont(TTFont('HeiseiKakuGo-W5','C:/Windows/Fonts/meiryo.ttc',subfontIndex=0))
body=ParagraphStyle('body',fontName='HeiseiKakuGo-W5',fontSize=9,leading=15,wordWrap='CJK',spaceAfter=8,textColor=colors.HexColor('#263645'))
title=ParagraphStyle('title',parent=body,fontSize=20,leading=27,spaceAfter=14,textColor=colors.HexColor('#123e50'))
head=ParagraphStyle('head',parent=body,fontSize=13,leading=20,spaceBefore=10,spaceAfter=8,textColor=colors.HexColor('#087f8c'))
small=ParagraphStyle('small',parent=body,fontSize=8,leading=12)
story=[]
def p(t,style=body):story.append(Paragraph(t,style))
def table(rows,widths):
 rows=[[Paragraph(str(x),small) for x in r] for r in rows]
 t=Table(rows,colWidths=widths,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8f1f4')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#becbd2')),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]));story.append(t);story.append(Spacer(1,8))
def fig(name,width,height):story.append(Image(str(F/'plots'/name),width=width,height=height));story.append(Spacer(1,6))
def footer(c,d):
 c.setFont('HeiseiKakuGo-W5',8);c.setFillColor(colors.HexColor('#647481'));c.drawString(42,24,'A80 / 2D fixed ROI z44 / EC2 verification / 2026-10-26 UTC');c.drawRightString(A4[0]-42,24,str(d.page))
p('固定 ROI 均一度最適化\nEC2 継続・独立検証',title)
p('2026年10月26日 | 42内側磁石・21対称ペア | NGSolve 6.2.2608',small)
p('局所収束を確認。CV 38,808.436460 ppm、平均磁場51.849956 mT。EC2で追加6反復・7評価を約89.65秒で完了し、投影勾配による停止条件を満たしました。時間上限による打ち切りではありません。',head)
table([['指標','初期状態','最終 cold 再計算'],['面積重み付き CV (ppm)','56,284.347517','38,808.436460'],['ROI 平均 |B| (mT)','97.186058','51.849956'],['ROI 中心 |B| (mT)','96.328183','50.793517'],['サンプル p-p / 平均 (ppm)','221,914.28','163,444.91']], [195,157,157])
p('初期状態に対してCVは31.05%低下、平均磁場は46.65%低下しました。平均磁場の下限を設けない今回の目的関数による結果です。ROI はヨーク上面 z=0 から44mm、全幅10mm×全厚2mmの固定楕円。|B| の面積平均で正規化した分散を最小化し、線形トレンドは除去していません。')
p('最適性と独立検証',head)
p('独立 cold 計算のスケール済み投影勾配は4.4044e-7（目標1e-6）。cold/warm CV差は7.3e-12 ppm。全21強度は上限3、制約の丸め誤差は1.8e-15以内（許容1e-12）。計37反復・40評価。これは固定離散モデルの局所収束であり、大域最適性の証明ではありません。')
table([['独立検証','DOF','CV (ppm)','平均 (mT)','非線形残差']]+[[{'base':'基準 cold','refined':'細分化','expanded':'外境界拡大'}[v['case']],f"{v['ndof']:,}",f"{v['CV_ppm']:.6f}",f"{v['mean_mT']:.6f}",f"{v['nonlinear_relative_residual']:.3e}"] for v in s['validations']],[95,85,112,107,110])
p('細分化のCV差 -0.117561 ppm、外境界半幅960→1920mmの差 -14.974494 ppm。外境界拡大時の平均磁場差は+0.03162%。ROI積分40,000→160,000点の基準CV差は-0.001412 ppmでした。細分化・外境界ケースは同一最終パラメータの評価であり、各モデルでの再最適化はしていません。',small)
story.append(PageBreak())
p('磁石配置と ROI 分布',title)
fig('final_configuration.png',509,242)
p('主磁石2個の形状・磁化と鋼ヨーク／くさびを固定。内側42個は左右21対の角度と強度だけを変更しました。全ての強度が上限3に達しています。図中の強度は既存モデルの仮想磁化倍率であり、市販N40磁石の製造可能な等級を表すものではありません。',small)
fig('ROI_ppm_initial_final.png',509,195)
p('分布図の色は中心値で正規化し、初期・最終で別スケールです。最適化指標CVは面積平均で正規化しています。形状・素材・ROIを変えた改善ではありません。元データは NPZ、磁石ごとの角度・強度・位置は final_magnets.csv、固定主磁石は fixed_main_magnets.csv に保存しました。',small)
p('材料・モデル上の留保',head)
p('2D無限奥行きモデルの結果です。鋼の既存B-H則（ma2015、表上限1.91T、vacuum_c1外挿）を変更していません。基準メッシュの鋼内サンプルの29.88%が表上限を超え、サンプル最大は2.676Tでした。この割合は面積比ではなく、角部最大もメッシュ依存です。実機材質・有限奥行き・製造可能な磁石強度での確認は別途必要です。')
story.append(PageBreak())
p('実測速度と保存記録',title)
fig('performance_and_concurrency.png',509,178)
table([['NGSolve threads','同一 warm 状態＋42感度 (s)','1 thread比','外部全体 (s)']]+[[str(v['threads']),f"{v['setup_forward_gradient_s']:.3f}",f"{v['speedup_vs_T1']:.3f}x",f"{v['external_s']:.3f}"] for v in s['benchmarks']],[95,190,90,134])
p('8スレッドで3.65倍。メッシュ生成を含まず、収束済み同一warm状態のセットアップ・順解析・42接線右辺を比較しました。各設定1回の測定で、実最適化全体やcold評価の倍率ではありません。勾配は一貫したJacobianを1回分解して42接線右辺を解く方式です。BLAS/OpenMP各1に制限し、全42勾配と数値一致を確認しました。')
p('独立検証は別ディレクトリで3プロセス×8スレッドを並行実行し、実経過111.82秒。各全体時間は基準80.59秒・細分化110.81秒・外境界94.71秒、各ピークRSS合計の上界6.39GiB。単独計測した逐次比較ではないため、時間合計286.11秒との比を実測高速化率とは扱いません。')
p('環境と再現性',head)
p('既存 m5.24xlarge / Xeon 8259CL、96 vCPU=48物理コア・SMT2、RAM 373.7GiB、2 NUMA。Python3.11.17 / NGSolve6.2.2608 / NumPy2.4.6 / SciPy1.17.1 / OpenBLAS0.3.34。Amazon Linux2とglibc2.26を維持し、既存隔離環境を再利用しました。原本ZIPは不変、作業用mesh.volのCRLF→LFだけを正規化。材料・数値条件は同一です。')
p('実行ログ、チェックポイント、最終解、全コード・設定、NPZ、CSV、SHA256記録をEBSとDeerに保存。詳細は FINAL_SUMMARY.json、results/timing_phases.json、README_REPRODUCE.txt を参照してください。旧ローカル履歴には制約違反試行も含まれるため、最終採用解と区別しています。',small)
p('EC2対象: [EC2_INSTANCE_REDACTED] / ap-northeast-1。計算完了後の停止は親タスクが調整します。本報告作成時点で停止操作は行っていません。',small)
out=F/'report_2d_z44_ec2_final_ja.pdf'
SimpleDocTemplate(str(out),pagesize=A4,rightMargin=42,leftMargin=42,topMargin=36,bottomMargin=42,title='A80 2D z44 EC2 最適化・独立検証',author='Codex').build(story,onFirstPage=footer,onLaterPages=footer)
print(out)
