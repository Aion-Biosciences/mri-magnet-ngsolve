import {RF_SECTIONS,renderRFEditor,rfStorageEditor,rfMeasurementMarkup,rfDesignKey,rfInputValue,rfSet,rfParameterUnavailable,rfEscape as esc} from './rf_editor.js';
import {validationMarkup} from './rf_validation_panel.js';
import {rfOptimizationData,rfOptimizationSnapshot,rfOptimizationResultMarkup} from './rf_optimization.js';
import {rfExecutionBlockers,rfExecutionWarnings,rfExecutionReadinessMarkup} from './rf_readiness.js';
const copy=x=>structuredClone(x);
const fmt=(x,n=3)=>Number.isFinite(x)?x.toLocaleString('ja-JP',{maximumFractionDigits:n}):'—';
const coilLabel=design=>({pcb:'PCB',litz:'リッツ線'}[design?.coil?.kind]||'RFコイル');
const statusLabel={queued:'準備待ち',preparing:'条件を準備中',running:'準備中',prepared:'準備完了・RF未計算',failed:'準備失敗',cancelled:'取消済み',cancel_requested:'取消要求済み',cancelling:'取消要求済み',interrupted:'中断',recovering:'状態を確認中'};
const jobModes=[['rf_single','単発RF解析'],['rf_sweep','周波数掃引'],['rf_optimize','RFコイル最適化']];
const activeJobStatuses=new Set(['queued','preparing','running','stopping','cancelling','cancel_requested','cancelrequested']);
const bytes=value=>!Number.isFinite(value)?'未確定':value>=1024**3?`${fmt(value/1024**3)} GiB`:value>=1024**2?`${fmt(value/1024**2)} MiB`:value>=1024?`${fmt(value/1024)} KiB`:`${fmt(value,0)} bytes`;
export function rfStorageMarkup(estimate){
  if(!estimate)return '<p class="rf-note">条件の確認後に容量の見積もりを表示します。</p>';
  const names={source_dc_bytes:'参照する静磁場',native_complex_av_bytes:'複素A/V',sampled_complex_vectors_bytes:'3D複素ベクトル',rf_mesh_bytes:'RFメッシュ',other_rf_bytes:'その他のRFデータ'};
  return `<p class="rf-storage-total">${estimate.estimated_total_bytes==null?`総容量は未確定 · 既知分 ${bytes(estimate.known_total_bytes)}`:`入力値からの総容量 ${bytes(estimate.estimated_total_bytes)}`}</p><dl class="rf-storage-components">${Object.entries(estimate.components||{}).map(([key,value])=>`<dt>${esc(names[key]||key)}</dt><dd>${bytes(value)}</dd>`).join('')}</dl>${estimate.source_dc_basis==='verified_input_files_only'?`<p class="rf-note">静磁場の入力ファイル分：${bytes(estimate.source_dc_known_bytes)}（完成保存量の下限）</p>`:''}<p class="rf-note ${estimate.fits_bundle_limit===false?'warn-text':''}">結果一式の上限 ${bytes(estimate.bundle_limit_bytes)} · ${estimate.fits_bundle_limit===false?'上限を超えます':estimate.fits_bundle_limit===true?'入力見積りは上限内':'未設定項目があるため上限内か未確定'}</p><p class="rf-note">圧縮前の見積りです。RF計算の実測値ではありません。${fmt(estimate.full_field_state_count,0)}周波数状態。保存データは自動間引きしません。</p>${estimate.notes?.length?`<details class="rf-advanced"><summary>見積もりの前提</summary>${estimate.notes.map(note=>`<p class="rf-note">${esc(note)}</p>`).join('')}</details>`:''}`;
}
export function rfGeometrySummary(geometry) {
  if(!geometry)return '<span>有効な条件を入力すると3Dを更新します。</span>';
  const s=geometry.summary||{},validation=geometry.validation||{};
  const outer=s.outer_diameter_m??geometry.outer_diameter_m;
  const z=s.bottom_z_m??s.plane_z_m??geometry.support_plane?.z_m??geometry.support_plane_z_m;
  const failed=validation.valid===false||validation.status==='failed';
  return `<span>外径 <b>${fmt(outer*1000)} mm</b></span><span>導体下面 Z <b>${fmt(z*1000)} mm</b></span><span>完成面との最小間隙 <b>${fmt(s.minimum_finished_clearance_m*1000)} mm</b></span><span>導体 <b>${(geometry.conductors||[]).length}</b></span><span class="${failed?'warn-text':''}">${esc(failed?'配置条件を要修正':validation.status==='passed'||validation.valid===true?'配置を確認':'配置プレビュー')}</span>`;
}
export function rfIssuesMarkup(geometry,readiness=null) {
  const v=geometry?.validation||{},issues=[...(v.errors||[]),...(v.issues||[]),...(v.warnings||[]),...(geometry?.warnings||[]),...(readiness?.issues||[]),...(readiness?.warnings||[])];
  const unique=[...new Set(issues.map(i=>typeof i==='string'?i:i.message||JSON.stringify(i)))];
  return (unique.length?`<ul>${unique.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'<p>入力条件の確認結果はプレビュー後に表示します。</p>')+(v.limitation?`<p>${esc(v.limitation)}</p>`:'');
}
export function rfReadinessMarkup(readiness){
  if(!readiness)return '<p class="rf-note">RFの材料・接触・数値条件を確認中です。</p>';
  const issues=readiness.issues||[];
  return `<p class="${readiness.ready?'rf-note':'warn-text'}">${readiness.ready?'RF求解の入力条件を確認しました。数値・モデルの妥当性は求解時に検証します。':`RF計算の前に ${issues.length} 件の入力条件を修正してください。`}</p>${issues.length?`<ul>${issues.map(row=>`<li>${esc(typeof row==='string'?row:row.message)}</li>`).join('')}</ul>`:''}`;
}
export function rfNumericalProgressMarkup(job){
  const p=job.numerical_progress||{},count=p.accepted_frequency_count;
  const frequency=Number.isFinite(p.frequency_hz)?fmt(p.frequency_hz/1e6,6)+' MHz':'—';
  const residual=Number.isFinite(p.linear_residual)?p.linear_residual.toExponential(3):job.status==='completed'?'保存情報なし':'未受理';
  return `<dt>${job.status==='completed'?'中心周波数':'評価中の周波数'}</dt><dd>${frequency}</dd><dt>受理済み周波数</dt><dd>${Number.isInteger(count)&&count>=0?count+' 点':'—'}</dd><dt>場の真の相対残差</dt><dd>${residual}</dd>`;
}
export function rfJobsMarkup(jobs=[]) {
  jobs=jobs.filter(j=>j.action!=='validate_reference');
  if(!jobs.length)return '<p class="rf-note">RFジョブはまだありません。基準モデルの求解は「数値検証」から実行できます。</p>';
  return jobs.map(j=>{
    const optimization=j.action==='optimize_device',solve=optimization||['solve_device','device_solve','solve'].includes(j.action);
    const label=solve?({running:optimization?'RF最適化中':'RF計算中',completed:optimization?'RF最適化終了（精度確認を参照）':'RF計算完了',failed:'RF計算失敗',cancelled:'中止',cancelling:'停止処理中'}[j.status]||statusLabel[j.status]||j.status):statusLabel[j.status]||j.status;
    const progress=j.numerical_progress||{};
    const optProgress=optimization?`<dt>実行した評価</dt><dd>${fmt(progress.evaluations??progress.optimizer_evaluations,0)}</dd><dt>暫定最良 SNR</dt><dd>${fmt(progress.best_snr,5)}</dd>`:'';
    return `<article class="rf-job"><div><strong>${esc(label||'状態不明')}</strong><span>${optimization?'RF SNR最適化':solve?'複素RF':esc({rf_single:'単発準備',rf_sweep:'周波数掃引の準備',rf_optimize:'最適化の準備'}[j.mode]||j.mode||'')}</span></div><small>${esc(j.id)}</small><p>${esc(j.message||j.reason||j.stage||'')}</p>${j.error?`<p class="warn-text rf-job-error"><b>失敗理由</b><br>${esc(typeof j.error==='string'?j.error:JSON.stringify(j.error))}</p>`:''}<dl><dt>数値計算</dt><dd>${solve?(j.status==='completed'?'計算済み（検証は結果を参照）':j.status==='running'?'実行中':'完了を未確認'):'未実施'}</dd><dt>開始</dt><dd>${esc(j.created_at||j.created_utc||j.started_at||'—')}</dd>${solve?`<dt>処理時間</dt><dd>${Number.isFinite(j.elapsed_s)?fmt(j.elapsed_s,1)+' s':'—'}</dd>${rfNumericalProgressMarkup(j)}${optProgress}`:''}</dl>${['queued','running','preparing','cancel_requested','cancelling'].includes(j.status)?`<button data-rf-action="cancel-job" data-rf-job="${esc(j.id)}">${solve?'RF計算を中止':'準備を取消'}</button>`:''}${solve&&j.status==='completed'?'<button data-rf-action="results">RF結果・比較を開く</button>':''}</article>`;
  }).join('');
}

export class RFPanel {
  constructor(container,hooks={}) {
    this.container=container;this.hooks=hooks;this.resultId=null;this.generation=0;this.revision=0;this.request=0;this.jobRequest=0;
    this.section='coil';this.available=false;this.loading=false;this.busy=false;this.active=false;this.design=null;this.geometry=null;this.project=null;
    this.savedDesigns=[];this.jobs=[];this.jobMode='rf_single';this.storageEstimate=null;this.error='';this.inputError='';this.message='';this.drafts=new Map();
    container.addEventListener('input',event=>this.input(event));
    container.addEventListener('change',event=>{if(event.target.dataset.rfImport!==undefined)this.importFile(event.target.files?.[0]);});
    container.addEventListener('click',event=>this.click(event));
    this.render();
  }
  dirty(){return Boolean(this.design&&this.savedKey!==rfDesignKey(this.design));}
  get previewPending(){const token=this.previewToken;return Boolean(token&&token.request===this.request&&token.generation===this.generation&&token.revision===this.revision);}
  hasUnsaved(){return this.dirty()||Boolean(this.optimizationPreviousDraft)||[...this.drafts.values()].some(d=>d.dirty||d.optimizationPreviousDraft);}
  activeJob(){return (this.jobs||[]).find(job=>activeJobStatuses.has(job.status))||null;}
  blockJobStart(){if(!this.fieldSnapshot&&!this.activeJob())return false;this.updateStatus();return true;}
  notify(){const snapshot=this.fieldSnapshot;this.hooks.onPreview?.({project:this.available?this.project:null,geometry:snapshot?.geometry||(!this.inputError?this.geometry:null),design:snapshot?.design||this.design,reset:this.resetScene,snapshot});this.resetScene=false;}
  clearComputedField(){this.fieldSnapshot=null;this.fieldRequest=(this.fieldRequest||0)+1;this.hooks.onFieldClear?.();}
  async showComputedResult(record){
    if(!record){this.clearComputedField();return;}
    if(!record.geometry||!record.design)throw Error('計算済みのコイル形状が保存結果にありません。RF結果の完全レポートを読み込んでください。');
    this.clearComputedField();
    const generation=this.generation,request=this.fieldRequest=(this.fieldRequest||0)+1;
    this.fieldSnapshot=record;this.notify();this.hooks.onHandles?.(false);this.updateStatus();
    if(record.geometry_only)return;
    try{await this.hooks.onFieldRequest?.(record,()=>generation===this.generation&&request===this.fieldRequest);}
    catch(error){if(generation===this.generation&&request===this.fieldRequest){this.error=error.message;this.clearComputedField();this.notify();this.updateStatus();}}
  }
  setActive(active){this.active=active;this.hooks.onActive?.(active);if(active){this.refreshJobs();this.startPoll();}else{clearTimeout(this.poll);}}
  remember(){if(this.resultId&&this.design)this.drafts.set(this.resultId,{design:copy(this.design),savedKey:this.savedKey,designId:this.designId,revision:this.revision,dirty:this.dirty(),optimizationPreviousDraft:this.optimizationPreviousDraft});}
  async setResult(resultId,result=null,project=null) {
    if(resultId===this.resultId&&this.initialized)return;
    this.remember();this.clearComputedField();this.initialized=true;this.resultId=resultId;const generation=++this.generation;this.revision=0;++this.request;clearTimeout(this.timer);clearTimeout(this.poll);
    this.available=false;this.loading=Boolean(resultId);this.busy=false;this.design=null;this.geometry=null;this.executionReadiness=null;this.storageEstimate=null;this.project=project;this.savedDesigns=[];this.jobs=[];this.error='';this.inputError='';this.message='';this.source=null;this.savedKey=null;this.designId=null;
    this.optimization=null;this.optimizationId='';this.optimizationError='';this.optimizationPreviousDraft=null;this.optimizationRequest=(this.optimizationRequest||0)+1;
    this.optimizationArchiveId=resultId?.startsWith('bundle_')&&['completed','cancelled','failed','interrupted'].includes(result?.saved_result?.rf_summary?.optimization_status)?resultId:'';
    this.render();this.notify();if(!resultId)return;
    try {
      const data=await this.hooks.api('/api/rf/context?result_id='+encodeURIComponent(resultId));
      if(generation!==this.generation)return;
      this.available=Boolean(data.available);if(!this.available){this.message=data.reason||data.message||'RF設計には検証済みの3次元磁場が必要です。';return;}
      this.accept(data);const draft=this.drafts.get(resultId);
      if(draft?.optimizationPreviousDraft)this.optimizationPreviousDraft=draft.optimizationPreviousDraft;
      if(draft&&draft.savedKey!==rfDesignKey(draft.design)){this.design=copy(draft.design);this.savedKey=draft.savedKey;this.designId=draft.designId;this.revision=draft.revision;this.optimizationPreviousDraft=draft.optimizationPreviousDraft;this.geometry=null;this.message='この保存結果の未保存RF条件を復元しました。';}
      this.resetScene=true;
    }catch(error){if(generation===this.generation)this.error=error.message;}
    finally{if(generation===this.generation){this.loading=false;this.render();this.notify();if(this.available&&!this.geometry)this.preview();if(this.active)this.startPoll();}}
  }
  accept(data,{saved=true}={}) {
    if(data.design)this.design=copy(data.design);
    if(data.geometry!==undefined)this.geometry=data.geometry;
    if(data.execution_readiness!==undefined)this.executionReadiness=data.execution_readiness;
    this.storageEstimate=data.storage_estimate||null;
    if(data.project)this.project=data.project;
    this.source=data.source_dc||data.source||this.design?.source_dc||this.source;
    if(data.saved_designs)this.savedDesigns=data.saved_designs;
    if(data.jobs)this.jobs=data.jobs;
    this.capabilities=data.capabilities||this.capabilities;this.catalogs=data.catalogs||this.catalogs;
    if(saved){this.designId=data.design_id||data.id||null;this.savedKey=this.design?rfDesignKey(this.design):null;}
  }
  input(event) {
    const target=event.target,path=target.dataset.rf;
    if(target.dataset.rfOptimizationSelect!==undefined){this.optimizationId=target.value;this.optimization=null;this.refreshOptimization();return;}
    if(target.dataset.rfFieldOption){const change={[target.dataset.rfFieldOption]:target.dataset.rfFieldOption==='phase_deg'?Number(target.value):target.value};this.fieldDisplayOptions={quantity:'B',...this.fieldDisplayOptions,...change};for(const control of this.container.querySelectorAll('[data-rf-field-option]'))if(['component','axis','phase_deg'].includes(control.dataset.rfFieldOption))control.disabled=this.fieldDisplayOptions.quantity==='loss';this.hooks.onFieldOptions?.(change);return;}
    if(target.dataset.rfJobMode!==undefined){if(jobModes.some(x=>x[0]===target.value))this.jobMode=target.value;return;}
    if(target.dataset.rfVectorField!==undefined&&this.design?.storage&&!this.busy){this.clearComputedField();const value=target.dataset.rfVectorField,fields=this.design.storage.save_vector_fields;this.design.storage.save_vector_fields=target.checked?[...new Set([...fields,value])]:fields.filter(x=>x!==value);++this.revision;++this.request;this.storageEstimate=null;clearTimeout(this.timer);this.updateStatus();this.notify();this.timer=setTimeout(()=>this.preview(),350);return;}
    if(target.dataset.rfChoice!==undefined&&this.design&&!this.busy){const row=this.design.optimization.parameters[Number(target.dataset.rfParameter)],value=target.dataset.rfChoice;if(!row||row.kind!=='catalog')return;this.clearComputedField();row.choices=target.checked?[...new Set([...row.choices,value])]:row.choices.filter(x=>x!==value);++this.revision;++this.request;this.inputError='';this.error='';this.geometry=null;clearTimeout(this.timer);this.updateStatus();this.notify();this.timer=setTimeout(()=>this.preview(),350);return;}
    if(!path||!this.design||this.busy)return;
    this.clearComputedField();this.executionReadiness=null;
    this.error='';this.message='';
    try{rfSet(this.design,path,rfInputValue(target));
      if(path==='coatings.contact'&&target.value==='conductive'){
        this.design.coatings.contact_resistance_ohm=0;
        const resistance=this.container.querySelector('[data-rf="coatings.contact_resistance_ohm"]');
        if(resistance){resistance.value='0';resistance.setAttribute?.('aria-invalid','false');}
      }
      if(path==='numerics.linear_backend'){this.design.numerics.backend=target.value==='cudss'?'gpu':'cpu';if(this.design.numerics.fallback_backend===target.value)this.design.numerics.fallback_backend=null;}
      if(path==='numerics.profile'&&target.value==='local')this.design.numerics.worker_threads=1;
      target.setAttribute?.('aria-invalid','false');this.inputError='';this.inputErrorPath='';}
    catch(error){this.inputError=error.message;this.inputErrorPath=path;target.setAttribute?.('aria-invalid','true');}
    for(const input of this.container.querySelectorAll('[data-rf]'))try{rfInputValue(input);}catch(error){this.inputError=error.message;this.inputErrorPath=input.dataset.rf;}
    ++this.revision;++this.request;clearTimeout(this.timer);this.geometry=null;this.storageEstimate=null;this.updateStatus();this.notify();
    if((['coil.kind','pcb.layers','numerics.linear_backend','numerics.profile'].includes(path)||path.startsWith('optimization.parameters.')&&path.endsWith('.enabled'))&&!this.inputError)this.renderEditor();
    if(!this.inputError)this.timer=setTimeout(()=>this.preview(),350);
  }
  changeFromScene(change) {
    if(!this.design||this.busy)return;
    this.clearComputedField();this.executionReadiness=null;
    if(Array.isArray(change.center_xy_m))this.design.coil.center_xy_m=change.center_xy_m;
    if(Number.isFinite(change.lift_m))this.design.coil.lift_m=Math.max(0,change.lift_m);
    if(Number.isFinite(change.inner_diameter_m))this.design.coil.inner_diameter_m=Math.max(.0001,change.inner_diameter_m);
    ++this.revision;++this.request;clearTimeout(this.timer);this.inputError='';this.error='';this.geometry=null;this.renderEditor();this.updateStatus();
    this.timer=setTimeout(()=>this.preview(),150);
  }
  async preview() {
    if(!this.available||!this.design||this.inputError||this.busy)return;
    const generation=this.generation,revision=this.revision,request=++this.request;
    this.previewToken={generation,revision,request};this.message='配置を確認中…';this.updateStatus();
    try{
      const data=await this.hooks.api('/api/rf/preview',{result_id:this.resultId,design:copy(this.design)});
      if(generation!==this.generation||revision!==this.revision||request!==this.request)return;
      this.accept(data,{saved:false});this.message=this.geometry?.validation?.status==='failed'?'配置条件に問題があります。「配置・未設定項目の確認」を修正してからジョブを準備してください。':'3Dを更新しました。RFのQ・SNRはまだ計算していません。';this.error='';this.notify();
    }catch(error){if(generation===this.generation&&revision===this.revision&&request===this.request){this.error=error.message;this.geometry=null;this.notify();}}
    finally{if(generation===this.generation&&revision===this.revision&&request===this.request){this.previewToken=null;this.updateStatus();}}
  }
  async action(label,callback,{allowInvalid=false}={}) {
    if(!this.available||!this.design||this.busy||this.inputError&&!allowInvalid)return;
    const generation=this.generation;clearTimeout(this.timer);++this.request;this.busy=true;this.error='';this.message=label;this.render();
    try{await callback(generation);}catch(error){if(generation===this.generation)this.error=error.message;}
    finally{if(generation===this.generation){this.busy=false;this.render();this.notify();}}
  }
  async save() {return this.action('RF条件を保存中…',async generation=>{const data=await this.hooks.api('/api/rf/designs',{result_id:this.resultId,design:copy(this.design)});if(generation!==this.generation)return;this.accept(data);this.message='RF条件を保存しました。磁石の条件・計算結果は保持されています。';this.remember();this.hooks.log?.('RF設計条件を保存しました。');});}
  async load(id) {
    if(!id)return;
    if(this.dirty()&&!await(this.hooks.confirmDiscard?.('未保存のRF条件を保存条件で置き換えます。')??Promise.resolve(globalThis.confirm?.('未保存のRF条件を保存条件で置き換えますか？')??false)))return;
    return this.action('保存したRF条件を読込中…',async generation=>{const data=await this.hooks.api('/api/rf/design?result_id='+encodeURIComponent(this.resultId)+'&id='+encodeURIComponent(id));if(generation!==this.generation)return;this.clearComputedField();this.accept(data);++this.revision;this.inputError='';this.message='保存したRF条件を読み込みました。';this.remember();},{allowInvalid:true});
  }
  async exportBundle() {return this.action('条件・静磁場を含む結果一式を保存中…',async generation=>{
    if(this.dirty()||!this.designId){const saved=await this.hooks.api('/api/rf/designs',{result_id:this.resultId,design:copy(this.design)});if(generation!==this.generation)return;this.accept(saved);}
    const data=await this.hooks.api('/api/rf/export',{result_id:this.resultId,design_id:this.designId});if(generation!==this.generation)return;
    this.hooks.onExport?.(data);this.message='静磁場とRF条件を含む結果一式を保存しました。RF場は未計算です。';
  });}
  exportJSON(){if(!this.design||this.inputError)return;this.hooks.onJSON?.(copy(this.design),'RF条件_'+(this.design.label||this.design.coil.kind)+'.rfdesign.json');}
  async importFile(file) {
    if(!file||!this.available||this.busy)return;
    if(file.size>4*1024*1024){this.error='RF条件JSONは4 MiB以下にしてください。';this.updateStatus();return;}
    if(this.dirty()&&!await(this.hooks.confirmDiscard?.('未保存のRF条件を読込ファイルで置き換えます。')??Promise.resolve(globalThis.confirm?.('未保存のRF条件を読込ファイルで置き換えますか？')??false)))return;
    try{const record=JSON.parse(await file.text());await this.action('RF条件を検証して読込中…',async generation=>{const data=await this.hooks.api('/api/rf/import',{result_id:this.resultId,record});if(generation!==this.generation)return;this.clearComputedField();this.accept(data);++this.revision;this.inputError='';this.message='RF条件を読み込みました。参照する静磁場との一致を確認しました。';this.remember();},{allowInvalid:true});}
    catch(error){this.error='RF条件を読み込めません: '+error.message;this.updateStatus();}
  }
  async prepareJob() {if(this.blockJobStart())return;const mode=this.container.querySelector('[data-rf-job-mode]')?.value||this.jobMode||'rf_single';this.jobMode=mode;return this.action('RFジョブの準備を開始…',async generation=>{
    const result=await this.hooks.api('/api/rf/jobs',{result_id:this.resultId,design:copy(this.design),mode});if(generation!==this.generation)return;
    const job=result.job||result;this.jobRequest=(this.jobRequest||0)+1;this.jobs=[job,...this.jobs.filter(x=>x.id!==job.id)];this.message='準備ジョブを開始しました。RF求解・最適化は実行しません。';this.section='saved';this.startPoll();
  });}
  async solveDevice(){if(this.blockJobStart())return;const blockers=rfExecutionBlockers(this);if(blockers.length){this.error='RF計算の前に入力条件を修正・再確認してください。 '+blockers[0].message;this.render();return;}return this.action('複素RF計算を開始…',async generation=>{
    const result=await this.hooks.api('/api/rf/solve',{result_id:this.resultId,design:copy(this.design)});if(generation!==this.generation)return;
    const job=result.job||result;this.jobRequest=(this.jobRequest||0)+1;this.jobs=[job,...this.jobs.filter(x=>x.id!==job.id)];this.section='saved';this.message='RF計算を開始しました。計算条件をジョブに固定し、完了後に結果を自動保存します。';this.startPoll();
  });}
  async optimizeDevice(){
    if(this.blockJobStart())return;
    const enabled=(this.design?.optimization?.parameters||[]).filter(row=>row.enabled);
    if(!enabled.length||enabled.some(row=>rfParameterUnavailable(this.design,row))||this.design?.optimization?.objective!=='snr_terminal'){
      this.error='SNR最大化の可変項目を選択し、固定が必要な項目のチェックを外してください。';this.section='optimization';this.render();return;
    }
    const blockers=rfExecutionBlockers(this);
    if(blockers.length){this.error='RF計算の前に入力条件を修正・再確認してください。 '+blockers[0].message;this.render();return;}
    return this.action('RFのSNR最適化を開始…',async generation=>{
      const response=await this.hooks.api('/api/rf/optimize',{result_id:this.resultId,design:copy(this.design)});
      if(generation!==this.generation)return;
      const job=response.job||response;this.jobRequest=(this.jobRequest||0)+1;this.jobs=[job,...this.jobs.filter(x=>x.id!==job.id)];
      this.optimizationId=job.id;this.optimization=null;this.section='optimization';this.message='磁石・B0・ROI・受信条件を固定してRF最適化を開始しました。';this.startPoll();await this.refreshOptimization();
    });
  }
  async refreshOptimization(){
    if(!this.available||!this.resultId)return;
    const jobs=(this.jobs||[]).filter(j=>j.action==='optimize_device');
    const identifier=this.optimizationId||jobs[0]?.id||this.optimizationArchiveId;
    if(!identifier){this.renderOptimization();return;}
    this.optimizationId=identifier;
    const generation=this.generation,request=this.optimizationRequest=(this.optimizationRequest||0)+1;
    try{
      const data=await this.hooks.api('/api/rf/optimization?id='+encodeURIComponent(identifier));
      if(generation!==this.generation||request!==this.optimizationRequest||identifier!==this.optimizationId)return;
      this.optimization=rfOptimizationData(data);this.optimizationError='';this.renderOptimization();
    }catch(error){if(generation===this.generation&&request===this.optimizationRequest){this.optimizationError=error.message;this.renderOptimization();}}
  }
  renderOptimization(){
    const node=this.container.querySelector('[data-rf-optimization-result]');if(!node)return;
    const jobs=(this.jobs||[]).filter(j=>j.action==='optimize_device');
    const archiveChoice=this.optimizationArchiveId?`<option value="${esc(this.optimizationArchiveId)}" ${this.optimizationArchiveId===this.optimizationId?'selected':''}>開いている保存結果</option>`:'';
    const choices=jobs.length||archiveChoice?`<label class="rf-field rf-opt-select"><span>保存したRF最適化</span><select data-rf-optimization-select>${archiveChoice}${jobs.map(j=>`<option value="${esc(j.id)}" ${j.id===this.optimizationId?'selected':''}>${esc(j.created_at||j.id)} · ${esc(j.status)}</option>`).join('')}</select></label>`:'';
    const html=choices+rfOptimizationResultMarkup(this.optimization,{job:jobs.find(j=>j.id===this.optimizationId),error:this.optimizationError,selected:this.fieldSnapshot?.optimization_view||'draft',canRestore:Boolean(this.optimizationPreviousDraft)});
    if(node.innerHTML!==html)node.innerHTML=html;
  }
  async showOptimizationView(kind){
    if(kind==='draft'){this.clearComputedField();this.hooks.onHandles?.(this.handles!==false);this.notify();this.updateStatus();this.renderOptimization();return;}
    const record=rfOptimizationSnapshot(this.optimization,kind);if(!record)return;
    this.clearComputedField();++this.request;clearTimeout(this.timer);
    this.fieldSnapshot={...copy(record),optimization_view:kind,geometry_only:true};
    this.notify();this.hooks.onHandles?.(false);this.updateStatus();this.renderOptimization();
  }
  editOptimizationBest(){
    const record=rfOptimizationSnapshot(this.optimization,'best');if(!record||this.busy)return;
    // Keep one explicit return point; merely viewing a result never mutates a draft.
    if(this.optimizationPreviousDraft){this.error='元の入力が退避されています。再度複製する前に、退避した入力を復元してください。';this.updateStatus();return;}
    this.optimizationPreviousDraft={design:copy(this.design),savedKey:this.savedKey,designId:this.designId,geometry:copy(this.geometry),inputError:this.inputError};
    this.clearComputedField();this.design=copy(record.design);this.designId=null;this.savedKey=null;this.geometry=copy(record.geometry);this.inputError='';this.error='';this.executionReadiness=null;++this.revision;++this.request;
    this.message='最良条件を編集用に複製しました。元の入力は退避してあり、戻すことができます。';this.remember();this.render();this.notify();this.preview();
  }
  restoreOptimizationDraft(){
    const previous=this.optimizationPreviousDraft;if(!previous||this.busy)return;
    this.clearComputedField();Object.assign(this,previous);this.optimizationPreviousDraft=null;this.executionReadiness=null;++this.revision;++this.request;this.error='';this.message='退避した入力を復元しました。';this.remember();this.render();this.notify();this.preview();
  }
  async resumeOptimization(id){
    if(!id||this.activeJob()||this.busy)return;
    return this.action('同じRF条件・残り予算で再開…',async generation=>{
      const response=await this.hooks.api('/api/rf/optimization/resume',{job_id:id});if(generation!==this.generation)return;
      const job=response.job||response;this.jobs=[job,...this.jobs.filter(x=>x.id!==job.id)];this.optimizationId=job.id;this.optimization=null;this.message='保存した探索条件で再開しました。右側の編集内容は再開条件には使いません。';this.startPoll();await this.refreshOptimization();
    });
  }
  workstationPreset(){
    if(!this.design||this.busy)return;
    this.clearComputedField();Object.assign(this.design.numerics,{backend:'cpu',profile:'workstation',worker_threads:8,blas_threads:1,linear_backend:'pardiso',fallback_backend:null});
    ++this.revision;++this.request;clearTimeout(this.timer);this.executionReadiness=null;this.inputError='';this.error='';this.message='CPU並列8スレッドを設定しました。';this.renderEditor();this.notify();this.preview();
  }
  async applyMaterialScenario(scenario){return this.action('RF材料の仮定ケースを設定中…',async generation=>{
    const data=await this.hooks.api('/api/rf/material-scenario',{result_id:this.resultId,design:copy(this.design),scenario});if(generation!==this.generation)return;
    this.clearComputedField();this.accept(data,{saved:false});++this.revision;this.message='仮定ケースを設定しました。物性値・出典・めっき厚を確認してからRFを計算してください。';
  });}
  async refreshJobs() {
    if(!this.available||!this.resultId)return;const generation=this.generation,request=this.jobRequest=(this.jobRequest||0)+1;
    try{const data=await this.hooks.api('/api/rf/jobs?result_id='+encodeURIComponent(this.resultId));if(generation!==this.generation||request!==this.jobRequest)return;const old=new Map(this.jobs.map(j=>[j.id,j.status]));this.jobs=Array.isArray(data)?data:data.jobs||[];if(this.jobs.some(j=>j.status==='completed'&&old.get(j.id)!=='completed'&&j.action!=='validate_reference'))this.hooks.onResultsChanged?.();this.jobError='';const error=this.container.querySelector('[data-rf-job-error]');if(error)error.textContent='';const node=this.container.querySelector('[data-rf-jobs]');if(node)node.innerHTML=rfJobsMarkup(this.jobs);this.updateStatus();if(this.section==='optimization')await this.refreshOptimization();}
    catch(error){if(generation===this.generation&&request===this.jobRequest){this.jobError=error.message;const node=this.container.querySelector('[data-rf-job-error]');if(node)node.textContent=this.jobError;}}
  }
  startPoll(){clearTimeout(this.poll);if(!this.active)return;this.poll=setTimeout(async()=>{await this.refreshJobs();if(this.section==='validation')await this.refreshValidation();this.startPoll();},2500);this.poll.unref?.();}
  async refreshValidation(){
    const previous=JSON.stringify([this.validation,this.validationError]);
    const generation=this.generation,request=this.validationRequest=(this.validationRequest||0)+1;
    try{const data=await this.hooks.api('/api/rf/validation');if(generation!==this.generation||request!==this.validationRequest)return;this.validation=data;this.validationError='';}
    catch(error){if(generation!==this.generation||request!==this.validationRequest)return;this.validationError=error.message;}
    if(this.section==='validation'&&previous!==JSON.stringify([this.validation,this.validationError]))this.renderEditor();
  }
  async startValidation(suite){
    if(this.validationBusy)return;this.validationBusy=true;this.validationRequest=(this.validationRequest||0)+1;this.validationError='';
    try{await this.hooks.api('/api/rf/validation/jobs',{result_id:this.resultId,suite});await this.refreshValidation();}
    catch(error){this.validationError=error.message;}
    finally{this.validationBusy=false;if(this.section==='validation')this.renderEditor();}
  }
  async cancelJob(id){if(!id)return;this.jobRequest=(this.jobRequest||0)+1;try{await this.hooks.api('/api/rf/jobs/cancel',{id});await this.refreshJobs();}catch(error){this.error=error.message;this.updateStatus();}}
  click(event) {
    const sectionTarget=event.target.closest('[data-rf-section]'),sectionName=sectionTarget?.dataset.rfSection;
    if(sectionName){if(this.inputError||this.busy){this.updateStatus();if(this.inputError)this.focusInput(this.inputErrorPath);return;}this.section=sectionName;this.renderEditor();if(sectionName==='validation')this.refreshValidation();if(sectionName==='optimization')this.refreshOptimization();const body=this.container.querySelector('[data-rf-editor]');if(body)body.scrollTop=0;this.focusInput(sectionTarget.dataset.rfFocus);return;}
    const target=event.target.closest('[data-rf-action]'),action=target?.dataset.rfAction;if(!action)return;
    if(action==='save')this.save();if(action==='preview')this.preview();if(action==='export')this.exportBundle();if(action==='json')this.exportJSON();
    if(action==='load')this.load(this.container.querySelector('[data-rf-saved-select]')?.value);
    if(action==='import')this.container.querySelector('[data-rf-import]')?.click();
    if(action==='jobs')this.refreshJobs();if(action==='prepare')this.prepareJob();if(action==='cancel-job')this.cancelJob(target.dataset.rfJob);
    if(action==='solve')this.solveDevice();if(action==='results')this.hooks.onResults?.();
    if(action==='optimize')this.optimizeDevice();if(action==='optimization-refresh')this.refreshOptimization();
    if(action==='optimization-view')this.showOptimizationView(target.dataset.rfOptView);
    if(action==='optimization-edit-best')this.editOptimizationBest();if(action==='optimization-restore-draft')this.restoreOptimizationDraft();
    if(action==='optimization-resume')this.resumeOptimization(target.dataset.rfJob);
    if(action==='workstation-preset')this.workstationPreset();
    if(action==='snr-objective'&&this.design){this.design.optimization.objective='snr_terminal';++this.revision;++this.request;this.renderEditor();this.preview();}
    if(action==='fix-parameter'&&this.design){const row=this.design.optimization.parameters[Number(target.dataset.rfParameter)];if(row){row.enabled=false;++this.revision;++this.request;this.renderEditor();this.preview();}}
    if(action==='material-scenario')this.applyMaterialScenario(target.dataset.rfScenario);
    if(action==='edit-layout'){this.showOptimizationView('draft');}
    if(action==='validation-refresh')this.refreshValidation();
    if(action==='validation-smoke')this.startValidation('smoke');
    if(action==='validation-reference')this.startValidation('reference');
    if(action==='cancel-validation'){this.hooks.api('/api/rf/jobs/cancel',{id:target.dataset.rfJob}).then(()=>this.refreshValidation()).catch(error=>{this.validationError=error.message;this.renderEditor();});}
    if(action==='nominal-thickness'&&this.design){this.clearComputedField();this.design.pcb.copper_thickness_m=this.design.pcb.nominal_oz*35e-6;this.revision++;this.renderEditor();this.preview();}
    if(action.startsWith('layer-')&&this.design){this.clearComputedField();const key=target.dataset.rfLayer,rows=this.design.coatings[key],i=Number(target.dataset.rfIndex);if(!Array.isArray(rows))return;if(action==='layer-add'&&rows.length<8)rows.push({material_id:'Cu',thickness_m:null,status:'unknown'});if(action==='layer-remove')rows.splice(i,1);if(action==='layer-up'&&i>0)[rows[i-1],rows[i]]=[rows[i],rows[i-1]];if(action==='layer-down'&&i<rows.length-1)[rows[i+1],rows[i]]=[rows[i],rows[i+1]];++this.revision;this.renderEditor();this.preview();}
    if(action==='view')this.hooks.onView?.(target.dataset.rfView);
    if(action==='fit-coil')this.hooks.onFitCoil?.();
    if(action==='toggle-handles'&&!this.fieldSnapshot){this.handles=this.handles===false;this.hooks.onHandles?.(this.handles);target.setAttribute('aria-pressed',String(this.handles));}
    if(action==='toggle-yoke'){this.transparent=!this.transparent;this.hooks.onYoke?.(this.transparent);target.setAttribute('aria-pressed',String(this.transparent));}
  }
  focusInput(path){
    if(!path)return;
    const fields=[...this.container.querySelectorAll('[data-rf]')];
    const input=fields.find(node=>node.dataset.rf===path)||fields.find(node=>node.dataset.rf?.startsWith(path+'.'));
    if(!input)return;
    for(let parent=input.parentElement;parent&&parent!==this.container;parent=parent.parentElement)if(parent.tagName==='DETAILS')parent.open=true;
    input.scrollIntoView?.({block:'nearest'});input.focus?.({preventScroll:true});
  }
  renderSaved() {
    const title=this.design?.label||'';
    return `<section class="rf-card"><h3>複素RF解析・最適化</h3><div data-rf-readiness>${rfReadinessMarkup(this.executionReadiness)}</div><p class="rf-note">編集中のコイルと固定した磁石・ROIで、損失、共振Q、理想源端SNRを計算します。未知のRF物性とめっき接触条件は「RF物性」「めっき」で設定してください。最適化する項目と上下限は「最適化」で設定します。</p><div class="rf-actions"><button data-rf-action="solve" class="primary">RFを1回計算</button><button data-rf-action="optimize">RFを最適化</button><button data-rf-action="results">RF計算結果・条件比較</button></div><p class="rf-note">計算資源は「回路・精度」で選択します。計算完了時に条件・静磁場・RF場・評価量を保存します。</p><p data-rf-job-error class="warn-text">${esc(this.jobError||'')}</p><div data-rf-jobs>${rfJobsMarkup(this.jobs)}</div></section>
    <section class="rf-card"><h3>RF条件の保存</h3><label class="rf-field"><span>設計ラベル</span><input data-rf="label" type="text" value="${esc(title)}"></label><p class="rf-note">同じ静磁場に対するRF条件を追加保存します。元の結果を上書きしません。</p><label class="rf-field"><span>保存した設計</span><select data-rf-saved-select><option value="">設計を選択…</option>${this.savedDesigns.map(s=>`<option value="${esc(s.id||s.design_id)}" ${(s.id||s.design_id)===this.designId?'selected':''}>${esc(s.label||s.name||s.summary?.label||s.id||s.design_id)} · ${esc(s.created_at||s.created_utc||'')}</option>`).join('')}</select></label><div class="rf-actions"><button data-rf-action="load">読込</button><button data-rf-action="save" class="primary">条件を保存</button></div><div class="rf-actions"><button data-rf-action="json">条件JSONを出力</button><button data-rf-action="import">条件JSONを読込</button></div><button class="rf-wide" data-rf-action="export">静磁場＋RF条件を結果一式に保存</button></section>
    <details class="rf-card"><summary>求解せずに実行条件を準備</summary><p class="rf-note">条件・幾何・参照元を検査し、実行用スナップショットだけを保存します。基準モデルのCPU検証は「数値検証」から実行します。</p><label class="rf-field"><span>準備するジョブ</span><select data-rf-job-mode>${jobModes.map(([value,label])=>`<option value="${value}" ${value===(this.jobMode||'rf_single')?'selected':''}>${label}</option>`).join('')}</select></label><div class="rf-actions"><button data-rf-action="prepare">条件を検証・ジョブを準備</button><button data-rf-action="jobs">状態更新</button></div></details>
    <section class="rf-card"><h3>保存容量の見積もり</h3><div data-rf-storage-estimate>${rfStorageMarkup(this.storageEstimate)}</div>${rfStorageEditor(this.design)}</section>
    ${rfMeasurementMarkup(this.design)}<details class="rf-card"><summary>設定と参照元を確認</summary><pre>${esc(JSON.stringify({source_dc:this.source,design:this.design},null,2))}</pre></details>`;
  }
  renderEditor(){
    const tabs=this.container.querySelector('[data-rf-sections]');if(tabs)tabs.innerHTML=RF_SECTIONS.map(([id,label])=>`<button data-rf-section="${id}" class="${this.section===id?'active':''}" aria-pressed="${this.section===id}">${label}</button>`).join('');
    const editor=this.container.querySelector('[data-rf-editor]');if(editor){
      const opened=this.section==='validation'?new Set([...editor.querySelectorAll('details[open][data-rf-detail]')].map(d=>d.dataset.rfDetail)):new Set();
      const scroll=editor.scrollTop;
      const scenarios=this.section==='materials'?`<section class="rf-card"><h3>仮定材料の感度ケース</h3><p class="rf-note">実測値がない場合の比較用です。現在の物性値を置き換え、仮定した出典を保存します。めっきの接触状態は「めっき」で別に指定してください。</p><div class="rf-actions">${[['nominal_assumed','公称の仮定'],['low_mu_assumed','低透磁率の仮定'],['high_mu_assumed','高透磁率の仮定']].map(([value,label])=>`<button data-rf-action="material-scenario" data-rf-scenario="${value}">${label}</button>`).join('')}</div></section>`:'';
      editor.innerHTML=this.section==='validation'?validationMarkup(this.validation,this.validationError):this.section==='saved'?this.renderSaved():(this.section==='optimization'?'<div data-rf-optimization-result></div>':'')+scenarios+renderRFEditor(this.design,this.section);
      for(const detail of editor.querySelectorAll('details[data-rf-detail]'))detail.open=opened.has(detail.dataset.rfDetail);
      editor.scrollTop=scroll;editor.inert=this.busy||this.validationBusy;
    }
    this.renderOptimization();this.updateStatus();
  }
  updateStatus(){
    const snapshot=this.fieldSnapshot,shownGeometry=snapshot?snapshot.geometry:this.geometry;
    const blockers=rfExecutionBlockers(this),blockingText=blockers.map(row=>row.message).join('\n');
    const execution=this.container.querySelector('[data-rf-execution-readiness]');
    if(execution){const previous=execution.querySelector?.('section');const scroll=previous?.scrollTop||0;execution.innerHTML=rfExecutionReadinessMarkup(blockers,{warnings:rfExecutionWarnings(this)});const current=execution.querySelector?.('section');if(current)current.scrollTop=scroll;}
    const active=this.activeJob(),notice=this.container.querySelector('[data-rf-active-job]');
    if(notice){notice.textContent=active?'この保存結果には進行中のRFジョブがあります。条件は編集・保存できます。':'';notice.classList.toggle('hidden',!active);}
    const unmet=this.executionReadiness?.ready===false?'RF計算の前に：'+(this.executionReadiness.issues?.[0]?.message||'求解条件を確認してください。'):'';
    const optimizationView=snapshot?.optimization_view==='baseline'?' · 最適化の初期条件':snapshot?.optimization_view==='best'?' · 最適化の選択候補':'';
    const viewNotice=snapshot?`計算済みの配置${optimizationView}を表示中です。新規計算には「編集中の条件へ戻る」を押し、3Dで条件を確認してください。`:'';
    const status=this.container.querySelector('[data-rf-status]');if(status){status.textContent=this.inputError||this.error||viewNotice||unmet||this.message||'入力すると3Dを更新します。';status.classList.toggle('warn-text',Boolean(this.inputError||this.error||(!snapshot&&unmet)));}
    const dirty=this.container.querySelector('[data-rf-dirty]');if(dirty){dirty.textContent=this.dirty()?'未保存の変更':this.designId?'保存済みのRF条件':'初期条件・未保存';dirty.classList.toggle('rf-unsaved',this.dirty()||!this.designId);}
    const field=this.container.querySelector('[data-rf-field-status]');if(field)field.textContent=snapshot?`3D：計算済みの${coilLabel(snapshot.design)}${optimizationView} · ${snapshot.design?.label||snapshot.identifier||snapshot.id}（保存結果・編集不可）。右側は別の編集用条件です。`:`3D：編集中の${coilLabel(this.design)} · 条件変更後のRF場は再計算が必要です。`;
    const fieldOptions=this.container.querySelector('[data-rf-field-controls]');if(fieldOptions){fieldOptions.classList.toggle('hidden',!snapshot);for(const option of fieldOptions.querySelectorAll?.('[data-rf-field-option]')||[])option.disabled=Boolean(snapshot?.geometry_only)||(this.fieldDisplayOptions?.quantity==='loss'&&['component','axis','phase_deg'].includes(option.dataset.rfFieldOption));}
    const returnButton=this.container.querySelector('[data-rf-action="edit-layout"]');if(returnButton)returnButton.textContent='編集中の条件へ戻る';
    const summary=this.container.querySelector('[data-rf-summary]');if(summary)summary.innerHTML=`<strong>${snapshot?'3D表示中・計算済み'+optimizationView:'編集中の配置'}：${esc(coilLabel(snapshot?.design||this.design))}</strong>`+rfGeometrySummary(shownGeometry);
    const context=this.container.querySelector('[data-rf-editor-context]');if(context)context.textContent=`編集用条件：${coilLabel(this.design)} · ${this.design?.label||'名称未設定'}。`+(snapshot?' 3Dの計算済み配置とは別です。変更すると編集中の配置へ戻ります。保存ボタンの対象もこの編集用条件です。':' この条件を3Dで表示しています。');
    const issues=this.container.querySelector('[data-rf-issues]');if(issues)issues.innerHTML=rfIssuesMarkup(shownGeometry,snapshot?null:this.executionReadiness);
    for(const readiness of this.container.querySelectorAll('[data-rf-readiness]'))readiness.innerHTML=rfReadinessMarkup(this.executionReadiness);
    const storage=this.container.querySelector('[data-rf-storage-estimate]');if(storage)storage.innerHTML=rfStorageMarkup(this.storageEstimate);
    const checks=this.container.querySelector('.rf-checks');if(checks){const label=checks.querySelector?.('summary');if(label)label.textContent=snapshot?'3D表示中の計算済み配置の確認':'編集中の配置・求解条件の確認';if(shownGeometry?.validation?.status==='failed'||(!snapshot&&this.executionReadiness?.ready===false))checks.open=true;}
    const handles=this.container.querySelector('[data-rf-action="toggle-handles"]');if(handles){handles.disabled=Boolean(snapshot);handles.setAttribute('aria-pressed',String(!snapshot&&this.handles!==false));}
    const help=this.container.querySelector('.rf-scene-help');if(help)help.textContent=snapshot?'計算済みの配置は編集できません。ドラッグ：視点回転 · ホイール：拡大':'色付きハンドルをドラッグ：寸法変更 · それ以外：視点回転 · ホイール：拡大。橙色の点線：追加Cuの外形包絡（詳細CADではありません）';
    const key=this.container.querySelector('.rf-scene-key');if(key)key.classList.toggle('hidden',Boolean(snapshot));
    for(const button of this.container.querySelectorAll('[data-rf-action="save"],[data-rf-action="export"],[data-rf-action="prepare"],[data-rf-action="solve"]'))button.disabled=Boolean(this.busy||this.inputError||!this.available);
    const prepare=this.container.querySelector('[data-rf-action="prepare"]');if(prepare)prepare.disabled=Boolean(prepare.disabled||snapshot||active||!this.geometry||this.geometry.validation?.status==='failed');
    for(const button of this.container.querySelectorAll('[data-rf-action="solve"]')){button.disabled=blockers.length>0;button.title=blockingText||'編集中のRF条件で計算します。';}
    for(const button of this.container.querySelectorAll('[data-rf-action="optimize"]')){button.disabled=blockers.length>0;button.title=blockingText||'可変項目と探索予算を指定し、磁石・B0・ROI・受信条件を固定してSNRを最大化します。';}
    for(const button of this.container.querySelectorAll('[data-rf-action="save"],[data-rf-action="export"]'))button.title='右側の編集中のRF条件を保存します。表示中の計算済み結果は変更しません。';
  }
  render(){
    const body=this.container.querySelector('[data-rf-body]');
    if(!body){this.container.innerHTML=`<div class="rf-heading"><div><span class="rf-eyebrow">RF COIL DESIGN</span><strong>RFコイル設計</strong><span class="pill quiet">第2章 · CPU基準検証</span></div><span data-rf-dirty></span></div><div class="rf-source" data-rf-source></div><div class="rf-top-actions"><button data-rf-action="save" class="primary">RF条件を保存</button><button data-rf-action="export">静磁場＋RF条件を保存</button><span>Q・RF場・SNR：未計算</span></div><div data-rf-empty class="rf-empty"></div><div data-rf-body class="rf-body"><section class="rf-scene-column"><div class="rf-view-toolbar"><button data-rf-action="view" data-rf-view="iso">等角</button><button data-rf-action="view" data-rf-view="top">上面 XY</button><button data-rf-action="view" data-rf-view="front">正面 XZ</button><button data-rf-action="view" data-rf-view="side">側面 YZ</button><button data-rf-action="fit-coil">コイルへ</button><button data-rf-action="toggle-handles" aria-pressed="true">編集ハンドル</button><button data-rf-action="toggle-yoke" aria-pressed="false">ヨーク透過</button></div><div id="rf-scene-container" class="rf-scene-container"><div class="rf-scene-key"><span class="rf-key-xy">● XY移動</span><span class="rf-key-height">● 高さ</span><span class="rf-key-diameter">● 内径</span></div><div class="rf-scene-help">色付きハンドルをドラッグ：寸法変更 · それ以外：視点回転 · ホイール：拡大<br>橙色の点線：追加Cuの外形包絡（詳細CADではありません）</div><div data-rf-scene-error class="rf-scene-error hidden"></div></div><div class="rf-summary" data-rf-summary></div><details class="rf-checks"><summary>配置・求解条件の確認</summary><div data-rf-issues></div></details></section><aside class="rf-editor-column"><div class="rf-sections" data-rf-sections></div><div class="rf-editor-scroll" data-rf-editor></div></aside></div><div class="rf-status" data-rf-status role="status"></div><input type="file" data-rf-import accept=".json,application/json" class="hidden">`;this.hooks.onMount?.(this.container.querySelector('#rf-scene-container'));}
    const chapter=this.container.querySelector('.rf-heading .pill');if(chapter)chapter.textContent='第4章 · RF解析・SNR最適化';
    const editorColumn=this.container.querySelector('.rf-editor-column');if(editorColumn&&!editorColumn.querySelector('[data-rf-editor-context]'))editorColumn.insertAdjacentHTML('afterbegin','<p class="rf-note" data-rf-editor-context style="padding:10px 12px;margin:0;border-bottom:1px solid #42515e" role="status"></p>');
    const actions=this.container.querySelector('.rf-top-actions');if(actions&&!actions.querySelector('[data-rf-action="optimize"]'))actions.innerHTML='<button data-rf-action="solve" class="primary">RFを1回計算</button><button data-rf-action="optimize">RFを最適化</button><button data-rf-action="results">RF計算結果・条件比較</button><button data-rf-action="save">RF条件を保存</button><button data-rf-action="export">静磁場＋RF条件を保存</button>';
    if(actions&&!this.container.querySelector('[data-rf-execution-readiness]'))actions.insertAdjacentHTML('afterend','<div data-rf-execution-readiness></div>');
    if(actions&&!this.container.querySelector('[data-rf-active-job]'))actions.insertAdjacentHTML('afterend','<p class="rf-note hidden" data-rf-active-job role="status"></p>');
    const sceneColumn=this.container.querySelector('.rf-scene-column');if(sceneColumn&&!sceneColumn.querySelector('[data-rf-field-status]'))sceneColumn.insertAdjacentHTML('afterbegin','<p class="rf-note" data-rf-field-status></p><div class="rf-view-toolbar hidden" data-rf-field-controls><label title="Jはリッツ線では束内平均です。損失密度はコイル体積内のみで、磁石・ヨークの表面損失は結果の損失内訳を参照してください。">物理量 <select data-rf-field-option="quantity"><option value="B">RF磁場 B1</option><option value="J">電流密度 J（束内平均）</option><option value="loss">時間平均のコイル損失密度</option></select></label><label>表示 <select data-rf-field-option="component"><option value="amplitude">ベクトル振幅</option><option value="phase">選択成分の位相</option><option value="real">選択成分の指定位相の実部</option></select></label><label>成分 <select data-rf-field-option="axis"><option value="z">Z成分</option><option value="x">X成分</option><option value="y">Y成分</option></select></label><label>位相 [deg] <input data-rf-field-option="phase_deg" type="number" min="-360" max="360" step="5" value="0" style="width:75px"></label><button data-rf-action="edit-layout">編集中の配置へ戻る</button></div>');
    const empty=this.container.querySelector('[data-rf-empty]'),content=this.container.querySelector('[data-rf-body]');
    empty.classList.toggle('hidden',this.available);content.classList.toggle('hidden',!this.available);empty.textContent=this.loading?'保存した3D磁場との対応を確認中…':this.error||this.message||'3次元磁場を保存した計算結果を開くと、RF条件を編集できます。';
    const source=this.container.querySelector('[data-rf-source]');source.textContent=this.source?`参照する保存結果：${this.source.project_name||this.project?.name||''} · ${this.resultId}（磁石・静磁場・ROIは固定）`:'参照する保存結果：未選択';
    this.renderEditor();this.updateStatus();
  }
  dispose(){this.active=false;clearTimeout(this.timer);clearTimeout(this.poll);this.clearComputedField();++this.generation;this.validationRequest=(this.validationRequest||0)+1;}
}
