from pathlib import Path
import json
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
R=Path(__file__).resolve().parent;F=R/'final_inner32_z50'
def load(p):return json.loads(p.read_text(encoding='utf8'))
s=load(F/'FINAL_SUMMARY.json');i=s['initial'];b=load(F/'results/validation_base.json');o=load(F/'results/optimizer_result.json');gd=load(F/'results/gradient_validation.json');comparison=load(F/'comparison_z60_z50.json')
pdfmetrics.registerFont(TTFont('Meiryo','C:/Windows/Fonts/meiryo.ttc',subfontIndex=0))
body=ParagraphStyle('body',fontName='Meiryo',fontSize=9,leading=14,wordWrap='CJK',spaceAfter=7,textColor=colors.HexColor('#263645'))
title=ParagraphStyle('title',parent=body,fontSize=18,leading=25,spaceAfter=10)
head=ParagraphStyle('head',parent=body,fontSize=12,leading=17,spaceAfter=7,textColor=colors.HexColor('#087f8c'))
small=ParagraphStyle('small',parent=body,fontSize=7.5,leading=11)
story=[]
def p(t,style=body):story.append(Paragraph(t,style))
def table(rows,widths):
 t=Table([[Paragraph(str(x),small) for x in row] for row in rows],colWidths=widths,repeatRows=1)
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8f1f4')),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#bdcbd2')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]));story.extend([t,Spacer(1,7)])
def fig(n,w,h):story.extend([Image(str(F/'plots'/n),width=w,height=h),Spacer(1,6)])
def footer(can,doc):can.setFont('Meiryo',7);can.drawString(43,22,'A80 / inner32 / outer10 / ROI50 / lambda0.1 / mean40');can.drawRightString(A4[0]-43,22,str(doc.page))
p('ROI高さ50 mmでの磁場最適化',title)
p('内側32磁石・16対 / 一次傾斜重み0.1 / 平均40 mT以上',head)
p(f"重み付きRMSは {i['weighted_RMS_ppm']:,.3f} → {b['weighted_RMS_ppm']:,.3f} ppm、最終平均磁場は {b['mean_B_T']*1000:.6f} mTです。前回から変えた物理条件はROI中心高さ60→50 mmのみです。初期値は今回も全32磁石が実際に右向き（+x）、強度1です。")
metrics=[('重み付きRMS (ppm)','weighted_RMS_ppm',1),('残差RMS (ppm)','residual_RMS_ppm',1),('一次傾斜RMS (ppm)','slope_RMS_ppm',1),('全CV (ppm)','RMS_ppm',1),('ROI平均 |B| (mT)','mean_B_T',1000),('中心 |B| (mT)','center_Bmag_T',1000),('gx (T/m)','gx_T_per_m',1),('gz (T/m)','gz_T_per_m',1)]
table([['指標','z50初期値','z50最終cold']]+[[name,format(i[k]*m,'.6e' if k.endswith('T_per_m') else ',.6f'),format(b[k]*m,'.6e' if k.endswith('T_per_m') else ',.6f')] for name,k,m in metrics],[205,152,152])
p(f"重み付きRMSは初期値から{100*(1-b['weighted_RMS_ppm']/i['weighted_RMS_ppm']):.2f}%改善しました。一方、残差RMS単独は416.42→953.55 ppmへ増えています。一次傾斜との重み付きトレードオフであり、残差だけを最小化した結果ではありません。",small)
p('目的と固定条件',head)
p('ROIはヨーク上面z=0から50 mm、全幅10 mm・全厚2 mmの固定楕円です。b=|B|を面積重みで bfit=平均+gx・x+gz・(z−zROI) に最小二乗近似し、残差r=b−bfit、傾斜s=bfit−平均として J=(〈r²〉+0.1〈s²〉)/〈b〉²を最小化しました。重み付きRMS=√J×10⁶、全CV=√(〈r²〉+〈s²〉)/〈b〉×10⁶です。')
p('主磁石20×20 mmは既存支点(±40,0) mmまわりの外向き10°、内側32磁石の配置・材料・鋼ヨーク・くさびは変更していません。原ID31/32および35-42は既存どおり空気です。16対の角度と強度を変数とし、強度0-3、実際の面積平均|B|≥0.040 Tをハード制約としました。g=平均/0.040−1≥0で、ペナルティやフィット中心値への置換はしていません。',small)
p(f"終了は{o['callback_iterations']}反復・{o['objective_evaluations']}評価。理由: {o['stop_reason']}。厳密KKT合格は {o['solver_success']} です。実用停滞基準は24反復以降、12反復の最良実行可能Jの改善率0.1%未満かつ8点以上が実行可能という既存設定です。物理制約やFEM精度は緩めていません。",small)
story.append(PageBreak());p('独立検証とz60との比較',title)
table([['独立評価','DOF','平均mT','重み付きppm','残差ppm','全CVppm']]+[[name,f"{x['ndof']:,}",f"{x['mean_B_T']*1000:.6f}",f"{x['weighted_RMS_ppm']:.3f}",f"{x['residual_RMS_ppm']:.3f}",f"{x['RMS_ppm']:.3f}"] for name,x in s['validations'].items()],[62,78,95,93,88,93])
p('基準メッシュのcold再求解、細分化メッシュ、外境界拡張を別ディレクトリで各8スレッド・3並列により検証しました。同じ候補の評価であり、各メッシュで再最適化した結果ではありません。全条件で平均40 mT以上、強度範囲、FEM残差条件を個別に確認しています。',small)
if 'feasibility_restoration' in s:
 r=s['feasibility_restoration'];p(f"最初の境界拡張では平均{r['original_expanded_mean_T']*1000:.6f} mTのため、強度を維持した最大{r['max_angle_change_degrees']:.6f}°の微小角度補正を1回行い、3条件すべてを再検証しました。物理的下限40 mTは変更していません。詳細はFEASIBILITY_RESTORATION.jsonに保存しました。",small)
