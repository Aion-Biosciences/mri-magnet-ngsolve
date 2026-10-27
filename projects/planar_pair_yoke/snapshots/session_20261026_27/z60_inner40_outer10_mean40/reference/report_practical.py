from pathlib import Path
import json
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
R=Path(__file__).resolve().parent;F=R/'final_inner40_outer10_z60_mean40'
def load(p):return json.loads(p.read_text(encoding='utf8'))
s=load(F/'FINAL_SUMMARY.json');b=load(F/'results/validation_base.json');i=load(F/'results/initial_metrics.json');o=load(F/'results/optimizer_result.json');profile=load(F/'results/timing_profile.json')
pdfmetrics.registerFont(TTFont('Meiryo','C:/Windows/Fonts/meiryo.ttc',subfontIndex=0))
body=ParagraphStyle('body',fontName='Meiryo',fontSize=9,leading=14,wordWrap='CJK',spaceAfter=7,textColor=colors.HexColor('#263645'))
title=ParagraphStyle('title',parent=body,fontSize=18,leading=26,spaceAfter=12,textColor=colors.HexColor('#123e50'))
head=ParagraphStyle('head',parent=body,fontSize=12,leading=17,spaceBefore=8,spaceAfter=7,textColor=colors.HexColor('#087f8c'))
small=ParagraphStyle('small',parent=body,fontSize=8,leading=12);story=[]
def p(t,style=body):story.append(Paragraph(t,style))
def table(rows,widths):
 t=Table([[Paragraph(str(x),small) for x in row] for row in rows],colWidths=widths);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8f1f4')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#becbd2')),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]));story.extend([t,Spacer(1,8)])
