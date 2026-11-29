import test from 'node:test';
import assert from 'node:assert/strict';
import {OuterEditor, parseOuterDimension, parseYokeMargin, parseOuterAngle, outerAngleInputDisplay, outerDimensionProblems} from '../web/outer_editor.js';
import {RecipeDraft, numericInputDisplay} from '../web/array_state.js';

function fixture() {
  return {
    schema_version: 'outer-size/1.0',
    groups: [
      {id: 'central', width_mm: 3.0000000000000013, height_mm: 12.234567890123456, depth_mm: 20},
      {id: 'ends', width_mm: 4, height_mm: 12, depth_mm: 15}
    ]
  };
}

function initialized(recipe = fixture()) {
  return {
    status: 'available', recipe,
    descriptors: [
      {id: 'central', name: '中央', body_ids: ['left', 'right'], anchor_mm: [12, 0, 2], tilt_deg: 22},
      {id: 'ends', name: '前後', body_ids: ['front-left', 'front-right', 'back-left', 'back-right']}
    ],
    summary: {groups: 2, outer_magnets: 6}, warnings: []
  };
}

function makeEditor(hooks = {}) {
  const editor = new OuterEditor({addEventListener() {}}, {
    api: async () => initialized(), onStatus() {}, onCandidate() {}, onApply() {}, log() {}, ...hooks
  });
  editor.render = () => {};
  editor.session = new RecipeDraft({revision: 4, bodies: [{id: 'left', magnetization: {Br_T: 1.279843943536132}}]}, fixture());
  editor.descriptors = initialized().descriptors;
  editor.selectedGroup = 'central';
  return editor;
}

function makeAngledEditor(hooks = {}) {
  const editor = makeEditor(hooks), recipe = fixture();
  recipe.anchor_mode = 'inner_bottom_edge';
  for (const group of recipe.groups) group.angle = {initial_deg:22.123456789012345, mode:'fixed', min_deg:5, max_deg:60};
  editor.session = new RecipeDraft(editor.session.base, recipe);
  editor.yokeSupport = {available:true};
  editor.descriptors[0].pivot_mm = [10.5, 0, 2.25];
  return editor;
}

test('positive dimensions preserve stored precision, and editing one dimension leaves other dimensions and Br exact', () => {
  const original = fixture(), editor = makeEditor();
  const width = original.groups[0].width_mm;
  assert.equal(parseOuterDimension(numericInputDisplay(width), width), width);
  assert.equal(editor.setDimension('central', 'width_mm', '3', {original: width}), false);
  assert.equal(editor.pending, false);
  editor.setDimension('central', 'height_mm', '14.25');
  assert.equal(editor.session.recipe.groups[0].height_mm, 14.25);
  assert.equal(editor.session.recipe.groups[0].width_mm, width);
  assert.deepEqual(editor.session.recipe.groups[1], original.groups[1]);
  assert.equal(editor.session.base.bodies[0].magnetization.Br_T, 1.279843943536132);
  assert.equal(editor.session.base.revision, 4);
  editor.discard();
  assert.deepEqual(editor.session.recipe, original);
  assert.equal(editor.pending, false);
});

test('invalid raw numbers are protected drafts, never API dimensions, and invalidate checked candidates', async () => {
  for (const raw of ['', '0', '-2', 'Infinity', 'NaN', '1e999']) {
    assert.throws(() => parseOuterDimension(raw, 3), /0 より大きい/);
    let requests = 0;
    const editor = makeEditor({api: () => { requests++; }});
    editor.session.acceptPreview(editor.session.token, {applicable: true, project: {revision: 5}});
    editor.setDimension('central', 'depth_mm', raw);
    assert.equal(editor.pending, true);
    assert.equal(editor.canApply, false);
    assert.equal(editor.session.payload().recipe.groups[0].depth_mm, 20);
    await assert.rejects(editor.preview(), /入力途中または無効/);
    assert.equal(requests, 0);
    editor.setDimension('central', 'depth_mm', '20');
    assert.equal(editor.invalidInputs.size, 0);
    assert.equal(editor.canApply, false);
    assert.equal(editor.pending, false);
  }
  assert.throws(() => parseOuterDimension('4', 3, true), /0 より大きい/);
  assert.equal(outerDimensionProblems(fixture()).length, 0);
  assert.ok(outerDimensionProblems({...fixture(), groups: [{id: 'bad', width_mm: '3', height_mm: 4, depth_mm: 5}]}).length);
});

