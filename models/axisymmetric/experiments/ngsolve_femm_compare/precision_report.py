"""Assemble transparent recovery, error-budget and adjoint evidence."""
from pathlib import Path
import json,base64,html,csv,time
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator,FixedFormatter,NullFormatter
import axisym as a
B=a.BASE;O=B/'deliverables';R=B/'recovery';A=B/'adjoint'
load=lambda p:json.loads(Path(p).read_text())
sweep=load(R/'sweep.json');summary=[];native=[]
for tag in dict.fromkeys(x['tag'] for x in sweep):
    rows=[x for x in sweep if x['tag']==tag and x['degree'] in (6,8)]
    summary.append({'tag':tag,'max_residual_diff_rms_ppm':max(x['residual_diff_rms_ppm'] for x in rows),'metric_range_ppm':[min(x['rms_ppm'] for x in rows),max(x['rms_ppm'] for x in rows)],'default':load(R/tag/'result.json')})

tags=['femm_steel_graded_L3840_h0.125_n7_H40','femm_steel_iabc_L192_h0.25_n7_H25']
for tag in tags:
    H=25 if tag.endswith('H25') else 40;d=np.genfromtxt(B/f'inputs/D80_H{H}_flat/femm_192.csv',names=True,delimiter=',');w=d['weight_mm3'];w=w/w.sum();source=load(B/'diagnosis'/tag/'result.json');C=source['metrics']['center_T'];f0=np.load(B/'diagnosis'/tag/'field.npz')
    refp=B/'results'/('D80_H40_flat_finite_L3.84_h0.25' if H==40 else 'D80_H25_flat_corrected_baseline_h0.25');ref=np.load(refp/'field_192.npz');mref=load(refp/'result.json')['metrics']['192']
    for sm in ['on','off']:
        f=np.genfromtxt(R/tag/f'native_smooth_{sm}.csv',names=True,delimiter=',');met,res=a.fit_metrics(d,f['Br_T'],f['Bz_T'],C,H)
        native.append({'tag':tag,'smooth':sm,'normalization':'same saved native smooth-on center for on/off isolation',**met,'residual_diff_rms_ppm':float(np.sqrt(w@(res-ref['residual_ppm'])**2)),'repeat_max_Br_difference_T':float(abs(f['Br_T']-f0['Br_T']).max()) if sm=='on' else None,'repeat_max_Bz_difference_T':float(abs(f['Bz_T']-f0['Bz_T']).max()) if sm=='on' else None})
(O/'recovery_precision_summary.json').write_text(json.dumps({'sweeps':summary,'native_smoothing':native,'definition':'Native objective and independent harmonic recovery are separately retained. Harmonic fitting uses FEMM nodal flux only; no NGSolve values enter the fit.','basis':'u_rr+3u_r/r+u_zz=0; psi=2*pi*r^2*u; analytic Br=-r*u_z, Bz=2u+r*u_r','verification':'Independent analytic-cylinder test recovered field maximum error <0.002ppm; polynomial reproduction and divB/curlB tests passed.','source_recovery':'FEMM FemmviewDoc.cpp GetElementB/GetNodalB/GetPointB: elemental B, inverse-distance patch average, linear interpolation. This explains high-frequency first-order readback error, while remaining smooth differences reflect PDE discretization and fit sensitivity.'},indent=2))

