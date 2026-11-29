import test from 'node:test';
import assert from 'node:assert/strict';
import {ComputePanel, parseMaxIterations, parseOptimizationOptions, computationProgress, computationProjectKey} from '../web/compute_panel.js';
import {savedProjectMarkup, savedDateJST} from '../web/saved_results.js';

const project = () => ({name:'計算対象', revision:3, bodies:[{id:'magnet',value:1}]});
const availability = () => ({single:{available:true,backend:'gpu'},optimize:{available:true,backend:'gpu'}});
const job = (status='solving', extra={}) => ({
  id:'job-1',mode:'single',status,created_at:'2026-11-12T01:00:00Z',updated_at:'2026-11-12T01:00:01Z',
  heartbeat_at:'2026-11-12T01:00:01Z',backend:'gpu',result_id:null,progress:{},...extra
});
function panel(hooks={}, element={innerHTML:'',addEventListener(){},querySelector(){return null;}}) {
  const ui=new ComputePanel(element,{
    api:async()=>({jobs:[],availability:availability()}),prepare:async()=>project(),onCompleted(){},log(){},...hooks
  });
  ui.schedulePoll=()=>{};
  ui.project=project();
  ui.availability=availability();
  return ui;
}

// Model native details state changing immediately, with toggle delivered later.
function detailsContainer() {
  let html='', nodes=new Map();
  const listeners=new Map();
  return {
    get innerHTML() { return html; },
    set innerHTML(value) {
      html=value;
      nodes=new Map([
        ['[data-compute-details]', {open:/data-compute-details open/.test(value)}],
        ['[data-compute-current]', {innerHTML:''}],
        ['[data-compute-errors]', {innerHTML:''}]
      ]);
    },
    addEventListener(type, callback) { listeners.set(type,callback); },
    querySelector(selector) { return nodes.get(selector) || null; },
    dispatch(type,target) { listeners.get(type)?.({target}); }
  };
}

test('numeric progress contains only recorded numbers and convergence, never heartbeat-based iterations or percent',()=>{
  const rows=computationProgress(job('solving',{heartbeat_at:'new heartbeat',progress:{iteration:0,evaluations:4,objective:0,nonlinear_residual:null,converged:false}}));
  assert.deepEqual(rows,[['最適化反復','0'],['目的関数評価','4'],['目的関数','0'],['FEM 収束','未収束']]);
  assert.deepEqual(computationProgress(job()),[]);
  const ui=panel();
  const html=ui.renderJob(job('solving',{message:'<img src=x onerror=bad>',heartbeat_at:'2026-11-12T01:04:00Z'}));
  assert.match(html,/数値進捗の記録待ち/);
  assert.match(html,/プロセスの生存確認/);
  assert.doesNotMatch(html,/<img/);
  assert.match(html,/&lt;img/);
  assert.doesNotMatch(html,/%|progressbar/);
  ui.dispose();
});

test('availability and positive integer limits gate the two start buttons independently',async()=>{
  const ui=panel({api:async()=>({jobs:[],availability:{single:{available:true,backend:'cpu'},optimize:{available:false,backend:'gpu',reason:'GPU 実行環境なし'}}})});
  await ui.load(project());
  assert.equal(ui.buttonState().single,true);
  assert.equal(ui.buttonState().optimize,false);
  assert.match(ui.container.innerHTML,/GPU 実行環境なし/);
  for(const raw of ['', '0','-1','2.5','101','Infinity','1e99']) assert.throws(()=>parseMaxIterations(raw),/1 以上/);
  assert.equal(parseMaxIterations('25'),25);
  ui.availability=availability();
  ui.maxIterationsInput='2.5';
  assert.equal(ui.buttonState().single,true);
  assert.equal(ui.buttonState().optimize,false);
  ui.dispose();
});