def fig(n,w,h):story.extend([Image(str(F/'plots'/n),width=w,height=h),Spacer(1,6)])
def footer(c,d):c.setFont('Meiryo',8);c.drawString(42,24,'A80 / inner40 / outer10 / ROI z60 / mean >= 40 mT / 2026-10-26 UTC');c.drawRightString(A4[0]-42,24,str(d.page))
p('平均40 mT以上の制約付き最適化',title)
p('内側40磁石・外側主磁石10°・ROI中心 z60 mm',head)
p(f"最終検証値：CV {s['CV_ppm']:,.6f} ppm、平均 {s['mean_mT']:.6f} mT、中心 {s['center_mT']:.6f} mT。ユーザー指定の実用収束として最適化を終了し、独立検証に基づく小さな実行可能性補正を加えました。元の厳密KKT条件の達成は主張しません。")
table([['指標','全右向き・強度1の初期値','最終 基準cold'],['面積重み付きCV (ppm)',f"{i['RMS_ppm']:,.6f}",f"{s['CV_ppm']:,.6f}"],['平均 |B| (mT)',f"{i['mean_B_T']*1000:.6f}",f"{s['mean_mT']:.6f}"],['中心 |B| (mT)',f"{i['center_Bmag_T']*1000:.6f}",f"{s['center_mT']:.6f}"],['標本p-p / 平均 (ppm)','保存配列参照',f"{s['p2p_mean_ppm']:,.2f}"]],[180,165,165])
p(f"CVは初期値から{s['CV_reduction_percent']:.2f}%低下しました。目的は|B|の相対分散（CV²）、面積重み付き平均|B| ≥ 0.040 Tはケース固有の厳密不等式です。ペナルティへの置換、線形トレンド除去、点勾配制約は行っていません。")
p('形状・初期条件',head)
p('外側主磁石2個（20×20 mm）は元の支点（±40,0）mm固定で外向き10°。支持三角くさびは元の構成規則で更新し、独立なヨーク寸法は維持しました。最小間隙の元ID31/32（中心±20.833333,16.5 mm）の1対を除去し、その領域を空気にしました。最小間隙は0.002993→0.784410 mmです。')
p('残る40磁石は20対、角度20＋強度20の40変数。全40個が物理的に右（+x、角度0°）・強度1を初期値とし、強度0～3で最適化しました。主磁石の本体角は左+10°／右−10°、磁化方向は左100°／右260°です。ROIは中央ヨーク上面z=0から60 mm、全幅10×全厚2 mmの固定楕円です。')
p('旧・平均磁場制約なしの低磁場計算はユーザー指示で中止し、別フォルダに保存済みです。その解を今回の初期値に使用していません。過去の42磁石・15°の結果とは磁石数、初期条件、平均磁場制約が異なるため、差を角度変更だけの効果とは解釈できません。',small)
story.append(PageBreak())
p('独立検証と40 mT制約の復元',title)
p(f"最適化は11:03:54 UTC、{o['callback_iterations']}反復・{o['objective_evaluations']}評価、{o['elapsed_optimizer_s']:.2f}秒でユーザー停止。停止時の最良実行可能解はCV 6485.579207 ppm、平均40.002940 mTでした。独立cold一致はCV差{s['checks']['cold_warm_CV_difference_ppm']:.2e} ppmです。")
p('最初の外境界拡大検証では平均39.931436 mTとなり、要求40 mTを下回りました。そこで既存の平均磁場感度を使い、角度だけの最小ノルム線形補正を1回実施しました。最大角度変化0.201901°、強度は不変です。基準上の予測目標40.100 mTは検証差への余裕として記録し、物理的な要求下限40 mTは変更していません。最適化の再開はありません。')
table([['独立cold検証','DOF','CV (ppm)','平均 (mT)','40 mT余裕 (mT)']]+[[{'base':'基準','refined':'細分メッシュ','expanded':'外境界拡大'}[v['case']],f"{v['ndof']:,}",f"{v['CV_ppm']:.6f}",f"{v['mean_mT']:.6f}",f"{v['mean_mT']-40:.6f}"] for v in s['validations']],[100,90,110,105,105])
p('同じ補正後パラメータをゼロ初期場から3条件で独立評価し、全て平均40 mT以上・強度上限以内を確認しました。細分と外境界拡大は再最適化ではありません。外境界依存は残り、無限領域極限や3Dでの制約保証ではありません。',small)
k=s['KKT'];ko=s['original_optimizer_KKT']
p(f"厳密収束の留保：停止時の非負乗数推定による射影Lagrangian勾配∞ノルムは{ko['projected_Lagrangian_gradient_inf']:.3e}、補完性{ko['complementarity_abs']:.3e}。補正後は{k['projected_Lagrangian_gradient_inf']:.3e}／{k['complementarity_abs']:.3e}です。元の勾配目標1e-6未達を明記します。目的倍率{o['actual_objective_scale']:.6f}、g=平均[T]/0.040−1≥0、L=f_scaled−λg、λ≥0。推定乗数と実際の補完性を分けて記録しました。",small)
p('FEM精度と感度検証',head)
p('元の非線形残差目標2e-14を維持。丸め誤差停滞時だけ、残差5e-14以下、Newton相対修正≤1e-12、ROI相対場変化≤5e-12、CV変化≤1e-5 ppm、目的相対変化≤5e-11、停滞・再計算安定性を全て要求する明示的フォールバックを使用します。元目標未達を合格と偽りません。最終3検証は全て元の2e-14を達成しました。',small)
p('初期状態の方向中心差分（h=0.001／0.0005）で、目的勾配の最大相対差1.81e-7、平均磁場の制約勾配2.74e-8。40本の同一接線感度から両勾配を計算しました。丸め誤差判定には9項目の回帰確認を保存しています。',small)
fig('optimization_history.png',380,275)
story.append(PageBreak())
p('磁化配置・場の分布・再現性',title)
fig('final_configuration.png',509,242)
fig('ROI_ppm_initial_final.png',509,195)
p('IDは除去前の元番号。ROIの色は中心場で規格化し、初期／最終で別の色範囲です。目的CVは面積平均で規格化しています。磁化角・強度・Br・中心座標CSV、場のNPZ、履歴・コード・メッシュ・解を保存しました。',small)
p(f"モデルの留保：2D無限奥行きであり3D性能や大域最適性は主張しません。強度0～3は仮想的な残留磁化倍率で、実磁石の製造可能性を保証しません。既存B-H則とvacuum_c1外挿を維持し、鋼標本の{100*b['steel']['fraction_samples_above_table_endpoint']:.2f}%が表終端1.91 Tを超えています（標本比であり面積比ではありません）。",small)
story.append(PageBreak())
p('並列実行・計算時間・保存',title)
fig('validation_concurrency.png',509,170)
c=s['independent_validation_concurrency']
p(f"補正後の独立検証を3プロセス×8スレッド、BLAS各1、別CPU・別出力で並列実行しました。実経過{c['actual_elapsed_seconds']:.2f}秒、各ピークRSS合計の上限{c['sum_peak_RSS_GiB']:.2f} GiB。直列再測定はしていないため、その和から速度倍率を主張しません。")
table([['最適化評価の実測内訳','合計秒'],['非線形求解',f"{profile['nonlinear_s']:.3f}"],['感度全体',f"{profile['sensitivity_s']:.3f}"],['感度内：右辺組立',f"{profile['RHS_assembly_s']:.3f}"],['感度内：Jacobian組立',f"{profile['Jacobian_assembly_s']:.3f}"],['感度内：因子分解',f"{profile['factorization_s']:.3f}"],['感度内：40右辺求解＋ROI',f"{profile['tangent_solve_and_ROI_s']:.3f}"]],[360,150])
p('感度計算では同じ非線形状態の接線行列を1回因子分解して40右辺へ再利用します。異なる非線形状態へ無条件で行列を使い回していません。以降の限定速度調査は別記録で行い、今回の最適化履歴と混在させません。',small)
p('EC2 m5.24xlarge：96 vCPU＝48物理コア×SMT2、2 NUMA、RAM373.7 GiB。Python3.11.17／NGSolve6.2.2608／NumPy2.4.6／SciPy1.17.1。OS・glibc・インフラ・認証構成は不変、全一時領域は/mnt/ngsolveです。',small)
p('原本と旧結果を保存し、今回の数値結果はDeerに戻して全ファイルのSHA256を照合しました。FINAL_SUMMARY.json、README_REPRODUCE.txt、FEASIBILITY_RESTORATION.jsonを参照してください。selected_candidate.jsonは補正後、optimizer_result.jsonはユーザー停止時の未補正結果を保持します。最終報告書と速度調査もEBSへ戻し、全照合後に親タスクが停止を調整します。',small)
out=F/'report_inner40_outer10_z60_mean40_ja.pdf'
SimpleDocTemplate(str(out),pagesize=A4,rightMargin=42,leftMargin=42,topMargin=36,bottomMargin=42,title='A80 内側40磁石・外側10度・ROI z60・平均40mT以上',author='Codex').build(story,onFirstPage=footer,onLaterPages=footer)
print(out)