plt.rcParams.update({'font.size':10,'axes.grid':True,'grid.alpha':.15})
fig,axs=plt.subplots(2,2,figsize=(13,9),layout='constrained')
for j,tag in enumerate(tags):
    H=25 if tag.endswith('H25') else 40;d=np.genfromtxt(B/f'inputs/D80_H{H}_flat/femm_192.csv',names=True,delimiter=',');refp=B/'results'/('D80_H40_flat_finite_L3.84_h0.25' if H==40 else 'D80_H25_flat_corrected_baseline_h0.25');ref=np.load(refp/'field_192.npz');raw=np.load(B/'diagnosis'/tag/'field.npz');rec=np.load(R/tag/'recovered_192.npz');w=d['weight_mm3'];w/=w.sum()
    for i,(f,label,lim) in enumerate([(raw,'Native FEMM smoothing',150),(rec,'Independent harmonic recovery',5)]):
        err=f['residual_ppm']-ref['residual_ppm'];ax=axs[i,j];sc=ax.scatter(d['r_mm'],d['z_mm']-H,c=err,s=2,cmap='coolwarm',vmin=-lim,vmax=lim,rasterized=True);fig.colorbar(sc,ax=ax,label='Residual difference (ppm)');ax.set(xlabel='r (mm)',ylabel='z - H (mm)',title=f'D80 / H{H}: {label}\nweighted RMS difference {np.sqrt(w@err**2):.3f} ppm')
fig.suptitle('Same 36,864 physical points and volume weights; each field retains its own center normalization',fontsize=12);fig.savefig(O/'recovery_difference_maps.png',dpi=170);plt.close(fig)

tv=load(A/'taylor_validation.json');fig,axs=plt.subplots(2,2,figsize=(13,9),layout='constrained')
for name in ['random_0','random_1','random_2']:
    rs=[r for r in tv['rows'] if r['direction']==name];axs[0,0].loglog([r['step_mm'] for r in rs],[r['J']['taylor_remainder'] for r in rs],'o-',label=name)
axs[0,0].set(xlabel='Perturbation (mm)',ylabel='First-order Taylor remainder',title='Nonlinear objective: second-order remainder');axs[0,0].legend()
axs[0,0].xaxis.set_major_locator(FixedLocator([.00125,.0025,.005,.01,.02]));axs[0,0].xaxis.set_major_formatter(FixedFormatter(['0.00125','0.0025','0.005','0.01','0.02']));axs[0,0].xaxis.set_minor_formatter(NullFormatter())
rs=[r for r in tv['rows'] if r['direction'].startswith('coordinate')];axs[0,1].semilogy(range(10),[r['J']['relative_error'] for r in rs],'o-',label='Objective');axs[0,1].semilogy(range(10),[r['center_T']['relative_error'] for r in rs],'o-',label='Center');axs[0,1].semilogy(range(10),[r['gradient_T_m']['relative_error'] for r in rs],'o-',label='Gradient constraint');axs[0,1].set(xlabel='Native coefficient index',ylabel='Relative directional error',title='Every coefficient checked by central difference');axs[0,1].legend()
opt=load(A/'optimization_adjoint.json');profile=np.genfromtxt(B/'inputs/D80_H25_adjoint_candidate/profile.csv',names=True,delimiter=',')
axs[1,0].plot(profile['r_mm'],profile['front_z_mm'],label='Six-step candidate');axs[1,0].axhline(0,c='gray',ls='--',label='Flat seed');axs[1,0].axhline(-5,c='black',label='Fixed back');axs[1,0].set(xlabel='r (mm)',ylabel='z (mm)',title='Exact 49-vertex piecewise-linear face');axs[1,0].legend()
for method in ['adjoint','fd']:
    p=A/f'optimization_{method}.json'
    if p.exists():
        oo=load(p);axs[1,1].plot(range(7),[tv['base']['rms_ppm']]+[r['rms_ppm'] for r in oo['history']],'o-' if method=='adjoint' else 'x--',label=method)
axs[1,1].axhline(100,c='black',ls='--',label='100ppm target');axs[1,1].set(xlabel='Limited SLSQP iteration',ylabel='RMS (ppm)',title='Same model and bounded six-step experiment');axs[1,1].legend();fig.savefig(O/'adjoint_validation_and_candidate.png',dpi=170);plt.close(fig)