test('body selection selects its whole verified symmetry group without editing the recipe', () => {
  const selections = [], editor = makeEditor({onSelection: id => selections.push(id)});
  const token = editor.session.token;
  assert.equal(editor.focusBody('back-right'), true);
  assert.equal(editor.selectedGroup, 'ends');
  assert.deepEqual(selections, ['ends']);
  assert.equal(editor.focusBody('inner-magnet'), false);
  assert.equal(editor.session.token, token);
  assert.equal(editor.pending, false);
});

test('a preview arriving after an input change or discard cannot become applicable', async () => {
  for (const change of ['dimension', 'invalid', 'discard']) {
    let resolve, candidates = 0;
    const editor = makeEditor({
      api: () => new Promise(done => { resolve = done; }),
      onCandidate: value => { if (value) candidates++; }
    });
    const request = editor.preview();
    if (change === 'dimension') editor.setDimension('central', 'width_mm', '4');
    else if (change === 'invalid') editor.setDimension('central', 'width_mm', '');
    else editor.discard();
    resolve({applicable: true, project: {revision: 5}, recipe: fixture()});
    await request;
    assert.equal(candidates, 0);
    assert.equal(editor.canApply, false);
  }
});

test('apply rechecks epoch and uses original input recipe with original accepted project', async () => {
  let submitted, committed = null;
  const editor = makeEditor({
    api: async (path, payload) => { submitted = {path, payload}; return {applicable: true, project: {revision: 5}}; },
    onApply: result => { committed = result; }
  });
  editor.setDimension('central', 'width_mm', '4.5');
  editor.session.acceptPreview(editor.session.token, {
    applicable: true, project: {revision: 5},
    recipe: {schema_version: 'outer-size/1.0', groups: [{id: 'normalized-candidate'}]}
  });
  await editor.apply();
  assert.equal(submitted.path, '/api/outer/apply');
  assert.equal(submitted.payload.project.revision, 4);
  assert.equal(submitted.payload.recipe.groups[0].id, 'central');
  assert.equal(submitted.payload.recipe.groups[0].width_mm, 4.5);
  assert.equal(committed.project.revision, 5);

  for (const change of ['invalid', 'discard']) {
    let resolve, commits = 0;
    const stale = makeEditor({api: () => new Promise(done => { resolve = done; }), onApply: () => { commits++; }});
    stale.session.acceptPreview(stale.session.token, {applicable: true, project: {revision: 5}});
    const request = stale.apply();
    if (change === 'invalid') stale.setDimension('central', 'width_mm', '');
    else stale.discard();
    resolve({applicable: true, project: {revision: 5}});
    await assert.rejects(request, /入力が変更された/);
    assert.equal(commits, 0);
  }
});

test('a later project load wins over an older initialize response, and unavailable groups remain read-only', async () => {
  const replies = [], editor = makeEditor({api: () => new Promise(resolve => replies.push(resolve))});
  const first = editor.load({revision: 1});
  const second = editor.load({revision: 2});
  replies[1](initialized());
  await second;
  replies[0](initialized());
  await first;
  assert.equal(editor.session.base.revision, 2);
  assert.equal(editor.loading, false);
  editor.hooks.api = async () => ({status: 'unavailable', reason: '左右の対応を確認できません。', warnings: []});
  await editor.load({revision: 3});
  assert.equal(editor.session, null);
  assert.equal(editor.pending, false);
  assert.equal(editor.canApply, false);
  assert.match(editor.error, /左右の対応/);
});

test('only the latest concurrent preview may certify a dimension draft', async () => {
  const replies = [], editor = makeEditor({api: () => new Promise(resolve => replies.push(resolve))});
  const first = editor.preview(), second = editor.preview();
  replies[1]({applicable: false, validation: {status: 'failed'}, project: {revision: 5}});
  await second;
  replies[0]({applicable: true, validation: {status: 'passed'}, project: {revision: 5}});
  await first;
  assert.equal(editor.canApply, false);
  assert.equal(editor.candidate.validation.status, 'failed');
});

