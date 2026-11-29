import {rfEscape as esc} from './rf_editor.js';
import {savedDateJST} from './saved_results.js';
import {rfMaterialSensitivityMarkup,rfRoiQuadratureVerified} from './rf_sensitivity.js';
import {rfOptimizationResultMarkup,rfOptimizationSnapshot} from './rf_optimization.js';

const finite=x=>typeof x==='number'&&Number.isFinite(x);
const number=(x,n=4)=>finite(x)?x.toLocaleString('ja-JP',{maximumSignificantDigits:n}):'—';
const scientific=x=>finite(x)?x.toExponential(3):'—';
const id=r=>r?.identifier||r?.id||'';
const sourceKey=r=>{const s=r?.source_dc||r?.design?.source_dc||{};return s.field_signature||s.field_sha256||s.source_field_sha256||s.result_id||s.id||null;};
const safeDownload=url=>typeof url==='string'&&url.startsWith('/')&&!url.startsWith('//')&&!/[\r\n]/.test(url)?url:null;
const receiver=r=>r?.design?.receiver||{};
const values=r=>{
  const c=r?.circuit||{},n=r?.nmr||{},em=r?.em||{};
  const geometry=r?.geometry||em.geometry||{};
  return {f0:c.target_frequency_hz??n.center_frequency_hz,R:c.target?.winding_resistance_ohm??em.impedance_ohm?.real,
    L:c.target?.inductance_H,Qcoil:c.Qcoil,Qinternal:c.Qinternal,Qloaded:c.Qloaded,C:c.tuning_capacitance_F,Cp:c.parasitic?.target_capacitance_F,
    bandwidth:c.loaded?.bandwidth_hz,internalBandwidth:c.internal?.bandwidth_hz,snr:n.snr_terminal_ideal_t0,
    signal:n.signal?.terminal_rms_V,noise:n.noise?.terminal_rms_V,volume:n.excitation?.volume_mm3,
    percent:n.excitation?.roi_percent,power:em.power_balance_relative??em.power_balance?.relative_error,
    coilZ:geometry.support_plane_z_m,clearance:geometry.summary?.minimum_finished_clearance_m,
    finishedZ:geometry.highest_finished_solid_z_m,extraCu:r?.design?.coatings?.additional_cu?.thickness_m};
};

export function rfComparisonEligibility(reference,candidate){
  const reasons=[];
  if(!reference||!candidate)return {compatible:false,reasons:['比較する2件を選択してください。']};
  if(!sourceKey(reference)||!sourceKey(candidate)||sourceKey(reference)!==sourceKey(candidate))reasons.push('参照静磁場・ROIの一致を確認できません。');
  const labels={temperature_K:'水温',half_bandwidth_hz:'励起半帯域',receive_bandwidth_hz:'受信ENBW',nf_db:'NF',
    nucleus:'核種',sample:'試料',excitation:'励起',observation:'観測定義'};
  const defaults={temperature_K:298.15,half_bandwidth_hz:10000,receive_bandwidth_hz:20000,nf_db:1,
    nucleus:'1H_water',sample:'water_fills_ROI',excitation:'ideal_90',observation:'terminal_t0'};
  for(const [key,label] of Object.entries(labels))if((receiver(reference)[key]??defaults[key])!==(receiver(candidate)[key]??defaults[key]))reasons.push(`${label}の条件が異なります。`);
  const a=values(reference).f0,b=values(candidate).f0;
  if(!finite(a)||!finite(b)||Math.abs(a-b)>Math.max(.01,Math.abs(a)*1e-6))reasons.push('中心共鳴周波数が一致しません。');
  return {compatible:reasons.length===0,reasons};
}

