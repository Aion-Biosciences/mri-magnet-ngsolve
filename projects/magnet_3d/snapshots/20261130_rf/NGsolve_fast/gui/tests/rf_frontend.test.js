import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {rfDesignKey,rfInputValue,rfSet,renderRFEditor,rfOptimizationMarkup,rfMaterialsMarkup} from '../web/rf_editor.js';
import {RFPanel,rfJobsMarkup,rfIssuesMarkup,rfGeometrySummary,rfStorageMarkup} from '../web/rf_panel.js';
import {buildRFOverlay,rfHandlePositions,RFScene} from '../web/rf_scene.js';

const design=()=>({format:'magnet-rf-design/1.0',label:'RF試験',source_dc:{field_signature:'a'.repeat(64)},coil:{kind:'pcb',center_xy_m:[0,0],inner_diameter_m:.01,turns:3,gap_m:.0005,clearance_m:.001,lift_m:0,lead_length_m:.003,bridge_clearance_m:.0003},pcb:{layers:1,nominal_oz:1,copper_thickness_m:35e-6,layer_copper_thickness_m:null,trace_width_m:.0005,layer_spacing_m:.0003,connection:'series',substrate_thickness_m:.0008,substrate_margin_m:.001,via_diameter_m:.0003,stack_id:'custom_fr4',return_type:'insulated_bridge'},litz:{product_id:'unconfirmed_40um_60',bare_diameter_m:40e-6,insulated_diameter_m:46e-6,strands:60,bundle_diameter_m:.00045,twist_pitch_m:null,twist_structure:'unknown',termination:'unconfirmed',min_bend_radius_m:.001},coatings:{magnet_layers:[{material_id:'Cu',thickness_m:null,status:'unknown'},{material_id:'Ni',thickness_m:null,status:'unknown'}],yoke_layers:[{material_id:'Ni',thickness_m:null,status:'unknown'}],additional_cu:{target:'none',thickness_m:0,coverage:'all'},contact:'unknown',contact_resistance_ohm:null},materials:{Cu:{status:'assumed',source:'<img src=x>',conductivity_S_m:58e6,mu_r_real:1,mu_r_loss:null,epsilon_r:null,loss_tangent:null,frequency_hz:null,bias_A_m:null,temperature_K:298.15,samples:[],uncertainty:{conductivity_S_m:null},interpolation:'none',extrapolation:'reject'}},circuit:{tuning_capacitance_F:null,capacitor_esr_ohm:null,capacitor_esl_H:null,matching:'ideal',external_coupling:'unspecified'},receiver:{temperature_K:298.15,coil_temperature_K:298.15,half_bandwidth_hz:10000,receive_bandwidth_hz:20000,nf_db:1,observation:'terminal_t0',observation_time_s:null,window_s:null},numerics:{backend:'cpu',frequency_hz:null,frequencies_hz:[],order:2,relative_tolerance:1e-8,max_memory_gib:24},optimization:{objective:'snr_terminal',max_evaluations:50,max_seconds:3600,parameters:[{path:'coil.inner_diameter_m',enabled:false,kind:'continuous',lower:.005,upper:.03},{path:'coil.kind',enabled:false,kind:'catalog',choices:['pcb','litz']}],constraints:{min_clearance_m:.001,max_outer_diameter_m:null,band_response_drop_db:null}}});
const geometry=()=>({conductors:[{id:'coil',layer:0,kind:'spiral',path_m:[[0,0,.02],[.01,0,.02],[.01,.01,.02]],section:{kind:'rectangle',width_m:.0005,height_m:.000035}},{id:'via',kind:'via',path_m:[[0,0,.02],[0,0,.021]],section:{kind:'circle',diameter_m:.0003}}],substrates:[{id:'board',center_m:[.005,.005,.019],size_m:[.02,.02,.0008]}],terminals:[{id:'port_1',position_m:[0,0,.02]},{id:'port_2',position_m:[.01,.01,.02]}],bounds_m:[[-.01,-.01,.018],[.02,.02,.022]],support_plane_z_m:.018,center_m:[0,0,.02],handles:{center_m:[0,0,.018]},summary:{outer_diameter_m:.017},validation:{status:'passed',warnings:['RF損失は未計算']} });
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
function panel(hooks={}) {
  const ui=Object.create(RFPanel.prototype);
  Object.assign(ui,{hooks,container:{querySelector:()=>null,querySelectorAll:()=>[]},generation:0,revision:0,request:0,section:'coil',resultId:null,available:false,busy:false,active:false,design:null,geometry:null,project:null,savedDesigns:[],jobs:[],error:'',inputError:'',message:'',drafts:new Map(),render(){},renderEditor(){},updateStatus(){}});
  return ui;
}

