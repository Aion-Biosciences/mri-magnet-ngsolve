import {fingerprint} from './array_state.js';
import {savedResultMarkup} from './saved_results.js';

const TERMINAL = new Set(['completed', 'failed', 'cancelled']);
const STATUS = {
  queued:'待機中', validating:'条件を検査中', meshing:'メッシュ生成中', solving:'静磁場を計算中',
  optimizing:'最適化中', exporting:'結果を書き出し中', completed:'完了', failed:'失敗',
  cancelled:'中止', cancelling:'中止処理中'
};
const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
}[character]));
const finite = value => typeof value === 'number' && Number.isFinite(value);
const fmt = value => finite(value) ? String(Number(value.toPrecision(7))) : '—';
const modeLabel = mode => mode === 'optimize' ? 'GPU 最適化' : '初期条件の静磁場計算';
const gradientLabel = method => ({adjoint:'2右辺随伴法', two_rhs_adjoint:'2右辺随伴法', finite_difference:'有限差分勾配', finite_difference_gpu_forward:'有限差分勾配'}[method] || method || '勾配方式の記録なし');
const historyLabel = job => `${job.project_name || '条件名の記録なし'} · ${modeLabel(job.mode)} · ${STATUS[job.status] || job.status} · ${job.id}`;
const dateLabel = value => {
  const timestamp = Date.parse(value);
  return Number.isFinite(timestamp) ? new Date(timestamp).toLocaleString('ja-JP') : value || '未記録';
};
const active = job => Boolean(job?.id && !TERMINAL.has(job.status));
const unwrapJob = result => result?.job || result;

export function parseMaxIterations(raw) {
  const value = Number(raw);
  if (!String(raw).trim() || !Number.isSafeInteger(value) || value < 1 || value > 100) throw Error('最適化の反復上限は 1 以上、100 以下の整数で指定してください。');
  return value;
}

export function parseOptimizationOptions(maxIterations, gradientMethod, threads) {
  if (!['adjoint','finite_difference'].includes(gradientMethod)) throw Error('勾配の計算方法を選択してください。');
  const count = Number(threads);
  if (!String(threads).trim() || ![1,2,4].includes(count)) throw Error('CPU補助処理のスレッド数は 1・2・4 から選択してください。');
  return {max_iterations:parseMaxIterations(maxIterations), gradient_method:gradientMethod, threads:count};
}

export function computationProjectKey(project) {
  if (!project) return null;
  const physics = structuredClone(project);
  // Keep every unknown condition field; omit only presentation/provenance.
  for (const key of ['name','revision','id','source','metadata','validation','created_at','updated_at']) delete physics[key];
  return fingerprint(physics);
}

/** Numeric solver progress and process liveness are deliberately separate. */
export function computationProgress(job) {
  const progress = job?.progress || {}, rows = [];
  if (finite(progress.iteration)) rows.push(['最適化反復', String(progress.iteration)]);
  if (finite(progress.max_iterations)) rows.push(['反復上限', String(progress.max_iterations)]);
  if (finite(progress.evaluations)) rows.push(['目的関数評価', String(progress.evaluations)]);
  if (finite(progress.field_solves)) rows.push(['非線形磁場解析', String(progress.field_solves)]);
  if (finite(progress.adjoint_solves)) rows.push(['随伴線形求解', String(progress.adjoint_solves)]);
  if (finite(progress.fd_fallback_columns)) rows.push(['有限差分で補完した勾配列', String(progress.fd_fallback_columns)]);
  if (finite(progress.mesh_builds)) rows.push(['メッシュ生成', String(progress.mesh_builds)]);
  if (finite(progress.warm_starts)) rows.push(['同一形状の再利用', String(progress.warm_starts)]);
  if (finite(progress.objective)) rows.push(['目的関数', fmt(progress.objective)]);
  if (finite(progress.nonlinear_residual)) rows.push(['非線形残差', fmt(progress.nonlinear_residual)]);
  if (typeof progress.converged === 'boolean') rows.push(['FEM 収束', progress.converged ? '確認済み' : '未収束']);
  return rows;
}

