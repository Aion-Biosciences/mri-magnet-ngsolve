from pathlib import Path
import json
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
R=Path(__file__).resolve().parent;F=R/'final_inner32_affine'
def load(p):return json.loads(p.read_text(encoding='utf8'))
s=load(F/'FINAL_SUMMARY.json');i=s['initial'];b=load(F/'results/validation_base.json');o=load(F/'results/optimizer_result.json');tm=load(F/'TIMETABLE.json');prof=load(F/'results/timing_profile.json');gd=load(F/'results/gradient_validation.json')
pdfmetrics.registerFont(TTFont('Meiryo','C:/Windows/Fonts/meiryo.ttc',subfontIndex=0))
body=ParagraphStyle('body',fontName='Meiryo',fontSize=9,leading=14,wordWrap='CJK',spaceAfter=7,textColor=colors.HexColor('#263645'));title=ParagraphStyle('title',parent=body,fontSize=18,leading=25,spaceAfter=10);head=ParagraphStyle('head',parent=body,fontSize=12,leading=17,spaceAfter=7,textColor=colors.HexColor('#087f8c'));small=ParagraphStyle('small',parent=body,fontSize=7.5,leading=11)
story=[]
def p(t,style=body):story.append(Paragraph(t,style))
def table(rows,widths):
 t=Table([[Paragraph(str(x),small) for x in row] for row in rows],colWidths=widths,repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8f1f4')),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#bdcbd2')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]));story.extend([t,Spacer(1,7)])
