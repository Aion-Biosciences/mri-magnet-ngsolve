import test from 'node:test';
import assert from 'node:assert/strict';
import {
  RecipeDraft, fingerprint, depthDimensions, recipeCounts,
  assignmentProblems, changeAngleMode, newAngle, removeSite, numericInputDisplay, numericInputValue
} from '../web/array_state.js';
import { ArrayEditor } from '../web/array_editor.js';

function fixture() {
  const groups = ['a', 'b', 'c'].map(id => newAngle(id));
  return {
    schema_version: 'inner-array/1.0',
    grid: { columns: 1, rows: 1, pitch_mode: 'manual', pitch_x_mm: 7.6, pitch_z_mm: 7.6 },
    clearance: { minimum_mm: .5, extra_xz_mm: 0, extra_center_mm: 0, check_mode: 'current' },
    types: [{ id: 'magnet', Br_T: 1.21 }, { id: 'unmagnetized', Br_T: 0 }],
    depth_profiles: [{ id: 'five', mode: 'span', span_mm: 70, count: 5, extra_gap_mm: 2 }],
    sites: [{ id: 'site', enabled: true, depth_id: 'five', type_id: 'magnet', angle_group_ids: ['a', 'b', 'c'] }],
    angle_groups: groups, managed_body_ids: ['original'], body_bindings: { 'site:R:0': 'original' }
  };
}

test('catalog preset creates an independent editable type without changing existing assignments or the base project', async () => {
  const recipe = fixture();
  const project = {revision: 1, materials: [{id: 'N40', kind: 'magnet'}]};
  const preset = {id: 'n35_square_4p4', name: 'N35・4.4 × 4.4 mm',
    type: {kind: 'rectangle', width_mm: 4.4, height_mm: 4.4, material_id: 'N35', Br_T: 1.2, mu_r: 1.05},
    material: {id: 'N35', name: 'N35', kind: 'magnet'}, note: '公称初期値'};
  const editor = new ArrayEditor({addEventListener() {}}, {
    api: async () => ({recipe, summary: {}, magnet_presets: [preset]}),
    onCandidate() {}, onStatus() {}
  });
  editor.render = () => {};
  await editor.load(project);
  editor.session.acceptPreview(editor.session.token, {applicable: true});
  editor.action('add-preset-type', preset.id);
  editor.action('add-preset-type', preset.id);
  const types = editor.session.recipe.types.slice(-2);
  assert.notEqual(types[0].id, types[1].id);
  assert.deepEqual(types[0], {...preset.type, id: types[0].id, name: preset.name});
  assert.equal(editor.canApply, false);
  assert.equal(editor.pending, true);
  assert.deepEqual(editor.session.recipe.sites, recipe.sites);
  assert.deepEqual(editor.session.recipe.depth_profiles, recipe.depth_profiles);
  assert.deepEqual(editor.session.base, project);
  assert.match(editor.typesPanel(editor.session.recipe), /細い磁石のラインナップ/);
  types[0].Br_T = 1.19;
  assert.equal(types[1].Br_T, 1.2);
  assert.equal(preset.type.Br_T, 1.2);
  editor.discard();
  assert.deepEqual(editor.session.recipe, recipe);
  assert.deepEqual(editor.session.payload().project, project);
  assert.equal(editor.pending, false);
});

test('numeric input formatting hides floating-point noise without rounding unchanged recipe values', () => {
  for (const original of [3.0000000000000013, 5.000000000000002, 1.279843943536132]) {
    const displayed = numericInputDisplay(original);
    assert.equal(numericInputValue(displayed, original), original);
    assert.equal(numericInputValue('4.25', original), 4.25);
    assert.equal(numericInputValue(displayed, original), original);
  }
  assert.equal(numericInputDisplay(3.0000000000000013), '3');
  assert.equal(numericInputDisplay(1.279843943536132), '1.27984394354');
});

