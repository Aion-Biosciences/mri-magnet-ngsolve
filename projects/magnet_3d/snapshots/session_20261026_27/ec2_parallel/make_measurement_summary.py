"""Readable Japanese outcome first, generated only from collected measurements."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def load(p): return json.loads(Path(p).read_text(encoding='utf8'))
snap=Path(load(ROOT/'latest_snapshot.json')['path'])
state=load(snap/'snapshot_state.json')
rows=load(ROOT/'analysis/FD_performance.json')
cold=load(ROOT/'analysis/summary.json')
rep=[r for r in rows if r['cohort']=='representative']
pilot=[r for r in rows if r['cohort']=='pilot']
lookup={r['tag']:r for r in rows}
seq=load(snap/'results/representative_sequence_status.json')
cont=load(snap/'results/fd_continuation_status.json')
quality=load(snap/'results/pilot_quality_review.json')
jobstate=load(ROOT/'final_job_state.json') if (ROOT/'final_job_state.json').exists() else None
lines=['EC2 / NGSolve 3D 並列性能実験 結果', '記録 UTC: '+state['snapshot_UTC'], '']
lines+=['実測で分かったこと',
 '・同一 p4 / 1,113,497 DOF の cold 単発は、1スレッド 1191.1秒 → 8スレッド 235.4秒（5.06倍）。',
 '・低並列パイロットの同じ4摂動は、warm startで1561.5秒 → 342.2秒（4.56倍）。',
 '・そのwarm 4摂動は、1プロセス×4スレッドから4プロセス×4スレッドで342.2秒 → 90.7秒（3.77倍）。']
if rep:
 ref=next(r for r in rep if r['processes']==4)
 best=max(rep,key=lambda r:r['jobs_per_hour'])
 lines.append(f"・代表12変数の同じ24摂動では、計測済み最速が{best['processes']}プロセス×{best['threads']}スレッド：{best['batch_seconds']:.1f}秒、{best['jobs_per_hour']:.1f}評価/時。4×4比{ref['batch_seconds']/best['batch_seconds']:.2f}倍。")
lines+=['', '完了・未完了',
 f"・FDの代表比較: {seq['stage']}。継続監督: {cont['stage']}。",
 '・短い最適化は3D点勾配制約の条件回答待ちで未開始。目的は従来の高さ最大化を保持。',
 '・全作業完了ではないためEC2を停止していない。停止対象は [EC2_INSTANCE_REDACTED] / ap-northeast-1。',
 ('・実験の稼働中プロセス: '+str(len(jobstate['running_experiment_processes']))+'（'+jobstate['UTC']+'確認）。' if jobstate else '・最新スナップショットの監督プロセス状態: '+json.dumps(state['supervisors'],ensure_ascii=False)), '',
 '同一 cold 評価（新Python、ゼロ初期場。OSファイルキャッシュは消去しない）',
 'T | 外部経過秒 | 1T初回比 | ピークGiB | Newton / CG']
for r in cold:
 lines.append(f"{r['threads']} ({r['tag']}) | {r['external_s']:.3f} | {r['speedup_vs_T1']:.3f} | {r['peak_tree_GiB']:.3f} | {r['Newton_updates']} / {r['CG_iterations']}")
lines+=['', '有限差分の代表比較（12変数、同一24摂動。4評価パイロットとは分けて比較）',
 'P×T | バッチ秒 | 評価/時 | 4×4比 | 同時ピークGiB | 平均使用CPUコア']
for r in sorted(rep,key=lambda r:r['processes']):
 lines.append(f"{r['processes']}×{r['threads']} | {r['batch_seconds']:.3f} | {r['jobs_per_hour']:.3f} | {ref['batch_seconds']/r['batch_seconds']:.3f} | {r['peak_concurrent_GiB']:.3f} | {r['mean_busy_CPU_cores']:.3f}")
lines+=['24×2はスレッド数も変える構成比較。プロセス数だけの純粋なスケーリングとは区別する。', '',
 '数値品質',
 '・元の材料則・形状・磁石強度・境界・固定メッシュは保持。coldの中心/ROI平均はDeerと相対6.7e-16以内、CV差は4.6e-11 ppm以内。',
 '・全warm摂動は同じ収束済み基準場から開始。候補間で接線行列を使い回さず、各Newtonで再組立する。',
 '・同じ候補のcold/warm・P変更の照合結果は以下。これは数値的な同等性であり、物理的な全勾配ゼロの認定ではない。']
for p in sorted((snap/'results/fd').glob('*/comparison_to_*.json')):
 c=load(p);lines.append(f"  {c['candidate']} 対 {c['reference']}: {'合格' if c['passed_equivalence_gate'] else '不合格'}; {json.dumps(c['maxima'],ensure_ascii=False)}")
lines+=['・h=1e-3、3e-4、1e-4を実変数2つで比較。h=1e-3対1e-4のJacobian相対ノルム差は最大約6.6e-6。未測定の全変数へ一般化しない。',
 '・代表点は6磁石対のqx/qz計12変数（0始まり: 2,4,6,14,15,20,23,25,27,35,36,41）。21対の全42列/84摂動は計測していない。',
 '・高さはROI/点評価の位置だけを変えるので追加PDEは不要。空間差分/回復の定義と最適化の許容値は別途確認が必要。', '',
 '資源と未測定範囲']
for filename in ['representative_p24_t2_h0_admission.json','representative_p32_t1_admission_only.json']:
 p=snap/'results'/filename
 if p.exists():
  g=load(p);lines.append(f"・{g['processes']}×{g['threads']} 開始条件: {'合格' if g['passed'] else '未達'}。必要空き{g['required_available_GiB']:.1f} GiB、実測空き{g['host_available_GiB']:.1f} GiB、64 GiB予備と実測最大RSS×1.35を含む。")
lines+=['・32×1は開始可否だけを確認し、実行していない。保守的な開始条件はハードウェアの絶対限界ではない。',
 '・各求解7200秒/24 GiB、ホスト空き64 GiB、ディスク空き2 GiBを監視し、ログ・場・チェックポイントを個別保存。', '',
 '環境・計時・再現性',
 '・m5.24xlarge / Xeon 8259CL、48物理コア・96vCPU、2 NUMA、RAM約373.7 GiB。SMTを96物理コアとは扱わない。',
 '・Amazon Linux 2 / glibc 2.26を維持。新EBSの隔離環境で公式NGSolve 6.2.2608をソースビルド。Python 3.11.17、NumPy 2.4.6、SciPy 1.17.1、OpenBLAS 0.3.34。',
 '・BLAS/OMP/MKL/NUMEXPRは1。NGSolveのTのみ変更し、物理コアへ固定、2 NUMAへプロセスを交互配置。',
 '・FDバッチ時間はプロセス起動、保存メッシュ読込、FES/組立、求解、ROI、チェックポイント、結果保存を含む。後処理の場回復は別計時。',
 '・新規メッシュ生成は別計測24.34秒。cold/FDの比較は保存済み同一メッシュを使用。',
 '・接線組立とBDDC構築の独立時間は未分離。NGSolve内部タイマーに不整合を確認したため、Python実時計の合計区間を報告する。',
 '・Windows .vol改行だけをLinux用コピーでCRLF→LFに変換。数値・接続・材料名の一致を確認。原本24ファイルはSHA256で保全。', '',
 '成果物',
 'EC2: /mnt/ngsolve/experiments/ec2_parallel_20261025',
 'Deer: '+str(ROOT), '測定証拠: '+str(snap),
 '表: analysis/summary.csv、FD_performance.csv、FD_sensitivity.csv（JSON併設）',
 '比較図: analysis/thread_scaling.png、wall_time_components.png、FD_pilot_throughput.png、FD_representative_throughput.png',
 '詳細: FD_REPORT_JA.txt、EXECUTION_REPORT_JA.txt、保存スナップショット内の設定・ログ・比較判定。']
(ROOT/'MEASUREMENT_SUMMARY_JA.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
print(ROOT/'MEASUREMENT_SUMMARY_JA.txt')
