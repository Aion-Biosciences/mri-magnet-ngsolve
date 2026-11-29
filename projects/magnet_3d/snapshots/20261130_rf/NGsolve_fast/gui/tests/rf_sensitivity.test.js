import test from 'node:test';
import assert from 'node:assert/strict';
import {rfMaterialFingerprint,rfMaterialComparisonKey,rfMaterialSensitivity,rfMaterialSensitivityMarkup,rfEffectivePostprocessing} from '../web/rf_sensitivity.js';
import {rfDeviceResultsMarkup} from '../web/rf_device_panel.js';
const verifiedQuadrature=()=>({policy:'nested_sobol_min16384_two_consecutive/1.0',converged:true,
  minimum_points:16384,required_consecutive_passes:2,consecutive_passing_refinements:2,
  levels:[{points:16384,consecutive_passing_refinements:2}]});

const fixture=(id='a',conductivity=6e6)=>({id,identifier:id,created_at:'2026-11-29T12:00:00+00:00',
  design:{label:'example',source_dc:Object.fromEntries(['project_sha256','field_manifest_sha256','field_signature','geometry_sha256','material_sha256','roi_sha256'].map(k=>[k,'a'.repeat(64)])),
    coil:{kind:'pcb',inner_diameter_m:.01,turns:3},pcb:{layers:1,copper_thickness_m:35e-6},litz:{strands:60},
    coatings:{contact:'conductive',additional_cu:{target:'none',thickness_m:0}},circuit:{capacitor_esr_ohm:.01},
    receiver:{temperature_K:298.15,receive_bandwidth_hz:20000,nf_db:1},
    numerics:{backend:'cpu',order:1,relative_tolerance:1e-8,formulation:'A-v',frequencies_hz:[],maxh_m:null,max_wall_seconds:1800},
    materials:{SS400:{conductivity_S_m:conductivity,mu_r_real:20,mu_r_loss:3,magnetic_loss_model:'intrinsic',status:'assumed',source:'hypothesis',uncertainty:{mu_r_real:null},samples:[]}},
    storage:{save_vector_fields:['B1']},optimization:{max_evaluations:30}},
  runtime_manifest:{'gui/magnet_gui/rf_device_solver.py':'c'.repeat(64)},
  em:{model_version:'rf-device/1.0',accepted:true,order:1,true_relative_residual:1e-12,power_balance_relative:1e-9,
    mesh_controls:{maxh_m:.001,conductor_maxh_m:.0001,body_maxh_m:.001,observation_maxh_m:.0002,domain_padding_m:.01},
    dielectric:{accepted:true,relative_residual:1e-12,power_balance_relative:1e-12,floating_charge_balance_relative:1e-12,quadrature_refinement_relative:1e-7}},
  circuit:{target_frequency_hz:2e6,Qinternal:10,target:{winding_resistance_ohm:.2},interpolation:{verified:true}},
  nmr:{snr_terminal_ideal_t0:5,excitation:{quadrature_convergence:verifiedQuadrature()}},verification:{measurement:'not_verified'}});

test('two material hypotheses show observed ranges and clear scope in results panel',()=>{
  const a=fixture(),b=fixture('b',3e6);b.circuit.Qinternal=8;b.nmr.snr_terminal_ideal_t0=4;b.circuit.target.winding_resistance_ohm=.3;
  const summary=rfMaterialSensitivity([a,b],a);
  assert.equal(summary.caseCount,2);assert.equal(summary.available,true);
  assert.deepEqual(summary.ranges.Qinternal,{count:2,min:8,max:10});
  assert.deepEqual(summary.ranges.SNR,{count:2,min:4,max:5});
  assert.deepEqual(summary.ranges.R,{count:2,min:.2,max:.3});
  const html=rfDeviceResultsMarkup({results:[a,b]},{selectedId:'a'});
  assert.match(html,/材料仮定による計算値の範囲/);assert.match(html,/2 ケース/);
  assert.match(html,/信頼区間・実材料の上下限ではない/);assert.match(html,/各設計のメッシュ収束は別/);
  assert.match(html,/同調前コイル端子 R（周囲損失込み）/);assert.doesNotMatch(html,/巻線 Rac/);
});

