import test from 'node:test';
import assert from 'node:assert/strict';
import {RFDeviceResultsPanel,rfDeviceResultMarkup,rfDeviceResultsMarkup,rfComparisonEligibility} from '../web/rf_device_panel.js';
import {RFPanel,rfJobsMarkup,rfReadinessMarkup,rfIssuesMarkup} from '../web/rf_panel.js';
import {rfCircuitMarkup,rfMaterialsMarkup} from '../web/rf_editor.js';

const record=(identifier='rf_1')=>({identifier,id:'hash_'+identifier,created_at:'2026-11-29T10:00:00+00:00',
  design:{label:'PCB <example>',coil:{kind:'pcb'},materials:{SS400:{status:'assumed',source:'仮定'}},
    source_dc:{field_signature:'a'.repeat(64)},receiver:{temperature_K:298.15,receive_bandwidth_hz:20000,nf_db:1}},
  em:{accepted:true,power_balance_relative:1e-7,linear_residual:1e-9,assumptions:['摂動近似'],limitations:['材料未同定']},
  circuit:{target_frequency_hz:2e6,Qcoil:100,Qinternal:80,Qloaded:null,tuning_capacitance_F:10e-9,
    target:{winding_resistance_ohm:.2,inductance_H:2e-6},internal:{bandwidth_hz:25000},loaded:{bandwidth_hz:null},
    interpolation:{sample_count:3,verified:false},samples:{frequencies_hz:[1.8e6,2e6,2.2e6],winding_impedance_ohm:[[.19,23],[.2,25],[.21,27]]}},
  nmr:{snr_terminal_ideal_t0:3,signal:{terminal_rms_V:6e-9},noise:{terminal_rms_V:2e-9,nf_db:1,receive_enbw_hz:20000,
    loss_terms:[{id:'Cu',resistance_ohm:.2,temperature_K:298.15}]},sample:{temperature_K:298.15},
    excitation:{volume_mm3:3,roi_volume_mm3:10,roi_percent:30,half_bandwidth_hz:10000}},
  verification:{measurement:'not_verified'},archive:{filename:'output.magnetresult',download_url:'/api/rf/download?id=a'}});
const element=()=>({innerHTML:'',addEventListener(){},removeEventListener(){}});
const deferred=()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return {resolve,promise};};

test('results separate three Qs, terminal SNR, unknown loaded bandwidth and unmeasured material',()=>{
  const html=rfDeviceResultMarkup(record());
  assert.match(html,/Qcoil/);assert.match(html,/Qinternal/);assert.match(html,/Qloaded/);
  assert.match(html,/同調前コイル端子 R（周囲損失込み）/);
  assert.match(html,/Qcoil · 同調前コイル端子/);
  assert.match(html,/導体・周囲金属・試料・誘電損失/);
  assert.match(html,/周囲材料とリード・戻り配線の形状/);
  assert.doesNotMatch(html,/巻線 Rac|同調前の巻線/);
  assert.match(html,/理想90°直後・源端 SNR/);assert.match(html,/受信回路出力の SNR：未評価/);
  assert.match(html,/材料の仮定/);assert.match(html,/補間精度は未認定/);assert.match(html,/摂動近似/);
  assert.match(html,/30 %/);assert.match(html,/25 kHz/);assert.match(html,/負荷時の半値幅<\/td><td>— kHz/);
  assert.match(html,/源端換算 R/);assert.match(html,/PCB &lt;example&gt;/);
  assert.doesNotMatch(html,/<example>/);assert.match(html,/10 kHz/);
});

