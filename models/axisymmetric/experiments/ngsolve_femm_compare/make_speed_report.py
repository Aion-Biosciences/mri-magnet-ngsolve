from pathlib import Path
import json,statistics,csv,base64,html
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
import axisym as a
B=a.BASE;S=B/'speed';O=B/'deliverables'
ng=json.loads((S/'ng_worker_results.json').read_text());npm=json.loads((S/'ng_process_measurement.json').read_text())
fm=[json.loads(p.read_text()) for p in sorted(S.glob('femm_repeat_*/measurement.json'))]
used=[r for r in fm if not r.get('resumed_observer')]
if len(used)<2:raise RuntimeError('Need two complete low-overhead FEMM observations before final report')
truth=json.loads((B/'results/D80_H40_flat_finite_L3.84_h0.25/result.json').read_text())['metrics']['192'];ref=np.load(B/'results/D80_H40_flat_finite_L3.84_h0.25/field_192.npz');w=ref['weight_mm3'];w=w/w.sum()
def err(m,res):return {'center_error_ppm':(m['center_T']/truth['center_T']-1)*1e6,'rms_metric_error_ppm':m['rms_ppm']-truth['rms_ppm'],'residual_difference_rms_ppm':res}
nr=np.load(B/'results/speed_ng_repeat_1/field_192.npz');ne=err(ng[0]['result']['metrics']['192'],float(np.sqrt(w@((nr['residual_ppm']-ref['residual_ppm'])**2))))
fe=err(used[0]['metrics'],used[0]['residual_difference_rms_ppm'])
criterion={'center_abs_error_ppm_max':250,'rms_metric_abs_error_ppm_max':1,'residual_distribution_rms_error_ppm_max':50,'interpretation':'Common forward-accuracy acceptance band for this timing comparison; not an assertion of sufficient accuracy for a 100 ppm optimum.'}
for e in [ne,fe]:assert abs(e['center_error_ppm'])<=250 and abs(e['rms_metric_error_ppm'])<=1 and e['residual_difference_rms_ppm']<=50
def describe(v):return {'n':len(v),'median':statistics.median(v),'min':min(v),'max':max(v),'stdev':statistics.stdev(v) if len(v)>1 else 0}
def loadinfo(m):
    load=m.get('system_load',[]);cpu=[r['system_cpu_percent'] for r in load[1:]];pids={}
    for row in load:
        for p in row['competing_processes']:
            if p['cpu_s'] is not None:pids.setdefault(p['pid'],{'name':p['name'],'values':[]})['values'].append(p['cpu_s'])
    busy=[{'pid':pid,'name':d['name'],'observed_cpu_increase_s':max(d['values'])-min(d['values'])} for pid,d in pids.items() if len(d['values'])>1]
    busy.sort(key=lambda x:x['observed_cpu_increase_s'],reverse=True)
    return {'system_cpu_median_percent':float(np.median(cpu)) if cpu else None,'system_cpu_max_percent':max(cpu) if cpu else None,'other_process_cpu_increase_s_lower_bound':sum(x['observed_cpu_increase_s'] for x in busy),'busiest_other_processes':busy[:8],'observer_cpu_s':m.get('observer_cpu_s'),'sampling_s':m.get('poll_resolution_s')}
ns={'mesh':describe([r['result']['times_s']['mesh'] for r in ng]),'assembly_nonlinear':describe([r['result']['times_s']['nonlinear'] for r in ng]),'roi_192':describe([r['result']['times_s']['sampling'] for r in ng]),'pipeline':describe([r['pipeline_s'] for r in ng])}
fs={'mesh':describe([r['phases_s']['mesh'] for r in used]),'assembly_nonlinear':describe([r['phases_s']['assembly_nonlinear_and_mesh_check'] for r in used]),'roi_192':describe([r['phases_s']['roi_192_read_evaluate_csv'] for r in used]),'pipeline':describe([r['wall_s'] for r in used]),'load_solution':describe([r['phases_s']['load_solution'] for r in used]),'startup_geometry':describe([r['phases_s']['startup_geometry'] for r in used])}
out={'criterion':criterion,'NGSolve':{'timing_s':ns,'accuracy':ne,'degree':3,'elements':ng[0]['result']['ne'],'dofs_total':ng[0]['result']['ndof'],'newton_updates':[len(r['result']['nonlinear'])-1 for r in ng],'peak_batch_rss_MiB':npm['peak_tree_rss_bytes']/2**20,'first_import_s':ng[0]['import_s'],'first_pipeline_s':ng[0]['pipeline_s'],'warm_pipeline_s':describe([r['pipeline_s'] for r in ng[1:]]),'threads_observed':npm['observed_max_threads_by_executable'],'configured_threads':1,'load':loadinfo(npm)},'FEMM':{'timing_s':fs,'accuracy':fe,'degree':1,'nodes_elements':[r['nodes_elements'] for r in used],'nodal_unknowns_note':'Total nodes recorded; constrained/free DOFs not exposed by saved CLI output.','nonlinear_iterations':'Not exposed by native CLI/saved answer; not inferred.','peak_tree_rss_MiB':[r['peak_tree_rss_bytes']/2**20 for r in used],'threads_observed':[r['observed_max_threads_by_executable'] for r in used],'load':[loadinfo(r) for r in used],'excluded_observer_interrupted_repeats':[r['repeat'] for r in fm if r.get('resumed_observer')]},'observed_pipeline_ratio_FEMM_over_NGSolve':fs['pipeline']['median']/ns['pipeline']['median'],'interpretation':'Forward solve only; specific meshes, orders, solver choices, precision band and hardware. Concurrent ClassE/other work and unpinned heterogeneous cores preclude a universal isolated solver-speed multiplier. No adjoint or full-optimization speedup measured.'}
(O/'speed_comparison.json').write_text(json.dumps(out,indent=2))
table_rows=[]
for name,stats in [('NGSolve',ns),('FEMM',fs)]:
    for phase,val in stats.items():table_rows.append({'solver':name,'phase':phase,**val})