test('prepare cancellation launches nothing, duplicate starts are suppressed and the exact accepted snapshot is posted',async()=>{
  let posts=0;
  const cancelled=panel({prepare:async()=>null,api:async()=>{posts++;return job();}});
  await cancelled.start('single');
  assert.equal(posts,0);
  assert.equal(cancelled.starting,false);
  cancelled.dispose();

  let resolvePrepare,prepares=0,payload;
  const accepted=project();
  const ui=panel({prepare:()=>{prepares++;return new Promise(resolve=>{resolvePrepare=resolve;});},api:async(path,body)=>{posts++;payload={path,body};return job('queued',{mode:'optimize'});}});
  ui.maxIterationsInput='17';
  const request=ui.start('optimize');
  await ui.start('single');
  assert.equal(prepares,1);
  resolvePrepare(accepted);
  await request;
  accepted.bodies[0].value=99;
  assert.equal(posts,1);
  assert.equal(payload.path,'/api/jobs');
  assert.equal(payload.body.mode,'optimize');
  assert.deepEqual(payload.body.options,{max_iterations:17,gradient_method:'adjoint',threads:1});
  assert.equal(payload.body.project.bodies[0].value,1);
  assert.equal(ui.selectedJob.status,'queued');
  assert.equal(ui.buttonState().single,false);
  ui.dispose();
});

test('execution options preserve the reference FD route and do not change the single-analysis request',async()=>{
  const requests=[];
  const ui=panel({api:async(path,body)=>{requests.push(body);return job('completed',{mode:body.mode});}});
  assert.equal(ui.gradientMethod,'adjoint');
  assert.equal(ui.threadsInput,'1');
  ui.gradientMethod='finite_difference'; ui.threadsInput='4'; ui.maxIterationsInput='3';
  await ui.start('optimize');
  assert.deepEqual(requests[0].options,{max_iterations:3,gradient_method:'finite_difference',threads:4});
  await ui.start('single');
  assert.deepEqual(requests[1].options,{});
  assert.deepEqual(parseOptimizationOptions('25','adjoint','2'),{max_iterations:25,gradient_method:'adjoint',threads:2});
  for(const args of [['25','unknown','1'],['25','adjoint','3'],['25','adjoint',''],['25','adjoint','2.5']]) {
    assert.throws(()=>parseOptimizationOptions(...args));
  }
  ui.gradientMethod='unknown';
  assert.equal(ui.buttonState().optimize,false);
  assert.equal(ui.buttonState().single,true);
  await assert.rejects(ui.start('optimize'));
  assert.equal(requests.length,2);
  ui.dispose();
});

test('history displays the recorded method, CPU threads and actual solver counts independently',()=>{
  const ui=panel();
  const measured=job('optimizing',{mode:'optimize',gradient_method:'adjoint',threads:4,
    progress:{evaluations:5,field_solves:4,adjoint_solves:6,fd_fallback_columns:1}});
  assert.deepEqual(computationProgress(measured),[
    ['目的関数評価','5'],['非線形磁場解析','4'],['随伴線形求解','6'],['有限差分で補完した勾配列','1']
  ]);
  assert.match(ui.renderJob(measured),/2右辺随伴法/);
  assert.match(ui.renderJob({...measured,gradient_method:'two_rhs_adjoint'}),/2右辺随伴法/);
  assert.match(ui.renderJob(measured),/CPU 4 スレッド/);
  assert.match(ui.renderJob(job('completed',{mode:'optimize',gradient_method:'finite_difference'})),/有限差分勾配/);
  assert.doesNotMatch(ui.renderJob(job('completed',{mode:'single',gradient_method:'adjoint'})),/2右辺随伴法/);
  ui.render();
  assert.match(ui.container.innerHTML,/勾配の計算方法/);
  assert.match(ui.container.innerHTML,/有限差分（比較用）/);
  ui.dispose();
});