test('comparison requires identical source and receive conditions and never treats null as zero',()=>{
  const reference=record(),candidate=record('rf_2');candidate.nmr.snr_terminal_ideal_t0=6;
  assert.equal(rfComparisonEligibility(reference,candidate).compatible,true);
  let html=rfDeviceResultMarkup(candidate,{reference});assert.match(html,/\+100 %/);
  candidate.design.receiver.nf_db=2;assert.equal(rfComparisonEligibility(reference,candidate).compatible,false);
  html=rfDeviceResultMarkup(candidate,{reference});assert.match(html,/NFの条件が異なります/);assert.doesNotMatch(html,/\+100 %/);
  candidate.design.receiver.nf_db=1;candidate.design.source_dc.field_signature='b'.repeat(64);
  assert.equal(rfComparisonEligibility(reference,candidate).compatible,false);
  delete candidate.design.source_dc;assert.equal(rfComparisonEligibility(reference,candidate).compatible,false);
});

test('copper comparisons reveal height movement caused by fixed finished-surface clearance',()=>{
  const a=record(),b=record('b');
  a.em.geometry={support_plane_z_m:.021,highest_finished_solid_z_m:.02,summary:{minimum_finished_clearance_m:.001}};
  b.em.geometry={support_plane_z_m:.02102,highest_finished_solid_z_m:.02002,summary:{minimum_finished_clearance_m:.001}};
  b.design.coatings={additional_cu:{thickness_m:20e-6}};
  const html=rfDeviceResultMarkup(b,{reference:a});
  assert.match(html,/コイル導体下面 Z/);assert.match(html,/21\.02 mm/);assert.match(html,/配置の変化も含まれます/);
  assert.match(html,/追加Cu厚/);assert.match(html,/20 µm/);
});

