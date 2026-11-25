import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {localToWorld, gridPoint, sitePoint, buildArrayOverlay, bodySiteMap,
  visibleIntersection, createClickGesture} from '../web/scene_selection.js';

const recipe = () => ({id:'array', grid:{columns:2,rows:3,pitch_x_mm:7.6,pitch_z_mm:7.6,
  rotation_deg:0,shear_deg:13,origin_x_mm:8.3,origin_z_mm:4.55}, sites:[]});
const close = (actual,expected) => actual.forEach((value,i)=>assert.ok(Math.abs(value-expected[i])<1e-11,`${actual} differs from ${expected}`));

test('right XZ lattice matches backend shear, rotation, anchor and independent pitches', () => {
  const r=recipe();
  close(gridPoint(r,1,2),[8.3+7.6+15.2*Math.tan(13*Math.PI/180),0,19.75]);
  r.grid={...r.grid,pitch_x_mm:6,pitch_z_mm:4,rotation_deg:90,shear_deg:45,origin_x_mm:20,origin_z_mm:10};
  close(gridPoint(r,2,3),[8,0,34]);
  close(localToWorld(r,12,12),[8,0,34]);
  close(sitePoint(r,{position_mode:'local',x_mm:12,z_mm:12}),[8,0,34]);
  close(sitePoint(r,{position_mode:'world',x_mm:12,z_mm:12}),[12,0,12]);
});

test('grid overlay selects empty cells and retained disabled sites without duplicate markers', () => {
  const r=recipe();r.sites=[
    {id:'active',position_mode:'grid',i:0,j:0,enabled:true},
    {id:'disabled',position_mode:'grid',i:1,j:1,enabled:false},
    {id:'outside',position_mode:'grid',i:4,j:2,enabled:false},
    {id:'world',position_mode:'world',x_mm:33,z_mm:11,enabled:true},
    {id:'local',position_mode:'local',x_mm:2,z_mm:4,enabled:false},
  ];
  const before=JSON.stringify(r),data=buildArrayOverlay(r);
  assert.equal(data.segments.length,7); // 3 horizontal + 4 vertical centre-to-centre segments.
  assert.equal(data.markers.length,7); // 4 empty grid cells + 3 disabled sites.
  assert.deepEqual(data.markers.filter(m=>m.siteId).map(m=>m.siteId),['disabled','outside','local']);
  assert.deepEqual(data.markers.filter(m=>!m.siteId).map(m=>[m.i,m.j]),[[1,0],[0,1],[0,2],[1,2]]);
  assert.deepEqual(data.points.get('world'),[33,0,11]);
  close(data.points.get('outside'),gridPoint(r,4,2));
  assert.equal(JSON.stringify(r),before);
  assert.deepEqual(buildArrayOverlay(null).markers,[]);
});

test('site selection covers both mirrors and every depth segment, including original imported IDs', () => {
  const r=recipe();r.sites=[{id:'site:one'},{id:'two'}];r.body_bindings={
    'site:one:L:0':'old_left_front','site:one:R:0':'old_right_front',
    'site:one:L:1':'old_left_back','site:one:R:1':'old_right_back',
    'deleted:L:0':'outer','two:R:0':'missing_body',
  };
  const project={bodies:['old_left_front','old_right_front','old_left_back','old_right_back','outer'].map(id=>({id}))};
  project.bodies.push({id:'generated',array_recipe_id:'array',array_site_id:'two'});
  project.bodies.push({id:'foreign',array_recipe_id:'foreign',array_site_id:'two'});
  const mapping=bodySiteMap(project,r);
  assert.equal(mapping.size,5);
  for(const id of ['old_left_front','old_right_front','old_left_back','old_right_back'])assert.equal(mapping.get(id),'site:one');
  assert.equal(mapping.get('generated'),'two');assert.equal(mapping.has('outer'),false);
  assert.equal(mapping.has('foreign'),false);
});

test('ray selection skips clipped front surface and chooses actual retained surface', () => {
  const object={isMesh:true,visible:true,userData:{bodyId:'magnet'},material:{visible:true}};
  const plane=new THREE.Plane(new THREE.Vector3(0,-1,0),0);
  const cut={object,point:new THREE.Vector3(2,3,4),distance:2};
  const kept={object,point:new THREE.Vector3(2,-3,4),distance:8};
  assert.equal(visibleIntersection([cut,kept],{clipEnabled:true,clipPlane:plane}),kept);
  assert.equal(visibleIntersection([cut,kept],{clipEnabled:false,clipPlane:plane}),cut);
  assert.equal(visibleIntersection([cut],{clipEnabled:true,clipPlane:plane}),null);
});

test('real Three ray intersections select the retained back face after the front half is clipped', () => {
  const geometry=new THREE.BoxGeometry(2,2,2),material=new THREE.MeshBasicMaterial({side:THREE.DoubleSide});
  const mesh=new THREE.Mesh(geometry,material);mesh.userData.bodyId='box';mesh.updateMatrixWorld(true);
  const ray=new THREE.Raycaster(new THREE.Vector3(.2,10,.3),new THREE.Vector3(0,-1,0));
  const hits=ray.intersectObject(mesh),plane=new THREE.Plane(new THREE.Vector3(0,-1,0),0);
  assert.equal(visibleIntersection(hits).point.y,1);
  assert.equal(visibleIntersection(hits,{clipEnabled:true,clipPlane:plane}).point.y,-1);
  geometry.dispose();material.dispose();
});

test('ray selection ignores hidden ancestors, hidden body IDs, material visibility and guides', () => {
  const hit=options=>({object:{isMesh:true,visible:true,userData:{bodyId:'magnet'},material:{visible:true},...options}});
  const hiddenParent=hit({parent:{visible:false}}), hiddenMesh=hit({visible:false});
  const guide=hit({isMesh:false}), hiddenMaterial=hit({material:{visible:false}});
  const accepted=hit({userData:{markerItems:[{i:0,j:1}]}});
  assert.equal(visibleIntersection([hiddenParent,hiddenMesh,guide,hiddenMaterial,accepted]),accepted);
  assert.equal(visibleIntersection([hit({})],{hidden:new Set(['magnet'])}),null);
  accepted.object.parent={visible:false};assert.equal(visibleIntersection([accepted]),null);
});

const event=(extra={})=>({pointerId:1,button:0,isPrimary:true,clientX:10,clientY:10,...extra});
test('only a stationary primary left click selects; right click, pan, pinch and cancelled gestures do not', () => {
  const g=createClickGesture();g.down(event());assert.equal(g.up(event({clientX:12})),true);
  g.down(event({button:2}));assert.equal(g.up(event({button:2})),false);
  g.down(event({shiftKey:true}));assert.equal(g.up(event()),false);
  g.down(event());g.move(event({clientX:40}));g.move(event());assert.equal(g.up(event()),false);
  g.down(event());g.down(event({pointerId:2,isPrimary:false}));assert.equal(g.up(event()),false);
  g.down(event());assert.equal(g.up(event({pointerId:2})),false);
  g.down(event());g.cancel();assert.equal(g.up(event()),false);
});