test('saved optimization rows use JST start time, total field RMS and the recorded termination',()=>{
  const archive={job_id:'job-1',started_at_jst:'2026-11-18T16:30:00Z',
    filename:'20261119_013000_JST_RMStotal_1234.50ppm_Bmean_50.03000mT.magnetresult',
    path:'gui/projects/result.magnetresult',self_contained:true,format:'magnet-result-archive/2.0',metrics:{total_RMS_ppm:1234.5,residual_RMS_ppm:2,mean_mT:50.03,objective_score_ppm:9},
    optimization_status:'iteration_limit'};
  const html=savedProjectMarkup({id:'archived',name:'Saved model',kind:'optimization_result',saved_at:'2026-11-20T00:00:00Z',result_archive:archive});
  assert.match(html,/2026\/11\/19 01:30:00 JST/);
  assert.doesNotMatch(html,/2026\/11\/20/);
  assert.match(html,/傾斜込み RMS 1,234.5 ppm/);
  assert.match(html,/平均 \|B\| 50.03 mT/);
  assert.match(html,/反復上限で終了/);
  assert.doesNotMatch(html,/最適化収束/);
  assert.match(html,/RMStotal_1234.50ppm/);
  const ui=panel();
  const jobMarkup=ui.renderJob(job('completed',{mode:'optimize',saved_result:archive}));
  assert.match(jobMarkup,/自動保存しました/);
  assert.match(jobMarkup,/反復上限で終了/);
  assert.match(jobMarkup,/条件・磁場・評価量を内包 \/ 単独再読込可/);
  assert.doesNotMatch(jobMarkup,/元のrunフォルダも保持/);
  ui.dispose();
});

test('manual save timestamps stay visible and archive failures never announce a successful extra save',()=>{
  const manual=savedProjectMarkup({id:'manual',name:'<model>',saved_at:'2026-11-18T15:00:00+00:00'});
  assert.match(manual,/保存日時 2026\/11\/19 00:00:00 JST/);
  assert.match(manual,/&lt;model&gt;/);
  assert.doesNotMatch(manual,/RMS|最適化結果 · 自動保存/);
  assert.equal(savedDateJST(null),'日時の記録なし');
  const ui=panel();
  const markup=ui.renderJob(job('completed',{mode:'optimize',saved_result_error:'disk <failed>'}));
  assert.match(markup,/自動保存ファイルの作成に失敗/);
  assert.match(markup,/disk &lt;failed&gt;/);
  assert.match(markup,/計算結果本体はジョブに保存されています/);
  assert.doesNotMatch(markup,/自動保存しました/);
  ui.dispose();
});

test('watched completion opens a saved result once, while historical completion waits for an explicit open',async()=>{
  const completions=[];
  const ui=panel({onCompleted:value=>completions.push(value.result_id)});
  ui.acceptJob(job('solving'),{watch:true});
  ui.acceptJob(job('completed',{updated_at:'2026-11-12T01:02:00Z',result_id:'result-1'}));
  ui.acceptJob(job('completed',{updated_at:'2026-11-12T01:02:00Z',result_id:'result-1'}));
  await Promise.resolve();
  assert.deepEqual(completions,['result-1']);
  ui.dispose();

  const old=panel({api:async()=>({jobs:[job('completed',{result_id:'historical'})],availability:availability()}),onCompleted:value=>completions.push(value.result_id)});
  await old.load(project());
  await Promise.resolve();
  assert.deepEqual(completions,['result-1']);
  await old.openResult();
  assert.deepEqual(completions,['result-1','historical']);
  old.dispose();
});

test('completed without a result, failure and cancellation never publish a field as a completed result',async()=>{
  let count=0;
  const ui=panel({onCompleted:()=>{count++;}});
  for(const [index,status] of ['completed','failed','cancelled'].entries()) {
    ui.acceptJob(job('solving',{id:'case-'+index}),{watch:true});
    ui.acceptJob(job(status,{id:'case-'+index,result_id:status==='completed'?null:'unaccepted'}));
    ui.selectedId='case-'+index;
    await ui.openResult();
    assert.equal(ui.buttonState().open,false);
  }
  await Promise.resolve();
  assert.equal(count,0);
  ui.dispose();
});

