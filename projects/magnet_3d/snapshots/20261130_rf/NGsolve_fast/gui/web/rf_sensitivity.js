// Observed material-case ranges only. This module never starts a solve.
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const sourceFields=['project_sha256','field_manifest_sha256','field_signature','geometry_sha256','material_sha256','roi_sha256'];
const meshFields=['maxh_m','conductor_maxh_m','body_maxh_m','observation_maxh_m','domain_padding_m'];
const postprocessModules=['rf_circuit.py','rf_nmr.py','nmr_physics.py','rf_bias_reader.py','native_field_reader.py'];
const materialMetadata=new Set(['label','name','description','source','status','uncertainty','reference','references','measurement_id','calibration_ref']);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number=x=>finite(x)?x.toLocaleString('ja-JP',{maximumSignificantDigits:5}):'—';
const key=x=>JSON.stringify(canonical(x));

function canonical(value){
  if(Array.isArray(value))return value.map(canonical);
  if(value&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));
  if(typeof value==='number'&&!Number.isFinite(value))throw new Error('Nonfinite material-case data');
  return value;
}

function materialValues(value){
  if(Array.isArray(value))return value.map(materialValues);
  if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).filter(([k])=>!materialMetadata.has(k)).map(([k,v])=>[k,materialValues(v)]));
  return value;
}

export function rfMaterialFingerprint(result){
  const materials=result?.design?.materials;
  if(!materials||typeof materials!=='object'||Array.isArray(materials)||!Object.keys(materials).length)return null;
  try{return key(materialValues(materials));}catch{return null;}
}

function accepted(result){
  const em=result?.em,dielectric=em?.dielectric;
  if(em?.accepted!==true||dielectric?.accepted!==true||result?.verification?.accepted===false)return false;
  for(const [value,limit] of [[em.true_relative_residual,1e-8],[em.power_balance_relative,1e-4],
    [dielectric.relative_residual,1e-8],[dielectric.power_balance_relative,1e-6],
    [dielectric.floating_charge_balance_relative,1e-7],[dielectric.quadrature_refinement_relative,1e-5]]){
    if(!finite(value)||value<0||value>limit)return false;
  }
  return true;
}

export function rfEffectivePostprocessing(result){
  // A derived result retains its EM-producing runtime and overrides only the
  // code actually used to re-evaluate circuit/ROI quantities. Compare the same
  // numerical module closure for normal and replay jobs, not driver filenames.
  const manifest=result.postprocessing_runtime_manifest??result.runtime_manifest??{};
  const modules=Object.fromEntries(postprocessModules.map(name=>[name,manifest['gui/magnet_gui/'+name]??null]));
  const q=result.nmr?.excitation?.quadrature_convergence||{};
  const policy=Object.fromEntries(['policy','sample_powers','minimum_points','maximum_points',
    'required_consecutive_passes','volume_tolerance_percentage_points','signal_relative_tolerance'].map(k=>[k,q[k]??null]));
  return {modules,quadrature_policy:policy,
    complete:postprocessModules.every(name=>typeof modules[name]==='string'&&/^[a-f0-9]{64}$/.test(modules[name]))};
}

export function rfMaterialComparisonKey(result){
  if(!accepted(result))return null;
  const design=result.design,source=result.source_dc||design?.source_dc;
  if(!design||!source||!sourceFields.every(k=>typeof source[k]==='string'&&/^[a-f0-9]{64}$/.test(source[k])))return null;
  if(!['coil','pcb','litz','coatings','circuit','receiver','numerics'].every(k=>design[k]&&typeof design[k]==='object'))return null;
  const numeric=design.numerics,em=result.em;
  const mesh=Object.fromEntries(meshFields.map(k=>[k,em.mesh_controls?.[k]??numeric[k]??null]));
  const frequency=result.circuit?.target_frequency_hz;
  if(!finite(frequency)||frequency<=0||!finite(em.order??numeric.order))return null;
  try{return key({source:Object.fromEntries(sourceFields.map(k=>[k,source[k]])),
    implementation:{solver:em.model_version??null,circuit:result.circuit?.model_version??null,
      nmr:result.nmr?.model_version??null,
      field_runtime_manifest:result.field_origin?.field_runtime_manifest??result.runtime_manifest??null,
      postprocessing:rfEffectivePostprocessing(result)},
    coil:design.coil,pcb:design.pcb,litz:design.litz,coatings:design.coatings,circuit:design.circuit,receiver:design.receiver,
    numerics:{backend:numeric.backend,formulation:numeric.formulation,order:em.order??numeric.order,
      relative_tolerance:numeric.relative_tolerance,mesh_controls:mesh,target_frequency_hz:frequency,
      requested_frequencies_hz:numeric.frequencies_hz?.length?numeric.frequencies_hz:[frequency*.75,frequency,frequency*1.25]}});
  }catch{return null;}
}

function metrics(result){
  return {Qinternal:result.circuit?.Qinternal,SNR:result.nmr?.snr_terminal_ideal_t0,
    R:result.circuit?.target?.winding_resistance_ohm};
}