test('preview never changes the accepted project or original draft payload', () => {
  const project = { revision: 1, bodies: [{ id: 'original' }] }, recipe = fixture();
  const draft = new RecipeDraft(project, recipe);
  const token = draft.token;
  const candidate = { applicable: true, project: { revision: 2, bodies: [{ id: 'new' }] }, recipe: { ...recipe, managed_body_ids: ['new'] } };
  assert.equal(draft.acceptPreview(token, candidate), true);
  assert.equal(draft.canApply, true);
  assert.equal(draft.pending, true);
  assert.deepEqual(project, { revision: 1, bodies: [{ id: 'original' }] });
  assert.deepEqual(draft.payload().recipe.managed_body_ids, ['original']);
  candidate.project.revision = 999;
  assert.equal(draft.preview.result.project.revision, 2);
});

test('input change invalidates a previously applicable preview and stale asynchronous responses', () => {
  const draft = new RecipeDraft({ revision: 1 }, fixture());
  const token = draft.token;
  draft.acceptPreview(token, { applicable: true });
  draft.change(recipe => { recipe.grid.pitch_x_mm = 9; });
  assert.equal(draft.canApply, false);
  assert.equal(draft.dirty, true);
  assert.equal(draft.acceptPreview(token, { applicable: true }), false);
  assert.equal(draft.preview, null);
  draft.acceptPreview(draft.token, { applicable: false, validation: { status: 'failed' } });
  assert.equal(draft.canApply, false);
  assert.equal(draft.pending, true);
});

test('discard restores exact original values, body bindings and zero magnetization types', () => {
  const recipe = fixture();
  recipe.sites[0].type_id_by_depth_group = ['magnet', 'unmagnetized', 'magnet'];
  const draft = new RecipeDraft({ revision: 8 }, recipe);
  draft.change(value => { value.sites[0].type_id_by_depth_group[1] = 'magnet'; value.grid.pitch_x_mm = 8; });
  draft.discard();
  assert.deepEqual(draft.recipe, recipe);
  assert.equal(draft.pending, false);
  assert.equal(fingerprint({ a: 1, b: 2 }), fingerprint({ b: 2, a: 1 }));
});

test('odd and even depth profiles preserve front/back symmetry and center-outward slots', () => {
  const five = depthDimensions({ mode: 'span', span_mm: 70, count: 5, extra_gap_mm: 2 }, .5);
  assert.equal(five.length, 12);
  assert.equal(five.gap, 2.5);
  assert.deepEqual(five.centers, [-29, -14.5, 0, 14.5, 29]);
  assert.deepEqual(five.groupDistances, [0, 14.5, 29]);
  const six = depthDimensions({ mode: 'length', segment_length_mm: 10, count: 6, extra_gap_mm: 1.5 }, .5);
  assert.equal(six.span, 70);
  assert.deepEqual(six.centers, [-30, -18, -6, 6, 18, 30]);
  assert.deepEqual(six.groupDistances, [6, 18, 30]);
});

test('authoritative depth mode changes only its derived dimension and rejects impossible or unsafe counts', () => {
  const profile = { mode: 'span', span_mm: 70, count: 5, segment_length_mm: 99, extra_gap_mm: 3 };
  const spanFixed = depthDimensions(profile, .5);
  assert.equal(spanFixed.length, 11.2);
  assert.equal(spanFixed.span, 70);
  const lengthFixed = depthDimensions({ ...profile, mode: 'length', segment_length_mm: 12 }, .5);
  assert.equal(lengthFixed.span, 74);
  assert.equal(depthDimensions({ ...profile, count: 2.7 }, .5).valid, false);
  assert.equal(depthDimensions({ ...profile, count: 1e8 }, .5).valid, false);
  assert.equal(depthDimensions({ ...profile, span_mm: 1 }, .5).valid, false);
});

test('angle mappings and type overrides must match the revised physical depth groups', () => {
  const recipe = fixture();
  assert.deepEqual(assignmentProblems(recipe), []);
  recipe.depth_profiles[0].count = 7;
  assert.equal(assignmentProblems(recipe)[0].site, 'site');
  assert.deepEqual(recipe.sites[0].angle_group_ids, ['a', 'b', 'c']);
  recipe.sites[0].angle_group_ids.push('c');
  assert.deepEqual(assignmentProblems(recipe), []);
  recipe.sites[0].type_id_by_depth_group = ['magnet', 'unmagnetized'];
  assert.equal(assignmentProblems(recipe).length, 1);
});