export class ComputePanel {
  constructor(container, hooks) {
    this.container = container;
    this.hooks = hooks;
    this.project = null;
    this.jobs = new Map();
    this.availability = null;
    this.selectedId = null;
    this.maxIterationsInput = '25';
    this.gradientMethod = 'adjoint';
    this.threadsInput = '1';
    this.initialized = false;
    this.loading = false;
    this.starting = false;
    this.stopping = false;
    this.disposed = false;
    this.error = '';
    this.pollError = '';
    this.timer = null;
    this.polling = false;
    this.detailsOpen = false;
    this.detailsElement = null;
    this.detailsOpenRequested = false;
    this.refreshEpoch = 0;
    this.jobEpochs = new Map();
    this.jobRequests = new Map();
    this.watched = new Set();
    this.completedNotifications = new Set();
    container.addEventListener('click', event => {
      const target = event.target.closest?.('[data-compute-action]');
      if (!target || !container.contains(target)) return;
      const action = target.dataset.computeAction;
      const operation = action === 'single' || action === 'optimize' ? () => this.start(action)
        : action === 'cancel' ? () => this.cancel() : action === 'refresh' ? () => this.refresh()
        : action === 'open' ? () => this.openResult() : null;
      if (operation) this.runAction(operation);
    });
    container.addEventListener('input', event => {
      if (!event.target.matches?.('[data-compute-iterations]')) return;
      this.maxIterationsInput = event.target.value;
      this.updateButtons();
    });
    container.addEventListener('change', event => {
      if (event.target.matches?.('[data-compute-gradient]')) {
        this.gradientMethod = event.target.value;
        this.render();
        return;
      }
      if (event.target.matches?.('[data-compute-threads]')) {
        this.threadsInput = event.target.value;
        this.updateButtons();
        return;
      }
      if (!event.target.matches?.('[data-compute-job]')) return;
      this.selectedId = event.target.value || null;
      this.render();
    });
    container.addEventListener('toggle', event => {
      // A removed details element can still have a queued toggle event.
      if (!this.disposed && !this.detailsOpenRequested && event.target === this.detailsElement &&
          container.querySelector?.('[data-compute-details]') === event.target) {
        this.detailsOpen = event.target.open;
      }
    }, true);
    this.render();
  }

  get selectedJob() { return this.jobs.get(this.selectedId) || null; }
  get activeJobs() { return [...this.jobs.values()].filter(active); }

  async runAction(action) {
    try { return await action(); }
    catch (error) {
      if (this.disposed) return;
      this.error = error.message;
      this.hooks.error?.(error.message);
      this.hooks.log?.(error.message, true);
      this.render();
    }
  }

  async load(project) {
    if (this.disposed) return;
    this.project = project ? structuredClone(project) : null;
    this.render();
    return this.refresh();
  }

  async refresh() {
    if (this.disposed) return;
    const epoch = ++this.refreshEpoch;
    this.loading = true;
    this.render();
    try {
      const response = await this.hooks.api('/api/jobs');
      if (this.disposed || epoch !== this.refreshEpoch) return;
      if (!Array.isArray(response?.jobs)) throw Error('計算ジョブの一覧を読み取れません。');
      this.availability = response.availability || null;
      for (const job of response.jobs) this.acceptJob(job, {watch:active(job)});
      if (!this.jobs.has(this.selectedId)) this.selectedId = this.activeJobs[0]?.id || response.jobs[0]?.id || null;
      this.initialized = true;
      this.error = '';
      this.schedulePoll();
    } catch (error) {
      if (this.disposed || epoch !== this.refreshEpoch) return;
      throw error;
    } finally {
      if (!this.disposed && epoch === this.refreshEpoch) {
        this.loading = false;
        this.render();
        this.notifyStatus();
      }
    }
  }

  acceptJob(input, {watch = false} = {}) {
    const job = unwrapJob(input);
    if (!job || typeof job.id !== 'string' || !job.id || typeof job.status !== 'string') throw Error('計算ジョブの状態を読み取れません。');
    const previous = this.jobs.get(job.id);
    if (previous) {
      if (TERMINAL.has(previous.status) && !TERMINAL.has(job.status)) return false;
      const before = Date.parse(previous.updated_at), after = Date.parse(job.updated_at);
      if (Number.isFinite(before) && Number.isFinite(after) && after < before) return false;
      if (previous.status === 'cancelling' && !TERMINAL.has(job.status) && job.status !== 'cancelling') return false;
    }
    this.jobs.set(job.id, structuredClone(job));
    if (watch) this.watched.add(job.id);
    if ((active(job) && (!previous || !active(previous))) ||
        (job.status === 'completed' && previous?.status !== 'completed' && this.watched.has(job.id))) {
      this.detailsOpen = true;
      this.detailsOpenRequested = true;
    }
    if (job.status === 'completed' && job.result_id && this.watched.has(job.id) && !this.completedNotifications.has(job.id)) {
      this.completedNotifications.add(job.id);
      // The callback may install a different project and call load again.
      Promise.resolve().then(() => {
        if (!this.disposed) return this.hooks.onCompleted?.(structuredClone(job), {automatic:true});
      }).catch(error => {
        if (!this.disposed) {
          this.error = '計算は完了しましたが結果を開けませんでした。' + error.message;
          this.hooks.error?.(this.error);
          this.render();
        }
      });
    }
    return true;
  }

