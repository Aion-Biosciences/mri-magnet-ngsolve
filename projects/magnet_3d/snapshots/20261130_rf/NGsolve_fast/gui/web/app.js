import { MagnetScene, bodyBounds } from './scene.js';
import { drawAxis, downloadCSV, download } from './charts.js';
import { ArrayEditor } from './array_editor.js';
import { OuterEditor } from './outer_editor.js';
import { LivePreview } from './live_preview.js';
import { FieldPanel } from './field_controls.js';
import { ComputePanel, computationProjectKey } from './compute_panel.js';
import { sceneDisplay, optimizationStatusLabel, savedFieldLayoutAvailable } from './scene_result.js';
import { NMRPanel } from './nmr_panel.js';
import { RFPanel } from './rf_panel.js';
import { RFDeviceResultsPanel } from './rf_device_panel.js';
import { RFScene } from './rf_scene.js';
import { savedProjectMarkup, savedResultMarkup, resultDownloadURL, compactDerivedQuantities, projectUserLabel } from './saved_results.js';

const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clone = value => structuredClone(value);
const fmt = (value, digits = 4) => typeof value === 'number' && Number.isFinite(value)
  ? value.toLocaleString('ja-JP', {maximumFractionDigits:digits}) : value == null ? '—' : String(value);
const short = value => String(value || '').replace(/^opt_/, '').replace(/_gpu_|_deer_|_cpu\d*_/g, ' · ').replace(/_2026\d{4}_v\d+$/, '');
const state = {
  project:null, original:null, results:null, cases:[], selected:null, undo:[], redo:[],
  dirty:false, busy:false, comparison:null, validation:null, axisRange:null, candidate:null,
  sourceChanged:false, tab:'array', editorMode:'inner', nameDraft:null, draft:null, draftStale:false,
  projectGeneration:0, resultRequest:0, resultId:null, pendingResult:null, computeStarts:new Map(), showOptimized:false, rfMode:false
};
let scene = null, rfScene = null, editor, toastTimer, decisionActive = false;
let rfFieldPreview=null;
const rfFieldOptions={quantity:'B',component:'amplitude',axis:'z',phase_deg:0};
const fieldPanel = new FieldPanel($('maps-view'));
const nmrPanel = new NMRPanel($('nmr-panel'), $('nmr-editor'), {
  api, log,
  onPreview: (coil, points) => { if(sceneDisplay(state).rf)scene?.setRFCoil(coil,points); },
  onEdit: () => setEditorMode('rf'),
  onResults: () => switchTab('results'),
  onFit: () => scene?.view('iso'),
  onExport: result => { const anchor=document.createElement('a');anchor.href=result.download_url;anchor.download=result.filename||'';anchor.click();log('NMR評価を含む結果一式を出力しました。'); }
});
const rfPanel = new RFPanel($('rf-view'), {
  api, log,
  onMount: container => {
    try { rfScene = new RFScene(container, change => rfPanel.changeFromScene(change)); }
    catch(error) { const note=container.querySelector('[data-rf-scene-error]');if(note){note.classList.remove('hidden');note.textContent='RFの3D表示を開始できません。 '+error.message;} }
  },
  onPreview: ({project,geometry,design,reset,snapshot}) => { if(project)rfScene?.setSavedProject(project,reset);rfScene?.setRFDesign(geometry,design);rfScene?.setHandlesVisible(!snapshot&&rfPanel.handles!==false);if(reset&&project)rfScene?.view('iso'); },
  onFieldClear: () => {rfFieldPreview=null;rfScene?.setRFField(null);},
  onFieldRequest: async (record,isCurrent) => {const preview=await api('/api/rf/field?id='+encodeURIComponent(record.identifier||record.id));if(!isCurrent())return;rfFieldPreview=preview;rfScene?.setRFField(preview,rfFieldOptions);},
  onFieldOptions: change => {if('phase_deg' in change&&!Number.isFinite(change.phase_deg))return;Object.assign(rfFieldOptions,change);if(rfFieldPreview)rfScene?.setRFField(rfFieldPreview,rfFieldOptions);},
  onResultsChanged: () => rfDeviceResults.refresh(),
  onResults: () => {switchTab('results');rfDeviceResults.refresh();$('rf-device-results-panel').scrollIntoView({behavior:'smooth',block:'start'});},
  onActive: active => rfScene?.setActive(active),
  onView: name => rfScene?.view(name), onFitCoil: () => rfScene?.fitCoil(),
  onHandles: visible => rfScene?.setHandlesVisible(visible),
  onYoke: transparent => {if(rfScene?.project)rfScene.setOptions({transparent});},
  onExport: result => { const anchor=document.createElement('a');anchor.href=result.download_url||('/api/results/'+encodeURIComponent(result.id)+'/download');anchor.download=result.filename||'';anchor.click();log('静磁場とRF条件を含む結果一式を保存しました。'); },
  onJSON: (record,filename) => download(JSON.stringify(record,null,2),filename,'application/json')
});
const rfDeviceResults=new RFDeviceResultsPanel($('rf-device-results-panel'),{
  api,
  onField:async record=>{if(!record){rfPanel.clearComputedField();return;}switchTab('rf');await rfPanel.showComputedResult(record);},
  onJSON:(record,filename)=>download(JSON.stringify(record,null,2),filename,'application/json')
});
const computePanel = new ComputePanel($('compute-panel'), {
  api: async (path, body) => {
    const start = path === '/api/jobs' && body ? {project:clone(body.project), generation:state.projectGeneration} : null;
    const result = await api(path, body);
    if (start) state.computeStarts.set((result.job || result).id, start);
    return result;
  },
  prepare: prepareComputation,
  onCompleted: displayComputedResult,
  log, error: message => toast(message, true)
});

async function api(path, body) {
  const options = {cache:'no-store'};
  if (body !== undefined) {
    options.method = 'POST';
    options.headers = {'Content-Type':'application/json'};
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  let data;
  try { data = await response.json(); }
  catch { throw Error(`応答を読み取れません (${response.status})`); }
  if (!response.ok) {
    const error = new Error(typeof data.error === 'string' ? data.error : JSON.stringify(data.error || data));
    error.data = data;
    throw error;
  }
  return data;
}

function number(id) {
  const raw = $(id).value, value = Number(raw);
  if (!raw.trim() || !Number.isFinite(value)) throw Error('有限の数値を入力してください。');
  return value;
}
function toast(message, error = false) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').className = 'toast' + (error ? ' error' : '');
  toastTimer = setTimeout(() => $('toast').classList.add('hidden'), error ? 8000 : 4000);
}
function log(message, error = false) {
  const line = document.createElement('div');
  line.className = error ? 'error' : '';
  line.textContent = `${new Date().toLocaleTimeString('ja-JP')}  ${message}`;
  $('event-log').prepend(line);
  while ($('event-log').children.length > 35) $('event-log').lastElementChild.remove();
  $('footer-message').textContent = message;
}
async function busy(label, action) {
  if (state.busy) return;
  state.busy = true;
  document.body.classList.add('busy');
  document.querySelector('.workspace').inert = true;
  $('footer-message').textContent = label;
  ['case-select','validate-button','envelope-button'].forEach(id => $(id).disabled = true);
  try { return await action(); }
  catch (error) {
    if (error.data?.validation) renderValidation(error.data.validation, '候補の適用を拒否 — 確定配置を保持しています');
    toast(error.message, true);
    log(error.message, true);
  } finally {
    state.busy = false;
    document.body.classList.remove('busy');
    document.querySelector('.workspace').inert = false;
    ['case-select','validate-button','envelope-button'].forEach(id => $(id).disabled = false);
    editor.updateStatus();
    flushComputedResult();
  }
}
function pushUndo() {
  state.undo.push(clone(state.project));
  if (state.undo.length > 40) state.undo.shift();
  state.redo = [];
}
function markDirty() {
  state.dirty = true;
  state.sourceChanged = state.results?.computed
    ? computationProjectKey(state.project) !== computationProjectKey(state.original) : true;
  $('dirty-badge').classList.remove('hidden');
  updateSourceWarning();
}
function updateSourceWarning() {
  $('source-warning').textContent = state.results?.computed
    ? '表示中の場は計算ジョブの結果です。現在の編集条件・未適用入力とは異なる場合があります。' + (sceneDisplay(state).available ? '最適化結果の形状は3Dの「最適化結果の配置」で確認できます。' : '結果の形状は「結果・比較」から開けます。')
    : '結果は元の計算条件で保存された場です。現在の編集・候補は反映されていません。';
  $('source-warning').classList.toggle('hidden', state.tab === 'array' || !state.results || !(state.sourceChanged || editor.pending));
}