test('yoke follow is explicit, preserves base constraints and unrelated dimensions, and accepts only nonnegative finite margins', () => {
  const editor = makeEditor();
  editor.session.base.constraints = {minimum_yoke_mm: 5};
  assert.equal(editor.session.recipe.yoke, undefined);
  assert.throws(() => editor.setYokeMode('follow'), /追従編集/);
  assert.equal(editor.pending, false);
  editor.yokeSupport = {available: true};
  assert.equal(editor.setYokeMode('follow'), true);
  assert.deepEqual(editor.session.recipe.yoke, {
    mode: 'follow', profile: 'straight', thickness_mode:'auto', support_margin_mm: 0, depth_margin_mm: 0, extra_thickness_mm: 0
  });
  editor.setYokeMargin('extra_thickness_mm', '2.5');
  editor.setYokeMargin('depth_margin_mm', '0');
  assert.equal(editor.session.recipe.yoke.extra_thickness_mm, 2.5);
  assert.equal(editor.session.base.constraints.minimum_yoke_mm, 5);
  assert.deepEqual(editor.session.recipe.groups, fixture().groups);
  assert.equal(parseYokeMargin('0', 1), 0);
  const exact = 0.12345678901234567;
  assert.equal(parseYokeMargin(numericInputDisplay(exact), exact), exact);
  for (const raw of ['', '-1', 'NaN', 'Infinity', '1e999']) {
    assert.throws(() => parseYokeMargin(raw, 0), /0 以上/);
  }
  editor.setYokeMargin('depth_margin_mm', '-1');
  assert.equal(editor.pending, true);
  assert.equal(editor.session.payload().recipe.yoke.depth_margin_mm, 0);
  assert.equal(editor.invalidInputs.size, 1);
  editor.setDimension('central', 'width_mm', '');
  editor.setYokeMode('fixed');
  assert.equal(editor.invalidInputs.has('yoke:depth_margin_mm'), false);
  assert.equal(editor.invalidInputs.has('central:width_mm'), true);
  assert.equal(editor.session.recipe.yoke.extra_thickness_mm, 2.5);
  editor.discard();
  assert.equal(editor.session.recipe.yoke, undefined);
  assert.equal(editor.pending, false);
  assert.ok(outerDimensionProblems({...fixture(), yoke: {mode:'follow', support_margin_mm:-1, depth_margin_mm:0, extra_thickness_mm:0}}).length);
});

test('yoke mode and margin edits invalidate candidates and late preview/apply responses', async () => {
  let cleared = 0;
  const checked = makeEditor({onCandidate: result => { if (result === null) cleared++; }});
  checked.yokeSupport = {available: true};
  checked.session.acceptPreview(checked.session.token, {applicable:true});
  checked.setDimension('central', 'depth_mm', '22');
  assert.equal(cleared, 1);
  checked.session.acceptPreview(checked.session.token, {applicable:true});
  checked.setYokeMode('follow');
  assert.equal(cleared, 2);
  for (const operation of ['preview', 'apply']) {
    for (const change of ['mode', 'margin', 'invalid']) {
      let resolve, commits = 0;
      const editor = makeEditor({api: () => new Promise(done => {resolve = done;}), onApply: () => {commits++;}});
      editor.yokeSupport = {available:true};
      editor.setYokeMode('follow');
      if (operation === 'apply') editor.session.acceptPreview(editor.session.token, {applicable:true});
      const request = editor[operation]();
      if (change === 'mode') editor.setYokeMode('fixed');
      else editor.setYokeMargin('support_margin_mm', change === 'invalid' ? '' : '3');
      resolve({applicable:true, project:{revision:5}, recipe:editor.session.recipe});
      if (operation === 'apply') await assert.rejects(request, /入力が変更された/);
      else await request;
      assert.equal(editor.canApply, false);
      assert.equal(commits, 0);
    }
  }
});