  async start(mode) {
    if (this.disposed || this.starting) return;
    if (!['single', 'optimize'].includes(mode)) throw Error('計算方法が不正です。');
    if (!this.project) throw Error('計算条件を読み込んでください。');
    if (this.activeJobs.length) throw Error('実行中の計算が終了してから次の計算を開始してください。');
    const backend = this.availability?.[mode];
    if (!backend?.available) throw Error(backend?.reason || '計算環境が利用できるか確認してください。');
    const options = mode === 'optimize' ? parseOptimizationOptions(this.maxIterationsInput, this.gradientMethod, this.threadsInput) : {};
    this.starting = true;
    this.error = '';
    this.render();
    this.notifyStatus();
    try {
      const project = await this.hooks.prepare(mode);
      if (!project || this.disposed) return;
      const payload = {project:structuredClone(project), mode, options};
      const job = unwrapJob(await this.hooks.api('/api/jobs', payload));
      if (this.disposed) return;
      this.acceptJob(job, {watch:true});
      this.selectedId = job.id;
      this.hooks.log?.(`${modeLabel(mode)}を開始しました。ジョブ ${job.id}`);
      this.schedulePoll();
      return job;
    } finally {
      if (!this.disposed) {
        this.starting = false;
        this.render();
        this.notifyStatus();
      }
    }
  }

  async cancel() {
    const job = this.selectedJob;
    if (this.disposed || this.stopping || !active(job) || job.status === 'cancelling') return;
    this.stopping = true;
    this.error = '';
    this.jobEpochs.set(job.id, (this.jobEpochs.get(job.id) || 0) + 1);
    this.render();
    try {
      const result = unwrapJob(await this.hooks.api(`/api/jobs/${encodeURIComponent(job.id)}/cancel`, {}));
      if (this.disposed) return;
      this.acceptJob(result, {watch:true});
      this.hooks.log?.('計算の中止を要求しました。終了状態が確認できるまで監視します。');
      this.schedulePoll();
      return result;
    } finally {
      if (!this.disposed) {
        this.stopping = false;
        this.render();
        this.notifyStatus();
      }
    }
  }

  async openResult() {
    const job = this.selectedJob;
    if (job?.status !== 'completed' || !job.result_id) return;
    await this.hooks.onCompleted?.(structuredClone(job), {automatic:false});
  }

  schedulePoll() {
    if (this.disposed || this.timer || this.polling || !this.activeJobs.length) return;
    this.timer = setTimeout(() => { this.timer = null; this.poll(); }, 2000);
  }

  async pollOne(id) {
    const epoch = this.jobEpochs.get(id) || 0, request = (this.jobRequests.get(id) || 0) + 1;
    this.jobRequests.set(id, request);
    let job;
    try { job = unwrapJob(await this.hooks.api('/api/jobs/' + encodeURIComponent(id))); }
    catch (error) {
      if (this.disposed || epoch !== (this.jobEpochs.get(id) || 0) || request !== this.jobRequests.get(id)) return;
      throw error;
    }
    if (this.disposed || epoch !== (this.jobEpochs.get(id) || 0) || request !== this.jobRequests.get(id)) return;
    this.acceptJob(job, {watch:true});
  }

  async poll() {
    if (this.disposed || this.polling) return;
    if (this.timer) { clearTimeout(this.timer); this.timer = null; }
    this.polling = true;
    try {
      const responses = await Promise.allSettled(this.activeJobs.map(job => this.pollOne(job.id)));
      if (this.disposed) return;
      const failures = responses.filter(result => result.status === 'rejected');
      this.pollError = failures.length ? '状態の取得に失敗しました。計算が停止したとは判定せず、再取得を続けます。 ' + failures[0].reason.message : '';
      this.renderStatus();
      this.notifyStatus();
    } finally {
      this.polling = false;
      this.schedulePoll();
    }
  }

  notifyStatus() {
    this.hooks.onStatus?.({starting:this.starting, active:this.activeJobs.length > 0, job:this.selectedJob});
  }