with (O/'speed_comparison.csv').open('w',newline='') as f:wr=csv.DictWriter(f,table_rows[0].keys());wr.writeheader();wr.writerows(table_rows)
plt.rcParams.update({'font.size':10,'axes.grid':True,'grid.alpha':.2})
fig,axs=plt.subplots(2,2,figsize=(15,10),layout='constrained');colors={'NGSolve':'#247f94','FEMM':'#c8743c'}
ax=axs[0,0];phases=['mesh','assembly_nonlinear','roi_192','pipeline'];x=np.arange(4)
for offset,name,stats in [(-.18,'NGSolve',ns),(.18,'FEMM',fs)]:ax.bar(x+offset,[stats[k]['median'] for k in phases],.34,label=name,color=colors[name])
ax.set(xticks=x,xticklabels=['Mesh','Assembly + solve','ROI 192 x 192','Pipeline'],yscale='log',ylabel='Median elapsed seconds (log scale)',title='Same geometry, finite domain and accuracy band');ax.legend()
ax=axs[0,1]
for i,name,vals in [(0,'NGSolve',[r['pipeline_s'] for r in ng]),(1,'FEMM',[r['wall_s'] for r in used])]:
    ax.scatter(np.full(len(vals),i)+np.linspace(-.04,.04,len(vals)),vals,c=colors[name],s=50);ax.plot([i-.15,i+.15],[statistics.median(vals)]*2,c=colors[name],lw=3)
ax.set(xticks=[0,1],xticklabels=['NGSolve (3 repeats)','FEMM (2 repeats)'],yscale='log',ylabel='Pipeline seconds (log scale)',title='Every accepted repeat; horizontal line = median')
pts=[]
for tag in ['speed_candidate_ng_h1_p2','speed_candidate_ng_h1_p3','D80_H40_flat_finite_L3.84']:
    p=B/'results'/tag/'result.json'
    if p.exists():
        d=json.loads(p.read_text());f=np.load(p.parent/'field_192.npz');pts.append({'solver':'NGSolve','time':d['times_s']['wall'],'center':abs((d['metrics']['192']['center_T']/truth['center_T']-1)*1e6),'resid':float(np.sqrt(w@((f['residual_ppm']-ref['residual_ppm'])**2))),'tag':tag})
for tag in ['femm_steel_graded_L3840_h0.25_n7_H40','femm_steel_graded_L3840_h0.125_n7_H40']:
    d=json.loads((B/'diagnosis'/tag/'result.json').read_text());f=np.load(B/'diagnosis'/tag/'field.npz');pts.append({'solver':'FEMM','time':d['wall_s'],'center':abs((d['metrics']['center_T']/truth['center_T']-1)*1e6),'resid':float(np.sqrt(w@((f['residual_ppm']-ref['residual_ppm'])**2))),'tag':tag})
for ax,key,limit,ylabel in [(axs[1,0],'center',250,'Absolute center-field discrepancy (ppm)'),(axs[1,1],'resid',50,'RMS difference of residual distributions (ppm)')]:
    for solver in ['NGSolve','FEMM']:
        ps=[r for r in pts if r['solver']==solver];ax.plot([r['time'] for r in ps],[max(r[key],1e-4) for r in ps],'o-',c=colors[solver],label=solver)
    ax.axhline(limit,c='#666',ls='--',label='Timing acceptance bound');ax.set(xscale='log',yscale='log',xlabel='Single observed forward time (s)',ylabel=ylabel,title='Convergence reference: NGSolve h=.25, p=4');ax.legend(fontsize=8)