test('yoke readout uses only supplied geometry values and expires as soon as input changes', () => {
  const editor = makeEditor();
  editor.yokeSupport = {available:true};
  editor.setYokeMode('follow');
  const epoch = editor.requestEpoch;
  const result = {recipe:editor.session.recipe, summary:{yoke:{width_mm:80.25, remaining_yoke_mm:5.2, required_remaining_mm:5, profile:'straight', changed:true}}};
  assert.equal(editor.setDraftResult(result, epoch), true);
  assert.match(editor.yokeReadout(), /入力案・未検査/);
  assert.match(editor.yokeReadout(), /80\.25 mm/);
  assert.match(editor.yokeReadout(), /5\.2 mm/);
  assert.doesNotMatch(editor.yokeReadout(), /ヨーク全奥行 Y/);
  assert.equal(editor.canApply, false);
  editor.setYokeMargin('support_margin_mm', '1');
  assert.doesNotMatch(editor.yokeReadout(), /80\.25/);
  assert.equal(editor.setDraftResult(result, epoch), false);
  editor.setDraftResult(result);
  editor.setYokeMargin('depth_margin_mm', '');
  assert.doesNotMatch(editor.yokeReadout(), /80\.25/);
  assert.equal(editor.setDraftResult(result), false);
});

test('follow panel exposes support reconstruction, hides fixed-yoke notices and deduplicates generated warnings', () => {
  const editor = makeEditor();
  editor.container.querySelectorAll = () => [];
  editor.container.querySelector = () => null;
  editor.yokeSupport = {available:true};
  editor.setYokeMode('follow');
  editor.initialWarnings = ['底辺中心を保持。ヨークは自動変更しません。', '共通の注意', '共通の注意'];
  const warning = '円弧外周が直線側面に変わります。';
  editor.session.acceptPreview(editor.session.token, {applicable:false, summary:{warnings:[warning], yoke:{width_mm:88, warnings:[warning,warning]}}});
  OuterEditor.prototype.render.call(editor);
  const html = editor.container.innerHTML;
  assert.match(html, /data-yoke-follow checked/);
  assert.match(html, /支持面の余裕・片側/);
  assert.match(html, /元の円弧外周は直線側面に変わります/);
  assert.doesNotMatch(html, /ヨークは自動変更しません/);
  assert.equal(html.split(warning).length - 1, 1);
  assert.equal(html.split('共通の注意').length - 1, 1);
  assert.match(html, /未適合または未確定/);
});

test('angle bounds use both open 90-degree limits without rounding exact stored values or constraining a fixed initial angle', () => {
  const editor = makeAngledEditor(), angle = editor.session.recipe.groups[0].angle;
  const original = angle.initial_deg;
  assert.equal(parseOuterAngle(outerAngleInputDisplay(original), original), original);
  for (const nearLimit of [-89.9999999999999, 89.9999999999999]) {
    assert.ok(Math.abs(Number(outerAngleInputDisplay(nearLimit))) < 90);
    assert.equal(parseOuterAngle(outerAngleInputDisplay(nearLimit), nearLimit), nearLimit);
    for (const raw of ['', '-', '-90', '-90.01', '90', '90.01', 'NaN', 'Infinity', '-Infinity']) {
      assert.throws(() => parseOuterAngle(raw, nearLimit), /−90 より大きく 90 未満/);
    }
  }
  assert.equal(parseOuterAngle('-0.1', original), -0.1);
  assert.equal(parseOuterAngle('0', original), 0);
  editor.setAngle('central', 'initial_deg', '80');
  assert.equal(outerDimensionProblems(editor.session.recipe).length, 0);
  editor.setAngleMode('central', 'optimize');
  assert.ok(outerDimensionProblems(editor.session.recipe).some(problem => problem.includes('範囲内')));
  editor.setAngle('central', 'max_deg', '85');
  assert.equal(outerDimensionProblems(editor.session.recipe).length, 0);
  editor.setAngle('central', 'min_deg', '85');
  assert.ok(outerDimensionProblems(editor.session.recipe).length);
  editor.setAngle('central', 'min_deg', '0');
  assert.equal(outerDimensionProblems(editor.session.recipe).length, 0);
  assert.equal(outerDimensionProblems(fixture()).length, 0);
  assert.ok(outerDimensionProblems({...fixture(), anchor_mode:'unknown'}).length);
});

