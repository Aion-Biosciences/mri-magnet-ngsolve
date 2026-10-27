"""Japanese final report from saved results only. No numerical solve."""
from pathlib import Path
import json,csv,time
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader
R=Path(__file__).resolve().parents[1]
def read(n):return json.loads((R/'results'/n).read_text(encoding='utf8'))
def main():
    started=time.perf_counter();opt=read('optimizer_result.json');ini=read('initial_metrics.json')
    vals=[read('validation_'+s+'.json') for s in ('base','refined','expanded')]
    final=vals[0];s=vals[1]['steel'];dif=read('validation_differences.json')
    gain=(1-final['RMS_ppm']/ini['RMS_ppm'])*100;polar=read('polar_chain_validation.json')
    pdfmetrics.registerFont(UnicodeCIDFont('HeiseiKakuGo-W5'))
    path=R/'report_fixedROI_z44.pdf';c=canvas.Canvas(str(path),pagesize=(842,595))
    c.setTitle('42 magnets: fixed ROI z44 mm homogeneity')
    def line(y,t,size=11):
        width=pdfmetrics.stringWidth(str(t),'HeiseiKakuGo-W5',size)
        if width>766:size*=766/width
        c.setFont('HeiseiKakuGo-W5',size);c.drawString(38,y,str(t))
    def footer(page):line(20,f'2D infinite depth / fixed ROI z44 mm / Page {page}',8)
    line(552,'42個磁石：ヨーク表面から44 mmの固定ROI均一度最適化',18)
    line(521,'基準面は中央の鉄ヨーク上面 z=0。ROI中心(0,44) mm、全幅10×全厚2 mmの楕円。')
    line(499,'21左右ペアの磁化方向・強度を変更。本体・位置は固定、強度0～3、平均磁場下限なし。')
    line(477,'目的は面積平均|B|基準RMS/CV。一次傾斜は除去せず、点勾配・停留高さの制約は課さない。')
    xs=[40,230,350,470,610];headers=['条件','中心 mT','平均 mT','RMS ppm','p2p ppm']
    c.setFillColorRGB(.91,.94,.97);c.rect(33,432,771,25,fill=1,stroke=0);c.setFillColorRGB(0,0,0)
    for x,t in zip(xs,headers):c.setFont('HeiseiKakuGo-W5',11);c.drawString(x,440,t)
    ip=read('initial_p2p.json')
    rows=[('初期',ini,ip['sampled_p2p_mean_ppm'])]+[(n,v,v['sampled_p2p_mean_ppm']) for n,v in zip(['最終 cold','細密メッシュ','境界拡大'],vals)]
    for j,(label,v,pp) in enumerate(rows):
        for x,t in zip(xs,[label,f"{1000*v['center_Bmag_T']:.6f}",f"{1000*v['mean_B_T']:.6f}",f"{v['RMS_ppm']:.3f}",f"{pp:.2f}"]):
            c.drawString(x,416-25*j,t)
    line(299,f"RMS改善 {gain:.3f}%：先行 {opt['prior_callback_iterations']}反復＋境界内polar {opt['continuation_callback_iterations']}反復。")
    line(277,f"最終停止：{opt['stop_reason']}",10)
    line(255,f"solver success={opt['solver_success']}、投影勾配最大成分={opt.get('projected_polar_gradient_inf_scaled')}。",10)
    line(233,'初回45分ガード後、強度3.003993の候補を3へ補正しcold検証。その可行解から厳密境界内で継続。',10)
    line(211,f"最適化計 {opt['elapsed_optimizer_s']/60:.2f}分（継続 {opt['elapsed_continuation_s']/60:.2f}分）。1 CPUスレッド、BELOW_NORMAL。",10)
    line(181,f"細密鋼：表上限1.91 T超 {s['count_samples_above_table']}/{s['samples']}標本（{s['fraction_samples_above_table_endpoint']*100:.2f}%）、最大 {s['max_sampled_B_T']:.5f} T。",10)
    line(159,'標本比率は面積率ではない。vacuum_c1外挿を使用。角部の点最大値はメッシュに依存する。',10)
    line(137,'強度係数は基準N40に対する仮想倍率であり、実物での製造可能性を示さない。2D無限奥行きの結果。',10)
    line(115,'p2pは内部40,000点＋楕円境界1,600点による標本範囲。局所停止と大域最適性は区別する。',10)
    line(93,f"RMS感度：細密 {dif[0]['RMS_difference_ppm']:+.4f} ppm、外部境界 {dif[1]['RMS_difference_ppm']:+.4f} ppm。",10)
    footer(1);c.showPage()
    figs=[('field_initial_final.png','初期・最終の|B|分布','同じ配置・固定ROI。|B|カラースケール上限300 mTでクリップ。'),
          ('ROI_ppm_initial_final.png','固定ROIの空間偏差','図は中心磁場正規化ppm、RMSは面積平均正規化。左右の色スケールは独立。'),
          ('optimization_history.png','最適化の経過','灰色は強度境界外を含むSLSQP試行、青は可行なpolar継続、赤星は独立cold検証。'),
          ('final_configuration.png','最終の磁化方向・強度','本体は回転しない。42磁石の座標・角度・強度はresults/final_magnets.csvに保存。')]
    for page,(filename,title,caption) in enumerate(figs,2):
        line(555,title,18);im=ImageReader(str(R/'plots'/filename));iw,ih=im.getSize()
        scale=min(770/iw,455/ih);w,h=iw*scale,ih*scale
        c.drawImage(im,(842-w)/2,80+(455-h)/2,width=w,height=h)
        line(52,caption,9);footer(page);c.showPage()
    c.save();assert len(PdfReader(str(path)).pages)==5
    md=f"""# 固定ROI z=44 mm：42磁石の第一段階均一度最適化

中央の鉄ヨーク上面z=0から44mm、ROI中心は絶対座標(0,44)mmです。磁石上面z=27からは17mmです。
全幅10×全厚2mmの楕円を均一面積で重み付けし、平均|B|基準のRMS/CVを最小化します。一次傾斜を除去しません。
21左右ペアの角度21・強度21を変更します。42個の本体・位置、主磁石・鋼・材料は固定。
強度0～3、平均磁場下限なし。停留点の高さ最大化や点勾配ゼロは今回の目的・制約ではありません。

初期RMS {ini['RMS_ppm']:.6f} ppm → 最終cold {final['RMS_ppm']:.6f} ppm（改善{gain:.4f}%）。
平均磁場 {ini['mean_B_T']*1000:.9f} → {final['mean_B_T']*1000:.9f} mT。
最終中心 {final['center_Bmag_T']*1000:.9f} mT、p2p {final['sampled_p2p_mean_ppm']:.4f} ppm。
RMSとp2pは異なる指標です。局所最適性・大域最適性を同一視しません。

## 停止と制約

初回SLSQPは23反復・24状態/勾配評価・2786.50秒で45分ガード停止。その後Deerでpolar8反復を行い、EC2移行指示で未収束のまま保存停止しました。
ガードは評価境界で確認し、途中の求解を破棄しないため1評価分の超過がありました。
最大強度3.0039929868、最大円盤制約違反0.0239738647の最終試行を、そのまま可行解とは扱いませんでした。
角度を保持して強度を3へ明示的に投影し、1回の再求解と独立cold検証でRMS39000.567229ppmを確認しました。
円盤許容値は1e-12、投影後残差は0です。初回の生ログ・結果・独立検証は親フォルダに保持しています。

継続は強度に直接0～3の境界を設定したL-BFGS-Bです。角度は周期ラジアン、連鎖微分を代数検証しています。
物理源・FEM残差・目的関数は同一で、新しい形状微分や高さ制約は導入していません。
継続 {opt['continuation_callback_iterations']}反復 / {opt['continuation_objective_evaluations']}状態・勾配評価。
全体 {opt['callback_iterations']}反復 / {opt['objective_evaluations']}状態評価。検証・投影の評価数は別です。
最終停止理由: {opt['stop_reason']}、success={opt['solver_success']}。
投影polar勾配最大成分（尺度調整後）: {opt.get('projected_polar_gradient_inf_scaled')}。
gtol={opt['gtol_scaled']}、ftol={opt['ftol_scaled']}。追加最大20反復・45分の安全ガード。
大域最適とは主張しません。成功フラグだけで精度を判断せず、停止理由・勾配・メッシュ感度を参照してください。

## 精度確認とモデル上の限界

最終候補をゼロ初期状態からcold再求解し、基準676060DOF、細密1133431DOF、外部境界±1920mm1088941DOFで比較。
基準外部境界は±960mm。全てp3H1、同じBH材料・非線形相対残差2e-14。
既存の同一形状メッシュを読取専用で再利用し、新しいメッシュ生成は行っていません。
メッシュメタデータ内のmesh_sは過去の生成時間であり、今回の計測時間に含めません。
ROI積分は40,000点、確認は10,000/90,000/160,000点。節点単純平均ではありません。
results/validation_differences.jsonは同じROI格子におけるBx/Bzと平均正規化ppm残差も比較します。
点勾配は診断値であり、この均一度問題の必須ゼロ制約ではありません。

細密鋼で表上限1.91T超 {s['count_samples_above_table']}/{s['samples']}標本、最大{s['max_sampled_B_T']:.6f}T。
各鋼三角形内7標本による比率であり面積率ではありません。角部の最大値はメッシュ依存です。
ma2015 PCHIP H(B)、vacuum_c1外挿を維持。材料出典とパラメータはconfigに保存。
N40 recoil μr=1.05を維持し、強度0でも磁石領域は空気へ変更しません。
基準Br約1.27984394Tに対し強度3は仮想Br約3.83953183Tで、実物N40の製造可能性を保証しません。
2D無限奥行きです。継承physical_depth_mmは非活性メタデータで、80mm奥行き3Dの結果ではありません。

## 保存物と再現

- report_fixedROI_z44.pdf、plots/: 初期・最終|B|、ROI中心正規化ppm、履歴、最終配置。
- results/comparison.csv、final_magnets.csv、final_pairs.csv: 数値比較と全磁石・ペア定義。
- results/optimizer_result.json、selected_candidate.json: 停止情報と採用可行パラメータ。
- results/continuation_history.csv: 追加反復のみ。optimizer_history.csv: 初回と継続の累積反復。
- results/validation_*.json、validation_differences.json: cold/積分/mesh/境界/field components/鋼外挿。
- reference/pre_continuation_*: 初回SLSQPと投影候補の保存値。原本は親フォルダにも保持。
- config/source_manifest.json、large_readonly_dependencies.json、validation_mesh_sources.json、continuation_source_hashes.json: 原本と大容量依存のSHA256。
- results/integrity_checks.json、artifact_manifest.json: 軽量検証と成果ハッシュ（最終整理時生成）。

保存済みフォルダへ再実行しないでください。code/config/referenceと必要なresults初期ファイルを独立新規フォルダにコピーします。
既存環境 C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe、NGSolve6.2.2608、Python3.11.9、1スレッド・BELOW_NORMALを使用。
config/optimization.jsonのmesh_fileとinitial_solutionを、ハッシュ照合した同じメッシュ・投影後cold解に設定。
results/initial_metrics.json/initial_savedmesh.solは最初の42磁石upper90解の固定44mm評価で、比較図用に保持しています。
results/gradient_validation.jsonは今回の初回同一物理FEM方向差分/Taylor検証であり、継続で同じ重い検証を繰り返していません。
実行入口は code/run_polar_continuation.py。code/run_optimizer.pyは初回SLSQPの保存コピーで、継続時には実行しません。
終了後 code/validate_final.py --case base、refined、expandedをそれぞれ逐次実行。
次にcode/plot_results.py、bundled Python/reportlabでcode/build_final_report.py。
再開時にはselected_candidate.jsonを採用し、境界外だった初回latest_iterationを初期値に使わないでください。
未追跡のsol/npz等の生データはローカル保持です。軽量ZIPやGitだけで生データのバックアップが完了したとは言えません。
元データ・repoは変更せず、commit/push、EC2、外部GPU、新規インストールは行っていません。
"""
    (R/'README.md').write_text(md,encoding='utf8')
    summary=dict(initial_RMS_ppm=ini['RMS_ppm'],final_cold_RMS_ppm=final['RMS_ppm'],improvement_percent=gain,
        optimizer_success=opt['solver_success'],stop_reason=opt['stop_reason'],projected_gradient=opt.get('projected_polar_gradient_inf_scaled'),
        prior_iterations=opt['prior_callback_iterations'],continuation_iterations=opt['continuation_callback_iterations'],
        optimizer_seconds=opt['elapsed_optimizer_s'],continuation_seconds=opt['elapsed_continuation_s'],
        final_validation_seconds=sum(v['validation_wall_s'] for v in vals),pages=5,pdf=str(path),report_creation_seconds=time.perf_counter()-started)
    (R/'results/report_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary))
if __name__=='__main__':main()