  buttonState() {
    let iterationsValid = true, optionsValid = true;
    try { parseMaxIterations(this.maxIterationsInput); } catch { iterationsValid = false; }
    try { parseOptimizationOptions(this.maxIterationsInput, this.gradientMethod, this.threadsInput); } catch { optionsValid = false; }
    const blocked = this.disposed || !this.project || this.loading || this.starting || this.activeJobs.length > 0;
    return {
      single:!blocked && this.availability?.single?.available === true,
      optimize:!blocked && optionsValid && this.availability?.optimize?.available === true,
      cancel:!this.stopping && active(this.selectedJob) && this.selectedJob.status !== 'cancelling',
      open:this.selectedJob?.status === 'completed' && Boolean(this.selectedJob.result_id),
      iterationsValid
    };
  }

  updateButtons() {
    const buttons = this.buttonState();
    for (const mode of ['single','optimize','cancel','open']) {
      const button = this.container.querySelector?.(`[data-compute-action="${mode}"]`);
      if (button) button.disabled = !buttons[mode];
    }
    const input = this.container.querySelector?.('[data-compute-iterations]');
    if (input) {
      if (buttons.iterationsValid) input.removeAttribute('aria-invalid');
      else input.setAttribute('aria-invalid', 'true');
    }
  }

  rememberDetailsState() {
    // Read the DOM synchronously: toggle is dispatched later than a selection change.
    // Explicit opening for a newly active/completed job takes priority once.
    if (!this.detailsOpenRequested && this.detailsElement &&
        this.container.querySelector?.('[data-compute-details]') === this.detailsElement) {
      this.detailsOpen = this.detailsElement.open;
    }
  }

  renderStatus() {
    const current = this.container.querySelector?.('[data-compute-current]');
    if (!current) { this.render(); return; }
    this.rememberDetailsState();
    current.innerHTML = this.renderJob(this.selectedJob);
    const errors = this.container.querySelector('[data-compute-errors]');
    if (errors) errors.innerHTML = this.errorMarkup();
    const select = this.container.querySelector('[data-compute-job]');
    if (select) for (const option of select.options) {
      const job = this.jobs.get(option.value);
      if (job) option.textContent = historyLabel(job);
    }
    const details = this.container.querySelector('[data-compute-details]');
    if (details && details.open !== this.detailsOpen) details.open = this.detailsOpen;
    this.detailsElement = details;
    this.detailsOpenRequested = false;
    this.updateButtons();
  }

  errorMarkup() {
    return `${this.error ? `<p class="warn-text tiny" role="alert">${esc(this.error)}</p>` : ''}
      ${this.pollError ? `<p class="warn-text tiny" role="status">${esc(this.pollError)}</p>` : ''}`;
  }

