const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const numeric = (value, digits) => typeof value === 'number' && Number.isFinite(value)
  ? value.toLocaleString('ja-JP', {maximumFractionDigits:digits}) : '—';

export function savedDateJST(value) {
  const date = new Date(value);
  return value && Number.isFinite(date.getTime())
    ? date.toLocaleString('ja-JP', {timeZone:'Asia/Tokyo', year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}) + ' JST'
    : '日時の記録なし';
}

export function archiveStatusLabel(archive) {
  return ({converged:'最適化収束',iteration_limit:'反復上限で終了',not_converged:'最適化収束未認定'}[archive?.optimization_status] || '最適化終了状態の記録なし');
}

function metricLine(archive) {
  return `${archive?.rf_result_id?'参照静磁場：':''}傾斜込み RMS ${numeric(archive?.metrics?.total_RMS_ppm,2)} ppm · 平均 |B| ${numeric(archive?.metrics?.mean_mT,5)} mT`;
}

function rfOptimizationLabel(archive) {
  const summary = archive?.rf_summary;
  if (!summary?.optimization_status) return 'RF最適化は未実施';
  const status = {completed:'RF探索計算終了',cancelled:'RF探索中止',interrupted:'RF探索中断',failed:'RF探索失敗'}[summary.optimization_status] || 'RF探索結果';
  return `${status} / ${summary.optimization_validated_final === true ? '最終数値精度確認済み' : '暫定・最終数値精度は未認定'}`;
}

function storageLabel(archive) {
  if (archive.self_contained === true && archive.rf_result_id) return '条件・静磁場・複素RF場・回路・NMR評価を内包 / 実機未検証 / 単独再読込可';
  if (archive.self_contained === true && archive.rf_design_id) return '条件・静磁場・評価量・RF条件を内包 / RF求解は未実施 / 単独再読込可';
  return archive.self_contained === true ? (archive.nmr_evaluation_id ? '条件・磁場・評価量・NMR評価を内包 / 単独再読込可' : '条件・磁場・評価量を内包 / 単独再読込可') : '元の計算フォルダを参照 / 結果一式の出力で内包形式に変換';
}

export function savedProjectMarkup(item) {
  const archive = item.result_archive || null;
  const resultLabel = archive?.rf_result_id ? (archive.rf_summary?.optimization_status ? 'RF SNR探索結果 · 自動保存' : '複素RF計算結果 · 自動保存') : archive?.rf_design_id ? '静磁場結果＋RF設計条件' : archive?.nmr_evaluation_id ? (archive.mode === 'single' ? 'NMR評価付き単発解析結果' : 'NMR評価付き最適化結果') : archive?.mode === 'single' ? '単発解析結果' : '最適化結果 · 自動保存';
  return `<button class="saved-item${archive ? ' saved-result-item' : ''}" data-open="${esc(item.id)}">
    <span class="saved-item-heading"><strong>${esc(item.name || item.id)}</strong><span class="pill quiet">${archive ? resultLabel : '保存条件'}</span></span>
    <small>${archive?.rf_result_id?'RF計算開始 ':archive ? '計算開始 ' : '保存日時 '}${esc(savedDateJST(archive?.rf_started_at || archive?.started_at_jst || item.saved_at))}</small>
    ${archive?.rf_result_id ? `<small>${esc(rfOptimizationLabel(archive))}</small>` : ''}
    ${archive ? `<span class="saved-item-metrics">${esc(metricLine(archive))}</span><small>${archive.rf_result_id?'参照静磁場: ':''}${esc(archive.mode === 'single' ? '初期条件で1回計算' : archiveStatusLabel(archive))}</small><small>${esc(storageLabel(archive))}</small>` : ''}
    <span class="saved-filename">${esc(archive?.filename || item.filename || '')}</span>
  </button>`;
}

export function savedResultMarkup(archive, error) {
  if (!archive && !error) return '';
  if (!archive) return `<div class="result-archive"><strong>自動保存ファイルの作成に失敗</strong><p class="warn-text tiny">${esc(error)}</p><p class="tiny muted">計算結果本体はジョブに保存されています。「状態を更新」で再確認してください。</p></div>`;
  return `<div class="result-archive"><strong>${archive.rf_result_id ? '静磁場・RF条件・複素場・RF評価を自動保存しました' : archive.rf_design_id ? '静磁場結果とRF設計条件を保存しました' : archive.nmr_evaluation_id ? (archive.mode === 'single' ? 'NMR評価付き単発解析結果を保存しました' : 'NMR評価付き最適化結果を保存しました') : archive.mode === 'single' ? '単発解析結果を保存しました' : '最適化結果を自動保存しました'}</strong>
    ${archive.rf_result_id?`<p class="tiny">RF計算開始 ${esc(savedDateJST(archive.rf_started_at))} · ${esc(rfOptimizationLabel(archive))}</p>`:''}
    <p class="tiny">${archive.rf_result_id?'参照静磁場の計算開始':'計算開始'} ${esc(savedDateJST(archive.started_at_jst))} · ${esc(archive.mode === 'single' ? '初期条件で1回計算' : archiveStatusLabel(archive))}</p>
    <p class="tiny">${esc(metricLine(archive))}</p>
    <p class="saved-filename">${esc(archive.filename)}</p>
    ${archive.path ? `<p class="tiny muted saved-result-path">保存先: ${esc(archive.path)}</p>` : ''}
    <p class="tiny muted">${esc(storageLabel(archive))}。${archive.self_contained === true ? '「保存条件・結果を開く」から再参照できます。結果一式（.magnetresult）は「条件・結果を読込」で別の場所からも開けます。' : 'このJSONだけでは磁場データを再表示できません。「結果・比較」の「結果一式をダウンロード」から内包形式で保存してください。'}</p>
    ${error ? `<p class="warn-text tiny">${esc(error)}</p>` : ''}
  </div>`;
}

export function resultDownloadURL(resultId) {
  return resultId ? '/api/results/' + encodeURIComponent(resultId) + '/download' : null;
}

export function projectUserLabel(project) {
  return [project?.metadata?.user_label, project?.metadata?.original_label, project?.name]
    .find(value => typeof value === 'string') ?? '';
}

// The package retains full arrays. The expandable inspector shows metadata and
// small vectors, never thousands of field samples duplicated in the page.
export function compactDerivedQuantities(value, depth = 0) {
  if (Array.isArray(value)) {
    if (value.length > 12) return {sample_count:value.length, display:'配列の全値は結果一式に保存'};
    return value.map(item => compactDerivedQuantities(item, depth + 1));
  }
  if (value && typeof value === 'object') {
    if (depth >= 12) return {display:'詳細は結果一式に保存'};
    return Object.fromEntries(Object.entries(value).map(([key,item]) => [key,compactDerivedQuantities(item, depth + 1)]));
  }
  return value;
}