test('joining five or six pieces preserves total span and other sites, requiring explicit angle and material confirmation', async () => {
  for (const count of [5, 6]) {
    const recipe = fixture();
    if (count === 6) recipe.depth_profiles[0] = {id:'five',mode:'length',count:6,segment_length_mm:10,extra_gap_mm:1.5};
    recipe.sites[0].name = 'Selected';
    recipe.sites[0].type_id_by_depth_group = ['unmagnetized','magnet','magnet'];
    recipe.sites.push({...structuredClone(recipe.sites[0]),id:'neighbor'});
    const project = {revision:8,bodies:[{id:'original'}]};
    let requests = 0;
    const container = {addEventListener(){},querySelector(){return null;},querySelectorAll(selector){
      return selector === '[data-mapping]' ? [{value:'b'}] : selector === '[data-type-mapping]' ? [{value:'magnet'}] : [];
    }};
    const editor = new ArrayEditor(container,{onStatus(){},onCandidate(){},api:async()=>{requests++;return {};}});
    editor.render = () => {};
    editor.session = new RecipeDraft(project,recipe);
    const before = structuredClone(editor.session.base);
    editor.action('single-site-depth','site',{});
    const changed = editor.session.recipe;
    const profile = changed.depth_profiles.find(p=>p.id===changed.sites[0].depth_id);
    const dimensions = depthDimensions(profile,.5);
    assert.equal(profile.count,1);
    assert.equal(profile.mode,'span');
    assert.equal(dimensions.length,70);
    assert.equal(dimensions.span,70);
    assert.deepEqual(dimensions.centers,[0]);
    assert.deepEqual(changed.depth_profiles[0],recipe.depth_profiles[0]);
    assert.deepEqual(changed.sites[1],recipe.sites[1]);
    assert.deepEqual(changed.angle_groups,recipe.angle_groups);
    assert.deepEqual(changed.sites[0].angle_group_ids,['a','b','c']);
    assert.deepEqual(changed.sites[0].type_id_by_depth_group,['unmagnetized','magnet','magnet']);
    await assert.rejects(editor.preview(),/割当を確定/);
    assert.equal(requests,0);
    editor.action('confirm-mapping','site',{});
    assert.deepEqual(changed.sites[0].angle_group_ids,['b']);
    assert.deepEqual(changed.sites[0].type_id_by_depth_group,['magnet']);
    assert.deepEqual(assignmentProblems(changed),[]);
    assert.deepEqual(editor.session.base,before);
    editor.discard();
    assert.deepEqual(editor.session.recipe,recipe);
  }
});

test('physical magnet count and shared variable count account for site disabling and extra sharing', () => {
  const recipe = fixture();
  recipe.sites.push({ ...recipe.sites[0], id: 'second' });
  assert.deepEqual(recipeCounts(recipe), { sites: 2, inner_magnets: 20, independent_angles: 3 });
  recipe.angle_groups[1].fixed = true;
  recipe.angle_groups[2].mode = 'fixed';
  recipe.sites[1].enabled = false;
  assert.deepEqual(recipeCounts(recipe), { sites: 1, inner_magnets: 10, independent_angles: 1 });
});