else:p('平均制約を回復するための追加補正は不要でした。',small)
table([['指標','前回z60最終','今回z50最終']]+[[name,format(comparison['z60_final'][k]*m,'.6e' if k.endswith('T_per_m') else ',.6f'),format(b[k]*m,'.6e' if k.endswith('T_per_m') else ',.6f')] for name,k,m in metrics],[205,152,152])
p(f"目的関数と平均制約の方向差分検証の最大相対差は {max(x['objective_relative_error'] for x in gd['checks']):.3e} と {max(x['mean_relative_error'] for x in gd['checks']):.3e}。最終KKT停留性指標は {b['constrained_KKT']['projected_Lagrangian_gradient_inf']:.3e}、相補性は {b['constrained_KKT']['complementarity_abs']:.3e} です。厳密1e-6未達を合格と扱いません。",small)
p('FEMは元の相対残差2e-14を目標とし、既存の丸め限界ゲートのみを維持しました。5e-14以下で残差停滞・微小Newton修正・ROI場と目的の安定が全て確認された場合だけ、元目標未達を明記して受理します。各実測値と判定は検証JSONに保存しています。',small)
story.append(PageBreak());p('場・配置と留保',title);fig('summary.png',509,370)
p('履歴は微小角度補正前、最終ROI図は補正後です。ROI図は縦方向を拡大表示し、初期・最終のカラースケールは別です。',small)
fig('configuration.png',509,232)
p(f"最終p-p/平均は{b['sampled_p2p_mean_ppm']:,.3f} ppm。強度範囲は{min(b['strengths']):.6f}-{max(b['strengths']):.6f}。鋼の標本の{100*b['steel']['fraction_samples_above_table_endpoint']:.3f}%がB-H表終端1.91 Tを超えています。この比率は面積比ではありません。既存vacuum_c1外挿は変更していません。",small)
p('2D無限奥行きモデルの局所解です。3D性能・大域最適性・強度倍率0-3の実製造可能性を保証しません。残差・傾斜・全CV・重み付き目的は区別して解釈してください。今回の依頼どおり追加時間計測・性能実験は行わず、既存の通常ログのみ残しています。EC2は停止しません。',small)
out=F/'report_inner32_z50_ja.pdf';SimpleDocTemplate(str(out),pagesize=A4,leftMargin=43,rightMargin=43,topMargin=37,bottomMargin=38,title='ROI50mm 一次傾斜重み付き磁場最適化',author='Codex').build(story,onFirstPage=footer,onLaterPages=footer);print(out)