export function rfRoiQuadratureVerified(q){
  const last=q?.levels?.at(-1);
  return q?.policy==='nested_sobol_min16384_two_consecutive/1.0'&&q.converged===true&&
    Number.isInteger(q.minimum_points)&&q.minimum_points>=16384&&
    Number.isInteger(q.required_consecutive_passes)&&q.required_consecutive_passes>=2&&
    last?.points>=q.minimum_points&&last?.consecutive_passing_refinements>=q.required_consecutive_passes&&
    q.consecutive_passing_refinements>=q.required_consecutive_passes;
}

export function rfMaterialSensitivity(results,selected){
  const groupKey=rfMaterialComparisonKey(selected);
  if(!groupKey)return {available:false,caseCount:0,reason:'数値受理・参照静磁場・比較条件が揃った結果を選択してください。',ranges:{}};
  const distinct=new Map();let matchingResults=0;
  // Repeated runs of one hypothesis are one case. Prefer the newest saved run.
  const candidates=[...(Array.isArray(results)?results:[])];
  if(!candidates.includes(selected))candidates.push(selected);
  candidates.sort((a,b)=>String(a.created_at||'').localeCompare(String(b.created_at||''))||String(a.id||a.identifier||'').localeCompare(String(b.id||b.identifier||'')));
  for(const result of candidates){
    if(rfMaterialComparisonKey(result)!==groupKey)continue;
    const materialKey=rfMaterialFingerprint(result);
    if(materialKey===null)continue;
    ++matchingResults;distinct.set(materialKey,result);
  }
  const cases=[...distinct.values()],ranges={};
  for(const metric of ['Qinternal','SNR','R']){
    const eligible=cases.filter(r=>metric==='Qinternal'?r.circuit?.interpolation?.verified===true:
      metric==='SNR'?rfRoiQuadratureVerified(r.nmr?.excitation?.quadrature_convergence):true);
    const values=eligible.map(r=>metrics(r)[metric]).filter(v=>finite(v)&&(metric==='SNR'?v>=0:v>0));
    ranges[metric]={count:values.length,min:values.length>=2?Math.min(...values):null,max:values.length>=2?Math.max(...values):null};
  }
  return {available:cases.length>=2,caseCount:cases.length,matchingResults,ranges,
    caseIds:cases.map(r=>r.identifier||r.id||''),
    unresolvedInterpolation:cases.some(r=>r.circuit?.interpolation?.verified!==true),
    unresolvedRoi:cases.some(r=>!rfRoiQuadratureVerified(r.nmr?.excitation?.quadrature_convergence)),
    missingRuntime:cases.some(r=>!Object.keys(r.field_origin?.field_runtime_manifest??r.runtime_manifest??{}).length||!rfEffectivePostprocessing(r).complete),
    reason:cases.length>=2?'':'材料の数値・モデルが異なる受理済みケースが2件以上必要です。同じ仮定の再計算や名称変更は別ケースに数えません。'};
}

export function rfMaterialSensitivityMarkup(results,selected){
  const summary=rfMaterialSensitivity(results,selected);
  const rows=[['Qinternal','内部共振器 Qinternal',''],['SNR','理想90°直後・源端 SNR',''],['R','同調前コイル端子 R（周囲損失込み）','Ω']];
  return `<section class="rf-card rf-material-sensitivity"><h3>材料仮定による計算値の範囲</h3><p class="rf-note">同じ静磁場・配置・回路・受信条件・数値精度で、材料条件のみが異なる ${summary.caseCount} ケース。</p>
    <p class="warn-text">計算した仮定ケースの範囲。信頼区間・実材料の上下限ではない。各設計のメッシュ収束は別。</p>
    ${summary.available?`<div style="overflow-x:auto"><table class="rf-validation-table"><thead><tr><th>評価量</th><th>観測した最小値</th><th>観測した最大値</th><th>有限値のケース数</th></tr></thead><tbody>${rows.map(([metric,label,unit])=>{const range=summary.ranges[metric];return `<tr><td>${label}</td><td>${number(range.min)} ${unit}</td><td>${number(range.max)} ${unit}</td><td>${range.count} / ${summary.caseCount}</td></tr>`;}).join('')}</tbody></table></div><p class="rf-note">同一材料仮定の再計算は最新の1件を使用。有限値が2件未満の量は範囲を表示しません。</p>`:`<p class="rf-note">${esc(summary.reason)}</p>`}
    ${summary.available&&(summary.unresolvedInterpolation||summary.unresolvedRoi)?`<p class="warn-text">${summary.unresolvedInterpolation?'周波数補間の精度未認定ケースはQの範囲から除外しています。':''}${summary.unresolvedRoi?'ROI積分の収束未認定ケースはSNRの範囲から除外しています。':''}</p>`:''}
    ${summary.available&&summary.missingRuntime?'<p class="warn-text">実行コードの保存目録がないケースを含みます。モデル版は比較していますが、コード内容の同一性は未確認です。</p>':''}
    <p class="rf-note">保存済みケースのみを集計します。新しい計算や最適化は開始しません。</p></section>`;
}