function metricsMarkup(result,reference){
  const current=values(result),baseline=values(reference),comparison=rfComparisonEligibility(reference,result);
  const rows=[['f0','ROI中心共鳴周波数','MHz',1e-6],['coilZ','コイル導体下面 Z','mm',1e3],
    ['clearance','完成金属面からの最小間隙','mm',1e3],['finishedZ','金属完成面の最高 Z','mm',1e3],
    ['extraCu','追加Cu厚','µm',1e6],['R','同調前コイル端子 R（周囲損失込み）','Ω',1],['L','同調前コイル端子 L（周囲・配線形状込み）','µH',1e6],
    ['Qcoil','Qcoil · 同調前コイル端子','',1],['Qinternal','Qinternal · 内部共振器','',1],['Qloaded','Qloaded · 外部結合込み','',1],
    ['C','同調容量','pF',1e12],['Cp','中心周波数での寄生容量','pF',1e12],['internalBandwidth','内部半値幅','kHz',1e-3],['bandwidth','負荷時の半値幅','kHz',1e-3],
    ['snr','理想90°直後・源端 SNR','',1],['signal','源端信号 RMS','nV',1e9],['noise','源端雑音 RMS','nV',1e9],
    ['volume','ROI内 ±励起半帯域の体積','mm³',1],['percent','ROIに占める割合','%',1]];
  const moved=reference&&finite(current.coilZ)&&finite(baseline.coilZ)&&Math.abs(current.coilZ-baseline.coilZ)>1e-9;
  return `${reference&&!comparison.compatible?`<p class="warn-text">異なる条件のため増減率を表示しません。${comparison.reasons.map(esc).join(' ')}</p>`:''}${moved?'<p class="warn-text">コイルの絶対Z位置が異なります。完成面からの間隙を固定したまま追加Cuを厚くするとコイルも上方へ移ります。Q・B1・SNRの差には配置の変化も含まれます。</p>':''}<div style="overflow-x:auto"><table class="rf-validation-table"><thead><tr><th>評価量</th><th>選択結果</th>${reference?'<th>比較基準</th><th>基準からの変化</th>':''}</tr></thead><tbody>${rows.map(([key,label,unit,scale])=>{
    const v=current[key],b=baseline[key],change=comparison.compatible&&finite(v)&&finite(b)&&b!==0?100*(v-b)/Math.abs(b):null;
    return `<tr><td>${label}</td><td>${number(finite(v)?v*scale:null)} ${unit}</td>${reference?`<td>${number(finite(b)?b*scale:null)} ${unit}</td><td>${finite(change)?`${change>0?'+':''}${number(change)} %`:'—'}</td>`:''}</tr>`;
  }).join('')}</tbody></table></div>`;
}