function unappliedConditionInputs() {
  if (!state.project) return [];
  const changed = [];
  const differs = (id, expected) => {
    const input = $(id), raw = input.value.trim();
    if (expected == null) return raw !== '' || input.validity?.badInput;
    return !raw || input.validity?.badInput || !Number.isFinite(Number(raw)) || Number(raw) !== expected;
  };
  const roi = state.project.roi || {};
  if (['x','y','z'].some((axis,index) => differs('roi-' + axis, roi.center_mm?.[index]) || differs('roi-d' + axis, roi.full_dimensions_mm?.[index]))) changed.push('ROI');
  if (differs('minimum-yoke', state.project.constraints?.minimum_yoke_mm) || differs('mean-floor', state.project.constraints?.mean_floor_T == null ? null : state.project.constraints.mean_floor_T * 1000)) changed.push('制約値');
  if ([...document.querySelectorAll('[data-objective]')].some(input => differs(input.id, state.project.objective?.[input.dataset.objective]))) changed.push('目的関数の重み・尺度');
  return changed;
}

async function prepareComputation() {
  if (state.busy || !state.project) throw Error('条件の読み込み・更新が終了してから計算を開始してください。');
  // Check before resolving the recipe: applying it redraws the condition forms.
  const uncommitted = unappliedConditionInputs();
  if (uncommitted.length) throw Error(`${uncommitted.join('、')}に未反映の入力があります。各項目の更新ボタンで確定してから計算してください。`);
  if (!await resolveDraft()) return null;
  if (state.busy || !state.project) return null;
  commitName();
  return clone(state.project);
}

function updateCaseCatalog(items) {
  state.cases = items;
  const selected = state.project?.source?.run_id ||
    (items.some(item => item.id === $('case-select').value) ? $('case-select').value : items[0]?.id || '');
  const compared = $('compare-select').value;
  const options = items.map(item => `<option value="${esc(item.id)}">${esc(item.label || short(item.id))}</option>`).join('');
  $('case-select').innerHTML = options;
  if (selected && !items.some(item => item.id === selected)) {
    $('case-select').add(new Option('開いている条件 / ' + (state.project?.name || selected), selected));
  }
  if (selected) $('case-select').value = selected;
  $('compare-select').innerHTML = '<option value="">比較するケースを選択</option>' + options;
  if (items.some(item => item.id === compared)) $('compare-select').value = compared;
}

async function refreshCaseCatalog() {
  const response = await api('/api/cases');
  updateCaseCatalog(Array.isArray(response) ? response : response.cases || []);
}

function flushComputedResult() {
  if (!state.pendingResult || state.busy || decisionActive) return;
  const pending = state.pendingResult;
  state.pendingResult = null;
  displayComputedResult(pending.job, pending.context).catch(error => { toast(error.message,true); log(error.message,true); });
}

async function displayComputedResult(job, context = {}) {
  if (!job.result_id) return;
  if (context.automatic && (state.busy || decisionActive)) {
    state.pendingResult = {job, context};
    return;
  }
  const started = state.computeStarts.get(job.id);
  if (context.automatic && (!started || started.generation !== state.projectGeneration)) {
    await refreshCaseCatalog();
    log(`計算 ${job.id} が完了しました。計算履歴の「計算結果を表示」から確認できます。`);
    return;
  }
  const generation = state.projectGeneration, request = ++state.resultRequest;
  const id = encodeURIComponent(job.result_id);
  const [results, loaded] = await Promise.all([api('/api/results/' + id), api('/api/cases/' + id)]);
  if (request !== state.resultRequest || generation !== state.projectGeneration) return;
  if (results.status?.fem !== 'converged') throw Error('この計算結果には収束した FEM 場の確認がありません。現在の結果表示を保持します。');
  const calculatedProject = loaded.project || loaded;
  state.results = results;
  state.original = calculatedProject;
  state.resultId = job.result_id;
  state.sourceChanged = computationProjectKey(state.project) !== computationProjectKey(calculatedProject);
  state.axisRange = null;
  state.comparison = null;
  $('compare-select').value = '';
  renderResults();
  renderScene();
  editor.updateStatus();
  updateSourceWarning();
  // Preserve an in-progress editor. Both result tabs now point to the new field.
  if (!context.automatic || (!editor.pending && state.nameDraft === null && !unappliedConditionInputs().length)) switchTab('maps');
  log(`計算結果を磁場分布・Z方向グラフへ反映しました: ${job.result_id}`);
  toast('計算結果を更新しました。編集条件は保持しています。');
  refreshCaseCatalog().catch(error => log('計算結果の一覧更新: ' + error.message,true));
}

const livePreview = new LivePreview({
  request: payload => api(payload.recipe.schema_version === 'outer-size/1.0' ? '/api/outer/draft' : '/api/array/draft', payload),
  pending: () => {
    state.draftStale = true;
    renderDraftNotice('入力案の3Dを更新中… 表示中の形状には最新入力がまだ反映されていません。');
    renderValidation(null);
  },
  result: result => {
    // A geometry-only result is never a checked or applicable candidate.
    state.draft = result;
    state.draftStale = false;
    if (state.editorMode === 'outer') outerEditor.setDraftResult(result);
    renderScene();
    renderDraftNotice('入力案を自動表示中 · 干渉・隙間は未検査です。「候補を生成・確認」で検査してから適用してください。');
    renderParts(); renderInspector();
  },
  error: error => {
    state.draftStale = true;
    renderDraftNotice('3Dを更新できません。表示は直前の形状です。' + error.message, true);
  }
});
function renderDraftNotice(message, error = false) {
  $('candidate-banner').classList.remove('hidden');
  $('candidate-banner').classList.toggle('bad', error);
  $('candidate-banner').textContent = message;
}
function syncSceneRecipe(recipe = state.candidate?.recipe || state.draft?.recipe) {
  if (resultLayoutVisible()) {
    scene?.setArrayRecipe(state.original.array_recipe || null);
    scene?.setBodySelection([]);
    scene?.select(state.selected);
    $('focus-site').disabled = !state.selected;
    $('editor-selection-label').textContent = '結果を表示中 · 編集内容は保持しています';
    return;
  }
  if (recipe?.schema_version !== 'inner-array/1.0') recipe = displayProject()?.array_recipe || innerEditor.session?.baseline;
  scene?.setArrayRecipe(recipe || null);
  if (state.editorMode === 'outer') selectOuterGroup(outerEditor.selectedGroup);
  else { scene?.setSiteSelection(innerEditor.selectedSite, recipe); updateSelectionLabel(innerEditor.selectedSite); }
}
function updateSelectionLabel(id) {
  const site = innerEditor.session?.recipe.sites.find(s => s.id === id);
  $('focus-site').disabled = !site;
  $('editor-selection-label').textContent = site ? `${site.name} · 左右・前後を共有` : '3Dからサイトを選択できます';
}
async function selectSite(id) {
  if (resultLayoutVisible()) {
    const body = displayProject()?.bodies.find(body => bodySiteId(body) === id);
    if (body) await selectBody(body.id);
    return;
  }
  if (!await setEditorMode('inner')) return;
  if (id && !innerEditor.focusSite(id)) return;
  scene?.setSiteSelection(id);
  if (id) {
    $('array-view').classList.remove('editor-collapsed');
    $('toggle-editor').setAttribute('aria-expanded','true');
    switchTab('array');
  }
}

async function applyDesignCandidate(result) {
  setResultLayout(false);
  const label = state.editorMode === 'outer' ? '外側磁石の寸法・角度' : '配列条件';
  livePreview.cancel(); state.draft = null; state.draftStale = false;
  pushUndo();
  state.project = result.project;
  state.candidate = null;
  $('candidate-banner').classList.add('hidden');
  markDirty();
  renderProject(false);
  await loadEditors(state.project, {preserveSelection:true});
  renderValidation(result.validation, '適用した配置の幾何検査');
  renderEnvelope(result.envelope);
  log(label + 'を確定配置へ適用しました。保存結果の磁場は再計算していません。');
  toast(label + 'を適用しました');
}
const innerEditor = new ArrayEditor($('array-editor'), {
  api, log, error: message => toast(message, true),
  onCandidate: showCandidate,
  onStatus: info => { updateInnerSummary(info); if (state.editorMode === 'inner') updateRecipeStatus(info); },
  onSelection: id => { if (!resultLayoutVisible()) { scene?.setSiteSelection(id); updateSelectionLabel(id); } },
  onApply: applyDesignCandidate
});
const outerEditor = new OuterEditor($('outer-editor'), {
  api, log, error: message => toast(message, true), onCandidate: showCandidate,
  onStatus: info => { if (state.editorMode === 'outer') updateRecipeStatus(info); },
  onSelection: selectOuterGroup, onApply: applyDesignCandidate
});
editor = innerEditor;

