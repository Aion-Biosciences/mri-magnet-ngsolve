"""Create the final tables and scientific figure from completed integrations only."""
import os,json,csv,hashlib,datetime,time,zipfile,sys
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
os.environ['MPLCONFIGDIR']=os.path.join(os.environ.get('TEMP',os.path.dirname(__file__)),'codex-bandscan-mpl-20261026')
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager,ticker
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
def table(p):return list(csv.DictReader(Path(p).open(encoding='utf-8-sig')))
def nums(rows,key):return np.array([float(x[key]) for x in rows])
def savecsv(p,rows):
    with Path(p).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def main():
    start=time.perf_counter()
    cfg=read(ROOT/'config/analysis.json');inspection=read(ROOT/'config/inspection.json')
    res=ROOT/'results'
    names={
        'fine':'fine96x288_dz0p125_airtrace',
        'medium':'medium64x192_dz0p25_airtrace',
        'cart':'cart8x64_dz0p125_airtrace',
        'p3':'p3_L480_64x192_dz0p25_airtrace',
        'boundary':'p3_L960_64x192_dz0p25_airtrace'}
    cases={k:read(res/n/'summary.json') for k,n in names.items()}
    rows={k:[r for r in s['rows'] if r['variant']=='fine'] for k,s in cases.items()}
    v={k:nums(r,'band_volume_cm3') for k,r in rows.items()}
    fine=rows['fine'];h=nums(fine,'height_above_top_mm');B=nums(fine,'center_B_mT')
    assert len(h)==22 and np.array_equal(h,np.arange(8,51,2))
    axial=nums(table(res/names['fine']/'axial_coarser.csv'),'band_volume_cm3')
    angular=nums(table(res/names['fine']/'angular_coarser.csv'),'band_volume_cm3')
    errors={
      'medium_minus_fine':v['medium']-v['fine'],
      'cartesian_minus_polar':v['cart']-v['fine'],
      'axial_coarser_minus_fine':axial-v['fine'],
      'angular_coarser_minus_fine':angular-v['fine'],
      'p3_minus_p4_same_quadrature':v['p3']-v['medium'],
      'boundary960_minus480_p3_same_quadrature':v['boundary']-v['p3']}
    intspread=np.max(np.abs(np.array([errors[k] for k in list(errors)[:4]])),axis=0)
    out=[]
    for i,r in enumerate(fine):
        row={k:r[k] for k in ('height_above_top_mm','absolute_z_mm','center_B_mT','center_frequency_kHz','band_half_width_mT','lower_B_mT','upper_B_mT','band_includes_zero','band_volume_cm3','available_geometric_volume_cm3','band_fraction_of_available')}
        row['sphere_radius_mm']=15;row['magnet_top_mm']=27;row['physical_depth_mm']=80
        row['integration_observed_spread_cm3']=float(intspread[i]);row['integration_observed_spread_percent']=float(intspread[i]/v['fine'][i]*100)
        for k,d in errors.items():row[k+'_cm3']=float(d[i]);row[k+'_percent']=float(d[i]/v['fine'][i]*100)
        row['p3_L480_center_B_mT']=rows['p3'][i]['center_B_mT'];row['p3_L960_center_B_mT']=rows['boundary'][i]['center_B_mT']
        out.append(row)
    savecsv(ROOT/'resonance_volume_22points.csv',out)
    summary={
      'domain':cfg,'method':'Full 3D |B|, clipped moving sphere, all disconnected pockets; z-profile crossing interpolation and area-weighted disk integration',
      'source':inspection['source'],'primary':{'order':4,'DOF':1113497,'elements':104070,'outer_half_width_mm':480},
      'sphere_full_volume_mL':4*np.pi*15**3/3/1000,
      'max_of_22_sampled_heights':out[int(np.argmax(v['fine']))],
      'integration_max_observed_relative_spread_percent':float(max(intspread/v['fine'])*100),
      'integration_max_excluding_h48_percent':float(max((intspread/v['fine'])[h!=48])*100),
      'error_comparisons':{k:{'max_abs_cm3':float(max(abs(d))),'max_abs_percent_relative_to_primary':float(max(abs(d/v['fine']))*100),'height_of_max_relative_difference_mm':float(h[np.argmax(abs(d/v['fine']))])} for k,d in errors.items()},
      'timing_scope':'New saved-field loading, point evaluation and numerical integration only; no FEM forward solve, no optimization. Python startup/import and figures excluded from per-case total_s.',
      'case_timings':{k:{q:s[q] for q in ('tag','nr','na','dz_mm','points_sampled','load_s','field_evaluation_s','integration_s','total_s','peak_private_bytes','threads','BLAS_threads','priority')} for k,s in cases.items()},
      'not_rigorous_error_bound':True,'p_convergence_not_h_refinement':True,'boundary_comparison_includes_remeshing':True,
      'all_integration_processes_completed':True,'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    write(ROOT/'results/final_summary.json',summary)

    # Font comes from Windows; no font/environment install.
    fp=Path('C:/Windows/Fonts/meiryo.ttc')
    if fp.exists():font_manager.fontManager.addfont(str(fp));plt.rcParams['font.family']=font_manager.FontProperties(fname=fp).get_name()
    plt.rcParams.update({'font.size':11,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'white'})
    fig,ax=plt.subplots(2,1,figsize=(10.6,9.3),sharex=True,gridspec_kw={'height_ratios':[1.05,1.]})
    fig.subplots_adjust(top=.875,bottom=.20,left=.125,right=.96,hspace=.22)
    fig.suptitle('中心周波数 ±10 kHz に入る体積と中心磁束密度',x=.125,y=.97,ha='left',fontsize=19,fontweight='bold')
    fig.text(.125,.925,'42個の内側磁石・奥行き80 mm｜各中心から半径15 mmの球内、磁石上面より上の空気',fontsize=10.8,color='#45515d')
    for a in ax:
        a.axvspan(7,15,color='#e8ebef',zorder=0);a.grid(True,alpha=.2);a.set_xlim(7,51)
    ax[0].plot(h,v['fine'],'o-',lw=1.8,ms=5,color='#087e8b',label='全ての該当領域（離れた領域も含む）')
    ax[0].errorbar(h,v['fine'],yerr=intspread,fmt='none',ecolor='#183841',capsize=2,lw=.8,label='積分条件変更の観測差')
    ax[0].set_ylabel('共鳴帯域内の体積 [mL = cm³]');ax[0].set_ylim(0,max(v['fine'])*1.16)
    peak=int(np.argmax(v['fine']))
    ax[0].annotate(f"{h[peak]:.0f} mm: {v['fine'][peak]:.3f} mL\n22標本で最大",(h[peak],v['fine'][peak]),xytext=(32,1.38),arrowprops={'arrowstyle':'->','color':'#087e8b'},fontsize=11,color='#075d68')
    ax[0].legend(loc='upper left',frameon=False,fontsize=10)
    ax[1].semilogy(h,B,'o-',lw=1.8,ms=5,color='#df7b2e')
    ax[1].set_ylabel('中心の |B| [mT・対数目盛]');ax[1].set_xlabel('磁石の最高面からの高さ h [mm]（絶対座標 z = 27 + h）')
    ax[1].set_ylim(.018,350);ax[1].set_yticks([.03,.1,.3,1,3,10,30,100,300]);ax[1].yaxis.set_major_formatter(ticker.FormatStrFormatter('%g'))
    ax[1].set_xticks(h);ax[1].tick_params(axis='x',labelsize=9)
    k=int(np.flatnonzero(h==48)[0]);ax[1].annotate(f'48 mm: {B[k]:.5f} mT\n帯域が |B|=0 を含む',xy=(48,B[k]),xytext=(33,.065),arrowprops={'arrowstyle':'->','color':'#ad5115'},color='#8a4518',fontsize=10)
    fig.text(.125,.10,'灰色域：球の下部が上面で切り取られる。高さ16 mm以上では球全体（14.137 mL）が対象。',fontsize=9.6,color='#45515d')
    fig.text(.125,.073,'¹H: γ/(2π) = 42.577478461 MHz/T → ±10 kHz = ±0.234865952 mT（NIST 2022 CODATA）',fontsize=9.5,color='#45515d')
    fig.text(.125,.043,'4次要素・保存済み3D解。積分比較は誤差保証ではなく、FEM次数・外境界の感度はCSVと説明書に別記。',fontsize=9.5,color='#45515d')
    fig.savefig(ROOT/'figures/resonance_volume_and_center_field.png',dpi=190)
    fig.savefig(ROOT/'figures/resonance_volume_and_center_field.svg')
    plt.close(fig)

    p3rel=abs(errors['p3_minus_p4_same_quadrature']/v['fine'])*100
    bdrel=abs(errors['boundary960_minus480_p3_same_quadrature']/v['fine'])*100
    lines=['# 42個磁石・奥行き80 mm：中心周波数±10 kHzの体積評価','',
      '保存済みの固定3D解を後処理しました。新たな磁場求解・最適化・EC2利用はありません。',
      '', '## 定義', '',
      '- 実際の永久磁石の最高面は z=27.000 mm。中心軸は x=y=0。高さ h=8,10,…,50 mm の22点は、絶対座標 z=35,…,77 mm です。',
      '- 各中心を中心とする半径15 mmの**球**と z≥27 mm の共通部分だけを対象にします。磁石・鋼内部は含みません。中心につながらない該当領域も全て加算します。以前の楕円ROIは使いません。',
      '- 条件は | |B(x,y,z)| − |B(center)| | ≤ 0.234865951706 mT。成分値や各断面の平均ではなく、3成分のノルムと各高さの中心値を用います。',
      '- ¹Hの γ/(2π)=42.577478461 MHz/T（NIST 2022 CODATA）。±10 kHzは上記磁場半幅に対応します。 https://physics.nist.gov/cuu/pdf/wall_2022.pdf',
      '- 利用可能な幾何体積は h=8/10/12/14 mm で12.187285/13.089969/13.741326/14.091090 mL、h≥16 mmでは14.137167 mLです。CSVに各点の値と共鳴帯域の体積比を保存しました。',
      '', '## 結果', '', '| 上面からの高さ [mm] | 絶対z [mm] | 中心 |B| [mT] | 該当体積 [mL] |', '|---:|---:|---:|---:|']
    # Escape pipes in the header for Markdown.
    lines[-2]='| 上面からの高さ [mm] | 絶対z [mm] | 中心磁束密度ノルム [mT] | 該当体積 [mL] |'
    for r in out:lines.append(f"| {r['height_above_top_mm']:.0f} | {r['absolute_z_mm']:.0f} | {r['center_B_mT']:.6f} | {r['band_volume_cm3']:.6f} |")
    lines.extend(['',f"22標本の最大は h={h[peak]:.0f} mm、{v['fine'][peak]:.6f} mLです。連続高さ全体での最大を求めたものではありません。",'',
      'h=48 mmは中心場0.033016 mT（約1.40573 kHz）で、±10 kHz帯域がゼロを含みます。今回は有限球に限定したため体積も有限です。低磁場域であることを、高均一な非ゼロ磁場の存在やNMR装置としての適性と同一視しません。磁場方向の均一性や信号感度は今回の体積条件に含めていません。',
      '', '## 積分と精度', '',
      '横断円盤を面積重み付きに積分し、各鉛直線上の |B| の帯域交差を区分線形補間して、球の弦と上面で切った区間長を加算しました。格子点が帯域内に入るかだけを数えないため、薄い帯も交差として捉えます。非単調な場の複数区間を加算します。',
      '',
      '主計算は二乗半径のGauss積分96点×方位288点（27,648本）、鉛直間隔0.125 mm。32×96/0.5 mm、64×192/0.25 mm、鉛直・方位の間引き、独立した区分Cartesian積分12,288本/0.125 mmを比較しました。これは固定した保存済み場の積分収束で、有限要素解の精度検証とは別です。',
      f"積分条件間の最大観測差は {summary['integration_max_observed_relative_spread_percent']:.3f}%、h=48 mmを除く最大は {summary['integration_max_excluding_h48_percent']:.3f}%。これは厳密な誤差上限や統計的信頼区間ではありません。全22点の差をCSVに記録しています。",'',
      '上面直上0.0001 mmではNGSolve/Netgenの点探索が一部を磁石側に割り当てました。全積分線について上面+0.002/+0.004 mmが空気であることを確認し、空気側の上面値へ線形外挿しました。主計算のこの補正前後の最大体積差は0.006%未満。旧結果と失敗した保護チェックは削除していません。', '',
      '採用解はH1スカラーポテンシャル4次、1,113,497自由度、104,070四面体、外部境界±480 mm。新しいFEM求解はせず、保存済みの同一メッシュ3次解と、別メッシュの境界±960 mm・3次解も同じ64×192/0.25 mm積分で比較しました。前者は次数感度、後者は外部境界拡大と再メッシュを合わせた感度です。独立した細密hメッシュの今回追加求解はしていません。',
      f"次数差の最大相対体積差は {max(p3rel):.3f}%、境界拡大＋再メッシュ差は {max(bdrel):.3f}%（いずれも主計算体積で正規化）。低磁場のh=48 mmは中心値自体の差が相対的に大きく、特に注意が必要です。",'',
      '各FEM解の比較では、その解自身の中心場を帯域の中心として使用しました。したがって場の空間分布と中心基準値の変化の両方を反映します。積分領域を拡張する検査は、ユーザーが半径15 mmを指定したため行いません。',
      '', '## 材料・物理解釈', '',
      '元の42内側磁石＋2主磁石、深さ80 mm、保存済み角度と仮想強度、recoil μr=1.05、鋼の非線形BH則を維持しました。1.91 Tを超える領域では元モデルのvacuum_c1外挿を使用するという留保も残ります。実物N40で全ての強度係数が製造可能であることや、鋼の実測ロット特性を保証する結果ではありません。',
      '', '## 計算資源と範囲', '',
      '全てDeer、1 NGSolve/BLASスレッド、BELOW_NORMAL優先度、逐次実行。GPU・MPI・外部計算資源は使用していません。時間は保存メッシュ・解の読込、点探索／場評価、体積積分とローカル結果保存を含む各スクリプト内wall timeです。Python起動/import、既存FEM求解、図作成は各積分時間に含みません。',
      '', '| 新規後処理 | 時間 [s] | ピークprivate memory [GiB] |', '|---|---:|---:|'])
    for k,s in cases.items():lines.append(f"| {k} | {s['total_s']:.3f} | {s['peak_private_bytes']/1024**3:.3f} |")
    origpath=res/'fine96x288_dz0p125'/'summary.json'
    timing_note=(f"fine行は保存したプロファイルの上面補正・再積分（{cases['fine']['total_s']:.3f} s）。その前の主プロファイル生成＋積分は{read(origpath)['total_s']:.3f} sで、両者は別工程です。" if origpath.exists() else 'fine行は保存解からの新しい全プロファイル生成・積分時間です。')
    lines.extend(['',timing_note+'全試行の記録はlogs/progress.jsonlと各results/*/summary.jsonにあります。','',
      '## 成果と再実行', '',
      '- figures/resonance_volume_and_center_field.png：2パネル図。SVGも保存。',
      '- resonance_volume_22points.csv：22点、絶対高さ、中心場／周波数、体積、利用可能体積、積分／FEM感度。',
      '- results/final_summary.json、validation/：条件、検証、元ファイルハッシュ。',
      '- code/：読み取り専用の保存場評価、積分、単体試験、作図。',
      '', '元の保存解フォルダ：', '', str(inspection['source']), '',
      'NGSolve環境のPython（既存6.2.2608）で code/inspect_source.py --source <上記フォルダ> を実行し、config/inspection.jsonのsourceを実在するコピー先に設定します。出力先は各スクリプト位置の親フォルダで決まるため、再実行はこの成果一式を新しい専用フォルダへコピーして行ってください。既存結果名へは書き込みません。',
      '', '```text',
      'python -B code/test_integration.py',
      'python -B code/sphere_volume.py --nr 96 --na 288 --dz 0.125 --name fresh_fine',
      'python -B code/cartesian_volume.py --nx 8 --ny 64 --dz 0.125 --name fresh_cartesian',
      '```', '',
      '全工程を別フォルダで再現するには `python -B code/reproduce.py --source <元保存解フォルダ> --output <新しい未存在フォルダ>` を使用します。NGSolveのPythonにmatplotlibがない場合は `--report-python <作図用Python>` を追加できます。これは保存場の後処理だけを行います。', '',
      '新しい実行では最初から修正済みの空気側上面評価を使います。make_deliverables.pyはこの測定キャンペーンのケース名を参照する集計用で、別名で再実行した場合は名前の対応表を更新してください。大きなBnorm_T.npyは再生成可能な後処理キャッシュです。mesh.volとpotential.solは元フォルダに保持されており、この軽量配布ZIPには入りません。GitやLibraryへの元生データのバックアップを行ったものではありません。',
      '', '## 実行上の記録', '',
      '最初のCartesian試行は空気判定保護チェックで停止し、未完のまま保存しました。原因を調べた後、別名の試行で空気側評価を修正して完了しています。OS全体のCIMプロセス一覧照会はアクセスを取得できず未実行でしたが、今回起動した各計算の終了は実行セッションの終了コードで確認しています。許可を回避する操作は行っていません。',
      '', 'Library添付の成否は別途library_status.jsonを参照してください。ローカル成果の完成と転送成功は区別します。'])
    (ROOT/'README_ja.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    write(ROOT/'validation/deliverable_checks.json',{'rows':len(out),'heights_exact':True,'all_positive_finite_volumes':bool(np.all(np.isfinite(v['fine'])) and np.all(v['fine']>=0)),'all_volumes_within_sphere':bool(np.all(v['fine']<=nums(fine,'available_geometric_volume_cm3'))),'figure_generation_s':time.perf_counter()-start,'figures_need_visual_inspection':True})
    print(json.dumps({'peak_height_mm':float(h[peak]),'peak_volume_mL':float(v['fine'][peak]),'error_summary':summary['error_comparisons']},indent=2),flush=True)
if __name__=='__main__':main()