test('inward fixed angles and negative or zero-crossing optimization ranges survive the draft payload without changing dimensions', () => {
  const editor = makeAngledEditor();
  const before = structuredClone(editor.session.recipe), base = structuredClone(editor.session.base);
  editor.setAngle('central', 'initial_deg', '-20');
  assert.equal(outerDimensionProblems(editor.session.recipe).length, 0);
  editor.setAngleMode('central', 'optimize');
  editor.setAngle('central', 'min_deg', '-45');
  editor.setAngle('central', 'max_deg', '-5');
  assert.equal(outerDimensionProblems(editor.session.recipe).length, 0);
  assert.deepEqual(editor.session.payload().recipe.groups[0].angle,
    {mode: 'optimize', initial_deg: -20, min_deg: -45, max_deg: -5});
  editor.setAngle('central', 'max_deg', '30');
  assert.equal(outerDimensionProblems(editor.session.recipe).length, 0);
  const angle = editor.session.recipe.groups[0].angle;
  for (const key of ['initial_deg', 'min_deg', 'max_deg']) {
    const original = angle[key];
    for (const invalid of [-90, 90]) {
      angle[key] = invalid;
      assert.ok(outerDimensionProblems(editor.session.recipe).some(problem => problem.includes('−90 より大きく 90 未満')));
    }
    angle[key] = original;
  }
  for (const key of ['width_mm', 'height_mm', 'depth_mm']) {
    assert.equal(editor.session.recipe.groups[0][key], before.groups[0][key]);
  }
  assert.deepEqual(editor.session.recipe.groups[1], before.groups[1]);
  assert.deepEqual(editor.session.base, base);
  editor.discard();
  assert.deepEqual(editor.session.recipe, before);
});

test('angle optimization enables matching support but starts no solver, and invalid raw angles never enter the recipe', async () => {
  let requests = 0;
  const editor = makeAngledEditor({api: () => {requests++;}});
  const source = structuredClone(editor.session.base), initial = editor.session.recipe.groups[0].angle.initial_deg;
  editor.setAngleMode('central', 'optimize');
  assert.equal(editor.session.recipe.yoke.mode, 'follow');
  assert.throws(() => editor.setYokeMode('fixed'), /最適化する場合/);
  editor.setAngle('central', 'initial_deg', '');
  assert.equal(editor.pending, true);
  assert.equal(editor.session.payload().recipe.groups[0].angle.initial_deg, initial);
  await assert.rejects(editor.preview(), /入力途中または無効/);
  assert.equal(requests, 0);
  editor.setAngle('central', 'initial_deg', outerAngleInputDisplay(initial), {original:initial});
  editor.setAngle('central', 'min_deg', '');
  editor.setAngleMode('central', 'fixed');
  assert.equal(editor.invalidInputs.size, 0);
  editor.setYokeMode('fixed');
  assert.deepEqual(editor.session.base, source);
  const unsupported = makeAngledEditor();
  unsupported.yokeSupport = {available:false, reason:'この支持形状は未対応です。'};
  assert.throws(() => unsupported.setAngleMode('central', 'optimize'), /未対応/);
  assert.equal(unsupported.pending, false);
});

test('circular profile explicitly sets support margin to zero, keeps depth margin editable and preserves other draft errors', () => {
  const editor = makeAngledEditor();
  editor.setYokeMode('follow');
  editor.setYokeMargin('support_margin_mm', '2.75');
  editor.setYokeMargin('depth_margin_mm', '1.25');
  editor.setYokeMargin('support_margin_mm', '');
  editor.setDimension('central', 'width_mm', '');
  editor.setYokeProfile('circular');
  assert.equal(editor.session.recipe.yoke.profile, 'circular');
  assert.equal(editor.session.recipe.yoke.support_margin_mm, 0);
  assert.equal(editor.invalidInputs.has('yoke:support_margin_mm'), false);
  assert.equal(editor.invalidInputs.has('central:width_mm'), true);
  assert.equal(editor.setYokeMargin('support_margin_mm', '1'), false);
  editor.setYokeMargin('depth_margin_mm', '2.5');
  assert.equal(editor.session.recipe.yoke.depth_margin_mm, 2.5);
  editor.setYokeProfile('straight');
  assert.equal(editor.session.recipe.yoke.support_margin_mm, 0);
  editor.discard();
  assert.equal(editor.session.recipe.yoke, undefined);
});