fig.savefig(O/'speed_accuracy_comparison.png',dpi=170);plt.close(fig)
def tab(rows,cols):return '<table><tr>'+''.join('<th>'+label+'</th>' for k,label in cols)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.6g}' if isinstance(r[k],(float,int)) else str(r[k]))+'</td>' for k,label in cols)+'</tr>' for r in rows)+'</table>'
ratio=out['observed_pipeline_ratio_FEMM_over_NGSolve'];detail='<h2>速度比較：同じ形状・領域・精度要求</h2>'
detail+=f'<p><b>代表設定の中央値:</b> NGSolve {ns["pipeline"]["median"]:.3f} s、FEMM {fs["pipeline"]["median"]:.3f} s。観測比は約{ratio:.1f}倍。ただしこれはDeer上の今回の設定・精度帯・同時負荷に限定した値で、一般的なソルバー速度倍率ではない。</p>'
detail+='<p>D80/H40平坦、同じ通常空気矩形L=3.84 m、同じ材料、同じ36,864点・体積重み・中心正規化。両者に課した共通の比較基準は、収束NGSolve参照に対し中心差250 ppm以内、RMS指標差1 ppm以内、残差分布差RMS50 ppm以内。実際のNGSolve残差分布精度はFEMMより高い。これは100 ppmの最適化目標に十分な精度を保証する基準ではない。</p>'
detail+=tab([{'solver':'NGSolve',**ne},{'solver':'FEMM',**fe}],[('solver','ソルバー'),('center_error_ppm','中心差ppm'),('rms_metric_error_ppm','指標差ppm'),('residual_difference_rms_ppm','残差分布差ppm')])
detail+=tab(table_rows,[('solver','ソルバー'),('phase','段階'),('n','n'),('median','中央値s'),('min','最小s'),('max','最大s'),('stdev','標本標準偏差s')])
detail+='<p>各段階の中央値を足しても、全体時間の中央値と一致するとは限らない。下段の収束図は別々の設定の単回観測で、厳密な反復計測の倍率には使わない。参照解そのもののゼロ差は対数グラフにプロットしていない。</p>'
detail+=f'<p>NGSolve: 3次、3,730要素・16,996自由度、Newton更新5回、NGSolve/BLAS/OMPは1スレッド。新規プロセスimport {ng[0]["import_s"]:.3f} s、最初の解析 {ng[0]["pipeline_s"]:.3f} s、後続2回中央値 {out["NGSolve"]["warm_pipeline_s"]["median"]:.3f} s。明示的なCoefficientFunction.Compile/JITは使用しない。FEMM: 1次、652,357節点・1,302,587要素。自由節点数と非線形反復数はCLI出力に露出しないため不明と記録し、推測していない。</p>'
detail+='<p>FEMMは各回新規専用プロセス・新規ファイル・ゼロ初期解。mi_createmeshを区切り、mi_analyzeは組立・非線形求解・内部メッシュ確認を含む。ROI時間はFEMMでは点読込・評価・CSV出力、NGSolveでは点読込・評価・指標計算。最終NPZ保存はNGSolve pipeline合計に含む。0.5秒周期の外部監視による合計時刻の丸めがあるが、各内部段階は高分解能タイマーまたはマーカーファイル時刻で記録。OSの観測スレッド数にはGUI・ランタイム補助スレッドも含み、計算並列数そのものではない。FEMMの精度設定1e-10、NGSolve相対自由度残差1e-10は異なる定義で、合否は共通の場の誤差基準で判定する。FEMMの設定を最速化したという主張ではない。</p>'
detail+=f'<p>ピーク常駐メモリ: NGSolve 3回バッチ {out["NGSolve"]["peak_batch_rss_MiB"]:.1f} MiB、FEMMツリー '+', '.join(f'{v:.1f}' for v in out['FEMM']['peak_tree_rss_MiB'])+' MiB。監視は短時間のピークを見落とす可能性がある。ハードウェアはCore i9-14900KF、24コア32論理CPU。アフィニティ固定なし、Below Normal。ClassEの存在をプロジェクト名一致で確認し、停止せず、system_loadにCPU・空きメモリと他プロセスのCPU増分を記録した。</p>'
detail+='<p>初回の試行は計測器自身のCPU負荷が高いことを検出した。計測器のみを低負荷版へ変更し、その試行は中央値から除外。後続の完全な2回をFEMMの正式集計に使用。該当プロセスと負荷時系列は保存済み。n=2/3は小標本であり、厳密な性能ベンチマークや信頼区間ではない。</p>'
detail+='<img alt="速度・精度比較" src="data:image/png;base64,'+base64.b64encode((O/'speed_accuracy_comparison.png').read_bytes()).decode()+'">'
detail+='<p><b>適用範囲:</b> 実測したのは前進解析のみ。随伴・形状勾配・最適化全体の速度は未測定。残差分布差約38 ppmが100 ppm目標に対し無視できないため、条件付きで依頼された本格最適化の開始条件はまだ満たしたと判定しない。次は独立な細分化で分布差の原因と限界を確定してから、随伴と固定ROI・中心正規化・制約感度のTaylor検証へ進む。</p>'
(O/'speed_report_fragment.html').write_text(detail,encoding='utf-8');print(json.dumps(out,indent=2))
