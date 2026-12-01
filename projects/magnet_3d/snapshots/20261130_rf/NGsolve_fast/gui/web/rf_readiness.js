import {rfEscape as esc} from './rf_editor.js';

const sections={coil:'コイル',coatings:'めっき',materials:'RF物性',circuit:'回路・精度',optimization:'最適化',saved:'計算・保存'};
const activeStatuses=new Set(['queued','preparing','running','stopping','cancelling','cancel_requested','cancelrequested']);
const warning=row=>row&&typeof row==='object'&&(row.severity==='warning'||row.level==='warning'||row.blocking===false);
const text=value=>typeof value==='string'?value:value?.message||value?.error||'';
const list=value=>Array.isArray(value)?value:[];

export function rfReadinessSection(path='') {
  const root=String(path).replace(/^design\./,'').split(/[.\[]/)[0];
  if(root==='materials')return 'materials';
  if(root==='coatings')return 'coatings';
  if(['coil','pcb','litz','geometry'].includes(root))return 'coil';
  if(['numerics','circuit','receiver','frequency_hz'].includes(root))return 'circuit';
  if(root==='optimization')return 'optimization';
  return 'saved';
}

function rowFor(value,{code='input_condition',section}={}) {
  const path=typeof value==='object'&&value?value.path:undefined;
  return {code:typeof value==='object'&&value?.code?String(value.code):code,
    message:String(text(value)||'入力条件を確認してください。'),
    section:path?rfReadinessSection(path):section||'saved',...(path?{path:String(path)}:{})};
}

function schemaError(message) {
  return /unknown\s+(?:field|key)|unexpected\s+(?:field|key)|extra\s+(?:field|input)|未知の(?:項目|キー)|未対応の(?:項目|キー)|許可されていない(?:項目|キー)|不明な(?:項目|キー)/i.test(message)
    || /(?:fallback_backend|linear_backend)/.test(message)&&/(?:unknown|unexpected|invalid|unsupported|余分|未対応|不明|未知|許可|未定義)/i.test(message);
}

/** All reasons the current editing state cannot start a solve; never changes it. */
export function rfExecutionBlockers(panel={}) {
  const rows=[],add=(code,message,extra={})=>rows.push({code,message,...extra});
  if(panel.error){
    const message=String(text(panel.error));
    add('server_error',schemaError(message)?message+'\nGUIとサーバーの版が一致していない可能性があります。起動しているGUIサーバーの更新状態を確認してください。':message,{action:'preview'});
  }
  if(panel.inputError)add('input_error',String(text(panel.inputError)),{section:panel.section&&sections[panel.section]?panel.section:'coil',...(panel.inputErrorPath?{path:panel.inputErrorPath}:{})});
  if(panel.loading)add('loading','保存した3D磁場とRF条件を読み込み中です。完了までお待ちください。');
  if(!panel.available)add('source_unavailable',panel.message||'RF計算には保存された3次元磁場が必要です。対応する保存結果を開いてください。',{section:'saved'});
  if(panel.busy)add('busy','RF条件の処理中です。完了までお待ちください。');
  if(panel.previewPending)add('preview_pending','編集中の条件を確認中です。確認が終わるまでお待ちください。');
  if(panel.fieldSnapshot)add('computed_snapshot','計算済みの配置を表示中です。編集中の条件に戻り、配置を確認してから計算できます。',{action:'edit-layout'});
  const active=typeof panel.activeJob==='function'?panel.activeJob():list(panel.jobs).find(job=>activeStatuses.has(job.status));
  if(active)add('active_job','RFジョブが実行中または停止処理中です。終了後に次の計算を開始できます。',{section:'saved'});
  const geometry=panel.geometry,validation=geometry?.validation;
  if(!geometry)add('geometry_missing','編集中のコイルの配置を確認できていません。入力を修正し、条件を再確認してください。',{section:'coil',action:'preview'});
  else if(validation?.status==='failed'||validation?.valid===false){
    const issues=[...list(validation.errors),...list(validation.issues)].filter(issue=>!warning(issue));
    if(issues.length)rows.push(...issues.map(issue=>rowFor(issue,{code:'geometry_failed',section:'coil'})));
    else add('geometry_failed','コイルの配置条件を満たしていません。形状・間隙を確認してください。',{section:'coil'});
  }
  const readiness=panel.executionReadiness;
  if(!readiness||readiness.ready==null)add('readiness_pending','RF物性・めっき・数値条件の確認が完了していません。条件を再確認してください。',{action:'preview'});
  else if(readiness.ready!==true){
    const issues=list(readiness.issues).filter(issue=>!warning(issue));
    if(issues.length)rows.push(...issues.map(issue=>rowFor(issue)));
    else add('readiness_failed','RF計算に必要な入力条件を満たしていません。条件を再確認してください。',{section:'saved',action:'preview'});
  }
  const seen=new Set();
  return rows.filter(row=>{const key=JSON.stringify([row.code,row.message,row.path]);if(seen.has(key))return false;seen.add(key);return true;});
}

/** Advisory messages are visible separately and never disable execution. */
export function rfExecutionWarnings(panel={}) {
  const g=panel.geometry,r=panel.executionReadiness,v=g?.validation;
  const rows=[...list(v?.warnings),...list(g?.warnings),...list(r?.warnings),...list(v?.issues).filter(warning),...list(r?.issues).filter(warning)];
  const seen=new Set();
  return rows.map(row=>rowFor(row,{code:'warning'})).filter(row=>{const key=JSON.stringify([row.message,row.path]);if(seen.has(key))return false;seen.add(key);return true;});
}

function jump(row) {
  if(!sections[row.section])return '';
  return `<button type="button" data-rf-section="${esc(row.section)}"${row.path?` data-rf-focus="${esc(row.path)}"`:''}>${sections[row.section]}を開く</button>`;
}

export function rfExecutionReadinessMarkup(blockers=[],{warnings=[]}={}) {
  const blocked=blockers.length>0,waiting=blockers.some(row=>['loading','busy','preview_pending','active_job','source_unavailable','input_error'].includes(row.code));
  return `<section class="rf-execution-readiness ${blocked?'is-blocked':'is-ready'}" aria-label="RF計算の開始条件">
    <div class="rf-execution-heading" role="status"><strong>${blocked?`RF計算を開始できません · ${blockers.length}件`:'RF計算を開始できます'}</strong><span>${blocked?esc(blockers[0].message):'入力条件の確認済み。数値精度とモデルの適用範囲は計算時に検証します。'}</span></div>
    ${blocked?`<details open><summary>開始できない理由と設定場所</summary><ul class="rf-execution-reasons">${blockers.map(row=>`<li data-rf-blocker="${esc(row.code)}"><span>${esc(row.message)}</span>${jump(row)}</li>`).join('')}</ul></details><div class="rf-execution-actions">${blockers.some(row=>row.action==='edit-layout')?'<button type="button" data-rf-action="edit-layout">編集中の条件へ戻る</button>':''}<button type="button" data-rf-action="preview"${waiting?' disabled':''}>条件を再確認</button></div>`:''}
    ${warnings.length?`<details class="rf-execution-warnings"><summary>注意事項 ${warnings.length}件（開始を妨げない項目）</summary><ul class="rf-execution-reasons">${warnings.map(row=>`<li><span>${esc(row.message)}</span>${jump(row)}</li>`).join('')}</ul></details>`:''}
  </section>`;
}