test('mode changes preserve current shape and Br directions while changing subsequent rotation semantics', () => {
  const group = { ...newAngle('a'), value_deg: 37, right_shape_sign: -1, right_shape_offset_deg: 14, right_magnetization_sign: -1, right_magnetization_offset_deg: 90 };
  const angles = () => [group.right_shape_sign * group.value_deg + group.right_shape_offset_deg, group.right_magnetization_sign * group.value_deg + group.right_magnetization_offset_deg];
  const initial = angles();
  changeAngleMode(group, 'magnetization');
  assert.deepEqual(angles(), initial);
  assert.equal(group.right_shape_sign, 0);
  group.value_deg += 10;
  assert.equal(angles()[0], initial[0]);
  assert.equal(angles()[1], initial[1] - 10);
  const beforeFixed = angles();
  changeAngleMode(group, 'fixed');
  group.value_deg += 8;
  assert.deepEqual(angles(), beforeFixed);
  changeAngleMode(group, 'coupled');
  assert.deepEqual(angles(), beforeFixed);
  group.value_deg += 5;
  assert.deepEqual(angles(), beforeFixed.map(a => a - 5));
});

test('coupled to fixed to coupled retains the imported negative rotation rule', () => {
  const group = { ...newAngle('existing'), value_deg: 30, right_shape_sign: -1, right_shape_offset_deg: 0, right_magnetization_sign: -1, right_magnetization_offset_deg: 180 };
  changeAngleMode(group, 'fixed');
  changeAngleMode(group, 'coupled');
  assert.equal(group.right_shape_sign, -1);
  assert.equal(group.right_magnetization_sign, -1);
  assert.equal(group.right_shape_offset_deg, 0);
  assert.equal(group.right_magnetization_offset_deg, 180);
});

test('zero shape or magnetic signs remain explicit constant-angle rules across fixed mode', () => {
  for (const [shape, magnetic] of [[0, -1], [-1, 0], [0, 0]]) {
    const group = { ...newAngle('constant'), value_deg: 25, right_shape_sign: shape, right_magnetization_sign: magnetic, right_magnetization_offset_deg: 180 };
    changeAngleMode(group, 'fixed');
    changeAngleMode(group, 'coupled');
    assert.equal(group.right_shape_sign, shape);
    assert.equal(group.right_magnetization_sign, magnetic);
    assert.equal(group.right_shape_offset_deg, 0);
    assert.equal(group.right_magnetization_offset_deg, 180);
  }
});

test('deleting a site removes obsolete binding keys but retains the original replacement body set', () => {
  const recipe = fixture();
  recipe.body_bindings['site:L:0'] = 'left';
  recipe.body_bindings['site_other:R:0'] = 'other';
  recipe.managed_body_ids.push('left', 'other');
  removeSite(recipe, 'site');
  assert.deepEqual(recipe.sites, []);
  assert.deepEqual(recipe.body_bindings, { 'site_other:R:0': 'other' });
  assert.deepEqual(recipe.managed_body_ids, ['original', 'left', 'other']);
});

test('an apply response cannot commit after an unconfirmed mapping change or explicit discard', async () => {
  for (const invalidate of ['mapping', 'discard']) {
    let resolve, commits = 0;
    const editor = new ArrayEditor({ addEventListener() {} }, {
      api: () => new Promise(done => { resolve = done; }),
      onApply: () => { commits++; }, onCandidate() {}, onStatus() {}
    });
    editor.render = () => {};
    editor.session = new RecipeDraft({ revision: 1 }, fixture());
    editor.session.acceptPreview(editor.session.token, { applicable: true });
    const result = editor.apply();
    if (invalidate === 'mapping') {
      editor.mappingDraft.set('site', ['b', 'b', 'c']);
      editor.requestEpoch++;
    } else editor.discard();
    resolve({ applicable: true, project: { revision: 2 } });
    await assert.rejects(result, /入力が変更された/);
    assert.equal(commits, 0);
  }
});

test('a preview response arriving after discard is ignored even when recipe values are identical', async () => {
  let resolve, candidates = 0;
  const editor = new ArrayEditor({ addEventListener() {} }, {
    api: () => new Promise(done => { resolve = done; }),
    onCandidate(value) { if (value) candidates++; }, onStatus() {}, log() {}
  });
  editor.render = () => {};
  editor.session = new RecipeDraft({ revision: 1 }, fixture());
  const request = editor.preview();
  editor.discard();
  resolve({ applicable: true, project: { revision: 2 } });
  await request;
  assert.equal(candidates, 0);
  assert.equal(editor.canApply, false);
});
