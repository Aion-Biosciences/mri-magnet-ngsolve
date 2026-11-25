import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {poleDirection, installPoleColors, setPoleColors} from '../web/pole_material.js';
import {MagnetScene} from '../web/scene.js';

test('pole direction follows the actual Br vector, including mirrors and magnetization-only rotation', () => {
  assert.deepEqual(poleDirection([0,0,1.2]),[0,0,1]);
  assert.deepEqual(poleDirection([0,0,-1.2]),[0,0,-1]);
  assert.deepEqual(poleDirection([3,0,4]),[.6,0,.8]);
  assert.deepEqual(poleDirection([3,0,-4]),[.6,0,-.8]);
  assert.deepEqual(poleDirection([0,2,0]),[0,1,0]);
  assert.equal(poleDirection([0,0,0]),null);
  assert.equal(poleDirection([NaN,0,1]),null);
});

test('pole display toggles uniforms without changing Br or sharing directions across magnets', () => {
  const br=[3,0,4],a=new THREE.MeshStandardMaterial({color:0x64b9b7,metalness:.16,roughness:.55}),b=a.clone();
  const color=a.color.getHex();
  installPoleColors(a,br); installPoleColors(b,[3,0,-4]);
  setPoleColors(a,true);
  assert.equal(a.userData.poles.uniforms.poleEnabled.value,true);
  assert.equal(b.userData.poles.uniforms.poleEnabled.value,false);
  assert.deepEqual(a.userData.poles.uniforms.poleDirection.value.toArray(),[.6,0,.8]);
  assert.deepEqual(b.userData.poles.uniforms.poleDirection.value.toArray(),[.6,0,-.8]);
  setPoleColors(a,false);
  assert.equal(a.metalness,.16); assert.equal(a.roughness,.55); assert.equal(a.color.getHex(),color);
  assert.deepEqual(br,[3,0,4]);
  const zero=new THREE.MeshStandardMaterial(); installPoleColors(zero,[0,0,0],true);
  assert.equal(zero.userData.poles,undefined);
});

test('selection preserves polar surface colors and still highlights edges, with normal appearance restored on toggle', () => {
  const material=new THREE.MeshStandardMaterial(); installPoleColors(material,[1,0,0],true);
  const group=new THREE.Group(),mesh=new THREE.Mesh(new THREE.BoxGeometry(),material);
  const edges=new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry),new THREE.LineBasicMaterial());
  edges.userData.baseColor=0x233e43; group.add(mesh,edges);
  const scene=Object.create(MagnetScene.prototype);
  Object.assign(scene,{settings:{poles:true},groups:new Map([['m',group]]),selected:'m',selectedSite:'s',selectedBodyIds:new Set(),bodyToSite:new Map([['m','s']]),problemIds:new Set()});
  scene.updateHighlights();
  assert.equal(material.emissive.getHex(),0);
  assert.equal(edges.material.color.getHex(),0xffdf94);
  scene.settings.poles=false; scene.updateHighlights();
  assert.equal(material.emissive.getHex(),0xffb648);
  scene.selected=null; scene.settings.poles=true;
  scene.setBodySelection(['m']);
  assert.equal(material.emissive.getHex(),0);
  assert.equal(edges.material.color.getHex(),0x9fe9ff);
  scene.setSiteSelection(null);
  assert.equal(edges.material.color.getHex(),0x233e43);
});
