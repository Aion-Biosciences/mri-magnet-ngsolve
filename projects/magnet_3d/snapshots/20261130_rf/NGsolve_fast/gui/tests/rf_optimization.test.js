import test from 'node:test';
import assert from 'node:assert/strict';
import {RFPanel,rfJobsMarkup} from '../web/rf_panel.js';
import {rfExecutionMarkup,rfOptimizationMarkup,rfParameterUnavailable,rfInputValue,rfDesignKey} from '../web/rf_editor.js';
import {rfOptimizationResultMarkup,rfOptimizationChart,rfOptimizationNearTie,rfOptimizationParameters} from '../web/rf_optimization.js';

const design=()=>({label:'draft',source_dc:{field_signature:'a'.repeat(64)},coil:{kind:'pcb',inner_diameter_m:.01},pcb:{nominal_oz:1,copper_thickness_m:35e-6,layer_copper_thickness_m:null},numerics:{backend:'cpu',linear_backend:'umfpack',profile:'local',worker_threads:1,fallback_backend:null},optimization:{objective:'snr_terminal',max_evaluations:4,max_seconds:600,parameters:[{path:'coil.inner_diameter_m',kind:'continuous',enabled:true,lower:.005,upper:.02}],constraints:{min_clearance_m:.001,max_outer_diameter_m:null,band_response_drop_db:null}}});
const snapshot=(label,snr)=>({design:{...design(),label},geometry:{summary:{outer_diameter_m:.02},conductors:[]},snr,Qinternal:12,R_ohm:.1,metrics:{snr_terminal:snr,q_internal:12,resistance_ohm:.1}});
const summary=()=>({status:'completed',validated_final:true,baseline:snapshot('baseline',10),best:snapshot('best',12),history:[{evaluation_index:0,phase:'baseline',status:'accepted',snr:10,Qinternal:11,elapsed_s:5},{evaluation_index:1,phase:'search',status:'accepted',snr:12,Qinternal:12,elapsed_s:4}],validation:{status:'passed'},termination_reason:'budget_exhausted'});
function panel(hooks={}){
  return Object.assign(Object.create(RFPanel.prototype),{container:{querySelector:()=>null,querySelectorAll:()=>[]},hooks,generation:0,revision:0,request:0,jobRequest:0,available:true,busy:false,active:false,resultId:'dc-a',design:design(),geometry:{conductors:[],validation:{status:'passed'}},executionReadiness:{ready:true},savedKey:'old',designId:'saved-old',section:'optimization',jobs:[],drafts:new Map(),optimization:summary(),optimizationId:'run-a',inputError:'',error:'',render(){},renderEditor(){},renderOptimization(){},updateStatus(){},preview(){}});
}
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};};

test('local default and explicit CPU parallel/GPU choices preserve no-fallback policy',()=>{
  const d=design(),before=structuredClone(d),html=rfExecutionMarkup(d);
  assert.deepEqual(d,before);assert.match(html,/value="umfpack" selected/);assert.match(html,/value="local" selected/);
  assert.match(html,/value="" selected>代替しない/);assert.match(html,/CPU並列設定（8スレッド）/);assert.match(html,/GPU · cuDSS 複素FP64/);
  assert.equal(rfInputValue({type:'select-one',value:'',dataset:{rfNullable:'true'}}),null);
});

test('unsupported catalog dimensions, coating geometry and mixed coil kinds are fixed',()=>{
  const d=design();
  for(const path of ['coil.kind','litz.strands','litz.product_id','coatings.additional_cu.thickness_m'])assert.ok(rfParameterUnavailable(d,{path}));
  assert.equal(rfParameterUnavailable(d,{path:'pcb.nominal_oz'}),'');d.pcb.copper_thickness_m=50e-6;
  assert.ok(rfParameterUnavailable(d,{path:'pcb.nominal_oz'}));
  d.pcb.layer_copper_thickness_m=[35e-6];assert.ok(rfParameterUnavailable(d,{path:'pcb.layers'}));
  d.coil.kind='litz';assert.ok(rfParameterUnavailable(d,{path:'pcb.trace_width_m'}));
  const html=rfOptimizationMarkup(d);assert.match(html,/磁石配置・B0・ROI・RF物性・受信条件を固定/);assert.match(html,/独立した2回の精度確認/);assert.match(html,/min="4"/);
});

test('computed baseline/best view never replaces the editable draft or requests an uncomputed field',async()=>{
  let shown,fieldCalls=0;const p=panel({onPreview:v=>shown=v,onFieldRequest:()=>fieldCalls++});
  const original=structuredClone(p.design),geometry=p.geometry;
  await p.showOptimizationView('best');assert.deepEqual(p.design,original);assert.equal(p.geometry,geometry);assert.equal(shown.design.label,'best');assert.equal(p.fieldSnapshot.geometry_only,true);assert.equal(fieldCalls,0);
  await p.showOptimizationView('baseline');assert.equal(shown.design.label,'baseline');assert.deepEqual(p.design,original);
  await p.showOptimizationView('draft');assert.equal(p.fieldSnapshot,null);assert.equal(shown.design.label,'draft');
  await p.showComputedResult({...snapshot('bundle baseline',10),geometry_only:true});assert.equal(fieldCalls,0);assert.deepEqual(p.design,original);
});