test('choosing ideal conducting contact fills zero without changing other physical inputs',()=>{
  const ui=panel();ui.available=true;ui.design=design();const before=structuredClone(ui.design);
  const resistance={dataset:{rf:'coatings.contact_resistance_ohm',rfNullable:'true'},type:'number',value:'',checkValidity:()=>true};
  ui.container={querySelector:()=>resistance,querySelectorAll:()=>[resistance]};
  ui.input({target:{dataset:{rf:'coatings.contact'},type:'select-one',value:'conductive'}});
  assert.equal(resistance.value,'0');assert.equal(ui.design.coatings.contact_resistance_ohm,0);
  before.coatings.contact='conductive';before.coatings.contact_resistance_ohm=0;
  assert.deepEqual(ui.design,before);assert.equal(ui.inputError,'');ui.dispose();
  const unknown=panel();unknown.design=design();unknown.input({target:{dataset:{rf:'coil.turns'},type:'number',value:'4',checkValidity:()=>true}});
  assert.equal(unknown.design.coatings.contact,'unknown');assert.equal(unknown.design.coatings.contact_resistance_ohm,null);unknown.dispose();
});

test('invalid input cancels preview waiting and a late response cannot clear the newer wait',async()=>{
  const a=deferred(),b=deferred();let calls=0;const ui=panel({api:()=>++calls===1?a.promise:b.promise});
  Object.assign(ui,{available:true,design:design(),resultId:'saved'});
  const first=ui.preview();assert.equal(ui.previewPending,true);
  ui.input({target:{dataset:{rf:'coil.turns'},type:'number',value:'',checkValidity:()=>false}});
  assert.equal(ui.previewPending,false);assert.ok(ui.inputError);
  ui.inputError='';const second=ui.preview();a.resolve({geometry:geometry(),execution_readiness:{ready:true}});await first;
  assert.equal(ui.previewPending,true);assert.equal(ui.geometry,null);
  b.resolve({geometry:geometry(),execution_readiness:{ready:true}});await second;
  assert.equal(ui.previewPending,false);assert.equal(ui.geometry.validation.status,'passed');ui.dispose();
});