async function loadEditors(project, options = {}) {
  await innerEditor.load(project, options);
  await outerEditor.load(project, options);
  editor.updateStatus();
  syncSceneRecipe();
}
function selectOuterGroup(id) {
  if (resultLayoutVisible()) return;
  const group = outerEditor.descriptors?.find(g => g.id === id);
  scene?.setBodySelection(group?.body_ids || []);
  $('focus-site').disabled = !group;
  $('editor-selection-label').textContent = group ? `${group.name} · ${group.body_ids.length}個を対称に変更` : '3Dの外側磁石を選択できます';
}
async function setEditorMode(mode) {
  if (state.busy) return false;
  if(mode==='rf') {
    if(!nmrPanel.available || !savedFieldLayoutAvailable(state.results,state.original)){toast('3次元磁場が保存された計算結果を開いてください。',true);return false;}
    if(!await resolveDraft())return false;
    state.rfMode=true;state.showOptimized=false;
    renderEditorMode();renderScene();editor.updateStatus();
    $('array-view').classList.remove('editor-collapsed');$('toggle-editor').setAttribute('aria-expanded','true');$('toggle-editor').textContent='3Dを広く';switchTab('array');
    return true;
  }
  state.rfMode=false;
  setResultLayout(false);
  if (state.editorMode !== mode) {
    if (!await resolveDraft()) { syncSceneRecipe(); return false; }
    livePreview.cancel(); state.draft = null; state.draftStale = false;
    state.editorMode = mode;
    editor = mode === 'outer' ? outerEditor : innerEditor;
    editor.updateStatus();
    syncSceneRecipe();
  }
  renderEditorMode();renderScene();editor.updateStatus();
  $('array-view').classList.remove('editor-collapsed');
  $('toggle-editor').setAttribute('aria-expanded','true');
  $('toggle-editor').textContent = '3Dを広く';
  switchTab('array');
  return true;
}
function renderEditorMode() {
  const mode=state.rfMode?'rf':state.editorMode;
  $('array-editor').classList.toggle('hidden',mode!=='inner');$('outer-editor').classList.toggle('hidden',mode!=='outer');$('nmr-editor').classList.toggle('hidden',mode!=='rf');
  document.querySelectorAll('[data-editor-mode]').forEach(button=>{button.classList.toggle('active',button.dataset.editorMode===mode);button.setAttribute('aria-pressed',String(button.dataset.editorMode===mode));});
  $('editor-pane-title').textContent=mode==='rf'?'RFコイル・NMR評価':mode==='outer'?'外側磁石の寸法・角度':'内側配列';
  if(mode==='rf')$('editor-selection-label').textContent='保存磁場に対応する配置';
}

function updateInnerSummary(info) {
  const count = info.counts;
  $('array-summary').innerHTML = count
    ? `<div>右側 <strong>${fmt(count.sites,0)}</strong> サイト</div><div>展開後の内側磁石 <strong>${fmt(count.inner_magnets,0)}</strong> 個</div><div>独立角度 <strong>${fmt(count.independent_angles,0)}</strong></div><span class="summary-status">${info.dirty ? '入力案の数です · 未適用' : '読み込んだ入力レシピ'}</span>`
    : `<span class="muted">${info.loading ? '保存形状を読み込み中…' : '既存形状の表示のみ'}</span>`;
}

function updateRecipeStatus(info) {
  $('array-preview').disabled = !info.available || state.busy || resultLayoutVisible();
  $('array-apply').disabled = !info.canApply || state.busy || resultLayoutVisible();
  $('array-cancel').disabled = !info.pending || state.busy || resultLayoutVisible();
  if(state.rfMode){$('recipe-status').className='pill quiet';$('recipe-status').textContent='RFコイル・保存結果';$('recipe-caption').textContent='コイル入力は自動プレビュー · 評価後に自動保存';updateSourceWarning();return;}
  const candidate = info.candidate;
  $('recipe-status').className = 'pill ' + (candidate ? candidate.applicable ? 'good' : 'bad' : info.dirty ? '' : 'quiet');
  $('recipe-status').textContent = info.loading ? '入力を準備中' : !info.available ? '寸法・配列入力対象外' : candidate ? candidate.applicable ? '候補確認済み・未適用' : '候補に未適合 / 未確定' : info.dirty ? '入力変更・未適用' : '確定配置を保持';
  $('recipe-caption').textContent = candidate ? '適用するまで確定配置は変わりません' : `${state.editorMode === 'outer' ? '外側寸法・角度' : '内側配列'} → 候補確認 → 適用`;
  updateSourceWarning();
  if (info.candidate || !info.available || !info.dirty) {
    livePreview.cancel();
    if (!info.dirty && !info.candidate) {
      const hadDraft = Boolean(state.draft);
      state.draft = null; state.draftStale = false;
      if (hadDraft && state.project) renderScene();
      $('candidate-banner').classList.add('hidden');
      updateSceneCaption();
      if (hadDraft) { renderParts(); renderInspector(); }
    }
    if (info.available) syncSceneRecipe();
  } else if (info.visualBlocked) {
    livePreview.cancel(); state.draftStale = true;
    renderDraftNotice('入力・共有角の割当を確認してください。3Dは直前の形状を保持しています。', true);
  } else {
    livePreview.schedule(`${state.editorMode}:${editor.generation}:${info.epoch}`, () => editor.session.payload());
  }
}

function showCandidate(result) {
  livePreview.cancel(); state.draft = null; state.draftStale = false;
  state.candidate = result;
  const project = result?.project || state.project;
  if (!project) return;
  renderScene();
  $('candidate-banner').classList.toggle('hidden', !result);
  $('candidate-banner').classList.toggle('bad', Boolean(result && !result.applicable));
  $('candidate-banner').textContent = result
    ? (result.applicable ? '未適用の候補 — 幾何検査に合格。内容を確認して「候補を適用」を押してください。' : '未適用の候補 — 幾何条件に未適合または未確定の項目があり、適用できません。') : '';
  updateSceneCaption();
  renderParts();
  renderInspector();
  if (result) {
    renderValidation(result.validation, '未適用候補の幾何検査');
    renderEnvelope(result.envelope);
    const warnings = result.summary?.warnings || [];
    if (warnings.length) $('diagnostic-list').insertAdjacentHTML('afterbegin', warnings.map(w => `<div class="diagnostic-item warn-text">△ ${esc(typeof w === 'string' ? w : w.message || JSON.stringify(w))}</div>`).join(''));
  } else renderValidation(null);
}

function askDecision({title, description, discard, accept, enabled = true}) {
  if (decisionActive) return Promise.resolve('cancel');
  decisionActive = true;
  const dialog = $('decision-dialog');
  $('decision-title').textContent = title;
  $('decision-description').textContent = description;
  $('decision-discard').textContent = discard;
  $('decision-accept').textContent = accept;
  $('decision-accept').disabled = !enabled;
  return new Promise(resolve => {
    const done = answer => { dialog.close(); decisionActive = false; resolve(answer); queueMicrotask(flushComputedResult); };
    $('decision-cancel').onclick = () => done('cancel');
    $('decision-discard').onclick = () => done('discard');
    $('decision-accept').onclick = () => done('accept');
    dialog.oncancel = event => { event.preventDefault(); done('cancel'); };
    dialog.showModal();
  });
}
async function resolveDraft() {
  if (!editor.pending) return true;
  const answer = await askDecision({
    title:state.editorMode === 'outer' ? '未適用の外側磁石の寸法・角度があります' : '未適用の配列入力があります',
    description:editor.canApply
      ? 'この入力案を適用して続けるか、入力案を破棄して確定配置で続けてください。'
      : '確定配置だけを保存・切り替えできます。入力案を残す場合はキャンセルし、候補を生成・確認してから適用してください。',
    discard:'入力案を破棄して続ける', accept:'適用して続ける', enabled:editor.canApply
  });
  if (answer === 'cancel') return false;
  if (answer === 'discard') { editor.discard(); return true; }
  let applied = false;
  await busy('候補を再確認して適用中…', async () => { await editor.apply(); applied = true; });
  return applied;
}
async function allowReplace() {
  if (state.busy || !await resolveDraft()) return false;
  try { commitName(); } catch (error) { toast(error.message, true); return false; }
  if (!state.dirty) return true;
  const answer = await askDecision({
    title:'未保存の確定編集があります', description:'現在の条件を保存してから、別の条件を開きますか？',
    discard:'保存せずに開く', accept:'保存して開く'
  });
  if (answer === 'cancel') return false;
  if (answer === 'discard') return true;
  await saveProject();
  return !state.dirty;
}