function lossesMarkup(result){
  const rows=result.nmr?.noise?.loss_terms||result.em?.losses_per_A2||[];
  if(!rows.length)return '<p class="rf-note">温度別の損失内訳は保存されていません。</p>';
  const total=rows.reduce((a,r)=>a+(finite(r.resistance_ohm)?r.resistance_ohm:0),0);
  return `<div style="overflow-x:auto"><table class="rf-validation-table"><thead><tr><th>損失項目</th><th>源端換算 R [Ω]</th><th>温度 [K]</th><th>抵抗の割合</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r.id||r.material_id||'—')}</td><td>${number(r.resistance_ohm)}</td><td>${number(r.temperature_K)}</td><td>${number(total>0&&finite(r.resistance_ohm)?100*r.resistance_ohm/total:null)} %</td></tr>`).join('')}</tbody></table></div><p class="rf-note">W / A<sub>rms</sub>² = Ω。熱雑音は各損失の R × 温度を加算しています。外部結合損失は源端 SNR に含めません。</p>`;
}

function impedanceMarkup(result){
  const samples=result.circuit?.samples||{},frequencies=samples.frequencies_hz||[],impedances=samples.winding_impedance_ohm||[];
  if(!frequencies.length)return '<p class="rf-note">周波数掃引データはありません。</p>';
  return `<div style="overflow-x:auto;max-height:240px"><table class="rf-validation-table"><thead><tr><th>周波数 [MHz]</th><th>R [Ω]</th><th>X [Ω]</th></tr></thead><tbody>${frequencies.map((f,k)=>`<tr><td>${number(f*1e-6,7)}</td><td>${number(impedances[k]?.[0],6)}</td><td>${number(impedances[k]?.[1],6)}</td></tr>`).join('')}</tbody></table></div>`;
}

export function rfDeviceResultMarkup(result,{reference=null,exporting=false}={}){
  if(!result)return '<p class="rf-note">保存したRF計算結果を選択してください。</p>';
  const c=result.circuit||{},n=result.nmr||{},em=result.em||{},design=result.design||{};
  const materials=Object.entries(design.materials||{}),assumed=materials.filter(([,m])=>m.status!=='measured');
  const verified=em.accepted===true&&result.verification?.accepted!==false;
  const warnings=[...new Set([...(result.warnings||[]),...(em.warnings||[]),...(em.assumptions||[]),...(em.limitations||[]),...(c.warnings||[]),...(n.warnings||[])].map(x=>typeof x==='string'?x:JSON.stringify(x)))];
  const archive=result.archive||{},download=safeDownload(archive.download_url||result.download_url);
  const archiveError=result.archive_error?(typeof result.archive_error==='string'?result.archive_error:JSON.stringify(result.archive_error)):'';
  const integration=n.excitation?.quadrature_convergence;
  const integrationConverged=rfRoiQuadratureVerified(integration);
  const legacyIntegration=integration&&typeof integration==='object'&&integration.policy!=='nested_sobol_min16384_two_consecutive/1.0';
  return `<article class="rf-card"><h3>${esc(design.label||id(result))} <span class="pill quiet">${design.coil?.kind==='litz'?'リッツ線':'PCB'}</span></h3>
    <p class="rf-note">${esc(savedDateJST(result.created_at))} · ${esc(id(result))}</p>
    <p class="${verified?'rf-note':'warn-text'}">${verified?'離散モデルの電力収支・線形求解を確認':'数値検証の完了を確認できません。暫定値として参照してください。'}。材料の実測校正や実機Qの一致を認定する表示ではありません。</p><p class="rf-note">このコイル設計のメッシュ・外部境界の収束：${esc(result.verification?.mesh||em.mesh_convergence||'未確認')}。</p>
    ${assumed.length?`<p class="warn-text">材料の仮定を含む計算：${assumed.map(([key])=>esc(key)).join(' / ')}。公称値・感度ケースの比較です。</p>`:''}
    ${metricsMarkup(result,reference)}
    ${result.optimization?rfOptimizationResultMarkup(result.optimization,{controls:false})+`<div class="rf-actions"><button data-rf-device-action="optimization-baseline" ${rfOptimizationSnapshot(result.optimization,'baseline')?'':'disabled'}>最適化の初期配置を3D表示</button><button data-rf-device-action="optimization-best" ${rfOptimizationSnapshot(result.optimization,'best')?'':'disabled'}>最良配置を3D表示</button></div>`:''}
    <p class="rf-note">Qcoil は同調前コイル端子の X/R。端子 R は導体・周囲金属・試料・誘電損失を含み、銅だけの抵抗ではありません。端子 L = ImZ/ω は解析した周囲材料とリード・戻り配線の形状を含みます。回路に別途追加したリード R/L・同調部品は Qinternal に含めます。Qinternal・Qloaded は共振応答の半値幅から求めます。未指定の外部結合や掃引外の半値点は「—」です。</p>
    <p class="${c.interpolation?.verified?'rf-note':'warn-text'}">${c.parasitic?.model==='extracted_frequency_samples'?'同調前コイル端子Z・寄生容量Cp':'同調前コイル端子Z'}の周波数補間：${c.interpolation?.verified?'追加求解点で許容誤差を確認':'補間精度は未認定'} · ${number(c.interpolation?.sample_count,5)} 求解点。細かい回路描画はFEM追加求解点数とは異なります。${c.parasitic?.model==='constant_lumped_assumption'?'寄生容量は周波数一定の集中定数を仮定しています。':''}</p>
    <section><h4>信号・雑音の定義</h4><p class="rf-note">水の¹H・${number(n.sample?.temperature_K)} K、ROI全体を水で満たす理想90°励起直後の単回評価。励起幅 ±${number(n.excitation?.half_bandwidth_hz? n.excitation.half_bandwidth_hz/1000:null)} kHz、受信 ENBW ${number(n.noise?.receive_enbw_hz? n.noise.receive_enbw_hz/1000:null)} kHz、NF ${number(n.noise?.nf_db)} dB。複素感度を空間積分してから絶対値を取ります。</p><p class="${integrationConverged?'rf-note':'warn-text'}">ROI積分の標本数収束：${integrationConverged?'最低16,384点・連続2段階で励起体積と信号の許容変化内':legacyIntegration?'旧積分条件・再評価が必要。体積・SNRは履歴値として表示しています。':'未認定。体積・SNRは暫定推定です。'}${integration?.levels?.length?` · 最終 ${number(integration.levels.at(-1).points,7)} 点`:''}</p><p class="rf-note">受信回路出力の SNR：未評価。源端の理想 SNR と回路の帯域を分けて表示しています。</p></section>
    <details><summary>損失・温度の内訳</summary>${lossesMarkup(result)}</details>
    <details><summary>求解した Z(f) の一覧</summary>${impedanceMarkup(result)}</details>
    <details><summary>数値確認・仮定・材料条件</summary><p class="rf-note">電力収支誤差 ${scientific(em.power_balance_relative??em.power_balance?.relative_error)} · 線形残差 ${scientific(em.true_relative_residual??em.linear_residual??em.relative_residual)}</p>${warnings.length?`<ul>${warnings.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}<pre>${esc(JSON.stringify({verification:result.verification,circuit_assumptions:c.assumptions,roi_quadrature:integration,materials:design.materials,uncertainty:result.uncertainty},null,2))}</pre></details>
    ${archiveError?`<section class="rf-archive-error" role="alert"><p class="warn-text">RF結果一式の自動保存に失敗しました：${esc(archiveError)}</p><p class="rf-note">計算結果はジョブに保存されています。同じ計算結果から結果一式の保存・再読込検証を再試行できます。</p><button data-rf-device-action="retry-export" ${exporting?'disabled':''}>${exporting?'結果一式を保存・検証中…':'RF結果一式の保存を再試行'}</button></section>`:''}
    <div class="rf-actions"><button data-rf-device-action="field" ${em.accepted===false?'disabled':''}>計算済みRF場を3D表示</button><button data-rf-device-action="json">レポートJSONを保存</button>${download?`<a href="${esc(download)}" download>条件・静磁場・RF結果一式を保存</a>`:''}</div>
    ${archive.filename?`<p class="rf-note">保存済み：${esc(archive.filename)}</p>`:''}</article>`;
}

