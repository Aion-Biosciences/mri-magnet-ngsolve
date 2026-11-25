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
  return `傾斜込み RMS ${numeric(archive?.metrics?.total_RMS_ppm,2)} ppm · 平均 |B| ${numeric(archive?.metrics?.mean_mT,5)} mT`;
}

export function savedProjectMarkup(item) {
  const archive = item.kind === 'optimization_result' ? item.result_archive : null;
  return `<button class="saved-item${archive ? ' saved-result-item' : ''}" data-open="${esc(item.id)}">
    <span class="saved-item-heading"><strong>${esc(item.name || item.id)}</strong><span class="pill quiet">${archive ? '最適化結果 · 自動保存' : '保存条件'}</span></span>
    <small>${archive ? '計算開始 ' : '保存日時 '}${esc(savedDateJST(archive?.started_at_jst || item.saved_at))}</small>
    ${archive ? `<span class="saved-item-metrics">${esc(metricLine(archive))}</span><small>${esc(archiveStatusLabel(archive))}</small><span class="saved-filename">${esc(archive.filename || item.filename || '')}</span>` : ''}
  </button>`;
}

export function savedResultMarkup(archive, error) {
  if (!archive && !error) return '';
  if (!archive) return `<div class="result-archive"><strong>自動保存ファイルの作成に失敗</strong><p class="warn-text tiny">${esc(error)}</p><p class="tiny muted">計算結果本体はジョブに保存されています。「状態を更新」で再確認してください。</p></div>`;
  return `<div class="result-archive"><strong>最適化結果を自動保存しました</strong>
    <p class="tiny">計算開始 ${esc(savedDateJST(archive.started_at_jst))} · ${esc(archiveStatusLabel(archive))}</p>
    <p class="tiny">${esc(metricLine(archive))}</p>
    <p class="saved-filename">${esc(archive.filename)}</p>
    ${archive.path ? `<p class="tiny muted saved-result-path">保存先: ${esc(archive.path)}</p>` : ''}
    <p class="tiny muted">「保存条件・結果を開く」から再参照できます。JSONは条件・指標・結果の参照情報です。3D場・磁場分布・Z軸データは元のrunフォルダも保持してください。</p>
    ${error ? `<p class="warn-text tiny">${esc(error)}</p>` : ''}
  </div>`;
}