async function installProject(project, {results = null, original = null, dirty = false, changed = false} = {}) {
  state.projectGeneration++;
  state.resultRequest++;
  livePreview.cancel(); state.draft = null; state.draftStale = false;
  state.project = project;
  state.showOptimized = false;
  state.rfMode = false;
  renderEditorMode();
  state.nameDraft = null;
  state.original = original || clone(project);
  state.results = results;
  state.resultId = results?.source?.job_id || results?.source?.run_id || project.source?.run_id || null;
  state.selected = null;
  state.undo = [];
  state.redo = [];
  state.dirty = dirty;
  state.sourceChanged = changed;
  state.candidate = null;
  state.comparison = null;
  state.axisRange = null;
  $('compare-select').value = '';
  $('case-select').value = project.source?.run_id || '';
  if (project.source?.run_id && !$('case-select').value) updateCaseCatalog(state.cases);
  $('dirty-badge').classList.toggle('hidden', !dirty);
  $('candidate-banner').classList.add('hidden');
  scene?.hidden.clear();
  renderProject(true);
  renderResults();
  renderValidation(null);
  await loadEditors(project);
  await computePanel.runAction(() => computePanel.load(project));
}
async function loadCase(id) {
  if (!id) return;
  if (!await allowReplace()) { $('case-select').value = state.project?.source?.run_id || ''; return; }
  await busy('ケースと保存結果を読み込み中…', async () => {
    const [project, results] = await Promise.all([api('/api/cases/' + encodeURIComponent(id)), api('/api/results/' + encodeURIComponent(id))]);
    await installProject(project.project || project, {results});
    log('保存形状を読み込みました。入力レシピは適用するまで元の形状を変更しません。');
  });
}
async function saveProject() {
  if (!state.project || state.busy || !await resolveDraft()) return;
  await busy('確定条件を保存中…', async () => {
    commitName();
    const result = await api('/api/projects', {project:state.project, name:projectUserLabel(state.project)});
    state.project = result.project || state.project;
    state.dirty = false;
    $('dirty-badge').classList.add('hidden');
    renderProject(false);
    await loadEditors(state.project, {preserveSelection:true});
    log('独立したプロジェクトへ保存: ' + (result.path || result.id));
    toast('確定条件と入力レシピを保存しました');
  });
}
async function edit(command, label) {
  if (!state.project || state.busy || !await resolveDraft()) return;
  setResultLayout(false);
  await busy(label + 'を確認中…', async () => {
    const result = await api('/api/edit', {project:state.project, command, guard:true});
    pushUndo();
    state.project = result.project || result;
    markDirty();
    renderProject(false);
    await loadEditors(state.project, {preserveSelection:true});
    renderValidation(result.validation || null);
    log(label);
  });
}
async function undo(redo = false) {
  if (state.busy || !await resolveDraft()) return;
  setResultLayout(false);
  const from = redo ? state.redo : state.undo, to = redo ? state.undo : state.redo;
  if (!from.length) return;
  await busy('確定条件の履歴を読み込み中…', async () => {
    to.push(clone(state.project));
    state.project = from.pop();
    markDirty();
    renderProject(false);
    await loadEditors(state.project, {preserveSelection:true});
    renderValidation(null);
    log(redo ? '確定編集をやり直しました。' : '確定編集を元に戻しました。');
  });
}