def fig(name,w,h):story.extend([Image(str(F/'plots'/name),width=w,height=h),Spacer(1,6)])
def footer(can,doc):can.setFont('Meiryo',7);can.drawString(40,22,'A80 / inner32 / outer10 / ROI60 / lambda0.1 / mean40');can.drawRightString(A4[0]-40,22,str(doc.page))
p('一次傾斜を重み付きで抑える磁場最適化',title)
p('最上層8個を除去 / 内側32個・16対 / 平均40 mT以上',head)
p(f"最終独立cold評価の重み付きRMSは {b['weighted_RMS_ppm']:,.3f} ppm、残差RMSは {b['residual_RMS_ppm']:,.3f} ppm、平均磁場は {b['mean_B_T']*1000:.6f} mTです。総CVと、傾斜を取り除いた残差は区別して記録します。")
table([['指標','全右向き・強度1の初期解','最終cold']]+[[name,format(i[key]*factor,'.6e' if key.endswith('T_per_m') else ',.6f'),format(b[key]*factor,'.6e' if key.endswith('T_per_m') else ',.6f')] for name,key,factor in [('重み付きRMS (ppm)','weighted_RMS_ppm',1),('残差RMS (ppm)','residual_RMS_ppm',1),('傾斜RMS (ppm)','slope_RMS_ppm',1),('総CV (ppm)','RMS_ppm',1),('面積平均 |B| (mT)','mean_B_T',1000),('中心 |B| (mT)','center_Bmag_T',1000),('gx (T/m)','gx_T_per_m',1),('gz (T/m)','gz_T_per_m',1)]],[205,150,154])
p(f"重み付きRMSは初期から {100*(1-b['weighted_RMS_ppm']/i['weighted_RMS_ppm']):.2f}%改善しました。一方、残差RMSだけを見ると331.18から1523.31 ppmへ増加しています。λ=0.1における傾斜抑制とのトレードオフであり、残差単独が改善したという結果ではありません。",small)
p('目的・形状・制約',head)
p('b=|B|を固定楕円上の面積重み付き最小二乗で bfit=平均+gx・x+gz・(z-zROI) に当てはめます。式の座標はm、gx・gzはT/mです。r=b-bfit、s=bfit-平均として、J=(〈r²〉+0.1〈s²〉)/〈b〉²を最小化しました。重み付きRMS=√J×10⁶です。λ=1は従来CV²と一致し、λ=0は残差のみとなります。今回はλ=0.1の1条件です。')
p('中心高さ25.5 mmの最上層、元ID35〜42の8個を除去しました。既に除去済みの31/32は復活させず、残る32個・16対を最適化しました。空いた領域は空気です。残存中心位置、20×20 mm主磁石の10°傾斜と支点(±40,0) mm、ヨーク・くさび・材料則は維持しています。最小隙間0.784410 mm、重なりなし、全38材料ラベルと除去箇所の空気化をメッシュで確認しました。')
p('ROIはヨーク上面z=0から60 mm、全幅10 mm・全高2 mmの楕円。初期値は全32個が物理的に+x（右）、強度1です。16角度と16強度を動かし、強度0〜3、実際の面積平均|B|≥0.040 Tをハード制約としました。制約はケース固有設定g=平均/0.040-1≥0で、フィット中心値やペナルティには置換していません。',small)
story.append(PageBreak());p('収束と独立検証',title)
p(f"{o['callback_iterations']}反復・{o['objective_evaluations']}評価、最適化計算 {o['elapsed_optimizer_s']:.2f}秒。終了理由: {o['stop_reason']}。厳密KKT基準の合格判定は {o['solver_success']} です。実用停滞は、24反復以降、12反復の最良実行可能J改善が0.1%未満かつ8点以上が実行可能の場合に受理する設定で、物理制約やFEM精度は緩めていません。")
table([['独立評価','DOF','平均mT','重み付きppm','残差ppm','総CVppm']]+[[name,f"{x['ndof']:,}",f"{x['mean_B_T']*1000:.6f}",f"{x['weighted_RMS_ppm']:.3f}",f"{x['residual_RMS_ppm']:.3f}",f"{x['RMS_ppm']:.3f}"] for name,x in s['validations'].items()],[62,78,95,93,88,93])
p(f"最初の外境界拡張評価では平均 {s['feasibility_restoration']['original_expanded_mean_T']*1000:.6f} mTとなり、40 mTを下回りました。強度を維持し、最大 {s['feasibility_restoration']['max_angle_change_degrees']:.6f}°の角度補正を1回加えた後、3条件を全て再検証しました。基準平均40.1 mTは数値的余裕を設ける補正目標で、物理下限40 mTを変更したものではありません。最適化終了の候補と補正後の最終候補を別々に保存しています。",small)
p('基準cold、細分化、外境界拡張の3条件を別ディレクトリ・各8スレッドで並列評価し、平均40 mTと強度境界を各々確認しました。これは同じ最終候補を異なる離散化で評価した結果で、各メッシュで再最適化した結果ではありません。',small)
p(f"補正前の同一候補cold/warm差: 重み付きRMS {s['checks']['cold_warm_weighted_ppm']:.3e} ppm、平均 {s['checks']['cold_warm_mean_mT']:.3e} mT。最終coldの射影Lagrangian勾配∞ノルム {b['constrained_KKT']['projected_Lagrangian_gradient_inf']:.3e}、相補性 {b['constrained_KKT']['complementarity_abs']:.3e}。厳密1e-6未達の場合は厳密収束とは主張しません。",small)
p(f"初期実PDEの方向差分試験: 目的微分の最大相対差 {max(x['objective_relative_error'] for x in gd['checks']):.3e}、平均制約微分 {max(x['mean_relative_error'] for x in gd['checks']):.3e}。単体試験でλ=1のCV²恒等性、完全一次場、定数場、ゼロ場の拒否も確認しました。",small)
p('非線形残差の従来目標2e-14を維持しました。5e-14以下の丸め限界受理は、残差停滞・微小Newton修正・ROI場と目的値の安定性を全て満たしたときだけ適用し、元目標未達を明記しています。最終各ケースの残差と判定はJSONに保存しています。',small)
fig('summary.png',509,370)
story.append(PageBreak());p('配置・モデル上の留保',title);fig('configuration.png',509,232)
p(f"最終標本p-p/平均は {b['sampled_p2p_mean_ppm']:,.3f} ppm。最終強度範囲は {min(b['strengths']):.6f}〜{max(b['strengths']):.6f}。鋼標本の {100*b['steel']['fraction_samples_above_table_endpoint']:.3f}% がB-H表終端1.91 Tを超えています。この標本比率は面積比ではありません。")
p('本結果は2D無限奥行きモデルの局所的な最適化で、3D性能や大域最適性を保証しません。強度0〜3は仮想的な残留磁化倍率であり、市販磁石で実現できる仕様を保証しません。鋼B-H則とvacuum_c1外挿は変更していません。最上層除去と目的関数変更を同時に行っているため、旧40個ケースとの差を一方だけの効果とは解釈できません。')
p('検証の並列実行',head);fig('validation_concurrency.png',509,170)
p(f"3ジョブの実経過は {s['validation_criticalpath_s']:.2f}秒、個別時間の合計は {s['validation_jobs_sum_s']:.2f}秒、ピークRSSの合計上限は {s['validation_sum_peak_GiB']:.2f} GiBでした。並列時の個別時間合計から未計測の逐次速度倍率を推定していません。",small)
p('環境は既存m5.24xlarge、96 vCPU=48物理コア×SMT2、RAM373.7 GiB。Python3.11.17、NGSolve6.2.2608、NumPy2.4.6、SciPy1.17.1。主計算24スレッド、独立検証3×8、BLAS等1スレッド。OS・glibc・AWS構成は変更せず、一時領域と結果は既存EBSを使いました。',small)
story.append(PageBreak());p('全体タイムテーブル（日本時間）',title)
p(f"依頼からこの報告生成時点: {tm['request_to_report_elapsed_s']/60:.2f}分。Codexタスク経過: {tm['agent_task_elapsed_s']/60:.2f}分。うち起動承認待ち {tm['approval_wait_s']:.0f}秒は準備作業と重複しています。最適化開始から最終独立検証完了までの実経過は {tm['optimization_validation_criticalpath_s']:.2f}秒（{tm['optimization_validation_criticalpath_s']/60:.2f}分）です。")
rs=[x for x in tm['rows'] if x['category']!='individual_job']
table([['工程','開始 JST','終了 JST','秒']]+[[x['stage'],x['start_JST'],x['end_JST'],f"{x['elapsed_s']:.1f}"] for x in rs],[215,112,112,70])
p('計測方法: 内部はUTC、表はUTC+9。数値工程は監督プロセスの単調時計とUTCログ、依頼・承認時刻は親タスクの記録です。準備開始時刻は概略です。Codex作業区間はコード確認・編集・試験・操作・推論・ツール待ちを含む結合区間で、純粋な思考時間やCPU時間、正確な能動コーディング時間ではありません。監視・資料作成は計算と重複します。表の行を単純合計しません。個別ジョブ・重複説明・根拠はtiming.csvに保存しました。',small)
p('最終バックアップ確認・通常停止は報告生成後の追記記録で管理します。停止前に他ジョブを確認し、親タスクと調整します。現時点では停止済みとは扱いません。',small)
story.append(PageBreak());p('時間の内訳とボトルネック',title)
keys=[('非線形求解 全体','nonlinear_s'),('  残差組立','residual_assembly_s'),('  Jacobian組立','nonlinear_Jacobian_assembly_s'),('  因子分解','nonlinear_factorization_s'),('  線形求解','nonlinear_linear_solve_s'),('  後退探索・丸め診断','nonlinear_backtracking_and_roundoff_s'),('陰的感度 全体','sensitivity_s'),('  定数RHS組立','constant_RHS_assembly_s'),('  感度Jacobian組立','sensitivity_Jacobian_assembly_s'),('  感度因子分解','sensitivity_factorization_s'),('  32 RHS求解・欠陥確認','tangent_solve_and_defect_s'),('  ROI微分','ROI_derivative_s'),('評価の合計','total_s'),('最適化内のその他経過','optimizer_unattributed_overhead_s')]
table([['最適化内の計測項目','合計秒']]+[[name,f'{prof[key]:.3f}'] for name,key in keys],[385,124])
p(f"因子分解の合計は {prof['factorization_total_s']:.2f}秒で、計測評価時間の {100*prof['factorization_total_s']/prof['total_s']:.1f}%です。表には親項目と内訳が混在するため加算不可です。その他経過にはSLSQP処理、評価間の探索、記録・チェックポイントI/O等が含まれ、純粋な最適化アルゴリズム時間には分離していません。キャッシュ再利用は {prof['cache_hits']}回です。",small)
p('次の改善候補: 同一接線行列の複数RHS処理や因子分解・メモリアクセスの効率が主な検討対象です。既に1回の因子分解を32感度に共有しています。非線形状態を無視した因子分解の無条件再利用はしません。今回24スレッドは既存同環境の実測を採用しており、32個ケースで新しい広範スレッド比較や速度倍率の再主張は行っていません。I/Oなど小さい費用の微調整より、再利用可能な検証済み実行テンプレートによるCodex準備時間短縮を優先できます。')
p('再現コード・全メッシュ・初期/最終解・全評価ログ・32個の磁化CSV・ROI/場NPZ・方向差分試験・個別時間表を保存しました。結果の転送とSHA256照合、旧成果の不変性は別の保存確認JSONに記録します。',small)
out=F/'report_inner32_affine_ja.pdf';SimpleDocTemplate(str(out),pagesize=A4,leftMargin=43,rightMargin=43,topMargin=37,bottomMargin=38,title='内側32磁石・一次傾斜重み付き最適化と作業時間',author='Codex').build(story,onFirstPage=footer,onLaterPages=footer);print(out)