test('one actual material hypothesis cannot fabricate a range from labels or uncertainty metadata',()=>{
  const a=fixture(),b=fixture('b');b.design.label='<img src=x onerror=bad>';
  b.design.materials.SS400.source='Different source';b.design.materials.SS400.status='documented';
  b.design.materials.SS400.uncertainty.mu_r_real=[10,50];b.circuit.Qinternal=12;
  assert.equal(rfMaterialFingerprint(a),rfMaterialFingerprint(b));
  const summary=rfMaterialSensitivity([a,b],a);
  assert.equal(summary.caseCount,1);assert.equal(summary.available,false);
  assert.equal(summary.ranges.Qinternal.min,null);
  const html=rfMaterialSensitivityMarkup([a,b],a);
  assert.doesNotMatch(html,/観測した最小値|<img/);assert.match(html,/2件以上必要/);
});

test('different source, receiver, geometry, coatings, circuit or actual numerical precision never mix',()=>{
  const a=fixture();
  const changes=[
    b=>b.design.source_dc.roi_sha256='b'.repeat(64),
    b=>b.design.receiver.nf_db=2,b=>b.design.receiver.receive_bandwidth_hz=10000,
    b=>b.design.coil.turns=4,b=>b.design.pcb.layers=2,b=>b.design.litz.strands=100,
    b=>b.design.coatings.additional_cu.thickness_m=20e-6,
    b=>b.design.circuit.capacitor_esr_ohm=.02,
    b=>b.em.mesh_controls.observation_maxh_m=.0003,
    b=>b.em.order=2,b=>b.design.numerics.relative_tolerance=1e-7,
    b=>b.design.numerics.frequencies_hz=[1e6,2e6,3e6],
    b=>b.circuit.target_frequency_hz=3e6,
    b=>b.em.model_version='rf-device/2.0',
    b=>b.runtime_manifest['gui/magnet_gui/rf_device_solver.py']='d'.repeat(64),
  ];
  for(const mutate of changes){const b=fixture('b',3e6);mutate(b);assert.equal(rfMaterialSensitivity([a,b],a).caseCount,1);}
});

test('effective mesh controls supersede defaults, while labels, storage, optimization and budgets do not partition',()=>{
  const a=fixture(),b=fixture('b',3e6);
  b.design.numerics.maxh_m=.001;b.design.numerics.max_wall_seconds=9000;b.design.numerics.max_memory_gib=99;
  b.design.numerics.max_complex_dofs=999999;b.design.numerics.allow_assumed_materials=true;
  b.design.label='renamed';b.design.storage={save_vector_fields:['B1','J']};b.design.optimization={max_evaluations:999};
  b.design.source_dc.result_id='portable_alias';
  assert.equal(rfMaterialComparisonKey(a),rfMaterialComparisonKey(b));
  assert.equal(rfMaterialSensitivity([a,b],a).caseCount,2);
});

test('canonical material values include numeric laws and tabulated samples, independent of key order',()=>{
  const a=fixture(),b=fixture('b');
  b.design.materials={SS400:Object.fromEntries(Object.entries(b.design.materials.SS400).reverse())};
  assert.equal(rfMaterialFingerprint(a),rfMaterialFingerprint(b));
  b.design.materials.SS400.samples=[{frequency_hz:2e6,bias_A_m:0,mu_r_real:12,mu_r_loss:2}];
  assert.notEqual(rfMaterialFingerprint(a),rfMaterialFingerprint(b));
});

test('repeated hypothesis selects newest run once, and missing quantity does not become zero',()=>{
  const a=fixture(),old=fixture('old'),b=fixture('b',3e6);
  old.created_at='2026-11-28T12:00:00+00:00';old.circuit.Qinternal=999;
  b.circuit.Qinternal=null;b.nmr.snr_terminal_ideal_t0=0;
  const result=rfMaterialSensitivity([old,a,b],a);
  assert.equal(result.caseCount,2);assert.deepEqual(result.caseIds,['a','b']);
  assert.deepEqual(result.ranges.Qinternal,{count:1,min:null,max:null});
  assert.deepEqual(result.ranges.SNR,{count:2,min:0,max:5});
});

