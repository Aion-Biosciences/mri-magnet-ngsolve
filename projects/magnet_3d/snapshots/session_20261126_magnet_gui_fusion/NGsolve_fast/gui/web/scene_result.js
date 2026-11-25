// Only the saved geometry paired with the displayed, converged field is eligible.
export function optimizedLayoutAvailable(results, project) {
  if (!project?.bodies?.length || results?.status?.fem !== 'converged') return false;
  const status = results.status.optimization;
  if (status === 'not_run') return false;
  const resultId = results.source?.run_id || results.case_id;
  if (!resultId || resultId !== project.source?.run_id) return false;
  return ['converged', 'iteration_limit', 'not_converged'].includes(status) ||
    Boolean(Object.keys(results.optimization || {}).length);
}

export function sceneDisplay(state) {
  const available = optimizedLayoutAvailable(state.results, state.original);
  const readOnly = Boolean(state.showOptimized && available);
  const project = readOnly ? state.original : state.candidate?.project || state.draft?.project || state.project;
  const label = readOnly ? '最適化結果（表示のみ）' : state.candidate ? '未適用候補' : state.draft ? '入力案・未検査' : '確定配置';
  return {available, readOnly, project, label};
}

export function optimizationStatusLabel(results) {
  return ({converged:'最適化収束', iteration_limit:'反復上限で終了', not_converged:'最適化収束未認定'}[results?.status?.optimization] || '最適化終了状態の記録なし');
}