test('angle, angle-mode and circular-profile edits reject stale preview and apply responses', async () => {
  for (const operation of ['preview', 'apply']) {
    for (const change of ['angle', 'angle_mode', 'profile']) {
      let resolve, commits = 0;
      const editor = makeAngledEditor({api: () => new Promise(done => {resolve=done;}), onApply: () => {commits++;}});
      editor.setYokeMode('follow');
      if (operation === 'apply') editor.session.acceptPreview(editor.session.token, {applicable:true});
      const request = editor[operation]();
      if (change === 'angle') editor.setAngle('central', 'initial_deg', '30');
      else if (change === 'angle_mode') editor.setAngleMode('central', 'optimize');
      else editor.setYokeProfile('circular');
      resolve({applicable:true, project:{revision:5}, recipe:editor.session.recipe});
      if (operation === 'apply') await assert.rejects(request, /入力が変更された/);
      else await request;
      assert.equal(commits, 0);
      assert.equal(editor.canApply, false);
    }
  }
});

test('angle and circular-yoke markup describes the correct pivot, initial-only checks and endpoint residual definition', () => {
  const editor = makeAngledEditor();
  editor.container.querySelectorAll = () => [];
  editor.container.querySelector = () => null;
  editor.setAngleMode('central', 'optimize');
  editor.setYokeProfile('circular');
  editor.session.acceptPreview(editor.session.token, {applicable:true, summary:{yoke:{
    profile:'circular_supports_radius_equals_magnet_width', method:'support_endpoint_to_base_plane', remaining_yoke_mm:5.5,
    required_remaining_mm:5, width_mm:88, angle_range_status:'residual_only', range_remaining_yoke_mm:5.1
  }}});
  OuterEditor.prototype.render.call(editor);
  const html = editor.container.innerHTML;
  assert.match(html, /10\.5 \/ 0 \/ 2\.25 mm/);
  assert.match(html, /内側底辺の稜線/);
  assert.match(html, /負の角度で内側へ、正の角度で外側へ傾斜/);
  assert.match(html, /0°で直立/);
  assert.match(html, /−90° より大きく 90° 未満（両端を除く）/);
  assert.match(html, /min="-90" max="90"[^>]*data-outer-angle="initial_deg"/);
  assert.match(html, /本体の回転に磁化 Br も追従/);
  assert.match(html, /初期角度の配置だけ/);
  assert.match(html, /探索範囲全体での適合は未検証/);
  assert.match(html, /data-yoke-margin="support_margin_mm"[^>]*disabled/);
  assert.doesNotMatch(html, /data-yoke-margin="depth_margin_mm"[^>]*disabled/);
  assert.match(html, /支持面の低い端から基板下面まで/);
  assert.match(html, /内側端と外側端の低い方/);
  assert.match(html, /支持外端の余裕/);
  assert.match(html, /角度範囲内の残厚下限/);
  assert.match(html, /角度範囲で確認したのは残厚だけ/);
  assert.doesNotMatch(html, /Z 方向の最小残厚/);
  assert.doesNotMatch(html, /元の円弧外周は直線側面に変わります/);
  editor.setAngleMode('central', 'fixed');
  editor.setYokeProfile('straight');
  OuterEditor.prototype.render.call(editor);
  assert.match(editor.container.innerHTML, /data-outer-angle="min_deg"[^>]*disabled/);
  assert.doesNotMatch(editor.container.innerHTML, /data-outer-angle="initial_deg"[^>]*disabled/);
  assert.match(editor.container.innerHTML, /外側へだけ追加/);
});