function renderProject(reset = false) {
  const project = state.project;
  if (!project) return;
  computePanel.project = clone(project);
  computePanel.render();
  $('project-title').textContent = project.name;
  $('project-name').value = state.nameDraft ?? projectUserLabel(project);
  $('revision-label').textContent = 'REV ' + (project.revision || 0);
  $('magnet-count').textContent = project.bodies.filter(b => b.role === 'magnet').length;
  $('variable-count').textContent = project.design_variables?.length || 0;
  $('roi-type').textContent = project.roi?.shape === 'ellipse' ? '面積楕円' : '体積楕円体';
  $('footer-count').textContent = `${project.bodies.length}部品 / ${project.design_variables?.length || 0}変数`;
  $('source-summary').textContent = project.metadata?.description || `${short(project.source?.run_id)} · 保存形状`;
  ['x','y','z'].forEach((axis, i) => {
    $('roi-' + axis).value = project.roi?.center_mm?.[i] ?? '';
    $('roi-d' + axis).value = project.roi?.full_dimensions_mm?.[i] ?? '';
  });
  $('minimum-yoke').value = project.constraints?.minimum_yoke_mm ?? '';
  $('mean-floor').value = project.constraints?.mean_floor_T != null ? project.constraints.mean_floor_T * 1000 : '';
  const objective = project.objective || {};
  const fields = [['gradient_weight','勾配ペナルティ λ'],['gradient_reference_T_m','勾配尺度 [T/m]'],['slope_weight','傾斜項の重み']].filter(([key]) => typeof objective[key] === 'number');
  $('objective-fields').innerHTML = fields.map(([key,label]) => `<label class="field-label" for="obj-${key}">${label}</label><input id="obj-${key}" data-objective="${key}" type="number" step="any" value="${objective[key]}">`).join('');
  $('objective-type').textContent = objective.type === 'normalized_residual_plus_gradient_penalty' ? '残差分散 + 勾配ペナルティ' : objective.type || '元ケースの目的定義';
  $('apply-objective').disabled = !fields.length;
  $('undo').disabled = !state.undo.length;
  $('redo').disabled = !state.redo.length;
  renderScene(reset);
}
function displayProject() { return sceneDisplay(state).project; }
function resultLayoutVisible() { return sceneDisplay(state).readOnly; }
function updateSceneCaption() {
  const view = sceneDisplay(state);
  if (view.project) $('scene-description').textContent = `${view.label} · ${view.project.bodies.filter(b => b.role === 'magnet').length}個の磁石 · mm`;
}
function renderScene(reset = false) {
  const view = sceneDisplay(state);
  if (!view.available) state.showOptimized = false;
  const checkbox = $('show-optimized-layout');
  checkbox.disabled = !view.available || view.rf;
  checkbox.checked = state.showOptimized && view.available;
  checkbox.parentElement.title = view.available ? 'ON: 保存された最適化結果 / OFF: 編集中の配置。編集条件は変更しません。' : '収束した磁場を持つ最適化結果を読み込むと使用できます。';
  $('array-view').classList.toggle('result-layout-mode', view.readOnly);
  $('array-view').classList.toggle('rf-layout-mode', view.rf);
  document.querySelector('.workspace').classList.toggle('rf-layout-mode', view.rf);
  $('array-editor').inert = view.readOnly;
  $('outer-editor').inert = view.readOnly;
  document.querySelector('.editor-mode-tabs').inert = false;
  $('result-layout-notice').classList.toggle('hidden', !view.readOnly);
  $('result-layout-notice').textContent = view.rf ? `RF評価対象: ${state.resultId} · 保存された磁場と同じ配置です。磁石の編集へ戻るには「内側配列」「外側磁石」を選択してください。` : view.readOnly
    ? `${optimizationStatusLabel(state.results)} · ${state.resultId || state.original.source.run_id} · 表示のみ。チェックを外すと編集に戻ります。` : '';
  document.querySelector('.scene-help').textContent = view.readOnly
    ? 'ドラッグ: 回転　右ドラッグ: 視点移動　ホイール: 拡大　磁石をクリック: 保存結果の数値を確認'
    : 'ドラッグ: 回転　右ドラッグ: 視点移動　ホイール: 拡大　磁石をクリック: 寸法・配列条件を編集';
  $('no-selection').querySelector('p').textContent = view.readOnly
    ? '磁石やヨークを選択すると、保存された結果の位置・寸法・磁化を確認できます。'
    : '右側で生成元サイトを編集し、この欄で個々の部品の値を確認できます。';
  if (!view.project) return;
  if (!view.project.bodies.some(b => b.id === state.selected)) state.selected = null;
  // A delayed input preview must never overwrite the selected result snapshot.
  if (reset || scene?.project !== view.project) scene?.setProject(view.project, reset);
  scene?.setRFCoil(view.rf && nmrPanel.visible && !nmrPanel.inputError ? nmrPanel.coil : null, view.rf && nmrPanel.current() ? nmrPanel.evaluation?.preview_points_mm : null);
  const ymax = Math.max(50, ...view.project.bodies.map(b => Math.max(Math.abs(bodyBounds(b).min.y), Math.abs(bodyBounds(b).max.y))));
  $('clip-range').min = -ymax;
  $('clip-range').max = ymax;
  scene?.clip($('clip-enabled').checked, Number($('clip-range').value));
  $('clip-value').textContent = fmt(Number($('clip-range').value), 1) + ' mm';
  syncSceneRecipe();
  const validation = state.validation;
  const pairs = (validation?.pairs || []).filter(p => !['passed','contact','ok','allowed_contact','separated'].includes(p.status)).slice(0,10);
  scene?.highlightProblems(view.readOnly ? new Set() : new Set([...pairs.flatMap(p => [p.a,p.b]), ...(validation?.issues || []).flatMap(item => item.bodies || [])]));
  updateSceneCaption();
  renderParts(); renderInspector();
}
function setResultLayout(enabled) {
  if (state.showOptimized === enabled) return;
  state.showOptimized = enabled;
  renderScene();
  editor.updateStatus();
}
function bodySiteId(body) {
  if (!body) return null;
  if (body.array_site_id) return body.array_site_id;
  for (const recipe of resultLayoutVisible() ? [state.original.array_recipe] : [innerEditor.session?.recipe, innerEditor.session?.baseline]) {
    const key = Object.entries(recipe?.body_bindings || {}).find(([, id]) => id === body.id)?.[0];
    if (key) return key.replace(/:[LR]:\d+$/, '');
  }
  return null;
}
function renderParts() {
  const query = $('part-search').value.toLowerCase();
  const bodies = displayProject()?.bodies || [];
  $('part-count').textContent = bodies.length;
  $('part-list').innerHTML = bodies.filter(b => `${b.id} ${b.name}`.toLowerCase().includes(query)).map(body => `<div class="part-row ${body.id === state.selected ? 'selected' : ''}" data-body="${esc(body.id)}" role="option" aria-selected="${body.id === state.selected}"><span class="part-icon ${body.role === 'yoke' ? 'yoke' : ''}"></span><span class="part-name" title="${esc(body.name)}">${esc(body.name)}</span><span class="part-group">${body.array_site_id ? '配列' : '既存'}</span></div>`).join('');
  $('part-list').querySelectorAll('[data-body]').forEach(element => element.onclick = () => selectBody(element.dataset.body));
}
async function selectBody(id) {
  state.selected = id;
  renderParts();
  renderInspector();
  scene?.select(id);
  const body = displayProject()?.bodies.find(b => b.id === id);
  if (resultLayoutVisible()) {
    $('selection-details').open = true;
    $('selected-caption').textContent = body ? `保存結果 · ${body.name}` : '磁石を選択して結果の数値を確認';
    $('focus-site').disabled = !body;
    document.querySelector('.right-panel').classList.toggle('has-selection', Boolean(body));
    return;
  }
  const siteId = bodySiteId(body);
  if (siteId && innerEditor.session?.recipe.sites.some(s => s.id === siteId)) await selectSite(siteId);
  else if (outerEditor.descriptors?.some(group => group.body_ids.includes(id))) {
    if (await setEditorMode('outer')) outerEditor.focusBody(id);
  }
  else {
    scene?.setSiteSelection(null);
    $('selection-details').open = true;
  }
  $('selected-caption').textContent = displayProject()?.bodies.find(b => b.id === id)?.name || '';
  document.querySelector('.right-panel').classList.toggle('has-selection', Boolean(id));
}
function renderInspector() {
  const body = displayProject()?.bodies.find(b => b.id === state.selected);
  $('no-selection').classList.toggle('hidden', Boolean(body));
  $('body-inspector').classList.toggle('hidden', !body);
  if (!body) { $('selected-caption').textContent = resultLayoutVisible() ? '磁石を選択して結果の数値を確認' : '磁石を選択して条件を編集'; return; }
  $('selected-caption').textContent = `${resultLayoutVisible() ? '保存結果 · ' : ''}${body.name}`;
  const bounds = bodyBounds(body), g = body.geometry;
  const center = g.kind === 'prism'
    ? [g.vertices_mm.reduce((sum, p) => sum + p[0], 0) / g.vertices_mm.length, (g.y_interval_mm[0] + g.y_interval_mm[1]) / 2, g.vertices_mm.reduce((sum, p) => sum + p[1], 0) / g.vertices_mm.length]
    : ['x','y','z'].map(axis => (bounds.min[axis] + bounds.max[axis]) / 2);
  const sourceSiteId = bodySiteId(body);
  const removedSite = !resultLayoutVisible() && sourceSiteId && !innerEditor.session?.recipe.sites.some(s => s.id === sourceSiteId);
  const siteId = removedSite ? null : sourceSiteId;
  const outerGroup = outerEditor.descriptors?.find(group => group.body_ids.includes(body.id));
  const rows = [
    ['中心 X / Y / Z [mm]', center.map(v => fmt(v, 8)).join(' / ')],
    ['外接寸法 X / Y / Z [mm]', ['x','y','z'].map(a => fmt(bounds.max[a] - bounds.min[a], 8)).join(' / ')],
    ['Br X / Y / Z [T]', (body.magnetization?.Br_T || [0,0,0]).map(v => fmt(v, 8)).join(' / ')],
    ['材料', body.magnetization?.material_id || body.material_id || '—'],
    ['比透磁率 μr', fmt(body.magnetization?.mu_r)],
    ['共有角', body.group_id || '—'],
    ['生成サイト', removedSite ? sourceSiteId + '（入力案で削除予定）' : siteId || 'レシピ管理対象外'],
    ['左右 / 奥行片', body.array_side ? `${body.array_side} / ${(body.array_segment_index ?? 0) + 1}` : '保存形状']
  ];
  $('body-inspector').innerHTML = `<div class="selected-title"><span class="tag">${state.candidate ? '未適用候補' : state.draft ? '入力案・未検査' : '確定配置'} / ${body.role === 'yoke' ? '鉄ヨーク' : '永久磁石'}</span><h2>${esc(body.name)}</h2><span class="muted tiny">${esc(body.id)}</span></div><label class="check-row"><input id="body-visible" type="checkbox" ${scene?.hidden.has(body.id) ? '' : 'checked'}>表示する</label><dl class="inspector-values">${rows.map(([label, value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl><div class="inspector-note">${removedSite ? '入力案では削除予定のサイトです。表示は変更前の部品で、確定配置はまだ保持されています。' : siteId ? '位置・断面・奥行・共有角は生成元サイトで編集します。左右・前後の対称規則を保持します。' : 'この部品は今回の内側配列編集の対象外です。固定した周辺物として干渉確認に含めます。'}</div>${siteId ? '<button id="inspect-site" class="wide secondary">生成元サイトを編集</button>' : ''}`;
  $('body-visible').onchange = event => scene?.setVisible(body.id, event.target.checked);
  if (resultLayoutVisible()) {
    $('body-inspector').querySelector('.tag').textContent = `保存結果（表示のみ） / ${body.role === 'yoke' ? '鉄ヨーク' : '永久磁石'}`;
    $('body-inspector').querySelector('.inspector-note').textContent = state.rfMode ? '保存された磁場と同じ位置・寸法・磁化です。「内側配列」「外側磁石」で条件編集に戻れます。' : '保存された結果の位置・寸法・磁化です。初期条件や未適用の入力は保持しています。編集へ戻るには「最適化結果の配置」のチェックを外してください。';
    $('inspect-site')?.remove();
    return;
  }
  if (outerGroup) {
    $('body-inspector').querySelector('.inspector-note').textContent = '外側磁石の寸法・初期角度は、左右・前後の対称な磁石と一緒に変更できます。内側底辺の稜線を基準に、本体と磁化を連動して回転します。';
    const button = document.createElement('button');
    button.className = 'wide secondary'; button.textContent = '外側磁石の寸法・角度を編集';
    button.onclick = async () => { if (await setEditorMode('outer')) outerEditor.focusBody(body.id); };
    $('body-inspector').append(button);
  }
  if (siteId) $('inspect-site').onclick = () => selectSite(siteId);
}

