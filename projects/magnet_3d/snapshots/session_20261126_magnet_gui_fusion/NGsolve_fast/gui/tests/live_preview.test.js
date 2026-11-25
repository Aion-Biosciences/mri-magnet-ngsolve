import test from 'node:test';
import assert from 'node:assert/strict';
import {LivePreview} from '../web/live_preview.js';
import {ArrayEditor} from '../web/array_editor.js';
import {RecipeDraft} from '../web/array_state.js';

const tick = () => new Promise(resolve => setTimeout(resolve, 8));
test('live geometry coalesces edits and drops stale responses while keeping requests serial', async () => {
  const requests = [], output = [];
  const live = new LivePreview({delay:1, request:payload => new Promise(resolve => requests.push({payload,resolve})), result:value => output.push(value), error:assert.fail});
  live.schedule('a', () => 'a'); live.schedule('b', () => 'b');
  await tick();
  assert.deepEqual(requests.map(r => r.payload), ['b']);
  live.schedule('c', () => 'c'); await tick();
  assert.equal(requests.length, 1);
  requests[0].resolve({applicable:false,geometry_only:true,shape:'b'}); await tick();
  assert.deepEqual(output, []);
  assert.deepEqual(requests.map(r => r.payload), ['b','c']);
  requests[1].resolve({applicable:false,geometry_only:true,shape:'c'}); await tick();
  assert.equal(output[0].shape, 'c');
  live.cancel();
});
test('discard or CAD candidate cancels an in-flight visual response and stale errors', async () => {
  for (const fails of [false,true]) {
    let complete, output = 0;
    const live = new LivePreview({delay:1,request:() => new Promise((resolve,reject) => {complete = fails ? reject : resolve;}),result:() => output++,error:() => output++});
    live.schedule('old',() => ({})); await tick(); live.cancel();
    complete(fails ? Error('old') : {geometry_only:true}); await tick();
    assert.equal(output, 0);
  }
});
test('selecting a visual site is read-only; dedicated type copies retain per-depth variants', () => {
  let selection;
  const editor = new ArrayEditor({addEventListener(){},scrollTop:0},{onStatus(){},onSelection:id => {selection=id;},onCandidate(){}});
  editor.render = () => {};
  const recipe = {grid:{},clearance:{minimum_mm:.5},types:[{id:'a',name:'active',Br_T:1.2},{id:'z',name:'zero',Br_T:0}],depth_profiles:[{id:'d',count:3,mode:'length',segment_length_mm:5,extra_gap_mm:1}],angle_groups:[],sites:[{id:'s',name:'S',enabled:true,type_id:'a',type_id_by_depth_group:['z','a'],depth_id:'d',angle_group_ids:[]},{id:'other',name:'Other',enabled:true,type_id:'a',depth_id:'d',angle_group_ids:[]}]};
  editor.session = new RecipeDraft({bodies:[]}, recipe);
  const before = editor.session.token;
  assert.equal(editor.focusSite('s'), true);
  assert.equal(selection,'s'); assert.equal(editor.session.token,before);
  editor.action('local-type','s',{});
  const changed=editor.session.recipe;
  assert.equal(changed.sites[1].type_id,'a');
  assert.notEqual(changed.sites[0].type_id,'a');
  assert.equal(changed.types.find(t=>t.id===changed.sites[0].type_id_by_depth_group[0]).Br_T,0);
  editor.action('local-depth','s',{});
  assert.equal(changed.sites[1].depth_id,'d');
  assert.notEqual(changed.sites[0].depth_id,'d');
  assert.deepEqual(editor.session.base,{bodies:[]});
});

test('an incomplete field remains repairable after selecting a site from 3D', () => {
  const editor = new ArrayEditor({addEventListener(){},scrollTop:0},{error:assert.fail});
  editor.render = () => {};
  editor.session = {recipe:{sites:[{id:'s'}]}};
  editor.invalidInputs.set('grid::pitch_x_mm','');
  assert.equal(editor.focusSite('s'),true);
  editor.onClick({target:{closest:() => ({dataset:{section:'grid'}})}});
  assert.equal(editor.section,'grid');
  assert.equal(editor.invalidInputs.get('grid::pitch_x_mm'),'');
});