budget={'status':'empirical numerical working budget, not a rigorous confidence bound or material-data uncertainty','target_ppm':100,'working_margin_ppm':5,'acceptance':'P+5 <=100 only after independent candidate remeshing and domain checks; near-threshold candidates require stronger verification. A native FEMM100ppm pass is a separate claim and is not inferred from harmonic recovery.','components_ppm':{'NG_spatial_discretization':1.,'far_domain':.05,'nonlinear_solver':.01,'ROI_quadrature':.01,'cross_solver_smooth_discrepancy_and_recovery':3.,'center_normalization_at_100ppm':.1},'basis':{'NG_flat_h1p3_to_fine_metric_ppm':.241904,'NG_flat_fine_mesh_change_ppm':.000185,'NG_flat_domain_L3_84_to7_68_metric_ppm':.004327,'FEMM_H25_harmonic_max_over_windows_degrees_ppm':2.349712,'FEMM_H40_fine_harmonic_max_ppm':.65637,'analytic_recovery_test_bound_ppm':.002,'center_error_effect':'A600ppm relative center error changes a100ppm metric by about0.06ppm; center offsets remain separately reported.'},'not_covered':['measurement uncertainty in B-H/Hc/mur','manufacturing tolerances','zero-thickness topology change','global optimality','native FEMM pointwise readback for the new candidate']}
(O/'NUMERICAL_ERROR_BUDGET.json').write_text(json.dumps(budget,indent=2))
checks={k:max(r[k]['relative_error'] for r in tv['rows']) for k in ['J','center_T','gradient_T_m']};orders={}
for n in ['random_0','random_1','random_2']:
    rr=[r['J']['taylor_remainder'] for r in tv['rows'] if r['direction']==n];orders[n]=(np.log(np.array(rr[:-1])/rr[1:])/np.log(2)).tolist()
remesh=load(A/'candidate_remesh_validation.json');refined=load(A/'refined_gradient.json') if (A/'refined_gradient.json').exists() else None
metrics=[{'L_m':x['L_m'],'h':x['h_factor'],'order':x['order'],**x['metrics']['192'],'wall_s':x['times_s']['wall'],'n24_minus_n192_ppm':x['metrics']['24']['rms_ppm']-x['metrics']['192']['rms_ppm']} for x in remesh['runs']]
cf=np.load(B/'results/D80_H25_candidate_remesh_L3.84_h0.25_p4/field_192.npz');fig,axs=plt.subplots(1,2,figsize=(13,5),layout='constrained')
for ax,key,scale,label,cmap in [(axs[0],'Bmag_T',1000,'|B| (mT)','viridis'),(axs[1],'residual_ppm',1,'Affine residual (ppm)','coolwarm')]:
    sc=ax.scatter(cf['r_mm'],cf['z_mm']-25,c=cf[key]*scale,s=3,cmap=cmap,rasterized=True);fig.colorbar(sc,ax=ax,label=label);ax.set(xlabel='r (mm)',ylabel='z - 25 mm (mm)')
axs[0].set_title('D80 / H25: independently remeshed candidate');axs[1].set_title('RMS 82.696 ppm; maximum absolute residual 336.823 ppm');fig.savefig(O/'candidate_roi_field.png',dpi=170);plt.close(fig)
final={'directional_max_relative_errors':checks,'taylor_observed_orders':orders,'tolerance_gradient_relative_norm_change':float(np.linalg.norm(np.array(tv['gradient']['J'])-tv['tight_tolerance']['gradient']['J'])/np.linalg.norm(tv['gradient']['J'])),'point_evaluator_relative_error':tv['point_evaluator_relative_error'],'candidate_remesh':metrics,'candidate':opt,'refined_gradient':refined}
if refined:final['gradient_mesh_relative_norm_change']=float(np.linalg.norm(np.array(tv['gradient']['J'])-refined['gradient']['J'])/np.linalg.norm(refined['gradient']['J']))
if (A/'optimization_fd.json').exists():
    fd=load(A/'optimization_fd.json');final['finite_difference_optimization']=fd;final['limited_optimization_time_ratio_fd_over_adjoint']=fd['wall_s']/opt['wall_s'];final['final_parameter_max_difference_mm']=float(np.max(abs(np.array(fd['p_mm'])-opt['p_mm'])))
    final['timing_comparison']=[{'method':x['method'],'setup_s':x['setup_s'],'wall_s':x['wall_s'],'forward_evaluations':len(x['calls']),'gradient_evaluations':len(x['gradient_calls']),'gradient_median_s':float(np.median([g['time_s'] for g in x['gradient_calls']])),'gradient_min_s':min(g['time_s'] for g in x['gradient_calls']),'gradient_max_s':max(g['time_s'] for g in x['gradient_calls'])} for x in [opt,fd]]