test('a polling response from before cancellation cannot restore a running state even with a later timestamp',async()=>{
  let resolvePoll;
  const ui=panel({api:(path)=>path.endsWith('/cancel')
    ? Promise.resolve(job('cancelling',{updated_at:'2026-11-12T01:02:00Z'}))
    : new Promise(resolve=>{resolvePoll=resolve;})});
  ui.acceptJob(job(),{watch:true});
  ui.selectedId='job-1';
  const poll=ui.pollOne('job-1');
  await ui.cancel();
  resolvePoll(job('solving',{updated_at:'2026-11-12T01:03:00Z'}));
  await poll;
  assert.equal(ui.selectedJob.status,'cancelling');
  ui.acceptJob(job('cancelled',{updated_at:'2026-11-12T01:04:00Z'}));
  ui.acceptJob(job('solving',{updated_at:'2026-11-12T01:05:00Z'}));
  assert.equal(ui.selectedJob.status,'cancelled');
  ui.dispose();
});

test('newer list refresh wins and an active historical job is selected and monitored on load',async()=>{
  const replies=[];
  const ui=panel({api:()=>new Promise(resolve=>replies.push(resolve))});
  const first=ui.refresh(),second=ui.refresh();
  replies[1]({jobs:[job('completed',{id:'old',result_id:'old-result'}),job('optimizing')],availability:availability()});
  await second;
  replies[0]({jobs:[],availability:{single:{available:false},optimize:{available:false}}});
  await first;
  assert.equal(ui.selectedId,'job-1');
  assert.equal(ui.watched.has('job-1'),true);
  assert.equal(ui.availability.optimize.available,true);
  ui.dispose();
});

test('transient poll errors preserve actual job state and resumed polling can report completion',async()=>{
  let shouldFail=true,completed=0;
  const ui=panel({api:async()=>{if(shouldFail)throw Error('一時通信エラー');return job('completed',{result_id:'recovered',updated_at:'2026-11-12T01:04:00Z'});},onCompleted:()=>{completed++;}});
  ui.acceptJob(job(),{watch:true});ui.selectedId='job-1';
  await ui.poll();
  assert.equal(ui.selectedJob.status,'solving');
  assert.match(ui.pollError,/停止したとは判定せず/);
  shouldFail=false;
  await ui.poll();
  await Promise.resolve();
  assert.equal(ui.pollError,'');
  assert.equal(ui.selectedJob.status,'completed');
  assert.equal(completed,1);
  ui.dispose();
});

test('disposing while preparation is pending prevents a new launch and ignores late refresh replies',async()=>{
  let resolvePrepare,posts=0;
  const ui=panel({prepare:()=>new Promise(resolve=>{resolvePrepare=resolve;}),api:async()=>{posts++;return job();}});
  const request=ui.start('single');
  ui.dispose();
  resolvePrepare(project());
  await request;
  assert.equal(posts,0);
  let resolveList;
  const listing=panel({api:()=>new Promise(resolve=>{resolveList=resolve;})});
  const refresh=listing.refresh();
  listing.dispose();
  resolveList({jobs:[job()],availability:availability()});
  await refresh;
  assert.equal(listing.jobs.size,0);
});

test('result matching ignores names and provenance but retains geometry, physical controls and unknown condition fields',()=>{
  const input={...project(),roi:{center_mm:[0,0,1]},numerics:{tolerance:1e-9},solver_policy:{quadrature:8}};
  const result={...structuredClone(input),name:'結果',revision:20,source:{run_id:'new-job'},metadata:{computed:true},validation:{status:'passed'}};
  assert.equal(computationProjectKey(input),computationProjectKey(result));
  result.bodies[0].value=2;
  assert.notEqual(computationProjectKey(input),computationProjectKey(result));
  result.bodies[0].value=1;
  result.solver_policy.quadrature=6;
  assert.notEqual(computationProjectKey(input),computationProjectKey(result));
  assert.equal(input.name,'計算対象');
  assert.equal(input.revision,3);
});

test('automatic and manual completion contexts are distinct so integration can protect a newly selected case',async()=>{
  const calls=[],ui=panel({onCompleted:(value,context)=>calls.push({id:value.id,...context})});
  ui.acceptJob(job(),{watch:true});
  ui.acceptJob(job('completed',{result_id:'computed-result'}));
  await Promise.resolve();
  ui.selectedId='job-1';
  await ui.openResult();
  assert.deepEqual(calls,[{id:'job-1',automatic:true},{id:'job-1',automatic:false}]);
  ui.dispose();
});

