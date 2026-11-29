import {rfEscape as esc,rfParameterLabels} from './rf_editor.js';

const finite=x=>typeof x==='number'&&Number.isFinite(x);
const number=(x,n=5)=>finite(x)?x.toLocaleString('ja-JP',{maximumSignificantDigits:n}):'—';
const labels={queued:'待機',running:'探索中',completed:'探索計算終了',cancelled:'中止',interrupted:'中断',failed:'失敗',
  budget_exhausted:'予算到達',refining:'最良候補の精度確認中',precision_failed:'精度確認を未通過',
  accepted:'受理',rejected:'不受理',cached:'保存した評価を再利用',baseline:'初期条件',search:'探索',refinement:'精度確認',refine_baseline:'初期条件の精度確認',refine_best:'最良候補の精度確認'};
const stops={budget_exhausted:'評価回数の上限に到達',time_budget:'時間予算に到達',local_pattern_complete:'近傍探索を終了',cancelled:'中止',failed:'計算・検証で停止'};
export const rfOptimizationData=data=>data?.optimization||data?.summary||data||null;
export function rfOptimizationParameters(parameters={}){
  return Object.entries(parameters).map(([path,value])=>{
    const length=path.endsWith('_m')||path.includes('center_xy_m.');
    const display=finite(value)?`${number(length?value*1000:value,7)}${length?' mm':''}`:({series:'直列',parallel:'並列'}[value]??value??'—');
    return `${rfParameterLabels[path]||path}: ${display}`;
  }).join(' / ');
}
export function rfOptimizationNearTie(summary){
  const tolerance=summary?.validation?.relative_tolerance;if(!finite(tolerance)||tolerance<=0)return null;
  const seen=new Set(),rows=(summary.history||[]).filter(r=>{
    if(r.status!=='accepted'||r.phase!=='search'||!finite(r.snr)||r.snr<=0)return false;
    const key=r.key||JSON.stringify(Object.entries(r.parameters||{}).sort());if(seen.has(key))return false;seen.add(key);return true;
  }).sort((a,b)=>b.snr-a.snr);
  if(rows.length<2)return null;
  const relativeGap=(rows[0].snr-rows[1].snr)/rows[0].snr;
  return relativeGap<=tolerance?{relativeGap,tolerance}:null;
}
function precisionShortfalls(validation){
  const tolerance=validation?.relative_tolerance;if(!finite(tolerance)||tolerance<=0)return '';
  const metrics={snr_terminal:'SNR',q_internal:'Qinternal',resistance_ohm:'抵抗R',inductance_H:'インダクタンスL',terminal_signal_rms_V:'信号RMS'};
  const entries=[['初期条件',validation.baseline_changes],['選択候補',validation.best_changes]].flatMap(([label,changes])=>Object.entries(changes||{}).filter(([,x])=>finite(x)&&Math.abs(x)>tolerance).map(([key,x])=>`${label}の${metrics[key]||key} ${number(Math.abs(x)*100,4)}%`));
  return entries.length?`細分化による変化が許容 ${number(tolerance*100,3)}% を超えた量：${entries.join('、')}。` : '';
}
export function rfOptimizationSnapshot(data,kind){
  const s=rfOptimizationData(data),row=kind==='best'?(s?.selected_final||s?.best):kind==='baseline'&&s?.selected_final?.phase?.includes('refine')?(s?.baseline_refined||s?.baseline):s?.[kind];
  const record=row?.report||row?.result||row;
  return record?.design&&record?.geometry?record:null;
}
export function rfOptimizationMetrics(row){
  const r=row?.report||row?.result||row||{},m=row?.metrics||r.metrics||{};
  return {snr:m.snr_terminal??m.snr??m.snr_terminal_ideal_t0??row?.snr??r.nmr?.snr_terminal_ideal_t0,
    q:m.Qinternal??m.q_internal??row?.Qinternal??r.circuit?.Qinternal,
    resistance:m.resistance_ohm??row?.R_ohm??r.em?.impedance_ohm?.real};
}
export function rfOptimizationChart(history=[]){
  const points=history.filter(r=>r.status==='accepted'&&finite(r.snr)).map((r,i)=>({x:finite(r.evaluation_index)?r.evaluation_index:i+1,y:r.snr,phase:r.phase}));
  if(!points.length)return '';
  const xmin=Math.min(...points.map(p=>p.x)),xmax=Math.max(...points.map(p=>p.x)),ymin=Math.min(...points.map(p=>p.y)),ymax=Math.max(...points.map(p=>p.y));
  const x=p=>45+285*(p.x-xmin)/(xmax-xmin||1),y=p=>125-95*(p.y-ymin)/(ymax-ymin||1);
  const trace=points.map(p=>`${x(p).toFixed(2)},${y(p).toFixed(2)}`).join(' ');
  return `<figure class="rf-opt-chart"><figcaption>受理した評価のSNR推移</figcaption><svg viewBox="0 0 350 158" role="img" aria-label="評価回数に対する源端SNR"><path d="M45 20V125H335" fill="none" stroke="#60788b"/><text x="4" y="33">${number(ymax,3)}</text><text x="4" y="128">${number(ymin,3)}</text><polyline points="${trace}" fill="none" stroke="#65cbc0" stroke-width="1.5"/>${points.map(p=>`<circle cx="${x(p).toFixed(2)}" cy="${y(p).toFixed(2)}" r="3" fill="${p.phase?.includes('refine')?'#efb35f':'#65cbc0'}"><title>${p.x}: SNR ${number(p.y,7)} · ${esc(labels[p.phase]||p.phase||'探索')}</title></circle>`).join('')}<text x="45" y="145">${xmin}</text><text x="310" y="145">${xmax}</text><text x="155" y="153">評価回数</text></svg></figure>`;
}
export function rfOptimizationResultMarkup(data,{job=null,error='',selected='draft',canRestore=false,controls=true}={}){
  const s=rfOptimizationData(data);
  const heading='<h3>最適化の進捗・結果</h3>';
  if(!s)return `<section class="rf-card">${heading}${error?`<p class="warn-text" role="alert">${esc(error)}</p>`:'<p class="rf-note">可変項目と上下限を指定して開始してください。受理済みの履歴と精度確認結果をここに表示します。</p>'}</section>`;
  const finalFine=Boolean(s.selected_final?.phase?.startsWith('refine_')||(s.selected_final?.key&&s.best_refined&&s.selected_final.key===s.best_refined.key));
  const baseline=rfOptimizationMetrics(finalFine?s.baseline_refined:s.baseline),best=rfOptimizationMetrics(s.selected_final||s.best),history=s.history||[];
  const verified=s.validated_final===true;
  const rawChanged=finite(baseline.snr)&&baseline.snr>0&&finite(best.snr)?100*(best.snr/baseline.snr-1):null;
  const changed=finite(rawChanged)&&Math.abs(rawChanged)<1e-8?0:rawChanged;
  const status=s.status||job?.status||'',reason=s.termination_reason||s.message||'';
  const active=['queued','preparing','running','refining','cancelling','cancel_requested'].includes(job?.status||status);
  const resumable=s.resume_available===true;
  const nearTie=rfOptimizationNearTie(s);
  const shortfalls=precisionShortfalls(s.validation);
  return `<section class="rf-card rf-opt-results">${heading}${error?`<p class="warn-text" role="alert">${esc(error)}</p>`:''}
    <p class="${verified?'rf-good':'warn-text'}">${esc(labels[status]||status||'保存した探索')} · ${verified?'独立した精度確認を通過':'最良値は暫定・精度確認を未通過'}</p>
    <p class="rf-note">${esc(stops[reason]||reason)}${active&&finite(job?.elapsed_s)?` · 今回の実行経過 ${number(job.elapsed_s)} s`:''}${finite(s.elapsed_s)?` · 保存済み累積時間 ${number(s.elapsed_s)} s`:''}</p>
    <p class="rf-note">${finalFine?(s.baseline_refined?.status==='accepted'?'初期条件と選択候補を同じ細分化メッシュ条件で比較しています。':'選択候補は細分化後の値です。同精度の初期条件が未受理のため改善率を確定できません。'):'探索メッシュでの比較です。細分化後の最終評価とは区別してください。'}</p>
    ${shortfalls?`<p class="warn-text">${esc(shortfalls)}</p>`:''}
    ${s.validation?.rank_reversed?'<p class="warn-text">細分化後に候補の順位が逆転しました。粗い探索の改善率だけでは判断できません。</p>':''}
    ${s.validation?.improvement_exceeds_discretization_uncertainty===false?'<p class="warn-text">改善幅は離散化による不確かさを上回っていません。有意なSNR改善は未確認です。</p>':''}
    ${nearTie?`<p class="rf-note">上位の探索候補間のSNR差 ${number(nearTie.relativeGap*100,3)}% は数値精度の目標 ${number(nearTie.tolerance*100,3)}% 以下で、厳密な順位は未確定です。初期条件からの改善確認と、形状の順位の確かさは別に判断してください。</p>`:''}
    <table class="rf-validation-table"><thead><tr><th>評価量</th><th>初期条件</th><th>${verified?'確認済み最良':'暫定最良'}</th></tr></thead><tbody>
    <tr><td>源端 SNR</td><td>${number(baseline.snr)}</td><td>${number(best.snr)}${finite(changed)?`<small>（${changed>0?'+':''}${number(changed,4)}%）</small>`:''}</td></tr>
    <tr><td>Qinternal</td><td>${number(baseline.q)}</td><td>${number(best.q)}</td></tr><tr><td>端子 R [Ω]</td><td>${number(baseline.resistance)}</td><td>${number(best.resistance)}</td></tr></tbody></table>
    ${finalFine?`<details><summary>探索メッシュでの比較</summary><p class="rf-note">初期 SNR ${number(rfOptimizationMetrics(s.baseline).snr)} → 探索最良 SNR ${number(rfOptimizationMetrics(s.best).snr)}。上の最終評価とはメッシュ精度が異なります。</p></details>`:''}
    ${controls?`<div class="rf-opt-view" role="group" aria-label="3Dに表示する条件">${[['draft','編集中'],['baseline','初期条件'],['best',verified?'確認済み最良':'暫定最良']].map(([kind,label])=>`<button data-rf-action="optimization-view" data-rf-opt-view="${kind}" aria-pressed="${selected===kind}" ${kind!=='draft'&&!rfOptimizationSnapshot(s,kind)?'disabled':''}>${label}</button>`).join('')}</div>
    <p class="rf-note">計算済み配置は閲覧専用です。表示の切替で編集中の条件は変わりません。</p>
    <div class="rf-actions"><button data-rf-action="optimization-edit-best" ${!rfOptimizationSnapshot(s,'best')?'disabled':''}>最良条件を複製して編集</button>${canRestore?'<button data-rf-action="optimization-restore-draft">退避した入力に戻す</button>':''}</div>
    <div class="rf-actions">${active?`<button data-rf-action="cancel-job" data-rf-job="${esc(job?.id||'')}">RF最適化を中止</button>`:''}${resumable&&!active?`<button data-rf-action="optimization-resume" data-rf-job="${esc(job?.id||'')}">同じ条件・残り予算で再開</button>`:''}</div>`:''}
    ${rfOptimizationChart(history)}
    <details ${history.length?'open':''}><summary>評価履歴 · ${history.length} 件</summary><div class="rf-opt-history"><table class="rf-validation-table"><thead><tr><th>#</th><th>段階・条件</th><th>SNR</th><th>Qinternal</th><th>時間 [s]</th></tr></thead><tbody>${history.map((r,i)=>{const m=rfOptimizationMetrics(r);return `<tr><td>${esc(r.evaluation_index??r.index??'—')}</td><td>${esc(labels[r.phase]||r.phase||'探索')}<br>${esc(labels[r.status]||r.status||'')}${r.parameters?`<small>${esc(rfOptimizationParameters(r.parameters))}</small>`:''}${r.reason||r.error?`<small>${esc(r.reason||r.error)}</small>`:''}</td><td>${number(m.snr)}</td><td>${number(m.q)}</td><td>${number(r.elapsed_s??r.seconds)}</td></tr>`;}).join('')}</tbody></table></div></details>
    <details><summary>精度確認・停止条件の記録</summary><pre>${esc(JSON.stringify({verification:s.validation,stop_reason:s.termination_reason,evaluations:s.evaluations,budget:s.budget,fixed:s.fixed||s.fixed_fingerprint},null,2))}</pre></details></section>`;
}
