from pathlib import Path
import json
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
R=Path(__file__).resolve().parent;F=R/'final_inner32_z50_leftinit'
def load(p):return json.loads(p.read_text(encoding='utf8'))
s=load(F/'FINAL_SUMMARY.json');c=load(F/'INITIALIZATION_COMPARISON.json');b=load(F/'results/validation_base.json');o=load(F/'results/optimizer_result.json');gd=load(F/'results/gradient_validation.json')
pdfmetrics.registerFont(TTFont('Meiryo','C:/Windows/Fonts/meiryo.ttc',subfontIndex=0))
body=ParagraphStyle('body',fontName='Meiryo',fontSize=9,leading=14,wordWrap='CJK',spaceAfter=7,textColor=colors.HexColor('#263645'))
title=ParagraphStyle('title',parent=body,fontSize=17,leading=24,spaceAfter=10)
head=ParagraphStyle('head',parent=body,fontSize=12,leading=17,spaceAfter=7,textColor=colors.HexColor('#087f8c'))
small=ParagraphStyle('small',parent=body,fontSize=7.5,leading=11)
story=[]
def p(t,style=body):story.append(Paragraph(t,style))
def table(rows,widths):
 t=Table([[Paragraph(str(x),small) for x in row] for row in rows],colWidths=widths,repeatRows=1)
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8f1f4')),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#bdcbd2')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]));story.extend([t,Spacer(1,7)])
def fig(n,w,h):story.extend([Image(str(F/'plots'/n),width=w,height=h),Spacer(1,6)])
def footer(can,doc):can.setFont('Meiryo',7);can.drawString(43,22,'A80 / inner32 / outer10 / ROI50 / lambda0.1 / right vs left initial');can.drawRightString(A4[0]-43,22,str(doc.page))
metric=[('重み付きRMS ppm','weighted_RMS_ppm',1),('残差RMS ppm','residual_RMS_ppm',1),('一次傾斜RMS ppm','slope_RMS_ppm',1),('全CV ppm','RMS_ppm',1),('平均 |B| mT','mean_B_T',1000),('中心 |B| mT','center_Bmag_T',1000),('gx T/m','gx_T_per_m',1),('gz T/m','gz_T_per_m',1)]
def fmt(k,v,m):return format(v*m,'.6e' if k.endswith('T_per_m') else ',.6f')
raw=c['stages']['raw_best_before_restoration'];fin=c['stages']['adopted_final'];d=fin['design'];f=fin['field']
p('初期磁化反転による解の比較',title)
p('32内側磁石：右向き初期値と左向き初期値',head)
p(f"左初期値からの最終重み付きRMSは {fin['left']['weighted_RMS_ppm']:,.3f} ppm、右初期値は {fin['right']['weighted_RMS_ppm']:,.3f} ppmでした。補正前の磁化成分最大差は {raw['design']['max_component_difference']:.6f}、補正後は {d['max_component_difference']:.6f}（基準磁化に対する倍率）です。")
p('同じ実用停止条件では、同じ設計・同等の磁場に到達しませんでした。左の目的値は右より劣ります。ただし厳密収束は未達で、異なる局所最適解の存在を証明した結果ではありません。' if not d['same_to_component_tolerance_1e8'] else '磁化成分は1e-8以内で一致しました。磁場の一致は独立に以下で比較します。')
table([['指標','右初期・補正前','左初期・補正前','右初期・最終','左初期・最終']]+[[n,fmt(k,raw['right'][k],m),fmt(k,raw['left'][k],m),fmt(k,fin['right'][k],m),fmt(k,fin['left'][k],m)] for n,k,m in metric],[105,101,101,101,101])
p('変更点と同一条件',head)
p('変更したのは全32個の内側磁石の初期磁化のみです。実際の物理ベクトルを右+x・強度1から左−x・強度1へ反転しました。角度は+x=0°、+z方向へ正、左は180°です。左右対称対はMxが同じ・Mzが反転するため、全磁石を左向きにできます。外側主磁石の方向100°/260°は変更していません。',small)
p('元ID31/32および35–42を除く32個・16対、主磁石10°・元の支点、材料、形状、強度0–3を固定。ROIはヨークz=0から50 mm、全幅10×全厚2 mmの楕円です。形状・材料・ROI積分および基準/細分/境界拡大のメッシュSHAを両ケースで照合しました。',small)
p('b=|B|を面積重み付きで bfit=平均+gx·x+gz·(z−50 mm) に最小二乗近似。r=b−bfit、s=bfit−平均として J=(〈r²〉+0.1〈s²〉)/〈b〉² を最小化します。重み付きRMS=√J×10⁶、全CV=√(〈r²〉+〈s²〉)/〈b〉×10⁶。平均は実際の〈|B|〉で、ケース固有の制約 g=平均/0.040−1≥0 を維持しています。',small)
p(f"左初期値の平均は{c['initial']['left']['mean_B_T']*1000:.6f} mT、重み付きRMSは{c['initial']['left']['weighted_RMS_ppm']:.3f} ppm。初期値は実行可能で、右初期値や既存最適解への置換・初期実行可能性回復は不要でした。",small)
story.append(PageBreak());p('独立検証と停止条件',title)
rows=[['ケース','検証','平均mT','重み付きppm','残差ppm','全CVppm']]
for side,root in [('右',F/'reference/right_start'),('左',F)]:
 for name in ['base','refined','expanded']:
  x=load(root/'results'/f'validation_{name}.json');rows.append([side,name,f"{x['mean_B_T']*1000:.6f}",f"{x['weighted_RMS_ppm']:.3f}",f"{x['residual_RMS_ppm']:.3f}",f"{x['RMS_ppm']:.3f}"])
