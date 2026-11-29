import {rfEscape as esc} from './rf_editor.js';
import {savedDateJST} from './saved_results.js';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const fmt=x=>finite(x)?x.toExponential(4):'—';
const labels={passed:'合格',failed:'未達',incomplete:'未完了',skipped:'未実施',running:'計算中',completed:'検証完了',queued:'開始待ち',cancelling:'中止処理中',stopping:'停止を確認中',cancelled:'中止',interrupted:'中断'};

export function validationMarkup(data,error='') {
  const jobs=data?.jobs||[],reports=data?.reports||[],active=jobs.some(j=>['queued','running','preparing','cancelling','stopping'].includes(j.status));
  return `<section class="rf-card"><h3>CPU複素RFソルバーの数値検証</h3><p class="rf-note">固定した小規模基準モデルで解析解・メッシュ収束・電力収支を確認します。磁石配置や編集中のRF条件を変更する計算ではありません。</p><div class="rf-actions"><button data-rf-action="validation-smoke" ${active?'disabled':''}>短い基準検証を実行</button><button data-rf-action="validation-reference" ${active?'disabled':''}>標準検証を実行</button><button data-rf-action="validation-refresh">状態更新</button></div><p class="rf-note">CPU 1スレッド・BLAS 1。中止は処理境界で反映し、応答がなければ10秒後に停止します。上限30分。静磁場ジョブとは同時実行しません。</p>${error?`<p class="warn-text">${esc(error)}</p>`:''}
    ${jobs.map(j=>`<article class="rf-job"><strong>${esc(labels[j.status]||j.status)}</strong><small>${esc(j.id)} · ${esc(savedDateJST(j.created_at))}</small><p>${esc(j.message||'')}</p>${j.error?`<p class="warn-text">${esc(j.error)}</p>`:''}<dl><dt>線形残差</dt><dd>${fmt(j.numerical_progress?.linear_residual)}</dd>${finite(j.numerical_progress?.solver_reported_relative_residual)?`<dt>独立ソルバーの報告残差</dt><dd>${fmt(j.numerical_progress.solver_reported_relative_residual)}</dd>`:''}<dt>電力収支誤差</dt><dd>${fmt(j.numerical_progress?.power_balance)}</dd><dt>処理時間</dt><dd>${finite(j.elapsed_s)?j.elapsed_s.toFixed(1)+' s':'—'}</dd></dl>${['queued','running','preparing','cancelling','stopping'].includes(j.status)?`<button data-rf-action="cancel-validation" data-rf-job="${esc(j.id)}">検証を中止</button>`:''}</article>`).join('')}${!jobs.length?'<p class="rf-note">保存された基準検証はまだありません。</p>':''}</section>
    ${reports.map(e=>e.error?`<p class="warn-text">${esc(e.error)}</p>`:reportMarkup(e)).join('')}`;
}
function reportMarkup(entry){
  const r=entry.report;
  return `<section class="rf-card"><h3>保存した検証 · ${esc(labels[r.status]||r.status)}</h3><small>${esc(entry.job_id)}</small><p class="rf-note">数値検証の結果です。SS400・めっき・リッツ実製品のQ精度や実測一致を認定するものではありません。</p><table class="rf-validation-table"><thead><tr><th>検証項目</th><th>判定</th></tr></thead><tbody>${(r.cases||[]).map(c=>`<tr><td>${esc(c.label||c.name||c.id)}</td><td>${esc(labels[c.status]||c.status||'—')}</td></tr>`).join('')}</tbody></table>${(r.cases||[]).map(c=>`<details data-rf-detail="${esc(entry.job_id+'-'+c.id)}"><summary>${esc(c.id)} · 詳細と誤差</summary><pre>${esc(JSON.stringify(c,null,2))}</pre></details>`).join('')}<details data-rf-detail="${esc(entry.job_id+'-summary')}"><summary>検証条件・集計</summary><pre>${esc(JSON.stringify({summary:r.summary,scope:r.scope,assumptions:r.assumptions,sources:r.sources,elapsed_s:r.elapsed_s},null,2))}</pre></details><a href="/api/rf/validation/report?id=${encodeURIComponent(entry.job_id)}" download="${esc(entry.job_id)}.json">検証レポートJSONを保存</a></section>`;
}