test('copying best retains a restorable draft and cannot overwrite an existing backup',()=>{
  const p=panel(),old=structuredClone(p.design),key=p.savedKey;
  p.editOptimizationBest();assert.equal(p.design.label,'best');assert.equal(p.designId,null);assert.deepEqual(p.optimizationPreviousDraft.design,old);assert.equal(p.hasUnsaved(),true);
  p.design.label='new edits';p.editOptimizationBest();assert.equal(p.design.label,'new edits');assert.match(p.error,/退避/);
  p.restoreOptimizationDraft();assert.deepEqual(p.design,old);assert.equal(p.savedKey,key);assert.equal(p.optimizationPreviousDraft,null);
});

test('stale optimization responses cannot cross the saved magnetic result boundary',async()=>{
  const wait=deferred(),p=panel({api:()=>wait.promise});p.optimization=null;
  const pending=p.refreshOptimization();p.generation++;p.resultId='dc-b';p.optimizationId='run-b';
  wait.resolve(summary());await pending;assert.equal(p.optimization,null);
});

test('an imported optimization archive exposes its own summary without a live source job',async()=>{
  const calls=[],p=panel({api:async path=>{calls.push(path);return path.startsWith('/api/rf/context')?{available:true,design:design(),geometry:{conductors:[],validation:{status:'passed'}},jobs:[]}:summary();}});
  p.design=null;p.resultId=null;await p.setResult('bundle_saved',{saved_result:{rf_summary:{optimization_status:'completed'}}},{});
  assert.equal(p.optimizationArchiveId,'bundle_saved');await p.refreshOptimization();
  assert.equal(calls.at(-1),'/api/rf/optimization?id=bundle_saved');assert.equal(p.optimization.status,'completed');
  await p.setResult('bundle_other',{saved_result:{rf_summary:{}}},{});assert.equal(p.optimizationArchiveId,'');assert.equal(p.optimization,null);
});

test('optimization start freezes an independent request and preserves the draft',async()=>{
  const requests=[],p=panel({api:async(path,body)=>{requests.push({path,body});return path==='/api/rf/optimize'?{job:{id:'new',action:'optimize_device',status:'running'}}:summary();}});
  const key=rfDesignKey(p.design);await p.optimizeDevice();assert.equal(requests[0].path,'/api/rf/optimize');assert.equal(requests[0].body.result_id,'dc-a');assert.notEqual(requests[0].body.design,p.design);assert.equal(rfDesignKey(p.design),key);assert.equal(p.optimizationId,'new');
});

test('active jobs and unsupported variable sets block a second numerical launch',async()=>{
  let calls=0;const p=panel({api:async()=>{calls++;}});p.jobs=[{id:'busy',status:'running'}];await p.optimizeDevice();assert.equal(calls,0);
  p.jobs=[];p.design.optimization.parameters.push({path:'litz.strands',enabled:true});await p.optimizeDevice();assert.equal(calls,0);assert.match(p.error,/固定/);
});

test('both numerical start methods reject stale validation and incomplete previews without API requests',async()=>{
  const states=[{error:'preview failed'},{executionReadiness:null},{geometry:null},{geometry:{validation:{valid:false}}},
    {previewToken:{generation:0,revision:0,request:0}},{inputError:'入力未完了'}];
  for(const state of states)for(const method of ['solveDevice','optimizeDevice']){
    let calls=0;const p=panel({api:async()=>{calls++;}});Object.assign(p,state);
    await p[method]();assert.equal(calls,0,method+' '+JSON.stringify(state));assert.match(p.error,/入力条件を修正/);p.dispose();
  }
});

test('resume posts only the saved job identity, never edited conditions or a larger budget',async()=>{
  const calls=[],p=panel({api:async(path,body)=>{calls.push({path,body});return path.endsWith('/resume')?{job:{id:'resumed',action:'optimize_device',status:'running'}}:summary();}});
  await p.resumeOptimization('original');assert.deepEqual(calls[0],{path:'/api/rf/optimization/resume',body:{job_id:'original'}});assert.equal(p.design.label,'draft');
});

test('history distinguishes provisional candidates, accepted refinements and unproven improvement',()=>{
  const s=summary();s.validated_final=false;s.status='cancelled';s.resume_available=true;s.validation.improvement_exceeds_discretization_uncertainty=false;s.history.push({status:'rejected',snr:999,error:'<script>'});
  const html=rfOptimizationResultMarkup(s,{job:{id:'x',status:'cancelled'}});assert.match(html,/暫定/);assert.match(html,/有意なSNR改善は未確認/);assert.match(html,/optimization-resume/);assert.match(html,/\+20%/);
  const graph=rfOptimizationChart(s.history);assert.match(graph,/polyline/);assert.doesNotMatch(graph,/999|NaN|Infinity/);
  const readonly=rfOptimizationResultMarkup(s,{controls:false});assert.doesNotMatch(readonly,/data-rf-action/);
  const markup=rfJobsMarkup([{id:'opt',action:'optimize_device',status:'running',numerical_progress:{evaluations:2,best_snr:12}}]);assert.match(markup,/RF最適化中/);assert.match(markup,/暫定最良 SNR/);assert.doesNotMatch(markup,/CPU複素RF/);
});

