"""Record a user-requested pause. No solver, optimization or plotting is invoked."""
import datetime,hashlib,json,shutil,time
from pathlib import Path
R=Path(__file__).resolve().parents[1]
P=R/'pause_20261022T041124'
P.mkdir(exist_ok=False)
def read(p):return json.loads((R/p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8')
watch=['status.json','logs/progress.jsonl','logs/pipeline_final_validate_resume_1792635884547328400.log']
before={}
for name in watch:
    p=R/name;before[name]=dict(bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns,sha256=sha(p))
# This is a metadata/process-stop check, not a numerical validation.
time.sleep(10)
after={}
for name in watch:
    p=R/name;after[name]=dict(bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns,sha256=sha(p))
assert before==after,'Numerical output still changing; do not mark stopped'
raw_status=read('status.json');pipeline=read('pipeline.json')
for name in ('status.json','pipeline.json','pipeline.lock','results/active_evaluation.lock','STOP'):
    p=R/name
    if p.exists():shutil.copy2(p,P/name.replace('/','__'))
opt=read('results/optimization_result.json');best=opt['best_observed'];cold=read('evaluations/final_cold/result.json')
kept=[]
for name in ('results/optimization_result.json','results/best_observed.json','results/iterations.jsonl',
             'checkpoints/best_observed/checkpoint.json','checkpoints/best_observed/solution.sol',
             'checkpoints/accepted_027/checkpoint.json','checkpoints/accepted_027/solution.sol',
             'evaluations/final_cold/mesh.vol','evaluations/final_cold/solution.sol','evaluations/final_cold/ROI.npz',
             'evaluations/final_cold/result.json'):
    p=R/name;assert p.exists();kept.append(dict(path=name,bytes=p.stat().st_size,sha256=sha(p)))
assert not (R/'evaluations/final_boundary_1920').exists()
assert not (R/'results/figure_metadata.json').exists()
assert not (R/'results/final_summary.json').exists()
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
info=dict(paused_by_user=True,checked_utc=stamp,stop_requested=read('STOP'),
    managed_exec_session=68091,managed_session_interrupt_exit_code=1,subsequent_session_lookup='Unknown process id 68091',
    controller_pid=57172,validation_pid=49252,
    process_visibility_caveat='Separate Get-Process could not see even known-live owned PIDs earlier. Stop confirmation uses managed session exit and subsequent unknown-session result plus unchanged numerical output and no subsequent stage artifacts.',
    numerical_log_last_utc=raw_status['utc'],numerical_outputs_unchanged_check_before=before,numerical_outputs_unchanged_check_after=after,
    optimization_finished_before_pause=True,optimizer=dict(accepted_iterations=opt['accepted_iterations'],
        objective_and_gradient_evaluations=opt['objective_and_gradient_evaluations'],stop_reason=opt['stop_reason'],
        converged=opt['converged'],elapsed_s=opt['elapsed_s'],RMS_ppm=best['RMS_ppm'],
        mean_mT=best['mean_B_T']*1000,center_mT=best['center_Bmag_T']*1000,angles_deg=best['angles_deg']),
    cold_finished_before_pause=dict(RMS_ppm=cold['RMS_ppm'],mean_mT=cold['mean_B_T']*1000,
        center_mT=cold['center_Bmag_T']*1000,angles_deg=cold['shape_angles_deg'],
        residual=cold['state_solve']['final_relative_residual'],utc=cold['utc']),
    interrupted_stage='final_fine_mesh nonlinear solve; mesh and request only, no completed solution or result',
    final_boundary_not_started=True,heavy_figures_not_started=True,
    numerical_checks_completed_before_pause=['new geometry AD/mixed FD/Taylor and remesh check','optimization','fresh cold final','ROI integration refinement','baseline steel sampling'],
    not_completed=['fine mesh sensitivity','expanded boundary sensitivity','final report figures/PDF/ZIP'],
    preserved_result_hashes=kept,
    stale_locks_preserved_as_guards=['pipeline.lock','results/active_evaluation.lock'],
    restart_prohibited_without_new_user_request=True,
    resume_note='A completed native cold mesh/solution and optimizer checkpoints are preserved. Future verification can use these after explicit resume authorization. The interrupted fine mesh solve has no solution checkpoint and needs a new uniquely named evaluation. Optimizer already converged; any further optimization is a new request. L-BFGS memory is not serialized.',
    no_other_processes_touched=True,no_repo_import_commit_push_or_transfer=True)
save(R/'results/pause_record.json',info)
save(P/'preserved_hashes.json',kept)
paused_status=dict(stage='paused_by_user',utc=stamp,active=False,paused=True,optimizer_iterations=opt['accepted_iterations'],
    objective_evaluations=opt['objective_and_gradient_evaluations'],converged=opt['converged'],
    stop_reason='User requested pause during final fine-mesh verification; optimizer had already converged',
    optimizer_stop_reason=opt['stop_reason'],best_optimizer_RMS_ppm=best['RMS_ppm'],
    cold_RMS_ppm=cold['RMS_ppm'],mean_mT=cold['mean_B_T']*1000,angles_deg=best['angles_deg'],
    raw_numerical_status_snapshot=str(P/'status.json'),pause_record='results/pause_record.json')
save(R/'status.json',paused_status)
pipeline.update(stage='paused_by_user',active=False,current_script=None,interrupted_script='final_validate.py',
    pause_record='results/pause_record.json',updated_utc=stamp)
save(R/'pipeline.json',pipeline)
text=f"""# 第2段階 z=7 mm — ユーザー指示で一時停止

停止要求：{info['stop_requested']['utc']}。今回の実行セッション68091に停止信号を送り、終了コード1を取得。
再照会は「Unknown process id 68091」。数値ログの最終更新は {raw_status['utc']} で、停止後に更新がないことを確認しました。
対象は今回のstage2 z7 runのみです。他のプロセスは操作していません。

最適化自体は停止指示前の04:09:56 UTCに **{opt['accepted_iterations']}反復・{opt['objective_and_gradient_evaluations']}評価** で収束済みでした。
停止理由は `{opt['stop_reason']}`。最大勾配は4.17e-11/rad、既定基準1e-10/radを満たしています。
本番の実測時間は {opt['elapsed_s']:.3f}秒（{opt['elapsed_s']/60:.2f}分）。

| 指標 | optimizer最良 | 完了済みfresh cold |
|---|---:|---:|
| RMS [ppm] | {best['RMS_ppm']:.9f} | {cold['RMS_ppm']:.9f} |
| ROI平均場 [mT] | {best['mean_B_T']*1000:.9f} | {cold['mean_B_T']*1000:.9f} |
| ROI中心場 [mT] | {best['center_Bmag_T']*1000:.9f} | {cold['center_Bmag_T']*1000:.9f} |

本体・磁化角（左から、deg）：{best['angles_deg']}。
x=[-46/3,-43/6,43/6,46/3] mm、全z=7 mm、サイズ[5,3,3,5] mm、N40係数1固定。
ROIは中心(0,18) mm、楕円全幅10・全厚2 mm。平均基準RMS、一次傾斜除去なし、平均場下限なし。
旧z=5 mmのcold RMSは2825.262468 ppm。今回の高さ変更のみ初期RMSは23909.038593 ppm。
今回得られた解は高さ変更直後より改善しましたが、旧高さの最終RMSより大きい値です。

細密メッシュの非線形検証を途中停止しました。外境界拡大検証・重い図生成は開始していません。
最終図/PDF/ZIPは未完成です。完全な精度検証済みの最終成果としては扱わないでください。
停止後の作業はログ・解の保全、ハッシュ記録と停止確認のみで、新規求解・探索・作図は行っていません。

## 保全した解と再開

- 最良変形解：checkpoints/best_observed/ と、そのcheckpoint.jsonが指す基準mesh。
- 受理27反復目：checkpoints/accepted_027/。
- 完了済み物理メッシュcold解：evaluations/final_cold/mesh.vol、solution.sol、ROI.npz、result.json。
- 全反復・評価：results/iterations.jsonl、results/shape_evaluations.jsonl。
- 停止記録：[results/pause_record.json](results/pause_record.json)。
- 停止前status・pipeline・lock：pause_20261022T041124/にコピー保全。元の数値ログは変更していません。
- STOPとstale lockは再起動防止のため残しています。新しい明示的な再開指示なしに削除しないでください。

保存済みcold解を使って後日図を作ることは可能です。未完のfine_meshには完成solutionがなく、再開する場合は原本を残して別評価名で計算が必要です。
最適化は既に収束済みで、L-BFGS内部履歴そのものは保存していません。追加探索が必要なら保存最良角から新runとして開始する判断が必要です。
別コマンドのGet-Processは稼働中PIDさえ表示しなかったため、CPU列では停止判定していません。管理セッションの終了と数値出力の停止・後続成果物未生成を根拠にしています。

repo取り込み、commit/push、Libraryや外部への転送はしていません。全データはこのtaskフォルダに残しています。
"""
(R/'README.md').write_text(text,encoding='utf-8')
print(json.dumps(info,ensure_ascii=False),flush=True)