test('specified thickness uses the measured central thickness exactly, enables follow and retains the value when returned to auto', () => {
  const editor = makeAngledEditor(), measured = 12.345678901234567;
  editor.yokeSupport.current_thickness_mm = measured;
  editor.session.base.constraints = {minimum_yoke_mm:5};
  editor.summary = {yoke:{height_mm:99}};
  editor.setThicknessMode('specified');
  assert.equal(editor.session.recipe.yoke.thickness_mm, measured);
  assert.equal(editor.session.recipe.yoke.mode, 'follow');
  assert.equal(editor.setThickness(numericInputDisplay(measured), {original:measured}), false);
  assert.throws(() => editor.setYokeMode('fixed'), /厚みを直接指定/);
  editor.setThickness('10.25');
  assert.equal(editor.session.payload().recipe.yoke.thickness_mm, 10.25);
  assert.equal(editor.session.base.constraints.minimum_yoke_mm, 5);
  editor.setThicknessMode('auto');
  editor.setYokeMode('fixed');
  assert.equal(editor.session.recipe.yoke.thickness_mm, 10.25);
  editor.setThicknessMode('specified');
  assert.equal(editor.session.recipe.yoke.thickness_mm, 10.25);
  editor.discard();
  assert.equal(editor.session.recipe.yoke, undefined);
});

test('missing or invalid direct thickness remains an explicit protected draft and cannot use bounding-box height as a guess', async () => {
  const editor = makeAngledEditor();
  editor.summary = {yoke:{height_mm:99}};
  editor.setThicknessMode('specified');
  assert.equal(editor.session.recipe.yoke.thickness_mm, undefined);
  assert.equal(editor.invalidInputs.has('yoke:thickness_mm'), true);
  await assert.rejects(editor.preview(), /入力途中または無効/);
  editor.setThickness('0');
  assert.equal(editor.invalidInputs.has('yoke:thickness_mm'), true);
  editor.setThickness('8');
  assert.equal(editor.invalidInputs.size, 0);
  editor.setThickness('-1');
  assert.equal(editor.session.payload().recipe.yoke.thickness_mm, 8);
  editor.setThicknessMode('auto');
  assert.equal(editor.invalidInputs.size, 0);
  for (const yoke of [
    {mode:'follow', thickness_mm:8},
    {mode:'fixed', thickness_mode:'specified', thickness_mm:8},
    {mode:'follow', thickness_mode:'specified', thickness_mm:null}
  ]) {
    assert.ok(outerDimensionProblems({...fixture(), yoke:{support_margin_mm:0, depth_margin_mm:0, extra_thickness_mm:0, ...yoke}}).length);
  }
});

test('thickness mode and value changes reject stale preview and apply replies', async () => {
  for (const operation of ['preview','apply']) for (const change of ['mode','value','invalid']) {
    let resolve, commits = 0;
    const editor = makeAngledEditor({api:()=>new Promise(done=>{resolve=done;}), onApply:()=>{commits++;}});
    editor.yokeSupport.current_thickness_mm = 12;
    editor.setThicknessMode('specified');
    if (operation === 'apply') editor.session.acceptPreview(editor.session.token, {applicable:true});
    const request = editor[operation]();
    if (change === 'mode') editor.setThicknessMode('auto');
    else editor.setThickness(change === 'invalid' ? '' : '14');
    resolve({applicable:true,project:{revision:5},recipe:editor.session.recipe});
    if (operation === 'apply') await assert.rejects(request, /入力が変更された/);
    else await request;
    assert.equal(commits, 0);
    assert.equal(editor.canApply, false);
  }
});

test('specified thickness markup and readout distinguish exact central thickness from total outer height', () => {
  const editor = makeAngledEditor();
  editor.container.querySelectorAll = () => [];
  editor.container.querySelector = () => null;
  editor.yokeSupport.current_thickness_mm = 12;
  editor.setThicknessMode('specified');
  editor.session.acceptPreview(editor.session.token, {applicable:true, summary:{yoke:{thickness_mm:12,height_mm:18,thickness_mode:'specified'}}});
  OuterEditor.prototype.render.call(editor);
  assert.match(editor.container.innerHTML, /中央上面から共通基板下面まで/);
  assert.match(editor.container.innerHTML, /厚みを自動で増やすことはありません/);
  assert.match(editor.container.innerHTML, /中央上面から基板下面までの厚み<\/dt><dd>12 mm/);
  assert.match(editor.container.innerHTML, /ヨーク全高さ Z<\/dt><dd>18 mm/);
});
