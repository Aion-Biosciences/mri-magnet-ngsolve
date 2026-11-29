const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (value, digits=3) => Number.isFinite(value) ? value.toLocaleString('ja-JP',{maximumFractionDigits:digits}) : '—';
const copy = value => structuredClone(value);
export function nmrSettingsKey(settings) {
  const sort = value => Array.isArray(value) ? value.map(sort) : value && typeof value === 'object' ? Object.fromEntries(Object.keys(value).sort().map(key=>[key,sort(value[key])])) : value;
  return JSON.stringify(sort(settings));
}
export function nmrMetricsMarkup(report) {
  if (!report) return '<p class="muted">保存した3次元磁場から励起体積と受信SNRを評価します。</p>';
  const e=report.excitation||{}, b=report.center_B_T;
  const magnitude=Array.isArray(b) ? Math.hypot(...b) : Number.NaN;
  return `<div class="nmr-metrics"><div><span>ROI内の励起割合</span><strong>${fmt(e.percent,3)} <small>%</small></strong></div><div><span>励起体積 / ROI体積</span><strong>${fmt(e.volume_mm3,3)} <small>/ ${fmt(e.roi_volume_mm3,3)} mm³</small></strong></div><div><span>ROI中心の |B| / 共鳴周波数</span><strong>${fmt(magnitude*1000,5)} <small>mT / ${fmt(report.center_frequency_hz/1e6,6)} MHz</small></strong></div></div>
  <div class="table-wrap"><table class="nmr-q-table"><thead><tr><th>共振器 Q</th><th>等価RF抵抗 [Ω]</th><th>信号 RMS [nV]</th><th>雑音 RMS [nV]</th><th>概算 SNR</th></tr></thead><tbody>${(report.q_results||[]).map(row=>`<tr><td>${fmt(row.q,1)}</td><td>${fmt(row.resistance_ohm,5)}</td><td>${fmt(row.signal_rms_V*1e9,4)}</td><td>${fmt(row.noise_rms_V*1e9,4)}</td><td><strong>${fmt(row.snr,4)}</strong></td></tr>`).join('')}</tbody></table></div>`;
}
export function nmrConvergenceMarkup(report) {
  const convergence=report?.excitation?.convergence;
  if(!convergence)return '';
  return `<p class="${convergence.converged?'muted':'nmr-stale'}">${convergence.converged?'積分の細分化差は設定した目標内です。':'積分の細分化差が目標未達です。数値は暫定推定として扱い、高精細で再評価してください。'} ${fmt(report.sampling_points,0)} 点 · 励起割合の変化 ${fmt(convergence.volume_change_percentage_points,4)} ポイント · 信号変化 ${fmt(convergence.signal_relative_change*100,3)} %</p>`;
}
export function nmrModelNotesMarkup(report) {
  const warnings=Array.isArray(report?.warnings)?report.warnings:[];
  const labels={volume:'励起体積',frequency:'基準周波数',signal:'受信信号',phase:'励起位相と相反積分',noise:'受信雑音',snr:'SNR',q:'共振器Q',receive_bandwidth:'受信等価雑音帯域',inductance:'インダクタンス',sample_clearance:'試料と導体の近接確認',sample:'試料'};
  const definitions=Object.entries(report?.definitions||{}).map(([key,value])=>`<dt>${esc(labels[key]||key)}</dt><dd>${esc(value)}</dd>`).join('');
  return `${warnings.length?`<div class="nmr-definitions"><strong>この評価の注意点</strong><ul>${warnings.map(warning=>`<li>${esc(warning)}</li>`).join('')}</ul></div>`:''}
    <details class="nmr-definitions"><summary>計算の前提・数値精度・信号と雑音の定義</summary><p>励起条件: |f(r) − f(ROI中心)| ≤ 半帯域。体積はROI内で積分し、割合は励起体積 ÷ ROI体積です。受信SNRは信号と雑音をともにRMSで比較します。Qは試料・磁石・ヨーク配置後の受信回路との結合損失を除く値です。</p><p>RF感度は自由空間のコイルモデルから推定します。磁石・ヨークによるRF磁場の変形、実際の励起不均一、受信開始遅延・緩和・装置雑音の追加分を含まない概算です。</p><p>NFは標準雑音温度290 Kを基準に、プリアンプの等価入力雑音温度 290 × (10^(NF/10) − 1) Kへ換算します。指定した共振器温度は受動損失の熱雑音に別途適用します。</p>${definitions?`<dl>${definitions}</dl>`:''}${report?`<pre>${esc(JSON.stringify({convergence:report.excitation?.convergence,coil:report.coil},null,2))}</pre>`:''}</details>`;
}