test('RF display input conversions preserve SI, unknown/null and separate nominal and finished thickness',()=>{
  assert.equal(rfInputValue({type:'number',value:'35',dataset:{rfScale:'0.000001'},checkValidity:()=>true}),35e-6);
  assert.equal(rfInputValue({type:'number',value:'25',dataset:{rfOffset:'273.15'},checkValidity:()=>true}),298.15);
  assert.equal(rfInputValue({type:'number',value:'',dataset:{rfNullable:'true'}}),null);
  assert.throws(()=>rfInputValue({type:'number',value:'',dataset:{}}));
  assert.deepEqual(rfInputValue({type:'text',value:'35, 70',dataset:{rfType:'array',rfScale:'0.000001'}}),[35e-6,70e-6]);
  const d=design();rfSet(d,'pcb.nominal_oz',4);assert.equal(d.pcb.copper_thickness_m,35e-6);
  assert.throws(()=>rfSet(d,'__proto__.x',true));
});
test('single-design RF deadline is displayed in minutes and stored in seconds',()=>{
  const d=design();d.numerics.max_wall_seconds=7200;
  const html=renderRFEditor(d,'circuit');
  assert.match(html,/numerics.max_wall_seconds/);
  assert.match(html,/RF単発評価の時間上限/);
  assert.match(html,/data-rf-scale="60"/);
  assert.equal(rfInputValue({type:'number',value:'120',dataset:{rfScale:'60'},checkValidity:()=>true}),7200);
});
test('design equality is stable across keys and sensitive to receiver, source and geometry conditions',()=>{
  const d=design();assert.equal(rfDesignKey(d),rfDesignKey(Object.fromEntries(Object.entries(d).reverse())));
  const b=design();b.receiver.nf_db=2;assert.notEqual(rfDesignKey(d),rfDesignKey(b));
  b.receiver.nf_db=1;b.source_dc.field_signature='b'.repeat(64);assert.notEqual(rfDesignKey(d),rfDesignKey(b));
});
test('guided editors expose layer routing, unfinished materials and distinct catalog choices without bogus bounds',()=>{
  const d=design();const pcb=renderRFEditor(d,'coil');assert.match(pcb,/完成銅厚/);assert.match(pcb,/各層の完成銅厚/);assert.match(pcb,/pcb.connection/);assert.match(pcb,/pcb.via_diameter_m/);
  assert.match(pcb,/裸銅とFR4/);assert.match(pcb,/ソルダーレジスト/);assert.match(pcb,/表面仕上げ層は含みません/);
  d.coil.kind='litz';const litz=renderRFEditor(d,'coil');assert.match(litz,/裸銅径/);assert.match(litz,/被覆込み/);assert.match(litz,/未確認の線材/);assert.match(litz,/撚りピッチ/);
  const opt=rfOptimizationMarkup(d);assert.match(opt,/data-rf-choice="pcb"/);assert.match(opt,/data-rf-parameter="1"/);assert.doesNotMatch(opt,/optimization.parameters.1.lower/);
  const material=rfMaterialsMarkup(d);assert.match(material,/&lt;img/);assert.doesNotMatch(material,/<img/);assert.match(material,/samples/);assert.match(material,/uncertainty/);
  assert.throws(()=>rfInputValue({type:'textarea',value:'{',dataset:{rfType:'json'}}));
});
test('RF geometry uses connected paths at true thickness, retains separate layer and terminal objects',()=>{
  const g=geometry(),overlay=buildRFOverlay(g),box=new THREE.Box3().setFromObject(overlay);
  assert.ok(overlay.children.some(o=>o.userData.rfConductor==='coil'));
  assert.ok(overlay.children.some(o=>o.userData.rfTerminal==='port_2'));
  assert.ok(overlay.children.some(o=>o.userData.rfSubstrate==='board'));
  assert.equal(overlay.children.filter(o=>o.geometry?.type==='TorusGeometry').length,0);
  const trace=overlay.children.find(o=>o.userData.rfConductor==='coil');trace.geometry.computeBoundingBox();assert.ok(Math.abs(trace.geometry.boundingBox.max.z-trace.geometry.boundingBox.min.z-.035)<1e-5);
  assert.ok(box.max.z>20);
  const handles=rfHandlePositions(g,design());assert.equal(handles.diameter[0],5);assert.equal(handles.xy[2],18.6);
});
test('coil placement handles do not move additional copper on the saved magnets',()=>{
  const g=geometry();g.finished_bodies=[{body_id:'magnet',additional_cu_m:.00002,bounds_m:[[-.03,-.03,0],[.03,.03,.01]]}];
  const scene={rfOverlay:new THREE.Group(),rfCoatingOverlay:new THREE.Group(),buildHandles(){}};
  RFScene.prototype.setRFDesign.call(scene,g,design());assert.equal(scene.rfCoatingOverlay.children.length,1);
  const coat=scene.rfCoatingOverlay.children[0],before=coat.getWorldPosition(new THREE.Vector3());scene.rfOverlay.position.set(4,5,6);
  assert.deepEqual(coat.getWorldPosition(new THREE.Vector3()).toArray(),before.toArray());
  const coilBox=new THREE.Box3().setFromObject(scene.rfOverlay);assert.ok(coilBox.min.x> -20);
});
test('old result and preview responses cannot replace the active saved source',async()=>{
  const first=deferred(),second=deferred(),preview=deferred();let count=0;
  const ui=panel({api:path=>path.includes('preview')?preview.promise:++count===1?first.promise:second.promise});
  const a=ui.setResult('a'),b=ui.setResult('b');
  second.resolve({available:true,design:design(),geometry:geometry(),project:{name:'saved-b'}});await b;
  first.resolve({available:true,design:{wrong:true},project:{name:'saved-a'}});await a;
  assert.equal(ui.resultId,'b');assert.equal(ui.project.name,'saved-b');assert.equal(ui.dirty(),false);
  const pending=ui.preview();ui.revision++;ui.geometry={new:true};preview.resolve({design:design(),geometry:{old:true}});await pending;assert.deepEqual(ui.geometry,{new:true});ui.dispose();
});
test('switching source preserves only its own unsaved RF draft',async()=>{
  const ui=panel({api:async(path,body)=>({available:true,design:body?.design||design(),geometry:geometry(),project:{name:path}})});
  await ui.setResult('a');ui.design.coil.turns=7;await ui.setResult('b');assert.equal(ui.design.coil.turns,3);assert.equal(ui.hasUnsaved(),true);
  await ui.setResult('a');assert.equal(ui.design.coil.turns,7);assert.equal(ui.dirty(),true);ui.dispose();
});
test('save is append-only through service identity and portable export uses the exact saved design',async()=>{
  const requests=[],exports=[];const ui=panel({api:async(path,body)=>{requests.push([path,body]);if(path.endsWith('designs'))return{design:body.design,geometry:geometry(),design_id:'rfdesign_1'};if(path.endsWith('export'))return{download_url:'/rf/download'};return{available:true,design:design(),geometry:geometry()};},onExport:x=>exports.push(x)});
  await ui.setResult('saved');ui.design.coil.turns=4;await ui.exportBundle();
  assert.equal(requests[1][0],'/api/rf/designs');assert.equal(requests[1][1].design.coil.turns,4);
  assert.equal(requests[2][1].design_id,'rfdesign_1');assert.equal(requests[2][1].result_id,'saved');assert.equal(ui.dirty(),false);assert.equal(exports.length,1);ui.dispose();
});
test('prepared optimizer job is not a calculated optimum and selected job mode survives rerender',async()=>{
  let selected='rf_optimize';const requests=[];const ui=panel({api:async(path,body)=>{requests.push([path,body]);return{id:'job-1',status:'prepared',mode:body.mode};}});
  Object.assign(ui,{available:true,design:design(),resultId:'saved',container:{querySelector:()=>({value:selected}),querySelectorAll:()=>[]},render(){selected='rf_single';}});
  await ui.prepareJob();assert.equal(requests[0][1].mode,'rf_optimize');assert.equal(ui.jobs[0].status,'prepared');
  assert.equal(ui.jobMode,'rf_optimize');assert.match(ui.renderSaved(),/value="rf_optimize" selected/);
  const html=rfJobsMarkup(ui.jobs);assert.match(html,/準備完了・RF未計算/);assert.match(html,/未実施/);assert.doesNotMatch(html,/最適解|Q\s*=|SNR\s*=/);ui.dispose();
});
test('geometry errors and source state are escaped and do not imply RF convergence',()=>{
  assert.match(rfIssuesMarkup({validation:{issues:['<script>x</script>'],warnings:['仮定値']}}),/&lt;script/);
  assert.match(rfGeometrySummary(geometry()),/18 mm/);
  assert.match(rfJobsMarkup([{id:'<img>',status:'failed',error:'<script>'}]),/&lt;img/);
  const failed=rfJobsMarkup([{id:'job',status:'failed',message:'準備に失敗しました。',error:'正規化SI条件の版が一致しません。'}]);assert.match(failed,/準備に失敗/);assert.match(failed,/正規化SI条件/);
});
test('RF future storage estimates preserve unknowns and distinguish the uncompressed capacity limit',()=>{
  const partial={status:'partial',estimated_total_bytes:null,known_total_bytes:1048576,components:{source_dc_bytes:1048576,native_complex_av_bytes:null},bundle_limit_bytes:2147483648,fits_bundle_limit:null,full_field_state_count:1};
  const text=rfStorageMarkup(partial);assert.match(text,/総容量は未確定/);assert.match(text,/1 MiB/);assert.match(text,/上限内か未確定/);assert.doesNotMatch(text,/入力見積りは上限内/);
  assert.match(rfStorageMarkup({...partial,fits_bundle_limit:false}),/上限を超えます/);
  const ui=panel();ui.input({target:{dataset:{rfJobMode:''},value:'rf_sweep'}});assert.equal(ui.jobMode,'rf_sweep');
});
test('an older job refresh cannot replace a later terminal status',async()=>{
  const first=deferred(),last=deferred();let calls=0;const ui=panel({api:()=>++calls===1?first.promise:last.promise});Object.assign(ui,{available:true,resultId:'source'});
  const old=ui.refreshJobs(),current=ui.refreshJobs();last.resolve({jobs:[{id:'a',status:'cancelled'}]});await current;first.resolve({jobs:[{id:'a',status:'preparing'}]});await old;assert.equal(ui.jobs[0].status,'cancelled');ui.dispose();
});
test('a bad preview clears the stale coil instead of retaining a valid-looking old shape',async()=>{
  const visible=[];const ui=panel({api:async()=>{throw Error('層の厚さが不正');},onPreview:p=>visible.push(p.geometry)});
  Object.assign(ui,{available:true,design:design(),geometry:geometry(),resultId:'saved'});await ui.preview();assert.equal(ui.geometry,null);assert.equal(visible.at(-1),null);assert.match(ui.error,/厚さ/);ui.dispose();
});

