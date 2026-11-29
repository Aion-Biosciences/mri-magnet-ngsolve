import test from 'node:test';
import assert from 'node:assert/strict';
import {NMRPanel,nmrSettingsKey,nmrMetricsMarkup,nmrConvergenceMarkup,nmrModelNotesMarkup} from '../web/nmr_panel.js';
import {sceneDisplay,savedFieldLayoutAvailable} from '../web/scene_result.js';
import * as THREE from 'three';
import {MagnetScene} from '../web/scene.js';

const settings=()=>({coil:{center_xy_mm:[0,0],inner_diameter_mm:15,turns:3,wire_diameter_mm:.5,wire_gap_mm:.5,clearance_mm:1,lift_mm:0,inductance_uH:null},half_bandwidth_hz:10000,receive_bandwidth_hz:20000,temperature_K:298.15,coil_temperature_K:298.15,nf_db:1,q_values:[10,15,20],accuracy:'standard'});
const coil=()=>({center_mm:[0,0,26.25],radii_mm:[7.75,8.75,9.75],wire_diameter_mm:.5,plane_z_mm:26.25,outer_diameter_mm:20});
const evaluation=()=>({settings:settings(),center_B_T:[.05,0,0],center_frequency_hz:2128874,excitation:{volume_mm3:10,roi_volume_mm3:20,percent:50},q_results:[{q:10,resistance_ohm:1,signal_rms_V:2e-9,noise_rms_V:1e-9,snr:2}],evaluation_id:'nmr-a'});
const element=()=>({innerHTML:'',addEventListener(){},querySelector(){return null;},querySelectorAll(){return [];}});
const defer=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {resolve,reject,promise};};
const panel=hooks=>new NMRPanel(element(),element(),hooks);

test('metrics distinguish ROI percentage, volume, center frequency and RMS signal/noise',()=>{
  const html=nmrMetricsMarkup(evaluation());
  assert.match(html,/50 <small>%/);assert.match(html,/10 <small>\/ 20 mm³/);assert.match(html,/2\.128874 MHz/);assert.match(html,/信号 RMS/);assert.match(html,/雑音 RMS/);assert.match(html,/概算 SNR/);
  const report=evaluation();report.q_results[0].q='<img>';assert.doesNotMatch(nmrMetricsMarkup(report),/<img>/);
});

test('RF inspection uses exact saved field geometry, including one-shot result, never magnetic drafts',()=>{
  const original={bodies:[{id:'saved'}],source:{run_id:'single'}},results={status:{fem:'converged',optimization:'not_run'},source:{run_id:'single'}};
  const draft={bodies:[{id:'draft'}]}, state={rfMode:true,results,original,project:{bodies:[]},draft:{project:draft}};
  assert.equal(savedFieldLayoutAvailable(results,original),true);
  assert.equal(sceneDisplay(state).project,original);assert.equal(sceneDisplay(state).readOnly,true);assert.equal(sceneDisplay(state).available,false);
  assert.equal(sceneDisplay({...state,rfMode:false}).project,draft);
  assert.equal(sceneDisplay({...state,original:{...original,source:{run_id:'other'}}}).rf,false);
  assert.equal(sceneDisplay({...state,results:{...results,status:{fem:'failed'}}}).rf,false);
});

test('result loads and old preview responses cannot overwrite the newly selected result',async()=>{
  const first=defer(),second=defer(),preview=defer();let calls=0;
  const ui=panel({api:async path=>path.includes('preview')?preview.promise:++calls===1?first.promise:second.promise});
  const a=ui.setResult('a',{}),b=ui.setResult('b',{});
  second.resolve({available:true,settings:settings(),coil:coil()});await b;
  first.resolve({available:true,settings:{...settings(),nf_db:9},coil:{wrong:true}});await a;
  assert.equal(ui.settings.nf_db,1);assert.equal(ui.resultId,'b');
  const p=ui.preview();ui.generation++;ui.coil={new:true};preview.resolve({coil:{old:true}});await p;
  assert.deepEqual(ui.coil,{new:true});ui.dispose();
});

