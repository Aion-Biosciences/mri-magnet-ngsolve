"""Create human-readable and PDF reports solely from completed, saved results."""
import json,csv,textwrap,argparse
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(map(str,row))+' |' for row in rows])
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',default='depth60_boundary480_p4');args=ap.parse_args();tag=args.tag
    run=read(ROOT/'runs'/tag/'result.json');diag=read(ROOT/'results'/('diagnostics_'+tag)/'diagnostics.json')
    rows=read(ROOT/'results/run_comparison.json');solvers=read(ROOT/'results/solver_comparison.json');config=read(ROOT/'config/case3d.json')
    steel=read(ROOT/'figures'/tag/'steel_statistics.json');ft=read(ROOT/'figures'/tag/'timing.json')
    long=read(ROOT/'runs/depth180_diagnostic_p3/result.json');preserve=read(ROOT/'results/source_preservation.json')
    d=diag['central_section'];cmp=diag['cross_model_comparison'];old=cmp['2D'];vol=diag['volume_scan'];bc=cmp['3D_center_mT']
    p2d=old['p2p_mean_ppm_sampled'];sym=run['metrics']['symmetry'];tm=run['timing_s'];base='figures/'+tag+'/'
    meshrows=[[r['tag'],r['DOF'],f"{r['center_mT']:.6f}",f"{r['mean_mT']:.6f}",f"{r['CV_ppm']:.3f}",f"{r['total_s']:.2f}"] for r in rows if not r['unit_validation_only']]
    geometryrows=[[i+1,f'{x:.9f}',f'{z:.9f}',s,f'{a:.9f}',1] for i,(x,z,s,a) in enumerate(zip(config['centers_x_mm'],config['centers_z_mm'],config['sizes_mm'],config['angles_deg']))]
    vt=[[v['length_mm'],f"{v['mean_mT']:.6f}",f"{v['CV_ppm']:.1f}",f"{v['fixed_center_max_abs_ppm_sampled']:.0f}",f"{v['p2p_fixed_center_ppm_sampled']:.0f}",f"{v['band_volume_mm3']:.2f}"] for v in vol]
    lt=[[f"{v['tolerance_fixed_center_ppm']:.1f}",'中央断面から超過' if v['full_ellipse_supported_length_mm'] is None else v['full_ellipse_supported_length_mm'],v['centerline_supported_length_mm']] for v in diag['conditional_lengths']]
    # Group mutually exclusive measured categories, preserving the combined assembly/preconditioner bucket.
    groups=[('Python import',tm['imports']),('Geometry / mesh / volume check',sum(tm.get(k,0) for k in ['geometry_construction','mesh_generation','mesh_volume_checks','mesh_load'])),('FES / material / forms',tm['FES']+tm['material_and_forms']),('Nonlinear residual + line-search residuals',tm['nonlinear_residual']),('Tangent assembly + BDDC setup',tm['tangent_assembly_and_BDDC_setup']),('CG linear solves',tm['linear_solve']),('Basic ROI + depth/volume diagnostics',tm['ROI_and_diagnostics']),('Checkpoint / solution / diagnostic / status writes',sum(tm.get(k,0) for k in ['checkpoint_save','solution_save','diagnostic_output','status_output'])),('Other Python bookkeeping',tm['unattributed_python_bookkeeping'])]
    assert abs(sum(v for _,v in groups)-run['total_Python_entry_wall_s'])<1e-6
    tt=[[k,f'{v:.3f}',f"{100*v/run['total_Python_entry_wall_s']:.2f}%"] for k,v in groups]
    with (ROOT/'results/final_timing_grouped.csv').open('w',newline='',encoding='utf-8') as f:
        wr=csv.writer(f);wr.writerow(['exclusive_category','wall_s','percent']);wr.writerows(tt)
    md=f'''# 2D最終配置の有限奥行60 mm・3D評価

最新12変数の保存配置を固定し、全6磁石とヨークを奥行60 mmにした3D前進評価を完了した。**3D最適化は行っていない。**
中央磁場は **{bc:.4f} mT**、中央楕円ROIの平均は **{d['mean_T']*1000:.4f} mT**、平均基準RMS/CVは **{d['CV_ppm']:.2f} ppm**。
2Dの同一評価点による平均 **{old['mean_T']*1000:.4f} mT** に対して **{cmp['mean_change_percent']:.2f}%** の変化があり、2D性能をそのまま有限長3Dへ移せない。
ROI全断面の均一性は中央面ですでに低下し、奥行端へ向かう平均磁場ドリフトも大きい。「60 mmあれば十分」という合否は、用途の許容偏差・必要なROI体積が未指定なので断定しない。

## 条件と再現元

原本: `A60_stage2_angle_x_height12_ROI10x2_opt30_20261022` の `accepted_030` と独立 `final_cold` 解。
原本は30反復上限で終了しており、大域的最適や収束達成は主張していない。
横位置・高さ・角度は保存精度のまま固定。中心磁石なし。角度は+xから+z向きを正とし、本体と磁化が一緒に回転する。

{table(['左から','x mm','z mm','正方形辺長 mm','角度 deg','N40強度比'],geometryrows)}

主磁石、ヨークは従来A60。全固体のy範囲は−30..30 mm。
全磁石μr=1.05、Br={config['Br_T']:.12f} T。元の非線形45#鋼H(B)とその表外延長を維持。
固定ROIは中心(x,z)=(0,18) mm、全幅10×厚2 mmの楕円。ROIは移動せず、平均磁場下限なし、一次傾斜除去なし。

## 2Dと3D中央断面

{table(['項目','2D無限奥行','3D奥行60 mm'],[
['中心 |B| mT',f"{cmp['2D_center_mT']:.6f}",f'{bc:.6f}'],
['楕円面積平均 |B| mT',f"{old['mean_T']*1000:.6f}",f"{d['mean_T']*1000:.6f}"],
['平均基準RMS/CV ppm',f"{old['CV_ppm']:.3f}",f"{d['CV_ppm']:.3f}"],
['平均基準p2p ppm（標本）',f'{p2d:.1f}',f"{d['p2p_mean_ppm_sampled']:.1f}"]])}

上表の2D/3D RMSと平均は同じ面積重み付き30×144点から比較。3Dの極値には追加の楕円境界点を含むため、2Dとp2pの極値探索点は完全一致ではない。
中心ベクトル Bx,By,Bz = **{np.array(diag['center_Bxyz_T'])*1000} mT**。
固定中心基準最大偏差は {d['fixed_center_max_abs_ppm_sampled']:.0f} ppm、中心方向からの最大角度差は {d['angle_from_fixed_center_max_deg_sampled']:.3f}°。
RMSは平均的なばらつき、p2pは最大値−最小値であり、同じ数値ではない。
今回の中央断面の変化は数値・境界感度より大きいが、2Dから3Dへ最適化し直した場合の改善量は未計算。

## 奥行と均一領域

全表でppm・±5 kHz・磁場方向の基準は3Dの **B(0,0,18 mm)** に固定する。
各断面のCVはその断面平均を使うが、断面平均の奥行ドリフトも別に保存しており、再正規化で端部低下を隠していない。
下表は中心を挟む楕円柱全体の体積統計。中央断面統計とは異なる。

{table(['全奥行 mm','体積平均 mT','体積CV ppm','固定中心最大偏差 ppm','固定中心p2p ppm','±5kHz内体積 mm³（概算）'],vt)}

±5 kHzは¹Hの42.57747892 MHz/Tを使い、固定中心磁場に対する±0.11743 mTの帯とした。
帯内体積は全標本の重み付き体積で、連結領域の体積ではない。閾値境界の離散化誤差を含む。
奥行刻み0.5→1 mmの比較で、体積CV差の最大は {max(abs(v['half_depth_density_CV_change_ppm']) for v in vol):.3f} ppm、帯内体積差の最大は {max(abs(v['half_depth_density_band_volume_change_mm3']) for v in vol):.3f} mm³。

{table(['固定中心からの許容偏差 ppm','楕円断面全体を含む全長 mm','中心線だけの全長 mm'],lt)}

上表は許容値を仮定した対応表で、ユーザーの合格条件ではない。片側0.5 mm刻みの標本判定で、連続領域の厳密な保証ではない。
±5kHz基準で中心線だけの長さが得られても、楕円断面全体の均一性を意味しない。
By、方向差、断面平均ドリフトは `results/diagnostics_{tag}/depth_profile_refined.csv` に保存。

## メッシュ・境界・物理整合の確認

{table(['run','DOF','中心 mT','中央平均 mT','中央CV ppm','総時間 s'],meshrows)}

表のCVは基本20×96点、上の採用値は30×144点。基準解の積分密度によるCV差は {run['metrics']['central_ROI_quadrature_RMS_change_ppm']:.4f} ppm。
p2からp3、細密p3、p4の比較で粗メッシュの誤差を確認し、p4を採用。
外境界±160→240→480 mmの変更には独立再メッシュ差も含む。最終2境界の差は平均約0.0334 mT、CV約14.0 ppm。
これは検証範囲の感度であり、全誤差の厳密な上界ではない。桁数は追跡用で、表示桁すべての物理精度を主張しない。

奥行180 mmの単発診断は中央平均 **{long['metrics']['central_section']['mean_T']*1000:.4f} mT**、CV **{long['metrics']['central_section']['CV_ppm']:.2f} ppm**。
長い奥行で2D値へ近づくかを確認する補助ケースであり、180 mmの完成設計や同精度のp4検証ではない。

無電流全領域H1スカラーポテンシャルを使用。2DのAyを3Dへ単純流用していない。
材料逆関数・NGSolve AD・状態接線差分を確認。単一μr=1直方体を独立表面磁荷積分と照合し、細密化後の7点最大ベクトル差は0.952%、中央差は0.343%。これは単体検証だけのμr=1で、本モデルはμr=1.05。
最終代数残差は {run['nonlinear_residual']:.3e}、Newton {run['Newton_updates']}更新、CG合計 {run['Krylov_iterations']}反復。
y反射の5点ベクトル相対差は {sym['relative_vector_L2']*100:.5f}%、中心Byは {diag['center_Bxyz_T'][1]*1e6:.4f} µT。有限メッシュ非対称性を含む。
閉空気箱での標本磁束収支比 |net|/absolute は {diag['flux_box']['relative_net_flux']:.3e}。H1勾配場は局所H(div)適合ではなく、これは補助診断である。

鋼は四面体重心 {steel['samples']}点を評価。最大標本|B|={steel['max_sample_B_T']:.5f} T、B-H表上限={steel['table_max_B_T']} T。
表外は {steel['samples_above_table']}点、体積重み付き割合は約 {100*steel['volume_fraction_above_table_estimate']:.5f}%。角部の数学的最大値や、広域飽和の認定ではない。
材料曲線は購入鋼の測定値ではなく、実物評価には材料・磁石製造差の確認が必要。

## 時間・RAM・高速化

基準解はDeer、NGSolve8スレッド、BLAS1、BELOW_NORMAL、ゼロポテンシャルからのコールドスタート。
固定形状のためメッシュ変形は0回、3D随伴・形状微分・最適化は未実施。

{table(['重複しない計時区分','wall秒','割合'],tt)}

総時間 **{run['total_Python_entry_wall_s']:.3f}秒**。ピークresident {run['memory']['peak_working_set_bytes']/1024**3:.3f} GiB、private commit {run['memory']['peak_private_commit_bytes']/1024**3:.3f} GiB。
計時開始はPython最初の文。import、基本ROI診断、保存を含み、OS側のPython起動と最後の小さなJSON書込みは含めない。
接線組立とBDDC前処理更新はNGSolve内部で同時実行されるため合算で記録。
別工程の密な保存解診断は {diag['total_before_save_s']:.2f}秒、分布図用場評価 {ft['field_grid_evaluation_s']:.2f}秒、図構成 {ft['figure_construction_s']:.2f}秒、図・データ保存 {ft['figure_and_data_save_s']:.2f}秒。

同一194889自由度のコールド前進比較は、直接解法 **{solvers['direct_total_s']:.3f}秒** → BDDC-CG **{solvers['BDDC_CG_total_s']:.3f}秒**、全体 **{solvers['total_speedup']:.2f}倍**。
同一ROIの最大ベクトル差 {solvers['max_ROI_vector_abs_difference_T']:.3e} T、相対L2差 {solvers['ROI_vector_relative_L2_difference']:.3e}、CV差 {solvers['CV_abs_difference_ppm']:.3e} ppm。
両者の要求非線形許容値は1e-11/1e-12だが、到達残差は双方約1.12e-13。物理・メッシュ・評価点は同じ。
各1回の測定で、統計的なベンチマークではない。他作業のCPU使用をログに記録し、専有環境とは主張しない。

次の優先順位は、(1)反復前処理の再利用と初期解再利用、(2)スカラー目的に対する3D随伴1回＋形状微分の縮約、(3)非線形要素計算・接線作用の行列フリー化、(4)GPU/MPI実装の同精度検証。
12変数の中央差分なら1勾配に24回の追加前進評価が必要になるため、旧2D実装の全状態接線を無条件に移植しない。
この前進時間だけから3D最適化全体やA100の速度は断定できない。3D随伴と形状微分の実測は今後必要。
GPUの行列フリーH1公式例は存在するが、本BH接線・前処理・FP64・転送を含む本モデルの検証ではない。
Deerの現NGSolveはCUDA/MPI無効、`ngsolve.gpu` backendはhost。今回GPU/MPIは使用していない。追加導入・Lambda起動・外部転送はゼロ。

## 保存物と再実行

* `config/case3d.json`: 精密な固定条件、元設定、ROI、材料。
* `code/`: 3D形状、材料逆関数、非線形求解、保存解評価、図、集計。
* `runs/{tag}/`: 採用するmesh/potential、Newton/CG/メモリログ、モデルと計時。
* `results/`: メッシュ・ソルバー・時間比較、密な深さ/体積CSV、原本ハッシュ検証。
* `figures/{tag}/`: 全体|B|、ROI絶対値とppm、奥行分布、均一性/方向、3D配置、PDF。
* `METHOD.md`: 方程式、接線、積分定義、制限、公式参考。
* `3D_evaluation_report.pdf`: 主要結果と分布図。

原本 {preserve['original_files_checked']}ファイルのハッシュ一致、コピー7ファイルの一致を確認。原本・repoを変更せず、commit/pushなし。
失敗した起動API呼出しと、DOF上限で求解前に止めた単体試験のログも保持。現在の主計算を妨げる権限・接続ブロッカーはない。
6種類のPNGとPDF作成元ページ画像は実表示確認済み。PDFは9ページとして保存・構造確認した。
Windows.Data.Pdfによる独立レンダリングの追加確認は、PowerShellのスクリプト実行ポリシーで拒否されたため未実施。ポリシー変更や別の起動方法による迂回は行っていない。
`reproduction_bundle.zip` はコード・入力・集計・図・採用3D解と比較用2D冷スタート解を含む。補助runの重複mesh/solution/checkpointはZIPから除外し、このフォルダ内の原本は保持する。

Python 3.11.9 / NGSolve・Netgen 6.2.2608 / NumPy 2.4.6 / SciPy 1.17.1。
このディレクトリで、既存の環境を使い、一意な新tagへ再実行する:

```powershell
& 'C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe' -B -u -X utf8 code/evaluate3d.py --tag verification_new --scale 1.5 --order 4 --extent 480 --linear bddc --tolerance 1e-12 --max-dof 600000
& 'C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe' -B -u -X utf8 code/analyze_saved3d.py --tag verification_new
& 'C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe' -B -u -X utf8 code/plot_saved3d.py --tag verification_new
```

既存tagは上書きしない。再現環境の違いでメッシュや最終桁は変わり得る。保存mesh/potentialを使う後処理と、新しいコールド求解を区別する。
前進評価はこのフォルダ内の入力だけで動く。`collect_evidence.py` の原本全体保全チェックだけはDeerの元フォルダと先行調査のbaselineを参照する。
'''
    (ROOT/'README.md').write_text(md,encoding='utf-8')
    # English printable companion; figures are the already verified saved images.
    pages=[]
    def page(title,lines):
        fig=plt.figure(figsize=(8.27,11.69));fig.text(.08,.95,title,fontsize=16,weight='bold',va='top');y=.90
        for line in lines:
            wrapped=textwrap.wrap(line,92) or ['']
            for part in wrapped:fig.text(.08,y,part,fontsize=9.6,va='top');y-=.022
            y-=.009
        pages.append(fig)
    page('Fixed 2D design evaluated in 3D: 60 mm depth',[
        f'Fixed accepted_030 design; no 3D optimization. N40 mur=1.05; original nonlinear steel. All six magnets and yoke extruded through y=-30..30 mm.',
        f'Center: {bc:.6f} mT. Central ellipse mean: {d["mean_T"]*1000:.6f} mT. Mean-based CV: {d["CV_ppm"]:.2f} ppm. Mean-based sampled p2p: {d["p2p_mean_ppm_sampled"]:.0f} ppm.',
        f'Planar same-point reference: mean {old["mean_T"]*1000:.6f} mT, CV {old["CV_ppm"]:.2f} ppm. Finite-depth mean change: {cmp["mean_change_percent"]:.2f}%. The 2D performance cannot be transferred unchanged.',
        'ROI: fixed ellipse 10 x 2 mm at (x,z)=(0,18) mm. No linear trend removed; no physical minimum mean-field constraint. All center deviations use the single B(0,0,18) reference.',
        'The accepted uniform depth depends on an application tolerance that has not been provided. Centerline tolerance is not the same as a full-ellipse or volume tolerance.',
        f'DOF={run["DOF"]}; Newton updates={run["Newton_updates"]}; total CG iterations={run["Krylov_iterations"]}; final algebraic relative residual={run["nonlinear_residual"]:.3e}.',
        f'Cold forward + basic diagnostics/saving: {run["total_Python_entry_wall_s"]:.2f} s. Peak resident {run["memory"]["peak_working_set_bytes"]/1024**3:.2f} GiB; private commit {run["memory"]["peak_private_commit_bytes"]/1024**3:.2f} GiB. 8 CPU threads, BLAS1; GPU/MPI not used.',
        f'Independent longer-depth diagnostic (180 mm): central mean {long["metrics"]["central_section"]["mean_T"]*1000:.4f} mT, CV {long["metrics"]["central_section"]["CV_ppm"]:.1f} ppm. This diagnostic uses p3 and is not a fully refined replacement design.',
        'Detailed Japanese report: README.md. Formulation, normalization, limitations and official references: METHOD.md. Raw results, conditions, code and hashes remain alongside this PDF.' ])
    page('Accuracy and measured CPU performance',[
        'Current-free scalar potential H=-grad(phi). Steel B(H) is the controlled inverse of the original H(B), not a replacement material. Permanent-magnet recoil is B=mu0*1.05*H+Br.',
        'p2/p3/refined-p3/p4 and exterior half-extents 160/240/480 mm were evaluated. Last boundary/remesh change: mean about 0.0334 mT and CV 14.0 ppm. This is observed sensitivity, not a strict continuum error bound.',
        f'Central quadrature density CV change: {run["metrics"]["central_ROI_quadrature_RMS_change_ppm"]:.3f} ppm. Reflection relative vector discrepancy: {sym["relative_vector_L2"]:.3e}. Sampled closed-box flux balance ratio: {diag["flux_box"]["relative_net_flux"]:.3e}.',
        f'Steel centroid samples: max {steel["max_sample_B_T"]:.5f} T; table limit 1.91 T; volume-weighted table-tail fraction {100*steel["volume_fraction_above_table_estimate"]:.5f}%. Corner supremum and actual purchased-lot behavior are not certified.',
        f'Same-mesh cold comparison: direct {solvers["direct_total_s"]:.2f} s vs BDDC-CG {solvers["BDDC_CG_total_s"]:.2f} s, {solvers["total_speedup"]:.2f}x measured. ROI relative vector difference {solvers["ROI_vector_relative_L2_difference"]:.3e}. Single measurements with recorded background load.',
        'Final run exclusive timing (seconds): '+ '; '.join(f'{k}: {v:.2f}' for k,v in groups),
        'BDDC setup is inside tangent assembly, so those terms are reported together. Dense field figures are separate from the forward timing. No 3D objective adjoint or shape gradient was timed.',
        'Next priorities: iterative preconditioner/state reuse; a validated scalar-objective adjoint and shape contractions; nonlinear matrix-free kernels; then GPU/MPI with identical residual and field accuracy. A100 or full optimization speedup is not measured.' ])
    fig=plt.figure(figsize=(8.27,11.69));ax=fig.add_axes([.07,.52,.86,.40]);ax.axis('off')
    ax.set_title('Elliptic-cylinder volume statistics',loc='left',fontsize=14,pad=18)
    t=ax.table(cellText=[[v[0],v[1],v[2],v[3],v[5]] for v in vt],colLabels=['Length\nmm','Mean\nmT','CV\nppm','Max center\ndeviation ppm','In-band\nvolume mm3'],loc='center',cellLoc='center');t.auto_set_font_size(False);t.set_fontsize(9);t.scale(1,2)
    fig.text(.08,.44,'Proton +/-5 kHz about the fixed center; total sampled in-band volume,\nnot a connected-volume guarantee. No application pass/fail is assumed.',fontsize=10)
    fig.text(.08,.37,'Conditional centered depth: whole ellipse vs centerline',fontsize=13,weight='bold')
    ax=fig.add_axes([.08,.10,.84,.23]);ax.axis('off');t=ax.table(cellText=[[f"{v['tolerance_fixed_center_ppm']:.1f}",'-' if v['full_ellipse_supported_length_mm'] is None else v['full_ellipse_supported_length_mm'],v['centerline_supported_length_mm']] for v in diag['conditional_lengths']],colLabels=['Tolerance ppm','Full ellipse length mm','Centerline length mm'],loc='center');t.auto_set_font_size(False);t.set_fontsize(9);t.scale(1,1.7);pages.append(fig)
    page_images=ROOT/'figures/report_pages';page_images.mkdir(exist_ok=True)
    with PdfPages(ROOT/'3D_evaluation_report.pdf') as pdf:
        for i,fig in enumerate(pages):
            fig.savefig(page_images/f'page_{i+1:02d}.png',dpi=140);pdf.savefig(fig);plt.close(fig)
        for name in ['geometry_3d','field_y0','ROI_absolute_y0','ROI_ppm_y0','depth_field','uniformity_and_direction']:
            im=plt.imread(ROOT/base/(name+'.png'));fig,ax=plt.subplots(figsize=(11.69,8.27));ax.imshow(im);ax.axis('off');fig.tight_layout();pdf.savefig(fig);plt.close(fig)
        page_count=pdf.get_pagecount()
    (ROOT/'results/report_pdf_structure.json').write_text(json.dumps({'pages':page_count,'text_page_source_previews':'figures/report_pages','figure_pages_source':base,'generated_by':'matplotlib PdfPages'},indent=2)+'\n')
    print(json.dumps({'README':str(ROOT/'README.md'),'PDF':str(ROOT/'3D_evaluation_report.pdf'),'center_mT':bc,'mean_mT':d['mean_T']*1000,'CV_ppm':d['CV_ppm']},indent=2))
if __name__=='__main__':main()
