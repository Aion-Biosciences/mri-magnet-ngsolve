"""Japanese measurement report from saved evidence; no implied background completion."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
latest=json.loads((ROOT/'latest_snapshot.json').read_text());snap=Path(latest['path'])
def load(p):return json.loads(Path(p).read_text())
timestamp=load(snap/'snapshot_state.json')['snapshot_UTC']
parts=[f'EC2 3D磁場・有限差分の並列性能記録\n確認日時 UTC: {timestamp}\n']
states={}
for label,name in [('小バッチ','fd_sequence_status.json'),('代表バッチ','representative_sequence_status.json')]:
    p=snap/'results'/name
    if p.exists():
        state=load(p);states[label]=state
        parts.append(label+'状態: '+json.dumps(state,ensure_ascii=False,indent=2)+'\n')
rows=load(ROOT/'analysis/FD_performance.json') if (ROOT/'analysis/FD_performance.json').exists() else []
for cohort,title in [('pilot','小バッチ：実変数2個、同じ4摂動評価'),('representative','代表バッチ：実変数12個、同じ24摂動評価')]:
    parts.append(title)
    cohort_rows=[r for r in rows if r['cohort']==cohort]
    if not cohort_rows:parts.append('完了結果はまだ取得していない。\n');continue
    parts.append('タグ / P×T / 初期場 / h / 経過秒 / 評価毎時 / 同時ピークGiB / 平均使用CPUコア')
    for r in cohort_rows:
        parts.append(f"{r['tag']} / {r['processes']}×{r['threads']} / {'warm' if r['warm_start'] else 'cold'} / {r['component_step']:g} / {r['batch_seconds']:.3f} / {r['jobs_per_hour']:.3f} / {r['peak_concurrent_GiB']:.3f} / {r['mean_busy_CPU_cores']:.3f}")
    parts.append('')
comparisons=[]
for p in sorted((snap/'results/fd').glob('*/comparison_to_*.json')):
    c=load(p);comparisons.append(c)
parts.append('同一候補の数値一致（物理的な全勾配ゼロの認定とは別）')
for c in comparisons:
    parts.append(f"{c['reference']} → {c['candidate']}: {'合格' if c['passed_equivalence_gate'] else '不合格'}、最大差 {json.dumps(c['maxima'],ensure_ascii=False)}")
quality=snap/'results/pilot_quality_review.json'
if quality.exists():
    q=load(quality);parts.append('摂動幅比較: '+json.dumps({'h0を代表計測へ使用可能':q['allow_representative_h0'],
        '検証変数':q['variables_tested'],'基準':q['h_review_limit']},ensure_ascii=False))
    for r in q['h_sensitivity']:
        parts.append(f"{r['method']} variable {r['variable']}: h=1e-4比の相対ノルム差（1e-3,3e-4）={r['relative_norm_difference_from_h1e4']}; 軸別最大絶対差={r.get('per_axis_max_abs_difference_from_h1e4')}")
for name in ['representative_p24_t2_h0_admission.json','representative_p32_t1_admission_only.json']:
    p=snap/'results'/name
    if p.exists():parts.append('資源判定 '+name+': '+json.dumps(load(p),ensure_ascii=False,indent=2))
parts.append('''\n範囲と解釈
・固定p4メッシュ1113497 DOF、104070要素、同じ材料則・配置・強度上限。原本は変更していない。
・coldは新しいプロセス・ゼロ初期ポテンシャル。warmは全候補が同じ収束済み基準場を読み込む。候補間の初期値持ち越しはない。
・各候補で非線形接線を再組立する。候補間で接線行列やBDDCを無条件再利用していない。
・NGSolveのTだけを増やし、OpenBLAS/OMP等は1。物理CPUに固定し、プロセス群は2 NUMAノードへ交互に配置する。
・計測はPython起動、保存メッシュ読込、FES/組立、求解、チェックポイント、ROI評価、最終保存を含む。後から行う回復場診断は別計時。
・前処理構築と接線組立の独立時間は未分離。NGSolve内部タイマーの異常値を確認したため、壁時計の合計区間を採用した。
・1候補7200秒/24GiB、ホスト64GiB余裕、ディスク2GiB余裕を監視。段階開始時は最大実測RSS×1.35を用いて保守的に判定する。
・代表点は6対の両磁化成分、12変数の24評価。全42列/84摂動を全設定で繰り返してはいない。未測定変数や別設計の速度は断定しない。
・高さだけの差分は保存場の再評価で済み、追加PDEは0回。固定z=90mmのROIを均一度最適化へ変更していない。
・同じhでの並列一致と、h依存・空間微分依存・離散化依存は別々に扱う。単一メッシュでの全勾配ゼロは未認定。
・短い最適化は3D制約条件の回答待ち。まだ開始していない。これは全作業完了の報告ではなく、EC2停止もしていない。
・実行中ジョブの有無は冒頭のスナップショット時点の状態であり、背景監督プロセスがrunningなら計算は継続している。
''')
parts.append('保存先 EC2: /mnt/ngsolve/experiments/ec2_parallel_20261025\nDeer: '+str(ROOT)+'\n証跡: '+str(snap)+'\n')
(ROOT/'FD_REPORT_JA.txt').write_text('\n'.join(parts),encoding='utf8')
print(ROOT/'FD_REPORT_JA.txt')
