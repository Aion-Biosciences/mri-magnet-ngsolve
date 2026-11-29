import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {rfFieldValues,rfFieldColor} from '../web/rf_field.js';
import {RFScene} from '../web/rf_scene.js';
const sample=()=>({axis_shape:[2,2],points_m:[[0,0,0],[1,0,0],[0,1,0],[1,1,0]],B_T_real:Array.from({length:4},()=>[3,0,0]),B_T_imag:Array.from({length:4},()=>[0,0,4])});
test('RF magnitude preserves complex vector energy',()=>assert.equal(rfFieldValues(sample()).values[0],5));
test('RF component phase and time real-part sign',()=>{assert.equal(rfFieldValues(sample(),{component:'phase'}).values[0],90);assert.equal(rfFieldValues(sample(),{component:'real',phase_deg:90}).values[0],-4);});
test('reject malformed or nonfinite fields',()=>{const p=sample();p.B_T_real[0][0]=NaN;assert.throws(()=>rfFieldValues(p));assert.throws(()=>rfFieldValues(sample(),{component:'unknown'}));});
test('color values are bounded and distinct',()=>{assert.deepEqual(rfFieldColor(-2,[0,1]),rfFieldColor(0,[0,1]));assert.notDeepEqual(rfFieldColor(0,[0,1]),rfFieldColor(1,[0,1]));});
test('conductor current and loss use their own saved physical units',()=>{const p=sample();p.conductor_samples={points_m:[[0,0,0]],J_A_m2_real:[[3,0,0]],J_A_m2_imag:[[0,4,0]],loss_W_m3_per_A2:[7]};assert.equal(rfFieldValues(p,{quantity:'J'}).values[0],5);const loss=rfFieldValues(p,{quantity:'loss',component:'phase'});assert.equal(loss.values[0],7);assert.equal(loss.unit,'W/m³/A²');assert.equal(loss.vectors,null);});

test('old RF previews default to all-valid and excluded points are unavailable, not physical zeros',()=>{
  assert.deepEqual(rfFieldValues(sample()).validMask,[true,true,true,true]);
  const p=sample();p.valid_mask=[false,true,true,true];p.B_T_real[0]=[1e9,0,0];
  const data=rfFieldValues(p);assert.deepEqual(data.validMask,p.valid_mask);assert.equal(data.excludedPoints,1);
  assert.equal(data.values[0],null);assert.equal(data.vectors[0],null);assert.deepEqual(data.bounds,[0,5]);
  for(const bad of [null,[],[true,true,true],[0,true,true,true]]){
    p.valid_mask=bad;assert.throws(()=>rfFieldValues(p),/有効点マスク/);
  }
});

test('masked grid triangles and sampled arrows are omitted and the exclusion is labelled',()=>{
  const p=sample();p.valid_mask=[false,true,true,true];p.frequency_hz=1e6;
  const view={rfFieldOverlay:new THREE.Group(),rfFieldLegend:{classList:{add(){},remove(){}},textContent:''}};
  RFScene.prototype.setRFField.call(view,p);
  const mesh=view.rfFieldOverlay.children.find(x=>x.isMesh);
  assert.equal(mesh.geometry.getIndex().count,0);
  assert.equal(view.rfFieldOverlay.children.filter(x=>x instanceof THREE.ArrowHelper).length,0);
  assert.match(view.rfFieldLegend.textContent,/1 点を非表示/);assert.match(view.rfFieldLegend.textContent,/磁場ゼロではありません/);
  p.valid_mask=[true,false,true,true];RFScene.prototype.setRFField.call(view,p);
  assert.deepEqual([...view.rfFieldOverlay.children.find(x=>x.isMesh).geometry.getIndex().array],[0,3,2]);
  assert.equal(view.rfFieldOverlay.children.filter(x=>x instanceof THREE.ArrowHelper).length,1);
  p.valid_mask=[false,false,false,false];RFScene.prototype.setRFField.call(view,p);
  assert.equal(view.rfFieldOverlay.children.find(x=>x.isMesh).geometry.getIndex().count,0);
  assert.ok(rfFieldValues(p).bounds.every(Number.isFinite));
});

test('a nonfinite valid magnetic point still rejects the preview',()=>{
  const p=sample();p.valid_mask=[false,true,true,true];p.B_T_real[1][0]=NaN;
  assert.throws(()=>rfFieldValues(p),/有限な複素ベクトル/);
});