  renderJob(job) {
    if (!job) return '<p class="muted tiny">計算ジョブはまだありません。確定した条件から計算を開始できます。</p>';
    const rows = computationProgress(job);
    return `<div class="compute-current-job">
      <div class="card-heading"><h3>${modeLabel(job.mode)}</h3><span class="pill ${job.status === 'completed' ? 'good' : job.status === 'failed' ? 'bad' : 'quiet'}">${esc(STATUS[job.status] || job.status)}</span></div>
      <p class="compute-job-target">このジョブの計算対象: <strong>${esc(job.project_name || '条件名の記録なし')}</strong>${finite(job.input_revision) ? ` · REV ${job.input_revision}` : ''}</p>
      <p class="compute-job-id">${esc(job.id)} · ${job.backend === 'gpu' ? 'GPU CG / BDDC' : job.backend === 'cpu' ? 'CPU' : '実行環境の記録なし'}${job.mode === 'optimize' ? ' · '+esc(gradientLabel(job.gradient_method)) : ''}${finite(job.threads) ? ` · CPU ${esc(job.threads)} スレッド` : ''}</p>
      ${job.stage ? `<p class="tiny">処理: ${esc(job.stage)}</p>` : ''}${job.message ? `<p class="tiny">${esc(job.message)}</p>` : ''}
      <div class="compute-progress"><h4>数値計算の進捗</h4>${rows.length ? `<dl>${rows.map(([label,value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>` : '<p class="tiny muted">数値進捗の記録待ちです。</p>'}</div>
      <div class="compute-heartbeat"><span>プロセスの生存確認</span><strong>${esc(dateLabel(job.heartbeat_at))}</strong>${finite(job.elapsed_s) ? `<span>経過 ${fmt(job.elapsed_s)} 秒</span>` : ''}<p class="tiny muted">生存確認時刻は、反復の進行や収束を示す値ではありません。</p></div>
      ${job.error ? `<p class="warn-text tiny">${esc(job.error)}</p>` : ''}
      ${savedResultMarkup(job.saved_result, job.saved_result_error)}
      <div class="compute-job-actions"><button type="button" data-compute-action="cancel">計算を中止</button><button type="button" data-compute-action="open" class="secondary">計算結果を表示</button></div>
    </div>`;
  }

  render() {
    if (this.disposed) return;
    this.rememberDetailsState();
    const single = this.availability?.single, optimize = this.availability?.optimize;
    const jobs = [...this.jobs.values()].sort((a,b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
    const modeStatus = (setting, fallback) => setting ? setting.available ? (setting.backend === 'gpu' ? 'GPU CG / BDDC' : setting.backend === 'cpu' ? 'CPU' : '利用可能') : setting.reason || '利用できません' : fallback;
    this.container.innerHTML = `<section class="compute-panel" aria-label="磁場計算の実行">
      <div class="card-heading"><div><span class="eyebrow">COMPUTE</span><h2>磁場を計算する</h2></div><button type="button" data-compute-action="refresh" ${this.loading ? 'disabled' : ''}>状態を更新</button></div>
      <p class="tiny muted compute-target" title="${esc(this.project?.name || '')}">${this.project ? `対象: ${esc(this.project.name || '読み込んだ条件')} · REV ${esc(this.project.revision ?? 0)}` : '計算条件を読み込んでください。'}</p>
      <div class="compute-start-options">
        <div><button type="button" class="primary" data-compute-action="single">初期条件で1回計算</button><p class="tiny muted">確定した配置を1回解析します。</p><p class="tiny compute-availability">${esc(modeStatus(single, '実行環境を確認中…'))}</p></div>
        <div><button type="button" class="primary" data-compute-action="optimize">GPUで最適化</button>
          <label>勾配の計算方法<select data-compute-gradient aria-label="勾配の計算方法" ${this.starting ? 'disabled' : ''}><option value="adjoint" ${this.gradientMethod === 'adjoint' ? 'selected' : ''}>随伴法</option><option value="finite_difference" ${this.gradientMethod === 'finite_difference' ? 'selected' : ''}>有限差分（比較用）</option></select></label>
          <p class="tiny muted">${this.gradientMethod === 'finite_difference' ? '各角度を少し変えて再解析します。比較・検証用です。' : '随伴法で、勾配取得のための磁場解析回数を減らします。'}</p>
          <label>最適化の反復上限<input type="number" step="1" min="1" max="100" data-compute-iterations value="${esc(this.maxIterationsInput)}" aria-label="最適化の反復上限" ${this.starting ? 'disabled' : ''}></label>
          <label>CPU補助処理のスレッド数<select data-compute-threads aria-label="CPU補助処理のスレッド数" ${this.starting ? 'disabled' : ''}>${[1,2,4].map(n=>`<option value="${n}" ${Number(this.threadsInput) === n ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
          <p class="tiny muted">CPU側の準備・残差評価などに適用します。</p>
          <p class="tiny compute-availability">${esc(modeStatus(optimize, '実行環境を確認中…'))}</p></div>
      </div>
      ${this.starting ? '<p class="tiny" role="status">確定条件を確認し、計算を開始しています…</p>' : ''}
      <details class="compute-details" data-compute-details ${this.detailsOpen ? 'open' : ''}><summary>計算の状態・履歴${jobs.length ? ` (${jobs.length})` : ''}</summary>
      ${jobs.length ? `<label class="compute-job-select">計算履歴<select data-compute-job aria-label="計算履歴">${jobs.map(job => `<option value="${esc(job.id)}" ${job.id === this.selectedId ? 'selected' : ''}>${esc(historyLabel(job))}</option>`).join('')}</select></label>` : ''}
      <div aria-live="polite" data-compute-current>${this.renderJob(this.selectedJob)}</div>
      </details>
      <div data-compute-errors>${this.errorMarkup()}</div>
    </section>`;
    this.detailsElement = this.container.querySelector?.('[data-compute-details]') || null;
    this.detailsOpenRequested = false;
    this.updateButtons();
  }

  dispose() {
    this.disposed = true;
    this.refreshEpoch++;
    clearTimeout(this.timer);
    this.timer = null;
  }
}