test('unaccepted fields and failed EQS quadrature are excluded, and incomplete source is not inferred',()=>{
  const a=fixture(),b=fixture('b',3e6);
  b.em.dielectric.quadrature_refinement_relative=1e-3;
  assert.equal(rfMaterialSensitivity([a,b],a).caseCount,1);
  b.em.dielectric.quadrature_refinement_relative=1e-7;b.em.accepted=false;
  assert.equal(rfMaterialSensitivity([a,b],a).caseCount,1);
  delete a.design.source_dc.roi_sha256;
  assert.equal(rfMaterialComparisonKey(a),null);
  assert.equal(rfMaterialSensitivity([a,b],a).available,false);
});

test('range keeps explicit interpolation and ROI-convergence warnings',()=>{
  const a=fixture(),b=fixture('b',3e6);b.circuit.interpolation.verified=false;
  b.nmr.excitation.quadrature_convergence.converged=false;
  const html=rfMaterialSensitivityMarkup([a,b],a);
  assert.match(html,/Qの範囲から除外/);assert.match(html,/SNRの範囲から除外/);
  const summary=rfMaterialSensitivity([a,b],a);
  assert.equal(summary.ranges.Qinternal.min,null);assert.equal(summary.ranges.SNR.min,null);
  assert.equal(summary.ranges.R.count,2);
});

test('legacy single-plateau converged flag cannot certify an SNR sensitivity range',()=>{
  const a=fixture(),b=fixture('b',3e6);
  b.nmr.excitation.quadrature_convergence={converged:true,levels:[{points:4096}]};
  const summary=rfMaterialSensitivity([a,b],a);
  assert.equal(summary.ranges.SNR.count,1);assert.equal(summary.ranges.SNR.min,null);
  assert.equal(summary.caseCount,1);  // Different policy is not a material-only case.
});

test('derived results use effective postprocessing hashes while retaining original EM provenance',()=>{
  const a=fixture(),b=fixture('b',3e6);
  for(const r of [a,b])for(const name of ['rf_circuit.py','rf_nmr.py','nmr_physics.py','rf_bias_reader.py','native_field_reader.py'])r.runtime_manifest['gui/magnet_gui/'+name]='e'.repeat(64);
  b.field_origin={field_runtime_manifest:structuredClone(a.runtime_manifest)};
  b.postprocessing_runtime_manifest={...b.runtime_manifest,'validation/reprocess_driver.py':'f'.repeat(64)};
  assert.equal(rfMaterialComparisonKey(a),rfMaterialComparisonKey(b));
  assert.equal(rfEffectivePostprocessing(b).complete,true);
  assert.equal(rfMaterialSensitivity([a,b],a).caseCount,2);
  b.postprocessing_runtime_manifest['gui/magnet_gui/rf_nmr.py']='1'.repeat(64);
  assert.equal(rfMaterialSensitivity([a,b],a).caseCount,1);
  b.postprocessing_runtime_manifest['gui/magnet_gui/rf_nmr.py']='e'.repeat(64);
  b.field_origin.field_runtime_manifest['gui/magnet_gui/rf_device_solver.py']='2'.repeat(64);
  assert.equal(rfMaterialSensitivity([a,b],a).caseCount,1);
});

test('postprocessing-only changes and changed stopping policy never merge material scenarios',()=>{
  const a=fixture(),b=fixture('b',3e6);
  a.postprocessing_runtime_manifest={'gui/magnet_gui/rf_nmr.py':'1'.repeat(64)};
  b.postprocessing_runtime_manifest={'gui/magnet_gui/rf_nmr.py':'2'.repeat(64)};
  assert.notEqual(rfMaterialComparisonKey(a),rfMaterialComparisonKey(b));
  b.postprocessing_runtime_manifest=structuredClone(a.postprocessing_runtime_manifest);
  assert.equal(rfMaterialComparisonKey(a),rfMaterialComparisonKey(b));
  b.nmr.excitation.quadrature_convergence.minimum_points=65536;
  assert.notEqual(rfMaterialComparisonKey(a),rfMaterialComparisonKey(b));
  assert.equal(rfEffectivePostprocessing(b).complete,false);
});