export class NMRPanel {
  constructor(container, editor, hooks={}) {
    this.container=container;this.editor=editor;this.hooks=hooks;
    this.resultId=null;this.generation=0;this.revision=0;this.request=0;this.visible=true;
    this.settings=null;this.coil=null;this.evaluation=null;this.savedEvaluation=null;this.available=false;
    this.loading=false;this.evaluating=false;this.exporting=false;this.error='';this.message='';this.inputError='';
    for(const element of [container,editor]) {
      element.addEventListener('input',event=>this.input(event));
      element.addEventListener('change',event=>{if(event.target.dataset.nmrVisible!==undefined){this.visible=event.target.checked;this.notify();}});
      element.addEventListener('click',event=>this.click(event));
    }
    this.render();
  }
  current() { return Boolean(this.evaluation && this.evaluationKey===nmrSettingsKey(this.settings) && !this.inputError); }
  notify() { this.hooks.onPreview?.(this.available && this.visible && !this.inputError ? this.coil : null, this.current() ? this.evaluation?.preview_points_mm : null); }
  async setResult(id, result) {
    if(id===this.resultId && this.initialized) return;
    this.initialized=true;this.resultId=id;const generation=++this.generation;clearTimeout(this.timer);++this.request;
    this.available=false;this.settings=null;this.coil=null;this.evaluation=null;this.savedEvaluation=null;this.evaluationKey=null;
    this.evaluating=false;this.exporting=false;this.error='';this.message='';this.inputError='';this.loading=Boolean(id);
    this.render();this.notify();
    if(!id) return;
    try {
      const data=await this.hooks.api('/api/nmr/'+encodeURIComponent(id));
      if(generation!==this.generation)return;
      this.available=Boolean(data.available);
      if(!this.available){this.message=data.reason||data.message||'この保存結果には評価に必要な3次元磁場がありません。';return;}
      this.settings=copy(data.settings);this.coil=data.coil;this.evaluation=data.evaluation||null;this.savedEvaluation=data.saved_evaluation||null;this.source=data.source;
      this.evaluationKey=this.evaluation ? nmrSettingsKey(this.evaluation.settings||this.settings) : null;
    } catch(error) { if(generation===this.generation)this.error=error.message; }
    finally { if(generation===this.generation){this.loading=false;this.render();this.notify();} }
  }
  input(event) {
    const target=event.target, path=target.dataset.nmr;
    if(!path || !this.settings || this.evaluating || this.exporting)return;
    this.inputError='';this.error='';this.message='';
    if(path==='accuracy')this.settings.accuracy=target.value;
    else {
      let value=target.value==='' && path==='coil.inductance_uH' ? null : Number(target.value);
      if(value!==null && (!String(target.value).trim() || !Number.isFinite(value) || !target.checkValidity()))this.inputError='入力範囲を確認してください。3D表示は有効な値が揃うと更新されます。';
      if(!this.inputError){
        if(target.dataset.scale)value*=Number(target.dataset.scale);
        if(target.dataset.offset)value+=Number(target.dataset.offset);
        const keys=path.split('.');let object=this.settings;for(const key of keys.slice(0,-1))object=object[key];object[keys.at(-1)]=value;
      }
    }
    // Other invalid fields must remain blocking even when a different field is edited.
    for(const element of [this.container,this.editor])for(const input of element.querySelectorAll('[data-nmr]'))if(input.type==='number' && ((!input.value.trim() && input.dataset.nmr!=='coil.inductance_uH') || !input.checkValidity()))this.inputError='入力範囲を確認してください。';
    ++this.revision;++this.request;clearTimeout(this.timer);this.coil=null;this.renderResult();this.updateEditorStatus();this.notify();
    if(!this.inputError)this.timer=setTimeout(()=>this.preview(),300);
  }
  async preview() {
    if(!this.available || this.inputError)return;
    const generation=this.generation,revision=this.revision,request=++this.request;
    const settings=copy(this.settings);this.message='コイル位置を確認中…';this.updateEditorStatus();
    try {
      const data=await this.hooks.api('/api/nmr/preview',{result_id:this.resultId,settings});
      if(generation!==this.generation || revision!==this.revision || request!==this.request)return;
      this.coil=data.coil;this.error='';this.message='3Dに反映しました。変更した条件で再評価してください。';this.notify();
    } catch(error) {if(generation===this.generation && revision===this.revision && request===this.request){this.coil=null;this.error=error.message;this.notify();}}
    finally {if(generation===this.generation && revision===this.revision && request===this.request){this.renderResult();this.updateEditorStatus();}}
  }
  async evaluate() {
    if(!this.available || this.inputError || this.evaluating || this.exporting)return;
    clearTimeout(this.timer);++this.request;const generation=this.generation,revision=this.revision;
    this.evaluating=true;this.error='';this.message='保存磁場を評価中…（FEMの再計算は行いません）';this.render();
    try {
      const data=await this.hooks.api('/api/nmr/evaluate',{result_id:this.resultId,settings:copy(this.settings)});
      if(generation!==this.generation || revision!==this.revision)return;
      this.settings=copy(data.settings||this.settings);this.coil=data.coil;this.evaluation=data.evaluation;this.savedEvaluation=data.saved_evaluation;
      this.evaluationKey=nmrSettingsKey(this.evaluation.settings||this.settings);this.message='評価を保存しました。条件・磁場を含む結果一式として出力できます。';
      this.hooks.log?.('NMR励起体積と概算SNRを評価・保存しました。');
    } catch(error) {if(generation===this.generation)this.error=error.message;}
    finally {if(generation===this.generation){this.evaluating=false;this.render();this.notify();}}
  }
  async export() {
    if(!this.current() || this.evaluating || this.exporting)return;
    const id=this.savedEvaluation?.id||this.evaluation?.evaluation_id;if(!id)return;
    const generation=this.generation;this.exporting=true;this.error='';this.message='NMR評価を含む結果一式を作成中…';this.render();
    try {
      const data=await this.hooks.api('/api/nmr/export',{result_id:this.resultId,settings:copy(this.settings),evaluation_id:id});
      if(generation!==this.generation)return;
      this.hooks.onExport?.(data);this.message='条件・磁場・NMR評価を含む結果一式を出力しました。';
    } catch(error) {if(generation===this.generation)this.error=error.message;}
    finally {if(generation===this.generation){this.exporting=false;this.render();}}
  }
  click(event) {
    const action=event.target.closest('[data-nmr-action]')?.dataset.nmrAction;if(!action)return;
    if(action==='evaluate')this.evaluate();
    if(action==='export')this.export();
    if(action==='edit')this.hooks.onEdit?.();
    if(action==='results')this.hooks.onResults?.();
    if(action==='fit')this.hooks.onFit?.();
  }
  statusMarkup() {
    return `<p class="nmr-status ${this.error||this.inputError?'warn-text':''}" role="status">${esc(this.inputError||this.error||this.message||'入力すると保存結果の3D上でコイル位置を更新します。')}</p>`;
  }
  inputMarkup(label,path,value,{unit='',min=0,max=1000,step='any',scale=null,offset=null,optional=false}={}) {
    return `<label class="nmr-field"><span>${label}</span><div><input type="number" data-nmr="${path}" value="${value??''}" min="${min}" max="${max}" step="${step}" ${scale?`data-scale="${scale}"`:''} ${offset?`data-offset="${offset}"`:''} ${optional?'placeholder="自動推定"':'required'} ${this.evaluating||this.exporting?'disabled':''}><small>${unit}</small></div></label>`;
  }
  renderResult() {
    const waiting=this.loading?'保存磁場の対応を確認中…':this.message||'計算済みの結果を開くと利用できます。';
    let content=`<p class="muted">${esc(this.error||waiting)}</p>`;
    if(this.available && this.settings){
      const s=this.settings,current=this.current();
      content=`<p class="nmr-assumptions">ROI全体が水（¹H）・${fmt(s.temperature_K-273.15,2)} ℃ · 理想90°励起直後・1回受信 · ROI内のみ</p>
      <div class="nmr-actions"><button data-nmr-action="edit">3DでRFコイルを調整</button><button data-nmr-action="evaluate" class="primary" ${this.evaluating||this.exporting||this.inputError?'disabled':''}>${this.evaluating?'評価中…':'励起体積・SNRを計算'}</button><button data-nmr-action="export" ${!current||this.evaluating||this.exporting?'disabled':''}>NMR評価を含む結果一式を保存</button></div>
      <p class="tiny muted">励起 ±${fmt(s.half_bandwidth_hz/1000,3)} kHz · 受信雑音帯域 ${fmt(s.receive_bandwidth_hz/1000,3)} kHz · NF ${fmt(s.nf_db,2)} dB · Q ${(s.q_values||[]).map(q=>fmt(q,1)).join(' / ')} · ${esc({preview:'粗い積分',standard:'標準積分',fine:'高精細積分'}[s.accuracy]||s.accuracy)}</p>
      ${this.statusMarkup()}${this.evaluation&&!current?'<p class="nmr-stale">条件を変更しています。以下は変更前の保存評価です。再評価すると更新されます。</p>':''}
      <div class="${this.evaluation&&!current?'nmr-old':''}">${nmrMetricsMarkup(this.evaluation)}${nmrConvergenceMarkup(this.evaluation)}</div>
      ${nmrModelNotesMarkup(this.evaluation)}`;
    }
    this.container.innerHTML=`<div class="section-heading">NMR励起体積・概算SNR <span class="pill quiet">理想条件の概算</span></div>${content}`;
  }
  renderEditor() {
    if(!this.available||!this.settings){this.editor.innerHTML=`<p class="muted">${esc(this.error||this.message||'対応する保存結果を読み込んでください。')}</p>`;return;}
    const s=this.settings,c=s.coil,field=(...args)=>this.inputMarkup(...args);
    this.editor.innerHTML=`<div class="nmr-editor-content"><p class="nmr-scope">保存された磁場と同じ磁石配置に置きます。磁石の編集条件とは独立した受信コイルです。</p>
    <div class="nmr-actions"><label><input type="checkbox" data-nmr-visible ${this.visible?'checked':''}> RFコイル表示</label><button data-nmr-action="fit">全体表示</button><button data-nmr-action="results">結果・比較へ</button></div>
    <div class="nmr-section-title">円形・平面巻線（水平 XY）</div><div class="nmr-fields">
    ${field('中心 X','coil.center_xy_mm.0',c.center_xy_mm[0],{unit:'mm',min:-1000})}${field('中心 Y','coil.center_xy_mm.1',c.center_xy_mm[1],{unit:'mm',min:-1000})}
    ${field('内径（導線内縁）','coil.inner_diameter_mm',c.inner_diameter_mm,{unit:'mm',min:0.1})}${field('巻数','coil.turns',c.turns,{min:1,max:40,step:1})}
    ${field('線径','coil.wire_diameter_mm',c.wire_diameter_mm,{unit:'mm',min:0.01,max:20})}${field('巻線間の隙間','coil.wire_gap_mm',c.wire_gap_mm,{unit:'mm',max:100})}
    ${field('磁石・ヨーク上端との間隙','coil.clearance_mm',c.clearance_mm,{unit:'mm',min:1,max:1000})}${field('追加の高さ','coil.lift_mm',c.lift_mm,{unit:'mm',max:1000})}
    </div><div data-nmr-coil-summary></div><div data-nmr-editor-status></div>
    <details open><summary>励起・受信の条件</summary><div class="nmr-fields">
    ${field('励起の半帯域（±）','half_bandwidth_hz',s.half_bandwidth_hz/1000,{unit:'kHz',min:0.001,max:10000,scale:1000})}${field('受信雑音帯域 ENBW','receive_bandwidth_hz',s.receive_bandwidth_hz/1000,{unit:'kHz',min:0.001,max:10000,scale:1000})}
    ${field('プリアンプ NF','nf_db',s.nf_db,{unit:'dB',max:30})}${field('試料温度','temperature_K',s.temperature_K-273.15,{unit:'℃',min:0,max:100,offset:273.15})}
    ${field('共振器温度','coil_temperature_K',s.coil_temperature_K-273.15,{unit:'℃',min:0,max:100,offset:273.15})}${field('実測 L（任意）','coil.inductance_uH',c.inductance_uH,{unit:'µH',min:0.0001,max:1000000,optional:true})}
    </div><label class="nmr-field"><span>ROI積分の精細度</span><select data-nmr="accuracy" ${this.evaluating||this.exporting?'disabled':''}>${[['preview','粗い（試用）'],['standard','標準'],['fine','高精細']].map(([value,label])=>`<option value="${value}" ${s.accuracy===value?'selected':''}>${label}</option>`).join('')}</select></label><p class="tiny muted">Q=10 / 15 / 20で比較します。間隙は金属上端から導線下面までの距離です。巻線間の短い接続線を省いた同心円で近似します。未指定のLは空芯の形状式から推定します。</p></details>
    <button class="primary nmr-evaluate" data-nmr-action="evaluate" ${this.evaluating||this.exporting||this.inputError?'disabled':''}>${this.evaluating?'評価中…':'励起体積・SNRを計算'}</button></div>`;
    this.updateEditorStatus();
  }
  updateEditorStatus() {
    const status=this.editor.querySelector('[data-nmr-editor-status]');if(status)status.innerHTML=this.statusMarkup();
    const summary=this.editor.querySelector('[data-nmr-coil-summary]');if(summary)summary.innerHTML=this.coil?`<div class="nmr-coil-summary">導線下面 Z <strong>${fmt(this.coil.plane_z_mm,3)} mm</strong><br>導線中心 Z <strong>${fmt(this.coil.center_mm?.[2],3)} mm</strong><br>外径 <strong>${fmt(this.coil.outer_diameter_mm,3)} mm</strong><br>銅色: コイル / 青色: 導線下面<br>橙色の点: ROI内の励起領域（評価後・間引き表示）</div>`:'';
    const evaluate=this.editor.querySelector('[data-nmr-action="evaluate"]');if(evaluate)evaluate.disabled=Boolean(this.evaluating||this.exporting||this.inputError);
  }
  render() {this.renderResult();this.renderEditor();}
  dispose(){clearTimeout(this.timer);++this.generation;}
}