function renderValidation(validation, label) {
  state.validation = validation;
  const badge = $('validation-badge');
  badge.className = 'pill ' + (!validation ? 'quiet' : validation.status === 'passed' ? 'good' : validation.status === 'failed' ? 'bad' : 'quiet');
  badge.textContent = !validation ? '未確認' : validation.status === 'passed' ? '合格' : validation.status === 'failed' ? '不適合' : '未確定';
  $('validation-summary').textContent = label || (!validation ? '現在の入力案を生成して、適用前に実形状を確認してください。' : validation.status === 'passed' ? `幾何検査に合格 · 最小非接触隙間 ${fmt(validation.minimum_gap_mm,6)} mm` : '不適合または未確定の項目があります。');
  const issues = validation?.issues || [], warnings = validation?.warnings || [];
  if (validation && validation.status !== 'passed') setDiagnosticsExpanded(true);
  const pairs = (validation?.pairs || []).filter(p => !['passed','contact','ok','allowed_contact','separated'].includes(p.status)).slice(0,10);
  const message = item => typeof item === 'string' ? item : item.message || item.detail || JSON.stringify(item);
  let html = issues.slice(0,10).map(item => `<div class="diagnostic-item bad">! ${esc(message(item))}</div>`).join('') + warnings.slice(0,10).map(item => `<div class="diagnostic-item warn-text">△ ${esc(message(item))}</div>`).join('');
  html += pairs.map(pair => `<div class="diagnostic-item bad" data-select="${esc(pair.a)}"><span>↔</span><span class="pair">${esc(pair.a)} / ${esc(pair.b)}</span><span>${fmt(pair.distance_mm,5)} mm / 要求 ${fmt(pair.required_mm,5)} mm</span></div>`).join('');
  if (validation) {
    html += `<div class="tiny ${validation.status === 'passed' ? 'good-text' : 'muted'}">最小実隙間 ${fmt(validation.minimum_gap_mm,6)} mm · 実形状 ${fmt(validation.checked_pairs,0)}ペア / 包絡 ${fmt(validation.broad_phase_pairs,0)}ペア · ヨーク残厚 ${fmt(validation.remaining_yoke_mm,5)} mm · ROI ${esc(validation.roi?.status || '未判定')}</div>`;
    if (validation.minimum_gap_pair) html += `<div class="diagnostic-item" data-select="${esc(validation.minimum_gap_pair[0])}"><span>最接近:</span><span class="pair">${esc(validation.minimum_gap_pair.join(' / '))}</span></div>`;
    html += `<div class="tiny muted">${esc(validation.scope || '現在角度の実形状を検査')}</div>`;
  }
  $('diagnostic-list').innerHTML = html;
  $('diagnostic-list').querySelectorAll('[data-select]').forEach(element => element.onclick = () => selectBody(element.dataset.select));
  scene?.highlightProblems(resultLayoutVisible() ? new Set() : new Set([...pairs.flatMap(p => [p.a,p.b]), ...issues.flatMap(item => item.bodies || [])]));
  if (!validation) $('envelope-summary').innerHTML = '';
}
function renderEnvelope(result) {
  if (!result) { $('envelope-summary').innerHTML = ''; return; }
  const good = result.status === 'certified' || result.status === 'not_applicable';
  const title = result.status === 'certified' ? '全回転範囲の隙間を保証' : result.status === 'not_applicable' ? '回転対象なし' : result.status === 'unsupported' ? 'この条件は包絡判定の対象外' : '包絡では全回転範囲を保証できません';
  $('envelope-summary').innerHTML = `<div class="diagnostic-item ${good ? 'good' : 'warn-text'}">${good ? '✓' : '△'} ${title} · 隙間下界 ${fmt(result.minimum_lower_bound_mm,6)} mm</div><div class="tiny muted">${esc(result.message || result.scope || '')}</div>${(result.issues || []).concat(result.warnings || []).map(item => `<div class="tiny warn-text">${esc(typeof item === 'string' ? item : item.message || JSON.stringify(item))}</div>`).join('')}${result.status === 'not_certified' ? '<div class="tiny muted">保証できないことは、現在の実形状の干渉確定とは異なります。</div>' : ''}`;
}
function switchTab(tab) {
  if (tab === 'design') tab = 'array';
  state.tab = tab;
  document.querySelectorAll('[data-tab]').forEach(button => { button.classList.toggle('active', button.dataset.tab === tab); button.setAttribute('aria-selected',String(button.dataset.tab === tab)); });
  document.querySelectorAll('.view').forEach(view => view.classList.toggle('active', view.id === tab + '-view'));
  document.querySelector('.workspace').classList.toggle('array-mode', tab === 'array');
  document.querySelector('.workspace').classList.toggle('rf-mode', tab === 'rf');
  if (tab === 'array') scene?.resize();
  updateSourceWarning();
  if (tab === 'axis') renderChart();
  fieldPanel.setActive(tab === 'maps');
  rfPanel.setActive(tab === 'rf');
  rfDeviceResults.setActive(tab === 'results');
  if(tab==='results')rfDeviceResults.refresh();
}
const metricDefs=[['mean_mT','平均 |B|','mT',5],['total_RMS_ppm','傾斜込み RMS','ppm',2],['residual_RMS_ppm','傾斜除去 RMS','ppm',2],['gradient_norm_T_m','ROI fit 勾配','T/m',5],['J','目的関数 J','',8],['objective_score_ppm','複合目的スコア','',2]];
function metricsOf(r){return r?.metrics||{};}
function renderResults(){
 const r=state.results;
 fieldPanel.setResults(r);
 nmrPanel.setResult(state.resultId,r);
 rfPanel.setResult(state.resultId,r,state.original);
 rfDeviceResults.setResult(state.resultId);
 $('result-state-title').textContent = r?.computed ? '計算ジョブの結果' : '保存結果の状態';
 $('result-archive').innerHTML = savedResultMarkup(r?.saved_result, r?.saved_result_error);
 $('result-design-load').classList.toggle('hidden', !r?.computed || !state.resultId);
 $('result-bundle-download').classList.toggle('hidden', !r?.computed || !state.resultId);
 $('result-bundle-download').disabled = r?.status?.optimization === 'not_run';
 $('result-bundle-download').title = r?.status?.optimization === 'not_run' ? '結果一式の出力は最適化結果が対象です。' : '条件・磁場分布・Z軸データ・評価量を含む、単独で再読込できるファイル';
 $('result-derived').classList.toggle('hidden', !r?.derived_quantities);
 $('result-derived-data').textContent = r?.derived_quantities ? JSON.stringify(compactDerivedQuantities(r.derived_quantities), null, 2) : '';
 if(!r){$('result-status').innerHTML='<p class="muted">この条件に保存結果は接続されていません。</p>';$('metrics-grid').innerHTML='';$('result-provenance').textContent='';$('compare-select').value='';renderChart();renderComparison();return;}
 const status=r.status||{},label={converged:'収束',passed:'合格',recorded:'記録あり',unknown:'記録なし',iteration_limit:'反復上限で終了',not_converged:'収束未認定',failed:'不合格',not_run:'未実施'};
 $('result-status').innerHTML=[['fem','FEM場'],['constraints','制約適合'],['verification','精度検証'],['optimization','最適化']].map(([k,title])=>`<div class="status-card"><span>${title}</span><strong class="${['converged','passed'].includes(status[k])?'good-text':'warn-text'}">${esc(label[status[k]]||status[k]||'記録なし')}</strong></div>`).join('');
 const m=metricsOf(r);$('metrics-grid').innerHTML=metricDefs.map(([k,title,u,d])=>`<div class="metric"><span>${title}</span><strong>${fmt(m[k],d)}</strong><small>${u}</small></div>`).join('');$('result-provenance').textContent=JSON.stringify({computed:r.computed,input_hash:r.input_hash,project_hash:r.project_hash,input_revision:r.input_revision,source:r.source,status:r.status,definitions:r.definitions,objective:r.objective||state.original?.objective,ROI:r.roi||state.original?.roi,numerics:state.original?.numerics},null,2);renderChart();renderComparison();
}
function renderChart(){const a=state.results?.axis,r=state.results?.roi||state.original?.roi;drawAxis($('axis-chart'),a,$('axis-component').value,r,state.comparison?.results?.axis,state.axisRange);const source=(state.results?.computed ? '計算結果 · ' + (state.resultId || '') + ' · ' : '') + (a?.canonical_label||(a?.alias_sources?.magnitude_T?.includes('p5')?'独立検証 p5':'保存場'));$('axis-notes').textContent=a?.count?`${source} · ${a.count.toLocaleString()}点 · ${(a.line?.x_mm??0)} / ${(a.line?.y_mm??0)} mmのZ平行線。${state.comparison?'青緑: 元ケース / 橙: 比較ケース。':''}グラフ上にカーソルを置くと保存サンプル値を表示します。`:'Z方向の数値サンプルが保存されていないケースです。磁場分布タブの保存画像をご確認ください。';if(!state.axisRange&&a?.series?.[a.x_key]){const x=a.series[a.x_key].filter(Number.isFinite);$('axis-min').value=Math.min(...x);$('axis-max').value=Math.max(...x);}}
function renderComparison(){if(!state.comparison){$('comparison-table').innerHTML='<p class="muted">比較するケースを選択すると、条件の違いと保存指標を表示します。</p>';return;}const a=metricsOf(state.results),b=metricsOf(state.comparison.results),p=state.original,q=state.comparison.project;const diff=[['ROI中心',p.roi?.center_mm,q.roi?.center_mm],['ROI全寸法',p.roi?.full_dimensions_mm,q.roi?.full_dimensions_mm],['ROI種類',p.roi?.shape,q.roi?.shape],['磁石数',p.bodies.filter(b=>b.role==='magnet').length,q.bodies.filter(b=>b.role==='magnet').length],['目的',p.objective,q.objective]].filter(([,x,y])=>JSON.stringify(x)!==JSON.stringify(y));$('comparison-table').innerHTML=(diff.length?`<p class="warn-text tiny">条件が異なります: ${diff.map(d=>esc(d[0])).join('、')}。目的値を同一条件の順位として扱わないでください。</p>`:'<p class="muted tiny">表示した主要条件に差はありません。材料・精度は出典も確認してください。</p>')+`<table><thead><tr><th>項目</th><th>元ケース</th><th>比較ケース</th></tr></thead><tbody>${metricDefs.map(([k,t,u,d])=>`<tr><td>${t} ${u}</td><td>${fmt(a[k],d)}</td><td>${fmt(b[k],d)}</td></tr>`).join('')}${diff.map(([k,x,y])=>`<tr><td>${esc(k)}</td><td>${esc(typeof x==='object'?JSON.stringify(x):x)}</td><td>${esc(typeof y==='object'?JSON.stringify(y):y)}</td></tr>`).join('')}</tbody></table>`;}



