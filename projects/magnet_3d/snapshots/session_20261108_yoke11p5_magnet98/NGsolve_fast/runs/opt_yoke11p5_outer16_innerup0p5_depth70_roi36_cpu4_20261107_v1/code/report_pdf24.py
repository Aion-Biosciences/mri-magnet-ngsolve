"""A4 PDF generated only from the independently validated82-magnet result."""
from pdf_layout24 import *
import csv
a=S['initial_p4'];b=S['selected_p4'];p=S['independent_p5'];opt=S['optimization']
metrics=[('mean_mT','平均 |B| [mT]'),('total_RMS_ppm','傾斜込み RMS [ppm]'),('residual_RMS_ppm','傾斜除去 RMS [ppm]'),('gradient_norm_T_m','3D fit 傾斜 [T/m]'),('J','目的関数 J')]
stop={'iteration_limit':'30反復上限（最適化の収束は未認定）','SLSQP_converged':'SLSQP停止基準を満足（大域的最適性は未認定）'}.get(opt['stop_reason'],opt['stop_reason'])
with PdfPages(pdfpath,metadata={'Title':'ヨーク増厚・内側上昇／外側16度／ROI36 計算報告書','Author':'NGsolve_fast'}) as pdf:
    f=page('ヨーク増厚・内側磁石の上方移動','82磁石 /24内側角度 / 外側16°固定 / Deer RTX5090＋CPU4')
    lines(f,f'採用評価：{S["selected"]}\n終了：{stop}\n反復数：{opt["iterations"]}、追加場評価数：{opt["attempted_field_evaluations"]}\n初期・採用を同じROIとp4精度で比較。p5は独立再計算。',y=.835,size=11)
    table(f,['指標','初期p4','採用p4','独立p5'],[[label,*[f'{v[k]:.7g}' for v in (a,b,p)]] for k,label in metrics],[.075,.48,.85,.20],9,[.34,.22,.22,.22])
    lines(f,f'初期比：J {100*(b["J"]/a["J"]-1):+.2f}%、傾斜込みRMS {100*(b["total_RMS_ppm"]/a["total_RMS_ppm"]-1):+.2f}%。\n傾斜除去RMS {100*(b["residual_RMS_ppm"]/a["residual_RMS_ppm"]-1):+.2f}%。1 T/mのsoft目標は{"達成" if b["gradient_norm_T_m"]<=1 else "未達成"}。\n独立cold・p5・外境界720 mm・ROI積分検証は合格。磁場求解の収束と、最適性の収束は区別します。',y=.43,size=10)
    lines(f,f'最適化開始：{jst(S["timing"]["optimization_start_utc"])}\n最適化終了：{jst(S["timing"]["optimization_end_utc"])}\n最適化本体UTC経過：{duration(S["timing"]["optimization_UTC_wall_s"])}\n旧成果を保持し、新runへ保存しました。',y=.22,size=10)
    finish(pdf,f,'主要結果')

    f=page('形状・配置・変数','中央ヨーク上面z0。x左右、y奥行、z高さ。')
    rows=[['5 mm角','N40、5×5×12 mm、60個'],['追加3 mm角','N40、3×3×12 mm、20個'],['奥行分割','12 mm×5、間隙2.5 mm×4、全長70 mm'],['各片中心y [mm]','−29、−14.5、0、14.5、29'],['5 mm角下段中心','x=±8.3/±15.9、z=4.55 mm'],['5 mm角中段中心','x=±10.054598/±17.654598、z=12.15'],['5 mm角上段中心','x=±11.809197/±19.409197、z=19.75'],['3 mm角中段中心','x=±3.8、z=12.15 mm'],['3 mm角上段中心','x=±4.0、z=19.75 mm'],['外側2個','N35H、30×20×70 mm、16°固定'],['ヨーク','中央厚11.5 mm、両端R30、スリットなし']]
    table(f,['項目','条件'],rows,[.075,.40,.85,.44],9,[.28,.72])
    lines(f,'5 mm角の中心列は下段を基準として鉛直から外向き13°。\n追加中段をx=±4 mmにすると全回転角の隙間下限0.397744 mmとなるため、追加中段だけ0.2 mm内側へ置き0.597744 mm以上を確保。上段は提案済み±4 mmを維持。\nヨーク下面を1.5 mm下げ、外側は16°固定。内側は全80個を+z0.5 mm移動、x/y不変。初期角度は前回82磁石の採用eval_0032を継承。',y=.35,size=10)
    finish(pdf,f,'配置条件')

    f=page('目的・物理条件・検証範囲')
    lines(f,'ROI：楕円体全径15×15×3 mm、中心(0,0,36) mm。\n体積重みで|B|に3D一次関数をfitします。\nJ = 傾斜除去分散 / 平均|B|²\n    + 4.562227340614752e−5 × ||g||² / (1 T/m)²\n傾斜込みRMS = std(|B|) / mean(|B|) ×10⁶ ppm\n傾斜除去RMS = std(一次fit残差) / mean(|B|) ×10⁶ ppm\n1 T/mはsoft目標で、超過を不適格にはしません。',y=.84,size=11)
    lines(f,'平均磁場28 mT以上、非接触間隙0.5 mm以上、ヨーク接触端から底面までの鉛直距離3 mm以上。\n内側8左右ペア×3奥行群＝24変数。形状と磁化を一緒に回転し、内角±180°。左右鏡映、前後共有、強度1。外側角は変数から除外。\nN40 Br=1.279843943536132 T、N35H Br=1.210 T、比透磁率1.05。非線形鋼材ma2015/vacuum_c1を継承。',y=.55,size=10)
    lines(f,'FP64 GPU組立・求解、NGSolve CPU4、BLAS1、1 worker。精度や対称性基準は変更なし。\n全24変数の形状・磁化微分、共有寄与数を軽量確認。初期場でGPU/CPU接線行列と1方向・2刻みの非線形Taylorを検証。固定外側の感度は再検証不要。',y=.28,size=10)
    finish(pdf,f,'目的・精度')

    image_page(pdf,'採用配置：等縮尺3D','geometry_3d.png','内側5 mm角60個＋3 mm角20個、外側2個。位置を固定し内側の形状・磁化角度を最適化。緑色は追加3 mm角。')
    image_page(pdf,'形状と磁化の断面','magnetization_sections.png','中央・隣接・最外端の3群。負のy側は前後共有。外側の形状・位置・磁化は全評価で固定。')
    image_page(pdf,'磁場分布と磁束線','full_field_flux.png','独立p5の保存場、y=0。|B|対数色スケール。流線はBx/Bz投影、線密度は表示設定。近傍の細部はROIと同じ精度認証ではない。')
    image_page(pdf,'ROIの磁場と残差','ROI_uniformity_sections.png','各行で共通色尺度。下段は体積3D一次fitを除いた残差であり、元の磁場不均一度とは区別。RMSは3D体積で評価。')
    axis=S['center_axis']['p5'];near=S['center_axis']['p4_p5_comparison']['near2_30']
    image_page(pdf,'中心Z軸の磁場と勾配','center_axis_field_gradient.png',f'ROI中心|B|={axis["B_mT"]:.6f} mT、局所d|B|/dz={axis["direct_gradient_T_m"]:.6f} T/m。体積fit傾斜とは別。z2～30 mmのp4/p5最大差 {near["maximum_field_delta_mT"]:.3g} mT、{near["maximum_gradient_delta_T_m"]:.3g} T/m。')

    f=page('独立検証・制約余裕')
    vals=S['validation'];rows=[]
    for k in ('cold','p5','outer'):
        c=vals[k];rows.append([k,'合格',f'{c["nonlinear_relative_residual"]:.3e}',f'{c["delta"]["J_relative"]:.3e}'])
    table(f,['検証','結果','非線形残差','J相対差'],rows,[.075,.66,.85,.15],10,[.18,.15,.32,.35])
    g=S['geometry'];margin=S['constraint_margins']
    lines(f,f'独立cold：ゼロ初期場。p5：同一採用形状で高次再計算。外境界：480→720 mm。\nROI積分：16×20×40、24×30×60、32×40×80で比較し基準を満足。\n採用最小非接触隙間 {g["minimum_noncontact_gap_mm"]:.9f} mm、下限への余裕 {margin["gap_mm"]:.9f} mm。\n鉛直残厚 {g["remaining_yoke_mm"]:.9f} mm、下限への余裕 {margin["steel_mm"]:.9f} mm。\n平均磁場下限への余裕 {margin["mean_mT"]:.6f} mT。',y=.61,size=10)
    lines(f,'全角度でも内側同士0.528932 mm以上、内側-ヨーク1.014466 mm以上。中段3 mm角と5 mm角は0.597744 mm以上。\n隙間の名目成立と製造公差は別です。組立・保持具・寸法公差・減磁・温度依存を認証した設計ではありません。全体最適性も未認証です。',y=.31,size=10)
    finish(pdf,f,'独立検証')
    image_page(pdf,'固定ヨークの円弧接触端','yoke_arc_detail.png','R30を維持し中央厚11.5 mm・外側16°に変更して固定。接触端と円弧端は一致。表示の鉛直高さは曲面法線方向の局所肉厚ではない。')

    f=page('採用内側角度','角度単位deg、強度1固定。外側角16°は固定値。')
    rows=[[name.replace('theta_',''),f'{angle:.8f}'] for name,angle in zip(S['variable_names'],S['angles_deg'])]
    table(f,['左右ペア・奥行群','採用角 [deg]'],rows,[.075,.20,.85,.65],9,[.70,.30])
    lines(f,'r0/r1/r2＝下/中/上段、x0/x1＝各側の内列/外列。3mm_middle/topは追加の中/上段。middle/adjacent/ends＝奥行中央/隣接ペア/最外端ペア。右側形状は左側角度の符号反転。磁化Mxは同方向、Mzは逆方向。',y=.16,size=9,spacing=.019,width=59)
    finish(pdf,f,'角度表')

    f=page('前回との比較と実測時間')
    old=S['previous_comparison']['p4']
    table(f,['指標','前回82個','今回82個'],[[label,f'{old[k]:.7g}',f'{b[k]:.7g}'] for k,label in metrics],[.075,.62,.85,.20],10,[.40,.30,.30])
    lines(f,'同じROI36・目的関数・p4の比較。ヨーク厚10→11.5 mm、外側固定角13→16°、内側全体+z0.5 mmを同時に変更した比較です。単一要因の効果ではありません。内側体積20,160 mm³・磁石数82は同じです。前回は30反復上限の候補。',y=.58,size=10)
    perf=S['performance'];gpu=S['GPU']
    lines(f,f'最適化本体UTC経過 {duration(S["timing"]["optimization_UTC_wall_s"])}、単調時計 {duration(opt["elapsed_s"])}。\n初期場 {S["timing"]["initial_field_host_s"]:.1f}秒。反復中央値 {perf["iteration"]["median_s"]:.1f}秒。\n通常場評価中央値 {perf["field"]["median_s"]:.1f}秒、勾配中央値 {perf["gradient"]["median_s"]:.1f}秒。\n境界差分用の追加場評価 {perf["extra_boundary_field_evaluations"]}回。\nGPU全体平均使用率 {gpu["optimization_mean_utilization_percent"]:.1f}%、最大使用メモリ {gpu["maximum_memory_GiB"]:.2f} GiB。デスクトップ分を含みます。',y=.39,size=10)
    lines(f,'再現：config/initial_angles.json、model24.py、motion24.py、config/experiment.jsonを参照。ソルバー本体ハッシュは前回と一致。CPU4は従来の検証済み設定を継承し、新しい高速化変更は加えていません。再計算は独立したrunで実行してください。',y=.16,size=9,spacing=.020,width=58)
    finish(pdf,f,'比較・時間')
    image_page(pdf,'GPU使用率とメモリ','GPU_usage.png','5秒間隔、タイムスタンプ付き。全デバイス測定。CPUメッシュ生成、残差処理、形状感度などの時間も含み、GPU使用率だけで数値進捗を判断しない。')

(D/'PDF_manifest.json').write_text(json.dumps(dict(file=pdfpath.name,pages=pages,figure_sources=figures,SHA256=hashlib.sha256(pdfpath.read_bytes()).hexdigest(),render_QA_pending=True),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
import fitz
out=D/'rendered';out.mkdir(exist_ok=True)
with fitz.open(pdfpath) as doc:
    for i,p in enumerate(doc):p.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False).save(out/f'page_{i+1:02}.png')
print(json.dumps(dict(file=str(pdfpath),pages=len(pages),rendered=True,visual_QA_pending=True)),flush=True)
