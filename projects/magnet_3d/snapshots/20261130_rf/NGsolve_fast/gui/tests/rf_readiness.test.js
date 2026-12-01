import test from 'node:test';
import assert from 'node:assert/strict';
import {rfExecutionBlockers,rfExecutionWarnings,rfExecutionReadinessMarkup,rfReadinessSection} from '../web/rf_readiness.js';

const ready=()=>({available:true,geometry:{validation:{status:'passed'}},executionReadiness:{ready:true,issues:[],warnings:[]},jobs:[]});

test('ready state is not a numerical acceptance certificate',()=>{
  const p=ready(),before=structuredClone(p),rows=rfExecutionBlockers(p);
  assert.deepEqual(rows,[]);assert.deepEqual(p,before);
  const html=rfExecutionReadinessMarkup(rows);assert.match(html,/RF計算を開始できます/);assert.match(html,/計算時に検証/);assert.doesNotMatch(html,/data-rf-action="solve"|data-rf-action="optimize"/);
});

test('server error remains blocking even with stale ready=true',()=>{
  const p={...ready(),error:'numerics: unknown fields fallback_backend, linear_backend'};
  const rows=rfExecutionBlockers(p);assert.equal(rows.length,1);assert.equal(rows[0].code,'server_error');
  assert.ok(rows[0].message.startsWith(p.error));assert.match(rows[0].message,/GUIとサーバーの版が一致していない可能性/);
  const html=rfExecutionReadinessMarkup(rows);assert.match(html,/RF計算を開始できません/);assert.match(html,/data-rf-action="preview"/);
});

test('ordinary errors retain their exact text without an invented version diagnosis',()=>{
  const rows=rfExecutionBlockers({...ready(),error:'保存磁場の読込に失敗しました。'});
  assert.equal(rows[0].message,'保存磁場の読込に失敗しました。');assert.doesNotMatch(rows[0].message,/版が一致/);
});

test('missing source, geometry and readiness each have an explicit reason',()=>{
  const rows=rfExecutionBlockers({available:false,loading:true,message:'この保存結果には3D磁場がありません。'});
  assert.deepEqual(rows.map(row=>row.code),['loading','source_unavailable','geometry_missing','readiness_pending']);
  assert.match(rows[1].message,/3D磁場がありません/);assert.match(rfExecutionReadinessMarkup(rows),/data-rf-action="preview" disabled/);
});

test('input error, active job, busy and computed snapshot are independent blockers',()=>{
  const rows=rfExecutionBlockers({...ready(),inputError:'数値を入力してください。',section:'circuit',busy:true,fieldSnapshot:{},activeJob:()=>({status:'running'})});
  assert.deepEqual(rows.map(row=>row.code),['input_error','busy','computed_snapshot','active_job']);
  assert.equal(rows[0].section,'circuit');assert.match(rfExecutionReadinessMarkup(rows),/data-rf-action="edit-layout"/);
  assert.deepEqual(rfExecutionBlockers({...ready(),jobs:[{status:'completed'}]}),[]);
  assert.equal(rfExecutionBlockers({...ready(),jobs:[{status:'cancel_requested'}]})[0].code,'active_job');
});

test('preflight paths lead to the correct RF editor including assumptions and project',()=>{
  const cases={'materials.Ni.mu_r_loss':'materials','coatings.magnet_layers.0.thickness_m':'coatings','pcb.layers':'coil','litz.bundle_diameter_m':'coil','coil.inner_diameter_m':'coil','numerics.allow_assumed_materials':'circuit','circuit.matching':'circuit','receiver.temperature_K':'circuit','project.bodies':'saved','source_dc.field_signature':'saved','design.materials.Cu.source':'materials','optimization.parameters.0':'optimization'};
  for(const [path,section] of Object.entries(cases))assert.equal(rfReadinessSection(path),section);
  const issues=Object.keys(cases).map(path=>({code:'required',path,message:'入力が必要です。'}));
  const rows=rfExecutionBlockers({...ready(),executionReadiness:{ready:false,issues}});
  assert.equal(rows.length,issues.length);assert.match(rfExecutionReadinessMarkup(rows),/data-rf-section="circuit" data-rf-focus="numerics.allow_assumed_materials"/);
});

test('failed geometry reports every error and handles valid=false',()=>{
  const p={...ready(),geometry:{validation:{valid:false,errors:['形状が接触しています。'],issues:[{path:'coil.clearance_m',message:'間隙不足です。'},{severity:'warning',message:'近似形状です。'}]}}};
  const rows=rfExecutionBlockers(p);assert.equal(rows.length,2);assert.equal(rows[1].path,'coil.clearance_m');assert.equal(rows[0].section,'coil');
  assert.equal(rfExecutionWarnings(p).length,1);
  assert.equal(rfExecutionBlockers({...ready(),geometry:{validation:{status:'failed'}}})[0].code,'geometry_failed');
});

test('ready=false without issues is still blocked, pending readiness is distinct',()=>{
  assert.equal(rfExecutionBlockers({...ready(),executionReadiness:{ready:false}})[0].code,'readiness_failed');
  assert.equal(rfExecutionBlockers({...ready(),executionReadiness:null})[0].code,'readiness_pending');
});

test('advisory warnings never disable an otherwise ready calculation',()=>{
  const p={...ready(),executionReadiness:{ready:true,warnings:[{code:'assumed',path:'materials.Cu.status',message:'仮定値です。'}],issues:[{severity:'warning',message:'適用範囲を求解時に確認します。'}]}};
  const rows=rfExecutionBlockers(p),warnings=rfExecutionWarnings(p);assert.deepEqual(rows,[]);assert.equal(warnings.length,2);
  const html=rfExecutionReadinessMarkup(rows,{warnings});assert.match(html,/RF計算を開始できます/);assert.match(html,/開始を妨げない項目/);assert.match(html,/仮定値です/);
});

test('messages, codes, paths and warnings are escaped without dropping original detail',()=>{
  const rows=[{code:'bad" onclick="attack',message:'<script>alert(1)</script>',section:'materials',path:'materials.Ni." x="1'}];
  const html=rfExecutionReadinessMarkup(rows,{warnings:[{message:'<img onerror="bad">'}]});
  assert.doesNotMatch(html,/<script|<img| onclick="attack/);assert.match(html,/&lt;script&gt;/);assert.match(html,/data-rf-focus="materials.Ni.&quot; x=&quot;1"/);
});