table(rows,[40,68,101,100,100,100])
p('基準cold・細分・外境界拡大を各8スレッドで3並列実行しました。同じ候補を評価し、各メッシュで再最適化はしていません。全て平均40 mT以上、強度範囲、FEM残差を検証しました。',small)
for side in ['right','left']:
 r=c['restoration'][side];label='右' if side=='right' else '左'
 if r:p(f"{label}初期ケース：補正前の境界拡大平均は{r['original_expanded_mean_T']*1000:.6f} mT。強度を保ち最大{r['max_angle_change_degrees']:.6f}°の一度の角度補正で余裕を確保し、全3条件を再検証。物理下限40 mTは変更していません。",small)
 else:p(f'{label}初期ケース：最終実行可能性の追加補正は不要でした。',small)
p(f"左は{o['callback_iterations']}反復・{o['objective_evaluations']}評価、停止理由 {o['stop_reason']}。右は{c['termination']['right']['callback_iterations']}反復。双方とも同じ実用的停滞基準（24反復以降、12反復内の最良実行可能Jの改善0.1%未満かつ実行可能点8個以上）を使用しました。",small)
p(f"左の平均制約は非活性です。この場合の乗数を0とするactive-set診断の停留指標は{b['strict_active_set_KKT']['projected_Lagrangian_gradient_inf']:.3e}、相補性は0。厳密目標1e-6に達しておらず、以下の全候補NNLS指標とは区別します。",small)
p(f"左の厳密KKT合格は{o['solver_success']}。最終ラグランジュ勾配指標{b['constrained_KKT']['projected_Lagrangian_gradient_inf']:.3e}、相補性{b['constrained_KKT']['complementarity_abs']:.3e}です。実用的停止を厳密KKT合格と解釈せず、2初期値から大域最適を主張しません。",small)
p(f"目的と平均制約の方向微分検証の最大相対誤差は{max(x['objective_relative_error'] for x in gd['checks']):.3e}、{max(x['mean_relative_error'] for x in gd['checks']):.3e}。同じ基準メッシュでcold/warm差は重み付き{s['checks']['cold_warm_weighted_ppm']:.3e} ppm、平均{s['checks']['cold_warm_mean_mT']:.3e} mTでした。",small)
p(f"目的の数値スケールは各初期値Jで正規化する同じ規則です。実際のスケール：右{load(F/'reference/right_start/results/optimizer_result.json')['actual_objective_scale']:.6e}、左{o['actual_objective_scale']:.6e}。実用停止はJの相対改善で判断します。",small)
p('FEM目標2e-14を維持。既存の丸め限界ゲートは残差5e-14以下に加えて残差停滞、Newton修正、ROI磁場・目的の安定を全て満たす場合だけ受理し、元目標未達を明記します。個別結果はstate_solveに保存しています。',small)
t=c['last_completed_callbacks'];p(f"最終callbackと最良実行可能候補の磁化成分差：右{t['right_terminal_minus_best_max_component']:.3e}、左{t['left_terminal_minus_best_max_component']:.3e}。補正前の磁場比較は最良実行可能候補のcold解です。callback末端が異なる場合の磁場は推測せず、設計差のみ別CSVへ保存しています。",small)
p(f"最終左の強度は{min(b['pair_strengths']):.6f}–{max(b['pair_strengths']):.6f}、上限近傍は{fin['left']['strength_pairs_at_upper_1e6']}/16対。右は{fin['right']['strength_pairs_at_upper_1e6']}/16対。平均余裕は右{fin['right']['mean_margin_mT']:.6f}、左{fin['left']['mean_margin_mT']:.6f} mTです。",small)
story.append(PageBreak());p('磁場・磁化の差と数値不確かさ',title)
table([['比較（左−右）','補正前','最終']]+[[name,f"{raw[block][key]:.6g}",f"{fin[block][key]:.6g}"] for name,block,key in [('磁化成分最大差','design','max_component_difference'),('強度最大差','design','max_strength_difference'),('角度最大差 °','design','max_meaningful_angle_difference_deg'),('磁場ベクトルRMS差 µT','field','vector_difference_RMS_uT'),('磁場ベクトル最大差 µT','field','vector_difference_max_uT'),('|B| RMS差 µT','field','magnitude_difference_RMS_uT'),('|B| 最大差 µT','field','magnitude_difference_max_uT'),('方向RMS差 °','field','orientation_difference_RMS_deg'),('平均正規化 |B| RMS差 ppm','field','normalized_magnitude_difference_RMS_ppm')]],[255,127,127])
p(f"最終磁場ベクトルRMS差は{f['vector_difference_RMS_uT']/1000:.6f} mTで、観測した基準対細分・境界拡大の最大RMS差{c['observed_uncertainty_max_vector_RMS_uT']:.3f} µTの約{f['vector_difference_RMS_uT']/c['observed_uncertainty_max_vector_RMS_uT']:.1f}倍です。差は今回確認した離散化・境界差より明らかに大きい一方、この有限比較は厳密誤差上界ではありません。",small)
p('磁場差は同一401×161表示格子の楕円内点のRMSです。目的値に使う100×400の面積Gauss積分とは区別します。角度差は2π周期を除き、強度≤1e-6の対は方向比較から除外します。CSVでは各対の元磁石IDとCartesian成分を保存しました。',small)
table([['基準解との差','磁場RMS µT','|B| RMS µT','重み付き差ppm']]+[[side+' '+case,f"{v['field']['vector_difference_RMS_uT']:.5f}",f"{v['field']['magnitude_difference_RMS_uT']:.5f}",f"{v['weighted_RMS_difference_ppm']:.5f}"] for side in ['right','left'] for case,v in c['cross_mesh_uncertainty'][side].items()],[188,107,107,107])
p(f"採用解の中心方向は右{fin['right']['center_angle_deg']:.6f}°、左{fin['left']['center_angle_deg']:.6f}°。全域の反転一致を調べるB左+B右のRMSは{f['global_reversal_vector_sum_RMS_uT']:.3f} µTです。単に|B|が近いだけで同じ磁場方向とは判断しません。",small)
p('左のゼロ強度は3対（元ID15/16、21/22、27/28）です。これらは方向不定として角度比較から除外し、図でも矢印を描きません。磁石領域と比透磁率1.05は残り、物理的に除去した空気領域とは異なります。',small)
p(f"鋼の標本点の{100*b['steel']['fraction_samples_above_table_endpoint']:.3f}%がB-H表端1.91 Tを超えます（右初期値は{100*c['stages']['adopted_final']['right']['steel_above_table_sample_fraction']:.3f}%、面積比ではありません）。左は外挿依存が大きい結果です。既存vacuum_c1外挿は変更していません。2Dの局所探索結果であり、3D性能、強度倍率0–3の実現性、大域最適性を保証しません。EC2はユーザー指定により稼働を維持します。",small)
story.append(PageBreak());p('比較図と保存物',title);fig('initialization_comparison.png',509,338);fig('configuration.png',509,231)
p('履歴は補正前、ROI差と磁石図は最終採用解です。再現コード・初期32ベクトルCSV・全履歴・補正前後候補・3独立検証・比較JSON/CSVを保存しています。時間計測や追加ベンチマークは実施せず、通常の求解ログのみ残しました。',small)
out=F/'report_initialization_comparison_ja.pdf';SimpleDocTemplate(str(out),pagesize=A4,leftMargin=43,rightMargin=43,topMargin=37,bottomMargin=38,title='ROI50 初期磁化反転の比較',author='Codex').build(story,onFirstPage=footer,onLaterPages=footer);print(out)