test('changed settings mark prior numbers stale and export sends exact saved evaluation identity',async()=>{
  const requests=[];const exports=[];
  const ui=panel({api:async(path,body)=>{requests.push([path,body]);if(path.endsWith('evaluate'))return{settings:settings(),coil:coil(),evaluation:evaluation(),saved_evaluation:{id:'nmr-a'}};if(path.endsWith('export'))return{filename:'result.magnetresult',download_url:'/download'};return{available:true,settings:settings(),coil:coil()};},onExport:data=>exports.push(data)});
  await ui.setResult('saved',{});await ui.evaluate();assert.equal(ui.current(),true);
  ui.settings.nf_db=2;ui.renderResult();assert.equal(ui.current(),false);assert.match(ui.container.innerHTML,/変更前の保存評価/);
  await ui.export();assert.equal(requests.length,2);
  ui.settings.nf_db=1;await ui.export();assert.equal(requests[2][1].evaluation_id,'nmr-a');assert.equal(requests[2][1].result_id,'saved');assert.equal(exports.length,1);ui.dispose();
});

test('failed previews hide coil and surface validation errors; evaluation has no invented numerical progress',async()=>{
  const visible=[];const ui=panel({api:async path=>{if(path.includes('preview'))throw Error('磁石との間隙が不足');return{available:true,settings:settings(),coil:coil()};},onPreview:value=>visible.push(value)});
  await ui.setResult('saved',{});await ui.preview();assert.equal(ui.coil,null);assert.equal(visible.at(-1),null);assert.match(ui.container.innerHTML,/間隙が不足/);
  ui.evaluating=true;ui.render();assert.match(ui.container.innerHTML,/評価中/);assert.doesNotMatch(ui.container.innerHTML,/progressbar/);ui.dispose();
});

test('settings comparisons are stable across object key order and preserve coil dimensions',()=>{
  const s=settings();assert.equal(nmrSettingsKey(s),nmrSettingsKey(Object.fromEntries(Object.entries(s).reverse())));
  const t=structuredClone(s);t.coil.inner_diameter_mm+=1;assert.notEqual(nmrSettingsKey(s),nmrSettingsKey(t));
});

test('coil geometry puts wire center above the supporting plane and clearing restores magnetic bounds',()=>{
  const scene={rfOverlay:new THREE.Group(),modelBox:new THREE.Box3(new THREE.Vector3(-2,-2,-2),new THREE.Vector3(2,2,2))};
  const geometry={...coil(),plane_z_mm:26};
  MagnetScene.prototype.setRFCoil.call(scene,geometry,[[0,0,20]]);
  const rings=scene.rfOverlay.children.filter(child=>child.geometry.type==='TorusGeometry');
  assert.equal(rings.length,3);assert.equal(rings[0].position.z,26.25);assert.equal(rings[0].geometry.parameters.tube,.25);
  const plane=scene.rfOverlay.children.find(child=>child.geometry.type==='PlaneGeometry');assert.equal(plane.position.z,26);
  assert.ok(scene.box.max.z>26);assert.equal(scene.modelBox.max.z,2);
  MagnetScene.prototype.setRFCoil.call(scene,null);
  assert.equal(scene.rfOverlay.children.length,0);assert.equal(scene.box.max.z,2);
});

test('unmet integration targets have an explicit provisional-number warning',()=>{
  assert.match(nmrConvergenceMarkup({sampling_points:32768,excitation:{convergence:{converged:false,volume_change_percentage_points:.2,signal_relative_change:.02}}}),/暫定推定/);
  assert.match(nmrConvergenceMarkup({sampling_points:32768,excitation:{convergence:{converged:true}}}),/目標内/);
});

test('model warnings and actual definitions include phase, noise reference and sampled proximity safely',()=>{
  const html=nmrModelNotesMarkup({warnings:['帯域の仮定を確認','<img src=x onerror=bad>'],definitions:{phase:'複素電圧を積分後に絶対値化',signal:'開放端RMS',noise:'Tcoil + 290*(F-1)',sample_clearance:'標本点の確認であり、連続な干渉判定ではありません。',sample:'<script>bad</script>'}});
  assert.match(html,/<li>帯域の仮定を確認<\/li>/);assert.match(html,/&lt;img/);assert.doesNotMatch(html,/<img|<script/);
  assert.match(html,/<details/);assert.match(html,/励起位相と相反積分/);assert.match(html,/複素電圧を積分後に絶対値化/);assert.match(html,/開放端RMS/);
  assert.match(html,/標準雑音温度290 K/);assert.match(html,/試料と導体の近接確認/);assert.match(html,/連続な干渉判定ではありません/);
});