export function rfDeviceResultsMarkup(data,{selectedId='',compareId='',error='',busy=false,exportingId=''}={}){
  const results=Array.isArray(data)?data:data?.results||[],selected=results.find(r=>id(r)===selectedId)||results[0],reference=results.find(r=>id(r)===compareId);
  const options=value=>results.map(r=>`<option value="${esc(id(r))}" ${id(r)===value?'selected':''}>${esc(r.design?.label||id(r))} · ${esc(savedDateJST(r.created_at))}</option>`).join('');
  return `<section class="rf-card"><h3>RF計算結果・条件比較</h3><p class="rf-note">固定した静磁場とROIに対する計算済みRF設計を比較します。異なる受信条件の増減率は表示しません。</p><div class="rf-actions"><button data-rf-device-action="refresh" ${busy?'disabled':''}>結果を更新</button></div>${error?`<p class="warn-text" role="alert">${esc(error)}</p>`:''}${results.length?`<label>表示する結果 <select data-rf-device-select="current">${options(id(selected))}</select></label><label>比較基準 <select data-rf-device-select="reference"><option value="">比較なし</option>${options(compareId)}</select></label>`:`<p class="rf-note">${busy?'保存したRF結果を読み込み中…':'この静磁場に対応するRF計算結果はまだありません。RF条件を設定して「RFを1回計算」を実行してください。'}</p>`}</section>${selected?rfDeviceResultMarkup(selected,{reference:reference&&id(reference)!==id(selected)?reference:null,exporting:exportingId===id(selected)})+rfMaterialSensitivityMarkup(results,selected):''}`;
}