(O/'ADJOINT_SMALL_OPTIMIZATION_RESULT.json').write_text(json.dumps(final,indent=2))

def table(rows,columns):return '<table><tr>'+''.join(f'<th>{label}</th>' for key,label in columns)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[key]:.7g}' if isinstance(r[key],(float,int)) else str(r[key]))+'</td>' for key,label in columns)+'</tr>' for r in rows)+'</table>'
def img(name):return '<img src="data:image/png;base64,'+base64.b64encode((O/name).read_bytes()).decode()+'">'
head='<!doctype html><html lang="ja"><meta charset="utf-8"><title>NGSolve / FEMM 精度・随伴検証</title><style>body{font-family:Segoe UI,Meiryo,sans-serif;max-width:1250px;margin:35px auto;line-height:1.7;padding:0 22px;color:#19313d}h1,h2{color:#185c73}table{border-collapse:collapse;width:100%;font-size:14px;margin:20px 0}td,th{border:1px solid #b7c8ce;padding:7px;text-align:right}th{background:#eaf2f4}img{max-width:100%}.key{background:#e8f5ef;padding:18px}details{margin-top:40px}</style><body>'
doc=head+'<h1>残差差の原因分離と非線形随伴の検証</h1><p>Deer / NGSolve6.2.2608 / 独立プロジェクト C:\\dev\\ngsolve_femm_compare。今回の段階では FEMM の新規 PDE 解析を行わず、保存解の読み取り専用 CLI を使った。既存 FEMM・ClassE 環境と実行中最適化は変更していない。</p>'
doc+='<p class="key">保存ポテンシャルから空気中の方程式を満たす場を独立回復すると、H40 の残差分布差は38.18→0.245 ppm、H25 は65.08→2.172 ppm。非線形随伴の全10係数・3方向 Taylor 検証を通過し、6反復の小規模試行で約82.7 ppm の候補を得た。元の FEMM 目的関数を回復値へ置換していない。</p>'
doc+='<h2>境界問題の適用範囲</h2><p>旧 H7、H17、H25、D80/H40 の代表 initial/best 保存モデルで、同心半円環に external フラグを付け、外周 A=0、周期接続なしという同じ構成を実ファイルで確認した。D50系は Ri60/Ro120 mm、D80/H40 は Ri96/Ro192 mm。どちらも外部環の相対透磁率は8→2となり、開境界とは異なる物理問題である。旧形状は幾何データとして再利用できるが、旧100 ppm判定を開境界での合格と扱えない。場の変化率は形状ごとに異なり、H7/H17へ他形状の変化率を流用しない。新 D80/H25 IABC 保存モデルには旧 external フラグがない。</p>'
doc+='<h2>磁場回復と平滑化の分離</h2><p>FEMM ソースの要素磁場→距離逆数による節点パッチ平均→要素内線形補間を確認。保存された ψ=2πr²u を、u_rr+3u_r/r+u_zz=0 を満たす正則多項式へ最小二乗フィットした。NGSolve の値はフィットに一切使用しない。次数4/6/8/10、半径6/8/10/12 mm、高さ半幅3/4/6/7 mm、u/ψの重みを比較した。下表の代表値は事前に固定した次数6・半径8 mm・高さ半幅4 mm・u重み。次数6/8全条件の最大差はH40細密0.66 ppm、H25約2.35 ppm。解析円柱による別試験では回復誤差0.002 ppm未満。次数や範囲を選んでNGSolveへ合わせる操作はしていない。</p>'
doc+=table([{'case':x['tag'],**x['default']} for x in summary],[('case','モデル'),('center_diff_ppm','中心差ppm'),('metric_diff_ppm','RMS指標差ppm'),('residual_diff_rms_ppm','残差分布差ppm')]);doc+=table(native,[('tag','モデル'),('smooth','平滑化'),('rms_ppm','RMS ppm'),('residual_diff_rms_ppm','残差分布差ppm')]);doc+='<p>平滑化オン・オフ表は同じ保存されたオン状態の中心磁場で正規化し、読出し処理の差を分離した。オンの再読出しは保存場と直接照合している。高周波差の縮小は回復の効果を示すが、回復後も節点解の離散化誤差が残る。FEMMもNGSolveも真値とは仮定していない。</p>'+img('recovery_difference_maps.png')
doc+='<h2>100 ppm判定の数値誤差予算</h2><p>独立解析解、両ソルバーの収束、回復法の範囲依存から、当面の作業予算を合計5 ppmとする。内訳はNG空間離散化1、遠方領域0.05、非線形0.01、ROI積分0.01、両ソルバーの滑らかな残差差と回復依存3、中心正規化0.1 ppmで、合計を上に丸めた。統計的信頼区間・厳密上界ではなく、B-H測定誤差や加工公差も含まない。候補ごとの再メッシュ・領域拡大を通した上で P+5≤100 を作業基準とする。境界付近の候補は追加検証が必要。回復診断から新候補の native FEMM100 ppm達成を推定しない。</p>'
doc+='<h2>随伴・形状微分</h2><p>Aφ=ru、非線形収束点での一貫した接線を使用。10係数→12係数→49頂点の原写像を維持し、T(r,z)=(r,z+d) の逆勾配変換とJacobianを明示した参照領域残差を自動微分する。径方向を動かさないため軸対称重みrは不変。磁石・背面・遠方・ROIの変位は0、ROI点と体積重みは固定。点評価の疎行列はNGSolveの直接評価とランダム係数で照合。Jの |B|、線形回帰射影、候補中心正規化をすべて含め、目的・中心・線形勾配の3本の随伴を解いた。</p>'
doc+=f'<p>差分との最大相対差: J {checks["J"]:.3g}、中心 {checks["center_T"]:.3g}、勾配 {checks["gradient_T_m"]:.3g}。Taylor余剰はほぼ二次。非線形許容値を1e-11→1e-13へ厳しくした目的感度の相対ノルム差は{final["tolerance_gradient_relative_norm_change"]:.3g}。'
if refined:doc+=f'メッシュをh1/p3→h0.5/p4に変えた目的感度の相対ノルム差は{final["gradient_mesh_relative_norm_change"]:.3g}。'
doc+='離散随伴の検証と連続問題への収束を区別している。</p>'+img('adjoint_validation_and_candidate.png')
doc+='<h2>小規模最適化と独立再メッシュ</h2><p>平坦D80/H25から6反復に制限したSLSQP。検証用探索範囲±1 mm、肉厚≥0、線形勾配≤1e-10 T/m、勾配大きさ罰則なし、磁場下限なし。最終肉厚は約4.01 mmで、ゼロ肉厚の位相変化は今回扱っていない。反復上限で停止した試行であり、大域最適解・最終設計とは主張しない。</p>'
doc+=table(metrics,[('L_m','空気L m'),('h','h'),('order','次数'),('center_T','中心T'),('gradient_T_m','勾配T/m'),('rms_ppm','RMS ppm'),('n24_minus_n192_ppm','n24−192 ppm'),('wall_s','前進s')])
doc+=img('candidate_roi_field.png')
doc+=f'<p>随伴試行全体 {opt["wall_s"]:.2f} s、初期構築 {opt["setup_s"]:.2f} s。'
if 'finite_difference_optimization' in final:
    fd=final['finite_difference_optimization'];doc+=f'同じ6反復・精度条件の中央差分試行 {fd["wall_s"]:.2f} s、観測比{fd["wall_s"]/opt["wall_s"]:.2f}倍。最終係数最大差{final["final_parameter_max_difference_mm"]:.3g} mm。'