test('validation catalog responses do not overwrite newer status or a disposed panel',async()=>{
  const first=deferred(),last=deferred(),after=deferred();let calls=0;
  const ui=panel({api:()=>[first,last,after][calls++].promise});ui.section='validation';
  const old=ui.refreshValidation(),current=ui.refreshValidation();
  last.resolve({jobs:[{id:'validation',status:'completed'}]});await current;
  first.resolve({jobs:[{id:'validation',status:'running'}]});await old;
  assert.equal(ui.validation.jobs[0].status,'completed');
  const pending=ui.refreshValidation();ui.dispose();
  after.resolve({jobs:[]});await pending;assert.equal(ui.validation.jobs.length,1);
});

test('computed Litz geometry, editor draft and disabled launch controls retain distinct identities',async()=>{
  const requests=[],previews=[],ui=panel({api:async(...args)=>{requests.push(args);throw Error('must not launch');},onPreview:value=>previews.push(value)});
  const nodes=new Map(),node=()=>({textContent:'',innerHTML:'',disabled:false,classList:{toggle(){}},setAttribute(){}});
  for(const selector of ['[data-rf-summary]','[data-rf-editor-context]','[data-rf-field-status]','[data-rf-status]',
      '[data-rf-action="edit-layout"]','[data-rf-action="toggle-handles"]'])nodes.set(selector,node());
  const solve=node(),prepare=node(),save=node(),exportButton=node();nodes.set('[data-rf-action="prepare"]',prepare);
  ui.container={querySelector:selector=>nodes.get(selector)||null,querySelectorAll:selector=>
    selector==='[data-rf-action="solve"]'?[solve]:
    selector==='[data-rf-action="save"],[data-rf-action="export"]'?[save,exportButton]:
    selector.startsWith('[data-rf-action="save"]')?[save,exportButton,prepare,solve]:[]};
  Object.assign(ui,{available:true,resultId:'dc',design:design(),geometry:geometry(),executionReadiness:{ready:true},updateStatus:RFPanel.prototype.updateStatus});
  ui.geometry.summary.outer_diameter_m=.005;ui.geometry.conductors=[{},{},{},{}];
  const savedDesign=design();savedDesign.coil.kind='litz';savedDesign.label='保存Litz';
  const savedGeometry=geometry();savedGeometry.summary.outer_diameter_m=.0085;savedGeometry.conductors=[{}];
  const snapshot={identifier:'saved-litz',design:savedDesign,geometry:savedGeometry};
  const draftKey=rfDesignKey(ui.design);await ui.showComputedResult(snapshot);
  const summary=nodes.get('[data-rf-summary]').innerHTML;
  assert.match(summary,/3D表示中・計算済み：リッツ線/);assert.match(summary,/8\.5 mm/);assert.match(summary,/導体 <b>1<\/b>/);
  assert.doesNotMatch(summary,/<b>5 mm|導体 <b>4<\/b>/);
  assert.match(nodes.get('[data-rf-editor-context]').textContent,/編集用条件：PCB/);
  assert.match(nodes.get('[data-rf-editor-context]').textContent,/保存ボタンの対象もこの編集用条件/);
  assert.match(nodes.get('[data-rf-status]').textContent,/編集中の条件へ戻る/);
  assert.equal(nodes.get('[data-rf-action="edit-layout"]').textContent,'編集中の条件へ戻る');
  assert.equal(solve.disabled,true);assert.equal(prepare.disabled,true);assert.equal(save.disabled,false);assert.equal(exportButton.disabled,false);
  assert.equal(nodes.get('[data-rf-action="toggle-handles"]').disabled,true);
  await ui.solveDevice();await ui.prepareJob();assert.equal(requests.length,0);
  assert.equal(rfDesignKey(ui.design),draftKey);assert.equal(previews.at(-1).geometry,savedGeometry);
  ui.click({target:{closest:selector=>selector==='[data-rf-action]'?{dataset:{rfAction:'edit-layout'}}:null}});
  assert.equal(ui.fieldSnapshot,null);assert.equal(previews.at(-1).geometry,ui.geometry);
  assert.match(nodes.get('[data-rf-summary]').innerHTML,/編集中の配置：PCB/);
  assert.match(nodes.get('[data-rf-summary]').innerHTML,/<b>5 mm/);
  assert.equal(solve.disabled,false);assert.equal(prepare.disabled,false);assert.equal(rfDesignKey(ui.design),draftKey);ui.dispose();
});