export class RFDeviceResultsPanel {
  constructor(container,hooks={}){
    this.container=container;this.hooks=hooks;this.results=[];this.resultId=null;this.selectedId='';this.compareId='';this.generation=0;this.request=0;this.catalogRequest=0;this.error='';this.busy=false;this.exportingId='';
    this.clickHandler=event=>this.click(event);this.changeHandler=event=>this.change(event);
    container.addEventListener('click',this.clickHandler);container.addEventListener('change',this.changeHandler);this.render();
  }
  async setResult(resultId){
    if(resultId===this.resultId)return;
    this.resultId=resultId;++this.generation;++this.request;++this.catalogRequest;this.catalogKey=null;this.results=[];this.selectedId='';this.compareId='';this.error='';this.busy=false;this.exportingId='';this.hooks.onField?.(null);this.render();
    if(resultId)await this.refresh();
  }
  setData(data){
    this.source=data?.source_dc||null;
    const previous=new Map(this.results.map(r=>[id(r),r]));
    this.results=(Array.isArray(data)?data:data?.results||[]).map(r=>({...previous.get(id(r)),...r,source_dc:r.source_dc||r.design?.source_dc||this.source}));
    if(!this.results.some(r=>id(r)===this.selectedId))this.selectedId=id(this.results[0]);
    if(!this.results.some(r=>id(r)===this.compareId))this.compareId='';
    this.render();
  }
  current(){return this.results.find(r=>id(r)===this.selectedId)||null;}
  setActive(active){this.active=active;clearTimeout(this.poll);if(active)this.startPoll();}
  startPoll(){clearTimeout(this.poll);if(!this.active)return;this.poll=setTimeout(async()=>{await this.refresh({silent:true});this.startPoll();},2500);this.poll.unref?.();}
  async refresh({silent=false}={}){
    if(!this.resultId||!this.hooks.api)return;
    const generation=this.generation,request=++this.catalogRequest;if(!silent){this.busy=true;this.error='';this.render();}
    try{const data=await this.hooks.api('/api/rf/results?result_id='+encodeURIComponent(this.resultId));if(generation===this.generation&&request===this.catalogRequest){const key=JSON.stringify(data);if(!silent||this.catalogKey!==key||this.error){this.error='';this.setData(data);}this.catalogKey=key;}}
    catch(error){if(generation===this.generation&&request===this.catalogRequest){this.error=error.message;if(silent)this.render();}}
    finally{if(generation===this.generation&&request===this.catalogRequest){this.busy=false;if(!silent)this.render();}}
  }
  async select(identifier,kind='current'){
    if(kind==='reference')this.compareId=identifier;else this.selectedId=identifier;
    ++this.request;this.error='';this.render();
    const entry=this.results.find(r=>id(r)===identifier);
    if(!entry||entry.geometry&&entry.files||!this.hooks.api)return;
    const generation=this.generation,request=this.request;
    try{const record=await this.hooks.api('/api/rf/result?id='+encodeURIComponent(identifier));
      if(generation!==this.generation||request!==this.request)return;
      const full=record.report||record.result||record;this.results=this.results.map(r=>id(r)===identifier?{...r,...full,identifier,source_dc:full.source_dc||r.source_dc}:r);this.render();
    }catch(error){if(generation===this.generation&&request===this.request){this.error=error.message;this.render();}}
  }
  change(event){const kind=event.target.dataset.rfDeviceSelect;if(kind)this.select(event.target.value,kind);}
  async retryArchive(){
    const current=this.current();if(!current||this.exportingId||!this.hooks.api)return;
    const identifier=id(current),generation=this.generation;this.exportingId=identifier;this.error='';this.render();
    try{
      const archive=await this.hooks.api('/api/rf/result/export',{id:identifier});
      if(generation!==this.generation)return;
      this.results=this.results.map(r=>id(r)===identifier?{...r,archive:archive.archive||archive,archive_error:null}:r);
      await this.refresh();
    }catch(error){if(generation===this.generation){this.error='RF結果一式の保存に失敗しました：'+error.message;this.results=this.results.map(r=>id(r)===identifier?{...r,archive_error:error.message}:r);}}
    finally{if(generation===this.generation){this.exportingId='';this.render();}}
  }
  async click(event){
    const action=event.target.closest('[data-rf-device-action]')?.dataset.rfDeviceAction;
    if(action==='refresh'){await this.refresh();return;}
    if(action==='retry-export'){await this.retryArchive();return;}
    const current=this.current();if(!current)return;
    const generation=this.generation,selected=this.selectedId;
    try{if((action==='field'||action==='json'||action==='optimization-baseline'||action==='optimization-best')&&(!current.geometry||!current.files)){await this.select(id(current));if(this.error||generation!==this.generation||selected!==this.selectedId)return;}
      const complete=this.current();
      if(action==='optimization-baseline'||action==='optimization-best'){
        const kind=action==='optimization-baseline'?'baseline':'best',record=rfOptimizationSnapshot(complete.optimization,kind);
        if(record)await this.hooks.onField?.({...structuredClone(record),geometry_only:true,optimization_view:kind});
      }
      if(action==='field')await this.hooks.onField?.(complete);
      if(action==='json')this.hooks.onJSON?.(structuredClone(complete),(id(complete)||'RF_result')+'.json');
    }catch(error){this.error=error.message;this.render();}
  }
  render(){this.container.innerHTML=rfDeviceResultsMarkup({results:this.results},{selectedId:this.selectedId,compareId:this.compareId,error:this.error,busy:this.busy,exportingId:this.exportingId});}
  dispose(){this.active=false;clearTimeout(this.poll);++this.generation;++this.request;++this.catalogRequest;this.container.removeEventListener?.('click',this.clickHandler);this.container.removeEventListener?.('change',this.changeHandler);}
}