doc+='各1回の限定試行で、既存 FEMM/ClassE は動作を続けている。一般的な最適化速度倍率ではない。詳細は各solveとgradientのJSONに記録。</p><p>今回の候補はNGSolveの独立再メッシュで検証した。新候補のFEMM再解析は実行中D80/H25へ負荷を加えないため未実施。別形状・より大きな変形・接触近傍で誤差予算を無条件に流用しない。</p>'
if 'timing_comparison' in final:doc+=table(final['timing_comparison'],[('method','方法'),('setup_s','初回構築s'),('wall_s','全体s'),('forward_evaluations','前進評価回数'),('gradient_evaluations','勾配回数'),('gradient_median_s','勾配中央値s'),('gradient_min_s','最小s'),('gradient_max_s','最大s')])+'<p>随伴の勾配時間には最終接線の再組立・分解、目的・中心・勾配制約の3右辺、10方向への縮約を含む。差分側は10変数の中央差分20解と状態復帰を含み、勾配制約のJacob​​ianには同じ検証済み随伴を使用した。SLSQPの最終評価により勾配7回、前進の記録数には差分用解も含む。両者ともこの段階ではメッシュ再生成を伴わない。初回のライブラリ導入時間と以前の前進ベンチマークは下の前段階記録に分離して残した。</p>'
doc+='<h2>再現手順と成果物</h2><pre>.venv\\Scripts\\python.exe -m pytest -q\n.venv\\Scripts\\python.exe recovery.py\n.venv\\Scripts\\python.exe validate_adjoint.py\n.venv\\Scripts\\python.exe optimize_small.py adjoint\n.venv\\Scripts\\python.exe optimize_small.py fd\n.venv\\Scripts\\python.exe remesh_candidate.py\n.venv\\Scripts\\python.exe precision_report.py</pre><p>recovery/ の切出し節点ポテンシャルも同梱し、巨大ANSなしで回復診断を再現できる。全ANSはローカルに保持。元のFEMM原本・実行プロセスを操作するスクリプトはない。一般化した随伴計画は実装済み範囲と未実装のゼロ肉厚・大変形を明示して更新した。</p>'
doc+='<p>一次資料: <a href="https://www.femm.info/Archives/doc/manual.pdf">FEMM4.2 manual</a>、<a href="https://raw.githubusercontent.com/cenit/FEMM/master/femm/FemmviewDoc.cpp">FEMM公開ソース（ミラー）</a>、<a href="https://docu.ngsolve.org/latest/i-tutorials/unit-7-optimization/03b_Shape_Derivative_Laplace_FullyAuto.html">NGSolve形状微分</a>。公式Laplace例をそのまま流用せず、今回の非線形・軸対称・点目的関数を別途検証した。</p>'
archive=O/'pre_recovery_report_archive.html'
if not archive.exists():archive.write_bytes((O/'NGSolve_FEMM_report.html').read_bytes())
old=archive.read_text(encoding='utf-8');body=old.split('<body>',1)[1].rsplit('</body>',1)[0]
doc+='<details><summary>前段階の境界・速度・初期比較（今回の結果を優先）</summary>'+body+'</details></body></html>'
(O/'NGSolve_FEMM_report.html').write_text(doc,encoding='utf-8');print(json.dumps({'adjoint_checks':checks,'candidate_remesh':metrics,'smoothing':native},indent=2))