test('failure from an obsolete list refresh is ignored after a newer successful refresh',async()=>{
  const requests=[],ui=panel({api:()=>new Promise((resolve,reject)=>requests.push({resolve,reject}))});
  const first=ui.refresh(),second=ui.refresh();
  requests[1].resolve({jobs:[],availability:availability()});
  await second;
  requests[0].reject(Error('obsolete failure'));
  await first;
  assert.equal(ui.error,'');
  assert.equal(ui.availability.single.available,true);
  ui.dispose();
});

test('history is compact until a watched job runs, then stays open on completion and identifies its project',async()=>{
  const ui=panel();
  assert.equal(ui.detailsOpen,false);
  assert.doesNotMatch(ui.container.innerHTML,/data-compute-details open/);
  ui.acceptJob(job('completed',{id:'old',project_name:'過去の小型ケース',result_id:'old-result'}));
  assert.equal(ui.detailsOpen,false);
  ui.acceptJob(job('solving',{project_name:'今回の98磁石条件',gradient_method:'finite_difference'}),{watch:true});
  assert.equal(ui.detailsOpen,true);
  ui.selectedId='job-1';
  ui.render();
  assert.match(ui.container.innerHTML,/data-compute-details open/);
  assert.match(ui.container.innerHTML,/今回の98磁石条件/);
  assert.match(ui.container.innerHTML,/過去の小型ケース/);
  assert.doesNotMatch(ui.renderJob(ui.selectedJob),/有限差分勾配/);
  assert.match(ui.renderJob({...ui.selectedJob,mode:'optimize'}),/有限差分勾配/);
  ui.detailsOpen=false;
  ui.acceptJob(job('completed',{project_name:'今回の98磁石条件',result_id:'new-result'}));
  assert.equal(ui.detailsOpen,true);
  await Promise.resolve();
  ui.dispose();
});

test('selecting history before the native toggle event preserves expansion and ignores removed details events',()=>{
  const container=detailsContainer(),ui=panel({},container);
  ui.acceptJob(job('completed',{id:'old',result_id:'old-result'}));
  ui.acceptJob(job('completed',{id:'recent',result_id:'recent-result'}));
  const oldDetails=container.querySelector('[data-compute-details]');
  oldDetails.open=true;
  container.dispatch('change',{value:'recent',matches:selector=>selector==='[data-compute-job]'});
  const currentDetails=container.querySelector('[data-compute-details]');
  assert.notEqual(currentDetails,oldDetails);
  assert.equal(ui.selectedId,'recent');
  assert.equal(currentDetails.open,true);
  assert.equal(ui.detailsOpen,true);

  oldDetails.open=false;
  container.dispatch('toggle',oldDetails);
  assert.equal(ui.detailsOpen,true);
  ui.renderStatus();
  assert.equal(currentDetails.open,true);

  currentDetails.open=false;
  ui.renderStatus();
  assert.equal(currentDetails.open,false);
  assert.equal(ui.detailsOpen,false);
  oldDetails.open=true;
  container.dispatch('toggle',oldDetails);
  ui.render();
  assert.equal(container.querySelector('[data-compute-details]').open,false);
  ui.dispose();
});

test('polling respects a manual collapse but new activity and watched completion explicitly reopen details',async()=>{
  const container=detailsContainer(),ui=panel({},container);
  ui.acceptJob(job(),{watch:true});
  ui.selectedId='job-1';
  ui.render();
  const details=container.querySelector('[data-compute-details]');
  assert.equal(details.open,true);
  details.open=false;
  ui.acceptJob(job('solving',{updated_at:'2026-11-12T01:01:00Z'}),{watch:true});
  ui.renderStatus();
  assert.equal(details.open,false);
  ui.acceptJob(job('completed',{result_id:'new-result',updated_at:'2026-11-12T01:02:00Z'}));
  // The pending manual-close event must not override the new completion notice.
  container.dispatch('toggle',details);
  ui.renderStatus();
  assert.equal(details.open,true);
  assert.equal(ui.detailsOpen,true);
  ui.render();
  assert.equal(container.querySelector('[data-compute-details]').open,true);
  await Promise.resolve();
  ui.dispose();
});