// Mutations below operate only on accepted projects. The editor owns provisional inputs.
$('array-preview').onclick = () => busy('候補を生成し、実形状と隙間を確認中…', async () => {
  await editor.preview();
  if (editor.candidate) switchTab('design');
});
$('array-apply').onclick = () => busy('候補を再検査して適用中…', () => editor.apply());
$('array-cancel').onclick = () => { editor.discard(); log('未適用の入力案を戻しました。確定配置を表示しています。'); };
$('edit-array').onclick = () => setEditorMode('inner');
$('edit-outer').onclick = () => setEditorMode('outer');
document.querySelectorAll('[data-editor-mode]').forEach(button => button.onclick = () => setEditorMode(button.dataset.editorMode));
$('case-select').onchange = event => loadCase(event.target.value);
$('reload-case').onclick = () => loadCase($('case-select').value);
$('save-project').onclick = saveProject;
$('result-design-load').onclick = () => { if (state.resultId) loadCase(state.resultId); };
$('result-bundle-download').onclick = () => {
  if (state.busy || !state.results?.computed || state.results.status?.optimization === 'not_run') return;
  const href = resultDownloadURL(state.resultId);
  if (!href) return;
  const anchor = document.createElement('a');
  anchor.href = href;
  anchor.download = '';
  anchor.click();
  log('条件・磁場・評価量を含む結果一式のダウンロードを要求しました。');
};
$('undo').onclick = () => undo();
$('redo').onclick = () => undo(true);
$('part-search').oninput = renderParts;
function readNameDraft() {
  if (!state.project) return;
  const value = $('project-name').value;
  state.nameDraft = value === projectUserLabel(state.project) ? null : value;
  $('dirty-badge').classList.toggle('hidden', !state.dirty && state.nameDraft === null);
}
function commitName() {
  // Also inspect the visible value so keyboard shortcuts do not depend on blur.
  readNameDraft();
  if (state.nameDraft === null) return;
  const name = state.nameDraft.trim();
  if (!name) throw Error('作業用ラベルを入力してください。');
  pushUndo();
  state.project.metadata ??= {};
  state.project.metadata.user_label = name;
  state.project.revision = (state.project.revision || 0) + 1;
  state.nameDraft = null;
  for (const target of [innerEditor, outerEditor]) if (target.session) {
    target.session.base = clone(state.project);
    target.session.preview = null;
  }
  markDirty();
  renderProject(false);
  editor.updateStatus();
}
$('project-name').oninput = readNameDraft;
$('project-name').onchange = readNameDraft;
$('apply-roi').onclick = () => {
  try {
    edit({type:'set_roi', changes:{center_mm:['x','y','z'].map(a => number('roi-' + a)), full_dimensions_mm:['x','y','z'].map(a => number('roi-d' + a))}}, 'ROIを更新');
  } catch (error) { toast(error.message, true); }
};
$('apply-constraints').onclick = () => {
  try {
    const changes = {};
    if ($('minimum-yoke').value.trim()) changes.minimum_yoke_mm = number('minimum-yoke');
    if ($('mean-floor').value.trim()) changes.mean_floor_T = number('mean-floor') / 1000;
    edit({type:'set_constraints', changes}, '制約値を更新');
  } catch (error) { toast(error.message, true); }
};
$('apply-objective').onclick = () => {
  try {
    const changes = {};
    document.querySelectorAll('[data-objective]').forEach(input => {
      const value = number(input.id);
      if (value !== state.project.objective[input.dataset.objective]) changes[input.dataset.objective] = value;
    });
    if (!Object.keys(changes).length) return toast('変更された項目はありません');
    edit({type:'set_objective', changes}, '目的関数の設定を更新');
  } catch (error) { toast(error.message, true); }
};
$('validate-button').onclick = () => busy('確定配置の実形状を確認中…', async () => {
  if (!state.project) return;
  const result = await api('/api/validate', {project:state.project});
  renderValidation(result.validation || result, '確定配置の診断（未適用の入力案は含みません）');
  log('確定配置の幾何検査が終了しました。');
});
$('envelope-button').onclick = () => busy('確定配置の回転包絡を確認中…', async () => {
  if (!state.project) return;
  renderEnvelope(await api('/api/envelope', {project:state.project}));
  log('確定配置の全回転範囲を確認しました。未適用の入力案は含みません。');
});