test('completed is not precision-certified without the independent validation flag',()=>{
  const s=summary();s.validated_final=false;
  const html=rfOptimizationResultMarkup(s);
  assert.match(html,/探索計算終了/);assert.match(html,/精度確認を未通過/);assert.doesNotMatch(html,/独立した精度確認を通過/);
  s.validation.relative_tolerance=.01;s.validation.baseline_changes={snr_terminal:.0026,q_internal:.017895,inductance_H:.01558};
  const detail=rfOptimizationResultMarkup(s);assert.match(detail,/初期条件のQinternal 1.79%/);assert.match(detail,/初期条件のインダクタンスL 1.558%/);assert.doesNotMatch(detail,/初期条件のSNR 0.26%/);
});

test('live wall time and checkpointed cumulative time are labelled separately',()=>{
  const s={...summary(),status:'running',validated_final:false,elapsed_s:0};
  const html=rfOptimizationResultMarkup(s,{job:{id:'active',status:'running',elapsed_s:45}});
  assert.match(html,/今回の実行経過 45 s/);assert.match(html,/保存済み累積時間 0 s/);
  const done=rfOptimizationResultMarkup({...s,status:'completed'},{job:{status:'completed',elapsed_s:60}});
  assert.doesNotMatch(done,/今回の実行経過/);
});

test('history shows physical dimensions and warns separately about nearly tied search shapes',()=>{
  const s=summary();s.validation.relative_tolerance=.01;
  s.history=[{key:'a',phase:'search',status:'accepted',snr:.001004527218,parameters:{'coil.inner_diameter_m':.0025}},
    {key:'b',phase:'search',status:'accepted',snr:.001004478256,parameters:{'coil.inner_diameter_m':.00275}},
    {key:'b',phase:'search',status:'accepted',snr:.001004478256,parameters:{'coil.inner_diameter_m':.00275}}];
  assert.ok(rfOptimizationNearTie(s));const html=rfOptimizationResultMarkup(s);
  assert.match(html,/内径: 2.5 mm/);assert.match(html,/内径: 2.75 mm/);assert.match(html,/厳密な順位は未確定/);assert.match(html,/独立した精度確認を通過/);
  s.history[1].snr=.0005;s.history.pop();assert.equal(rfOptimizationNearTie(s),null);
  s.history[1].snr=s.history[0].snr;s.history[1].status='rejected';assert.equal(rfOptimizationNearTie(s),null);
  assert.equal(rfOptimizationParameters({'coil.center_xy_m.0':-.001,'pcb.connection':'parallel'}),'中心X: -1 mm / 層の接続: 並列');
});

test('final comparison uses the selected fine result and the equally refined baseline',()=>{
  const s=summary();s.baseline_refined={...snapshot('fine initial',8),key:'fi',phase:'refine_baseline',status:'accepted'};
  s.best_refined={...snapshot('fine best',10),key:'fb',phase:'refine_best',status:'accepted'};s.selected_final=s.best_refined;
  const html=rfOptimizationResultMarkup(s);
  assert.match(html,/同じ細分化メッシュ条件/);assert.match(html,/\+25%/);assert.doesNotMatch(html,/\+20%/);
  assert.match(html,/探索メッシュでの比較/);assert.match(html,/探索最良 SNR 12/);
});

test('an unchanged design displays zero percent instead of floating-point noise',()=>{
  const s=summary();s.baseline.snr=.00256606958;s.baseline.metrics.snr_terminal=s.baseline.snr;
  s.best.snr=s.baseline.snr*(1-6.18e-14);s.best.metrics.snr_terminal=s.best.snr;
  const before=structuredClone(s),html=rfOptimizationResultMarkup(s);
  assert.match(html,/（0%）/);assert.doesNotMatch(html,/0\.000000000006/);assert.deepEqual(s,before);
});

test('changing a variable checkbox updates the variable count without a numerical solve',()=>{
  const p=panel();let renders=0;p.renderEditor=()=>renders++;
  p.input({target:{dataset:{rf:'optimization.parameters.0.enabled'},type:'checkbox',checked:false,setAttribute(){}}});
  clearTimeout(p.timer);assert.equal(p.design.optimization.parameters[0].enabled,false);assert.equal(renders,1);
});

test('workstation preset is explicit and does not alter physics or mesh accuracy',()=>{
  const p=panel();p.design.numerics.order=2;p.design.numerics.relative_tolerance=1e-8;const coil=structuredClone(p.design.coil);
  p.workstationPreset();assert.equal(p.design.numerics.profile,'workstation');assert.equal(p.design.numerics.worker_threads,8);assert.equal(p.design.numerics.linear_backend,'pardiso');assert.equal(p.design.numerics.fallback_backend,null);assert.equal(p.design.numerics.relative_tolerance,1e-8);assert.equal(p.design.numerics.order,2);assert.deepEqual(p.design.coil,coil);
});