test('saving preserves the displayed snapshot while draft edits return to the editing view',async()=>{
  const savedDesign=design();savedDesign.coil.kind='litz';const snapshot={geometry:geometry(),design:savedDesign};
  const requests=[],ui=panel({api:async(path,body)=>{requests.push([path,body]);return{design:body.design,geometry:geometry(),design_id:'draft-saved'};}});
  Object.assign(ui,{available:true,resultId:'dc',design:design(),geometry:geometry(),fieldSnapshot:snapshot});
  await ui.save();assert.equal(requests[0][1].design.coil.kind,'pcb');assert.equal(ui.fieldSnapshot,snapshot);
  ui.input({target:{dataset:{rf:'coil.turns'},type:'number',value:'4',checkValidity:()=>true}});
  assert.equal(ui.fieldSnapshot,null);assert.equal(ui.design.coil.turns,4);assert.equal(snapshot.design.coil.turns,3);ui.dispose();
});

test('catalog and storage edits clear the computed view, and regenerated editors refresh launch guards',()=>{
  for(const target of [{dataset:{rfChoice:'litz',rfParameter:'1'},checked:false},{dataset:{rfVectorField:'B'},checked:true}]){
    const ui=panel();Object.assign(ui,{design:design(),fieldSnapshot:{design:design()},geometry:geometry()});
    ui.design.storage={save_vector_fields:[]};ui.input({target});assert.equal(ui.fieldSnapshot,null);ui.dispose();
  }
  const ui=panel();let updates=0;ui.updateStatus=()=>updates++;RFPanel.prototype.renderEditor.call(ui);assert.equal(updates,1);
});