document.querySelectorAll('[data-tab]').forEach(button => button.onclick = () => switchTab(button.dataset.tab));
document.querySelectorAll('[data-view]').forEach(button => button.onclick = () => {
  scene?.view(button.dataset.view);
  document.querySelectorAll('[data-view]').forEach(other => other.classList.toggle('active', other === button));
});
$('fit-view').onclick = () => scene?.view('iso');
$('focus-site').onclick = () => resultLayoutVisible() || state.editorMode === 'outer' ? scene?.focusSelected() : scene?.focusSite();
$('show-optimized-layout').onchange = event => setResultLayout(event.target.checked);
$('show-lattice').onchange = event => scene?.setOptions({lattice:event.target.checked});
$('toggle-project').onclick = () => {
  const hidden = document.querySelector('.workspace').classList.toggle('project-collapsed');
  $('toggle-project').setAttribute('aria-expanded', String(!hidden));
};
$('toggle-editor').onclick = () => {
  const hidden = $('array-view').classList.toggle('editor-collapsed');
  $('toggle-editor').setAttribute('aria-expanded', String(!hidden));
  $('toggle-editor').textContent = hidden ? '設定を表示' : '3Dを広く';
};
function setDiagnosticsExpanded(expanded) {
  $('diagnostics').classList.toggle('expanded', expanded);
  $('diagnostics-tab').setAttribute('aria-expanded',String(expanded));
}
$('diagnostics-tab').onclick = () => setDiagnosticsExpanded(!$('diagnostics').classList.contains('expanded'));
let splitterStart = null;
const splitter = $('studio-splitter');
function setEditorWidth(width) {
  const available = $('array-view').clientWidth;
  const value = Math.max(330, Math.min(width, Math.max(330, available - 365), 680));
  $('array-view').style.setProperty('--editor-width', `${value}px`);
  splitter.setAttribute('aria-valuenow',String(Math.round(value)));
}
splitter.onpointerdown = event => {
  if (event.button !== 0) return;
  splitterStart = {x:event.clientX, width:$('editor-pane').getBoundingClientRect().width};
  splitter.setPointerCapture(event.pointerId);
  event.preventDefault();
};
splitter.onpointermove = event => {
  if (splitterStart) setEditorWidth(splitterStart.width + splitterStart.x - event.clientX);
};
splitter.onpointerup = splitter.onpointercancel = () => { splitterStart = null; };
splitter.onkeydown = event => {
  if (!['ArrowLeft','ArrowRight'].includes(event.key)) return;
  event.preventDefault();
  setEditorWidth($('editor-pane').getBoundingClientRect().width + (event.key === 'ArrowLeft' ? 25 : -25));
};
$('show-arrows').onchange = event => scene?.setOptions({arrows:event.target.checked});
$('show-poles').onchange = event => {
  const enabled = event.target.checked;
  scene?.setOptions({poles:enabled});
  $('pole-legend').classList.toggle('hidden', !enabled);
  $('scene-container').classList.toggle('poles-mode', enabled);
  document.querySelector('[data-selection-legend]').title = enabled
    ? '赤：Br方向側のN極、黒：逆方向側のS極（磁化ゼロは通常色）。輪郭の水色：同じ対称グループ、金色：クリックした部品。'
    : '水色の強調：同じサイト・外側グループの左右・前後の磁石。橙の磁石：直接クリックした部品。格子上の小球：サイト・空セル。';
};
$('show-roi').onchange = event => scene?.setOptions({roi:event.target.checked});
$('transparent-yoke').onchange = event => scene?.setOptions({transparent:event.target.checked});
function updateClip() {
  $('clip-range').disabled = !$('clip-enabled').checked;
  $('clip-value').textContent = number('clip-range').toFixed(1) + ' mm';
  scene?.clip($('clip-enabled').checked, number('clip-range'));
}
$('clip-enabled').onchange = updateClip;
$('clip-range').oninput = updateClip;
$('axis-component').onchange = renderChart;
$('axis-export').onclick = () => { if (!downloadCSV(state.results?.axis)) toast('出力できる保存データがありません', true); };
$('axis-apply-range').onclick = () => {
  try {
    const lo = number('axis-min'), hi = number('axis-max');
    if (lo >= hi) throw Error('Z範囲の上限を下限より大きくしてください。');
    state.axisRange = [lo, hi];
    renderChart();
  } catch (error) { toast(error.message, true); }
};
$('axis-roi-range').onclick = () => {
  const roi = state.results?.roi || state.original?.roi;
  if (!roi) return;
  const half = Math.max(roi.full_dimensions_mm[2], 2);
  state.axisRange = [roi.center_mm[2] - half, roi.center_mm[2] + half];
  $('axis-min').value = state.axisRange[0];
  $('axis-max').value = state.axisRange[1];
  renderChart();
};
$('axis-full-range').onclick = () => { state.axisRange = null; renderChart(); };
$('compare-select').onchange = event => {
  const id = event.target.value;
  if (!id) { state.comparison = null; renderComparison(); renderChart(); return; }
  busy('比較ケースを読み込み中…', async () => {
    const [project, results] = await Promise.all([api('/api/cases/' + encodeURIComponent(id)), api('/api/results/' + encodeURIComponent(id))]);
    state.comparison = {project:project.project || project, results};
    renderComparison();
    renderChart();
  });
};

$('open-project').onclick = () => busy('保存条件・結果の一覧を読み込み中…', async () => {
  const result = await api('/api/projects'), items = Array.isArray(result) ? result : result.projects || [];
  $('saved-project-list').innerHTML = items.length
    ? items.map(savedProjectMarkup).join('')
    : '<p class="muted">保存した条件・最適化結果はまだありません。</p>';
  $('saved-project-list').querySelectorAll('[data-open]').forEach(button => button.onclick = async () => {
    $('open-dialog').close();
    if (!await allowReplace()) return;
    await busy('保存条件・結果を読み込み中…', async () => {
      const result = await api('/api/projects/' + encodeURIComponent(button.dataset.open));
      const project = result.project || result;
      let results = null, original = null;
      if (project.source?.run_id) {
        try {
          const id = encodeURIComponent(project.source.run_id);
          [results, original] = await Promise.all([api('/api/results/' + id), api('/api/cases/' + id)]);
          original = original.project || original;
        } catch (error) { log('元の結果を読み込めません: ' + error.message, true); results = null; }
      }
      await installProject(project, {results, original, changed:true});
      log('保存条件・結果を開きました。');
    });
  });
  $('open-dialog').showModal();
});
$('export-project').onclick = async () => {
  if (state.busy || !state.project || !await resolveDraft()) return;
  await busy('実条件から保存名を生成中…', async () => {
    commitName();
    const result = await api('/api/condition-name', {project:state.project});
    download(JSON.stringify(result.project, null, 2), result.filename);
    log('実条件から自動命名した条件をJSON出力しました: ' + result.filename);
  });
};
$('import-project').onclick = () => { if (!state.busy) $('json-file').click(); };
$('json-file').onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  if (!await allowReplace()) { event.target.value = ''; return; }
  const isBundle = /\.magnetresult$/i.test(file.name);
  await busy(isBundle ? '結果一式の整合性を確認中…' : 'JSON条件の整合性を確認中…', async () => {
    if (isBundle) {
      const response = await fetch('/api/bundles/import', {method:'POST', headers:{'Content-Type':'application/octet-stream'}, body:file});
      const result = await response.json();
      if (!response.ok) throw Error(result.error || '結果一式を読み込めませんでした。');
      const project = result.project;
      if (!project?.source?.run_id) throw Error('結果一式に計算結果の識別情報がありません。');
      const id = encodeURIComponent(project.source.run_id);
      const [results, original] = await Promise.all([api('/api/results/' + id), api('/api/cases/' + id)]);
      await installProject(project, {results, original:original.project || original});
      await refreshCaseCatalog();
      switchTab('results');
      log('結果一式を読み込みました。保存した磁場分布・Z軸グラフ・評価量を参照できます。');
      return;
    }
    const raw = JSON.parse(await file.text());
    const result = await api('/api/import', {project:raw});
    await installProject(result.project || raw, {dirty:true, changed:true});
    switchTab('array');
    log('JSON条件を読み込みました。');
  });
  event.target.value = '';
};
$('help-button').onclick = () => $('help-dialog').showModal();
document.querySelectorAll('.dialog-close').forEach(button => button.onclick = () => button.closest('dialog').close());
$('clear-log').onclick = () => $('event-log').innerHTML = '';
document.addEventListener('keydown', event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') { event.preventDefault(); saveProject(); }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z' && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)) { event.preventDefault(); undo(event.shiftKey); }
});
window.addEventListener('beforeunload', event => {
  if (state.dirty || editor.pending || state.nameDraft !== null || rfPanel.hasUnsaved()) { event.preventDefault(); event.returnValue = ''; }
});

let chartResizeFrame = 0, lastChartSize = '';
new ResizeObserver(entries => {
  const rect = entries[0]?.contentRect;
  if (!rect || rect.width < 1 || rect.height < 1 || state.tab !== 'axis') return;
  const size = Math.round(rect.width) + 'x' + Math.round(rect.height);
  if (size === lastChartSize) return;
  lastChartSize = size;
  cancelAnimationFrame(chartResizeFrame);
  chartResizeFrame = requestAnimationFrame(renderChart);
}).observe($('axis-chart'));

async function init() {
  switchTab('array');
  try { scene = new MagnetScene($('scene-container'), selectBody, {onSiteSelect:selectSite, onCellSelect:async ({i,j}) => { if (resultLayoutVisible() || !await setEditorMode('inner')) return; innerEditor.focusCell(i,j); $('array-view').classList.remove('editor-collapsed'); $('toggle-editor').setAttribute('aria-expanded','true'); switchTab('array'); }}); }
  catch (error) {
    $('scene-error').classList.remove('hidden');
    $('scene-error').textContent = '3D表示を開始できません。WebGL設定をご確認ください。 ' + error.message;
    log('3D表示: ' + error.message, true);
  }
  try {
    const [, result] = await Promise.all([api('/api/health'), api('/api/cases')]);
    state.cases = Array.isArray(result) ? result : result.cases || [];
    updateCaseCatalog(state.cases);
    const initial = state.cases.find(c => c.id.includes('3mm6seg') && c.id.includes('roi40')) || state.cases[0];
    if (initial) await loadCase(initial.id);
    else log('利用できるケースがありません。JSON条件を読み込んでください。');
  } catch (error) {
    $('connection').innerHTML = '<i style="background:#ef7e7e"></i>接続エラー';
    toast(error.message, true);
    log(error.message, true);
  }
}
init();