test('untrusted content and unsafe archive URLs cannot become active markup',()=>{
  const r=record('<script>');r.em.warnings=['<img src=x onerror=bad>'];r.archive.download_url='javascript:alert(1)';
  const html=rfDeviceResultsMarkup({results:[r]});
  assert.doesNotMatch(html,/<script>|<img |href="javascript/);assert.match(html,/&lt;img/);
  assert.match(html,/&lt;script&gt;/);
  assert.match(rfDeviceResultsMarkup({results:[]}),/まだありません/);
});

test('linear solve residual and unresolved ROI integration stay distinct from mesh convergence',()=>{
  const r=record();delete r.em.linear_residual;r.em.true_relative_residual=2e-9;
  r.nmr.status='quadrature_refinement_limit';r.nmr.excitation.quadrature_convergence={policy:'nested_sobol_min16384_two_consecutive/1.0',converged:false,levels:[{points:65536}]};
  const html=rfDeviceResultMarkup(r);assert.match(html,/2\.000e-9/);assert.match(html,/体積・SNRは暫定推定/);
  assert.match(html,/65,536 点/);assert.match(html,/メッシュ・外部境界の収束/);
  Object.assign(r.nmr.excitation.quadrature_convergence,{converged:true,minimum_points:16384,
    required_consecutive_passes:2,consecutive_passing_refinements:2,levels:[{points:65536,consecutive_passing_refinements:2}]});
  assert.match(rfDeviceResultMarkup(r),/励起体積と信号の許容変化内/);
  delete r.nmr.excitation.quadrature_convergence.policy;
  assert.match(rfDeviceResultMarkup(r),/旧積分条件・再評価が必要/);
  assert.doesNotMatch(rfDeviceResultMarkup(r),/連続2段階で励起体積と信号の許容変化内/);
});

test('switching saved DC source discards late catalog responses and clears RF field',async()=>{
  const a=deferred(),b=deferred(),fields=[];let calls=0;
  const ui=new RFDeviceResultsPanel(element(),{api:()=>++calls===1?a.promise:b.promise,onField:r=>fields.push(r)});
  const first=ui.setResult('dc_a'),second=ui.setResult('dc_b');
  b.resolve({results:[record('b')]});await second;a.resolve({results:[record('a')]});await first;
  assert.equal(ui.resultId,'dc_b');assert.equal(ui.selectedId,'b');assert.equal(ui.results[0].identifier,'b');
  assert.deepEqual(fields,[null,null]);ui.dispose();
});

test('field display loads full immutable geometry instead of using edited geometry',async()=>{
  const r=record(),requests=[],fields=[];const full={...r,geometry:{saved:true},files:{'field.json':{}}};
  const ui=new RFDeviceResultsPanel(element(),{api:async url=>{requests.push(url);return full;},onField:r=>fields.push(r)});
  ui.setData({results:[r]});
  await ui.click({target:{closest:()=>({dataset:{rfDeviceAction:'field'}})}});
  assert.deepEqual(requests,['/api/rf/result?id=rf_1']);assert.deepEqual(fields[0].geometry,{saved:true});
  assert.equal(fields[0].identifier,'rf_1');ui.dispose();
});

test('late full-report fetch cannot display a field for the previous selection',async()=>{
  const pending=deferred(),fields=[];const ui=new RFDeviceResultsPanel(element(),{api:()=>pending.promise,onField:r=>fields.push(r)});
  ui.setData({results:[record('a'),record('b')]});
  const show=ui.click({target:{closest:()=>({dataset:{rfDeviceAction:'field'}})}});
  ui.selectedId='b';++ui.request;
  pending.resolve({...record('a'),geometry:{saved:'a'},files:{}});await show;
  assert.equal(fields.length,0);assert.equal(ui.selectedId,'b');ui.dispose();
});

test('actual RF jobs and preparation-only jobs remain distinguishable',()=>{
  const html=rfJobsMarkup([{id:'calc',action:'solve_device',status:'completed',elapsed_s:1.2},
                           {id:'prepare',action:'prepare',status:'prepared'}]);
  assert.match(html,/RF計算完了/);assert.match(html,/計算済み/);assert.match(html,/準備完了・RF未計算/);
  assert.match(html,/数値計算<\/dt><dd>未実施/);assert.match(html,/RF結果・比較を開く/);
});

test('RF jobs show active frequency separately from accepted frequency count and residual',()=>{
  const current={id:'calc',action:'solve_device',status:'running',numerical_progress:{frequency_hz:2.125e6,accepted_frequency_count:2,linear_residual:null}};
  let html=rfJobsMarkup([current]);
  assert.match(html,/評価中の周波数<\/dt><dd>2\.125 MHz/);
  assert.match(html,/受理済み周波数<\/dt><dd>2 点/);
  assert.match(html,/場の真の相対残差<\/dt><dd>未受理/);
  current.status='completed';current.numerical_progress.linear_residual=1e-12;
  html=rfJobsMarkup([current]);assert.match(html,/中心周波数/);assert.match(html,/1\.000e-12/);
});

test('single solve takes an immutable current design and does not invoke magnet optimizer',async()=>{
  const calls=[];const ui=Object.create(RFPanel.prototype);
  Object.assign(ui,{available:true,design:record().design,resultId:'dc',jobs:[],generation:0,request:0,
    geometry:{validation:{status:'passed'}},executionReadiness:{ready:true},
    hooks:{api:async(path,body)=>{calls.push([path,body]);return {id:'job',action:'solve_device',status:'queued'};}},
    active:false,render(){},notify(){},container:{querySelector:()=>null,querySelectorAll:()=>[]}});
  await ui.solveDevice();
  assert.equal(calls[0][0],'/api/rf/solve');assert.equal(calls[0][1].result_id,'dc');
  assert.notEqual(calls[0][1].design,ui.design);assert.equal(ui.jobs[0].action,'solve_device');
  ui.dispose();
});

test('known active RF jobs block programmatic solve and preparation before sending requests',async()=>{
  const calls=[],ui=Object.create(RFPanel.prototype);
  Object.assign(ui,{available:true,design:record().design,resultId:'dc',generation:0,request:0,
    hooks:{api:async(...args)=>{calls.push(args);throw Error('must not reach API');}},
    updateStatus(){},active:false});
  for(const status of ['queued','preparing','running','stopping','cancelling','cancel_requested','cancelrequested']){
    ui.jobs=[{id:'same-source',status}];
    await ui.solveDevice();await ui.prepareJob();assert.equal(calls.length,0);
    assert.equal(ui.activeJob().status,status);
  }
  for(const status of ['completed','prepared','failed','cancelled','interrupted']){
    ui.jobs=[{id:'finished',status}];assert.equal(ui.activeJob(),null);
  }
});

test('job refresh reenables solve and prepare after completion while condition save stays available',async()=>{
  const ui=Object.create(RFPanel.prototype),solve={},prepare={},save={},exportButton={};
  const notice={textContent:'',classList:{toggle(name,value){this.hidden=value;}}};
  const container={querySelector:selector=>({'[data-rf-active-job]':notice,'[data-rf-action="prepare"]':prepare}[selector]||null),
    querySelectorAll:selector=>selector==='[data-rf-action="solve"]'?[solve]:selector.startsWith('[data-rf-action="save"]')?[save,exportButton,prepare,solve]:[]};
  Object.assign(ui,{container,available:true,design:record().design,resultId:'dc',generation:0,jobRequest:0,
    geometry:{validation:{status:'passed'}},executionReadiness:{ready:true},busy:false,inputError:'',
    jobs:[{id:'running',status:'running',action:'solve_device'}],
    hooks:{api:async()=>({jobs:[{id:'running',status:'completed',action:'solve_device'}]})}});
  ui.updateStatus();assert.equal(solve.disabled,true);assert.equal(prepare.disabled,true);
  assert.match(notice.textContent,/条件は編集・保存できます/);
  assert.equal(save.disabled,false);assert.equal(exportButton.disabled,false);assert.equal(notice.classList.hidden,false);
  await ui.refreshJobs();assert.equal(solve.disabled,false);assert.equal(prepare.disabled,false);
  assert.equal(save.disabled,false);assert.equal(notice.classList.hidden,true);
});

test('circuit editors expose assumptions, passive coupling and independent loss definitions',()=>{
  const d=record().design;d.circuit={};d.numerics={frequencies_hz:[]};d.materials.SS400.uncertainty={};
  const html=rfCircuitMarkup(d);assert.match(html,/external_coupling_beta/);assert.match(html,/capacitor_temperature_K/);
  assert.match(html,/lead_resistance_ohm/);assert.match(html,/理想0の仮定/);assert.match(html,/GPU · cuDSS 複素FP64/);assert.doesNotMatch(html,/RF対応は後続工程/);
  assert.match(html,/numerics.conductor_maxh_m/);assert.match(html,/numerics.body_maxh_m/);
  assert.match(html,/numerics.domain_padding_m/);assert.match(html,/numerics.max_complex_dofs/);
  assert.match(html,/メッシュ・外部境界の収束確認/);
  const materials=rfMaterialsMarkup(d);assert.match(materials,/magnetic_loss_model/);assert.match(materials,/dielectric_loss_model/);
  assert.match(materials,/固有損失/);assert.match(materials,/分極損失のみ/);
});

test('preflight issues explain disabled solves and distinguish input readiness from numerical acceptance',async()=>{
  const readiness={ready:false,issues:[{path:'materials.Ni',message:'Niの厚み <未定>'}],warnings:[]};
  assert.match(rfReadinessMarkup(readiness),/RF計算の前に 1 件/);
  assert.match(rfIssuesMarkup(null,readiness),/Niの厚み &lt;未定&gt;/);
  assert.match(rfReadinessMarkup({ready:true,issues:[]}),/数値・モデルの妥当性は求解時/);
  let called=false;const ui=Object.create(RFPanel.prototype);
  Object.assign(ui,{executionReadiness:readiness,render(){},hooks:{api:async()=>{called=true;}}});
  await ui.solveDevice();assert.equal(called,false);assert.match(ui.error,/入力条件を修正/);
});

test('time-averaged coil loss disables phase controls while J retains complex component views',()=>{
  const controls=['component','axis','phase_deg'].map(key=>({dataset:{rfFieldOption:key},disabled:false}));
  const changes=[],ui=Object.create(RFPanel.prototype);
  Object.assign(ui,{container:{querySelectorAll:()=>controls},hooks:{onFieldOptions:value=>changes.push(value)}});
  ui.input({target:{dataset:{rfFieldOption:'quantity'},value:'loss'}});
  assert.ok(controls.every(c=>c.disabled));assert.deepEqual(changes[0],{quantity:'loss'});
  ui.input({target:{dataset:{rfFieldOption:'quantity'},value:'J'}});
  assert.ok(controls.every(c=>!c.disabled));assert.equal(ui.fieldDisplayOptions.quantity,'J');
});

test('archive errors are escaped and offer retry without relabelling the accepted solve as failed',()=>{
  const r=record();r.archive=null;r.archive_error='書込不可 <img src=x onerror=bad>';
  const html=rfDeviceResultMarkup(r);
  assert.match(html,/RF結果一式の自動保存に失敗/);assert.match(html,/計算結果はジョブに保存/);
  assert.match(html,/data-rf-device-action="retry-export"/);assert.match(html,/&lt;img/);assert.doesNotMatch(html,/<img /);
  assert.match(html,/離散モデルの電力収支・線形求解を確認/);
  assert.match(rfDeviceResultMarkup(r,{exporting:true}),/retry-export" disabled/);
});

test('archive retry posts the selected public identifier once then refreshes the catalog',async()=>{
  const r=record('job_public');r.archive=null;r.archive_error='disk busy';
  const archive={id:'bundle_saved',filename:'saved.magnetresult',download_url:'/api/results/bundle_saved/download'};
  const pending=deferred(),requests=[];
  const ui=new RFDeviceResultsPanel(element(),{api:async(path,body)=>{
    requests.push([path,body]);if(path==='/api/rf/result/export')return pending.promise;
    return {results:[{...r,archive,archive_error:null}]};
  }});
  ui.resultId='dc_result';ui.setData({results:[r]});
  const action=ui.click({target:{closest:()=>({dataset:{rfDeviceAction:'retry-export'}})}});
  await ui.retryArchive();assert.equal(requests.length,1);assert.equal(ui.exportingId,'job_public');
  assert.match(ui.container.innerHTML,/保存・検証中/);
  pending.resolve(archive);await action;
  assert.deepEqual(requests[0],['/api/rf/result/export',{id:'job_public'}]);
  assert.equal(requests[1][0],'/api/rf/results?result_id=dc_result');
  assert.equal(ui.current().archive_error,null);assert.equal(ui.current().archive.filename,'saved.magnetresult');
  assert.equal(ui.exportingId,'');assert.doesNotMatch(ui.container.innerHTML,/自動保存に失敗/);ui.dispose();
});

test('failed archive retry preserves the computed result and exposes the retry error',async()=>{
  const r=record();r.archive=null;r.archive_error='first error';
  const ui=new RFDeviceResultsPanel(element(),{api:async()=>{throw Error('容量不足');}});
  ui.resultId='dc';ui.setData({results:[r]});await ui.retryArchive();
  assert.equal(ui.current().em.accepted,true);assert.equal(ui.current().archive_error,'容量不足');
  assert.match(ui.error,/容量不足/);assert.equal(ui.exportingId,'');
  assert.match(ui.container.innerHTML,/保存を再試行/);ui.dispose();
});

test('archive retry completion cannot overwrite a later saved-DC selection',async()=>{
  const pending=deferred(),requests=[];
  const ui=new RFDeviceResultsPanel(element(),{api:async(path,body)=>{
    requests.push([path,body]);return path==='/api/rf/result/export'?pending.promise:{results:[record('b')]};
  }});
  const a=record('a');a.archive_error='save failed';ui.resultId='dc_a';ui.setData({results:[a]});
  const action=ui.retryArchive();await ui.setResult('dc_b');
  pending.resolve({filename:'old.magnetresult'});await action;
  assert.equal(ui.resultId,'dc_b');assert.equal(ui.current().identifier,'b');
  assert.notEqual(ui.current().archive.filename,'old.magnetresult');
  assert.equal(requests.length,2);ui.dispose();
});
