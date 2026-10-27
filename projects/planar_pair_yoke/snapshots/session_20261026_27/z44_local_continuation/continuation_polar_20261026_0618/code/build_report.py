"""Create a compact Japanese PDF and README from verified saved outputs."""
from pathlib import Path
import json,csv,datetime,hashlib,time
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader
R=Path(__file__).resolve().parents[1]
def load(n):return json.loads((R/'results'/n).read_text())
def main():
    started=time.perf_counter()
    opt=load('optimizer_result.json');ini=load('initial_metrics.json')
    rows=[load('validation_'+n+'.json') for n in ['base','refined','expanded']]
    fin=rows[0];grad=load('gradient_validation.json');selection=load('selected_candidate.json')
    pdfmetrics.registerFont(UnicodeCIDFont('HeiseiKakuGo-W5'))
    pdf=R/'report_fixedROI_z44.pdf';c=canvas.Canvas(str(pdf),pagesize=(842,595));c.setTitle('42 magnets - Fixed ROI z44 mm homogeneity')
    def line(y,text,size=11):
        width=pdfmetrics.stringWidth(str(text),'HeiseiKakuGo-W5',size)
        if width>766:size*=766/width
        c.setFont('HeiseiKakuGo-W5',size);c.drawString(38,y,str(text))
    def foot(page):
        line(20,f'2D / infinite depth / fixed ROI z44 mm | Page {page}',8)
    line(552,'内側42個磁石：固定ROIの第一段階均一度最適化',19)
    line(519,'基準面：中央の鉄ヨーク上面 z=0 mm。ROI中心 (0,44 mm)、全幅10 × 全厚2 mmの楕円。')
    line(497,'左右21ペアの方向・強度を変更。本体・位置・主磁石・鋼は固定。強度 0～3、平均磁場下限なし。')
    line(475,'目的は面積重み付き平均 |B| 基準のRMS/CV。一次傾斜を除去せず、停留点制約は使用しない。')
    headers=['状態','中心 mT','平均 mT','RMS ppm','p2p ppm']
    xs=[40,240,355,470,600]
    c.setFillColorRGB(.91,.94,.97);c.rect(33,423,771,26,fill=1,stroke=0);c.setFillColorRGB(0,0,0)
    for x,t in zip(xs,headers):c.setFont('HeiseiKakuGo-W5',11);c.drawString(x,431,t)
    ip=load('initial_p2p.json');table=[('初期',ini,ip['sampled_p2p_mean_ppm'])]+[(a,b,b['sampled_p2p_mean_ppm']) for a,b in zip(['最終 cold','細密メッシュ','境界拡大'],rows)]
    for k,(label,v,pp) in enumerate(table):
        data=[label,f"{v['center_Bmag_T']*1000:.6f}",f"{v['mean_B_T']*1000:.6f}",f"{v['RMS_ppm']:.3f}",f"{pp:.2f}"]
        for x,t in zip(xs,data):c.drawString(x,406-27*k,t)
    improvement=(1-fin['RMS_ppm']/ini['RMS_ppm'])*100
    line(276,f'RMS改善率 {improvement:.3f}% 。最適化 {opt["callback_iterations"]}反復 / {opt["objective_evaluations"]}状態評価。')
    line(254,f'停止理由：{opt["stop_reason"]}',10)
    line(232,f'収束フラグ：{opt["solver_success"]}。強度補正の再評価：{selection["projection_test_performed"]}。大域最適性は主張しない。')
    line(210,f'最適化時間 {opt["elapsed_optimizer_s"]/60:.2f}分。1 CPUスレッド、BELOW_NORMAL。')
    line(188,f'新しいFEM方向感度検証：相対差 {grad["rows"][-1]["relative_error"]:.3g}、Taylor次数 {grad["Taylor_order"]:.4f}。')
    s=rows[1]['steel'];line(158,f'細密鋼標本：1.91 T超 {s["count_samples_above_table"]}/{s["samples"]}点、最大 {s["max_sampled_B_T"]:.5f} T。')
    line(136,'標本率は面積率ではない。表外は既存vacuum_c1延長則。角部の点最大値はメッシュ依存。',10)
    line(114,'強度は基準N40の仮想倍率。実物N40での製造可能性や有限奥行き3Dの均一性を保証しない。',10)
    line(92,'p2pは楕円内40,000点＋境界1,600点の標本値。RMSとは異なる指標。',10)
    foot(1);c.showPage()
    figures=[('field_initial_final.png','初期・最終の磁束密度ノルム','同じ幾何・同じROI。色表示上限300 mT。内部磁化の方向と強度だけを変更。'),
             ('ROI_ppm_initial_final.png','固定ROIの偏差','図は中心値正規化ppm、目的RMSは面積平均正規化。初期・最終は別カラースケール。'),
             ('optimization_history.png','反復履歴','探索中には強度制約外の候補を含む。最終採用は可行候補の独立cold再評価。'),
             ('final_configuration.png','最終配置と磁化','番号と詳細な42磁石パラメータはresults/final_magnets.csv。磁石本体は回転しない。')]
    for page,(filename,title,caption) in enumerate(figures,2):
        line(555,title,18);path=R/'plots'/filename;img=ImageReader(str(path));iw,ih=img.getSize()
        scale=min(770/iw,455/ih);w,h=iw*scale,ih*scale
        c.drawImage(img,(842-w)/2,80+(455-h)/2,width=w,height=h)
        line(52,caption,9);foot(page);c.showPage()
    c.save();reader=PdfReader(str(pdf));assert len(reader.pages)==5
    md=f"""# 固定ROI z=44 mm：42内側磁石の第一段階最適化

中央の鉄ヨーク上面z=0から44mm、絶対中心(0,44)mm。磁石上面z=27からは17mmです。
全幅10mm・全厚2mm楕円の面積平均|B|基準RMS/CVを最小化し、一次傾斜は除去しません。
左右21ペアの方向21＋強度21の42変数。固定本体、強度0～3、平均磁場下限なし。停留点の高さや点勾配は制約にしません。

初期RMS {ini['RMS_ppm']:.6f} ppm、最終cold {fin['RMS_ppm']:.6f} ppm（改善 {improvement:.4f}%）。
最終cold平均 {fin['mean_B_T']*1000:.9f} mT、中心 {fin['center_Bmag_T']*1000:.9f} mT。
停止理由: {opt['stop_reason']}。success={opt['solver_success']}、{opt['callback_iterations']}反復、{opt['objective_evaluations']}評価。
大域最適性は未確認です。制約外の探索途中点を最終可行値として扱いません。
最終選定: {selection['selection']}。強度上限への明示的射影と再評価の実施: {selection['projection_test_performed']}。
射影は必要な場合に上限超過強度のみを3へ戻し、角度は保持します。元optimizer結果を保存し、追加最適化反復は行いません。

## 保存物

- report_fixedROI_z44.pdf: 図付き5ページ報告書。
- results/comparison.csv: 初期・cold・細密・境界拡大の比較。
- results/final_magnets.csv: 42個の座標、方向、強度、Br。
- results/optimizer_history.csv / evaluations.jsonl / checkpoints/: 途中履歴と再開材料。
- results/gradient_validation.json: 同一メッシュの非線形方向差分/Taylor試験。
- results/validation_*.json: cold、積分、対称誤差、鋼表外、DOF、時間。
- plots/: 全体|B|、ROI ppm、履歴、磁化配置。
- config/: 形状、材料、ROI、初期化、数値設定を保持。
- reference/: 準備時の説明と原本参照。

## 数値上の留保

2D無限奥行きです。継承physical_depth_mmは非活性メタデータで、80mmの3D計算ではありません。
N40 recoil μr=1.05を保持。強度0でも磁石領域は空気化しません。強度最大3は仮想磁化です。
鋼はma2015 PCHIP H(B)、表上限1.91T、vacuum_c1延長を維持。表外標本率は面積率ではありません。
細密鋼では {s['count_samples_above_table']}/{s['samples']} 標本が表外、最大{ s['max_sampled_B_T']:.6f}T。
40,000面積重み点を目的に使用し、最大160,000点の積分比較を保存しました。
角度/強度の代わりに21ペアのCartesian磁化成分を使用し、半径3の円盤制約で同じ可行集合を表します。
全FEM領域を解き、磁場を左右平均していません。新しい感度検証を済ませてから最適化を開始しました。

## 再現手順

元フォルダを実行出力先として再使用せず、code/config/referenceを新規フォルダへコピーし、空のresults/logs/checkpoints/plotsを作成してください。
Deerの C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe を使います。新規導入はしていません。
config/optimization.jsonのmesh_file/initial_solutionは既存原本への読み取り専用依存です。config/large_readonly_dependencies.jsonのSHA256と照合してください。
同じ幾何の保存済みmeshを利用する場合、code/run_initial_validation.py → code/run_optimizer.py → code/select_feasible_candidate.py → code/validate_final.py --case base/refined/expanded を順番に実行します。
各validate_finalのcaseは別コマンドで逐次実行してください。code/plot_results.pyは保存済み数値だけから図を作ります。
PDFは既存のbundled Python/reportlabでcode/build_report.pyを実行します。
run_optimizerはgradient_validation.jsonのpassedを要求します。厳密な完全再構築ではconfigの寸法・材料を保持してsolve_initial.geometryからmeshを新規生成してください。
solver本体、元結果、repoは変更していません。新しいcommit/push、EC2、外部GPUは使用していません。
"""
    (R/'README.md').write_text(md,encoding='utf8')
    summary=dict(initial_RMS_ppm=ini['RMS_ppm'],final_cold_RMS_ppm=fin['RMS_ppm'],improvement_percent=improvement,
        optimizer_success=opt['solver_success'],stop_reason=opt['stop_reason'],optimizer_seconds=opt['elapsed_optimizer_s'],
        validation_seconds=sum(v['validation_wall_s'] for v in rows),pages=len(reader.pages),pdf=str(pdf),report_creation_seconds=time.perf_counter()-started)
    (R/'results/report_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary))
if __name__=='__main__':main()
