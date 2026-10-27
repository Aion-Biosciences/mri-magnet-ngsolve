from pathlib import Path
import json,csv,datetime
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parent;F=R/'final_inner40_outer10_z60_mean40';S=F/'speed_investigation'
r=json.loads((S/'speed_results.json').read_text());a,b=r['results'];rows=[]
for run in [a,b]:
 p={k:0. for k in ['nonlinear_s','residual_assembly_norm_s','Jacobian_assembly_s','factorization_s','linear_solve_s','line_search_s','sensitivity_s','sensitivity_Jacobian_s','sensitivity_factorization_s','sensitivity_solve_defect_s','ROI_derivative_s']}
 for x in run['records']:
  v=x['record'];t=v['state_solve'];g=v['sensitivity'];p['nonlinear_s']+=t['wall_s'];p['sensitivity_s']+=g['total_s']
  for k,val in t['phase_timers'].items():p[k]+=val
  p['sensitivity_Jacobian_s']+=g['Jacobian_assembly_s'];p['sensitivity_factorization_s']+=g['factorization_s'];p['sensitivity_solve_defect_s']+=sum(g['tangent_solve_defect_s']);p['ROI_derivative_s']+=sum(g['ROI_derivative_s'])
 rows.append(dict(threads=run['threads'],total_s=run['total_s'],external_s=run['external_s'],peak_RSS_GiB=run['peak_RSS_GiB'],**p))
checks=[]
for index,(x,y) in enumerate(zip(a['records'],b['records'])):
 vx=x['record'];vy=y['record'];checks.append(dict(state=['initial','optimizer_evaluation90','restored_final'][index],mean_difference_T=abs(vx['mean_B_T']-vy['mean_B_T']),mean_feasibility_same=vx['mean_field_feasible']==vy['mean_field_feasible'],**b['numerical_checks'][index]))
assert all(c['mean_difference_T']<1e-10 and c['mean_feasibility_same'] for c in checks)
summary=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),status='BOUNDED_SPEED_INVESTIGATION_COMPLETE',scope='Same three states; one sequential measurement per thread setting; includes setup and complete objective and mean gradients; no optimizer rerun',settings=[8,24],selected_threads=24,internal_speedup=a['total_s']/b['total_s'],external_speedup=a['external_s']/b['external_s'],external_time_reduction_percent=100*(1-b['external_s']/a['external_s']),investigation_elapsed_s=r['total_elapsed_s'],phase_totals=rows,numerical_checks=checks,measured_adoption='24NGSolve threads, BLAS1 for this same model future sequential evaluation; full optimizer wall-time gain not measured',unchanged=['physical model','hard mean bound','strength bounds','FEM targets','final candidate','optimizer checkpoints'],rejected=['Unconditional reuse of nonlinear tangent across changed states: violates consistent Newton/sensitivity logic','Extensive optimization of plot/I/O costs: measured plotting1.28s is negligible'],untested=['Two-adjoint approach for objective and mean could replace40tangent right-hand sides, but requires derivation and directional validation; not implemented','Multi-RHS native factor solve may reduce serial solve overhead; current inverse reused40times already','Threads32/48/96 and NUMA sweeps not measured; diminishing returns expected but not asserted'],concurrency='Final independent validation already measured3processesx8threads85.66s. Do not assign3x24without controlled resource/performance measurement.')
(S/'SPEED_SUMMARY.json').write_text(json.dumps(summary,indent=2)+'\n')
with (S/'timing_comparison.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
fig,axs=plt.subplots(1,2,figsize=(10,4),layout='constrained')
axs[0].bar(['8 threads','24 threads'],[a['external_s'],b['external_s']],color=['#557ab5','#087f8c']);axs[0].set(ylabel='Measured elapsed seconds',title=f"Same three states: {summary['external_speedup']:.3f}x external speedup")
for ax in axs:ax.grid(axis='y',alpha=.2)
bottom=np.zeros(2)
for key,label,color in [('nonlinear_s','Nonlinear state solve','#557ab5'),('sensitivity_s','Objective + mean sensitivities','#da9945')]:
 vals=[x[key] for x in rows];axs[1].bar(['8 threads','24 threads'],vals,bottom=bottom,label=label,color=color);bottom+=vals
axs[1].set(ylabel='Measured seconds',title='Dominant phases');axs[1].legend(fontsize=8)
fig.savefig(S/'speed_comparison.png',dpi=180);plt.close(fig)
text=f'''限定速度調査：完了
同一40磁石・外側10度・ROI z60・平均40mT制約の保存状態3点を、同一初期場から順番に再評価。最適化は再開していません。
8スレッド：内部{a['total_s']:.6f}秒／プロセス経過{a['external_s']:.6f}秒、ピークRSS{a['peak_RSS_GiB']:.3f}GiB。
24スレッド：内部{b['total_s']:.6f}秒／プロセス経過{b['external_s']:.6f}秒、ピークRSS{b['peak_RSS_GiB']:.3f}GiB。
実測内部倍率{summary['internal_speedup']:.4f}、プロセス経過倍率{summary['external_speedup']:.4f}（時間{summary['external_time_reduction_percent']:.2f}%短縮）。各条件1回・3状態の限定比較であり、最適化全体の同倍率短縮を保証しません。
調査全体{r['total_elapsed_s']:.2f}秒。BLAS1、同一物理コア配置から8／24コア。目的と平均磁場の勾配、CV、平均磁場、Newton更新数の一致確認を保存しました。
今後の同モデル逐次評価は24スレッドが有望。独立検証は今回実測済みの3×8スレッドを維持する案です。
実測内訳：timing_comparison.csv。非線形接線の因子分解が主要コストで、単一状態の感度行列は既に1回因子分解を40右辺へ再利用しています。別の非線形状態への無条件再利用は採用しません。
未検証案：目的・平均の2随伴による右辺数削減、多右辺一括求解。導出・精度検証を要するため今回は実装しません。32/48/96スレッド網羅測定も行いません。
図表処理は4図＋CSVで1.283秒。これ以上の並列化工数に見合う主要コストではありません。新インフラ・精度低下・モデル変更はありません。
'''
(S/'SPEED_REPORT_JA.txt').write_text(text,encoding='utf8')
s=json.loads((F/'FINAL_SUMMARY.json').read_text());s['speed_investigation']=summary;(F/'FINAL_SUMMARY.json').write_text(json.dumps(s,indent=2)+'\n')
print(json.dumps(summary,indent=2))
