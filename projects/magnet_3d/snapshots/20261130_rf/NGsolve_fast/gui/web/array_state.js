// Pure recipe state and derived dimensions. Certification belongs to the server.
export const copy = value => structuredClone(value);

export function numericInputDisplay(value) {
  return Number.isFinite(value) ? String(Number(value.toPrecision(12))) : '';
}

export function numericInputValue(raw, original) {
  // Formatting is cosmetic. Returning to the displayed initial value restores
  // the exact stored number, including precision omitted from the input label.
  return Number(raw) === Number(numericInputDisplay(original)) ? original : Number(raw);
}

export function fingerprint(value) {
  if (Array.isArray(value)) return '[' + value.map(fingerprint).join(',') + ']';
  if (value && typeof value === 'object') {
    return '{' + Object.keys(value).sort().map(key => JSON.stringify(key) + ':' + fingerprint(value[key])).join(',') + '}';
  }
  return JSON.stringify(value);
}

export class RecipeDraft {
  constructor(project, recipe) {
    this.base = copy(project);
    this.baseline = copy(recipe);
    this.recipe = copy(recipe);
    this.preview = null;
  }
  get dirty() { return fingerprint(this.recipe) !== fingerprint(this.baseline); }
  get token() { return fingerprint([this.base, this.recipe]); }
  get canApply() { return this.preview?.token === this.token && this.preview.result.applicable === true; }
  get pending() { return this.dirty || this.preview !== null; }
  change(update) {
    update(this.recipe);
    this.preview = null;
  }
  acceptPreview(token, result) {
    if (token !== this.token) return false;
    this.preview = { token, result: copy(result) };
    return true;
  }
  payload() {
    // Do not use the normalized candidate recipe with the old base project:
    // its managed_body_ids describe the new, not the original, body population.
    return { project: copy(this.base), recipe: copy(this.recipe) };
  }
  discard() {
    this.recipe = copy(this.baseline);
    this.preview = null;
  }
}

export function depthDimensions(profile, minimum) {
  const count = Number(profile.count), gap = Number(minimum) + Number(profile.extra_gap_mm);
  const length = profile.mode === 'span'
    ? (Number(profile.span_mm) - (count - 1) * gap) / count
    : Number(profile.segment_length_mm);
  const span = count * length + (count - 1) * gap;
  const valid = Number.isInteger(count) && count >= 1 && count <= 200 && Number.isFinite(gap) && gap >= 0 && Number.isFinite(length) && length > 0;
  const centers = valid ? Array.from({ length: count }, (_, k) => (k - (count - 1) / 2) * (length + gap)) : [];
  const groupDistances = [...new Set(centers.map(y => Math.abs(y)))].sort((a, b) => a - b);
  return { count, gap, length, span, centers, groupDistances, slots: Math.ceil(count / 2), valid };
}

export function unsegmentedDepth(profile, minimum) {
  const d = depthDimensions(profile, minimum);
  if (!d.valid) throw Error('元の奥行分割の長さ・分割数・隙間を修正してください。');
  return {id:profile.id, name:profile.name, mode:'span', count:1,
    span_mm:d.span, segment_length_mm:d.span, extra_gap_mm:0};
}

export function recipeCounts(recipe) {
  const profiles = new Map(recipe.depth_profiles.map(p => [p.id, p]));
  const active = recipe.sites.filter(s => s.enabled);
  const referenced = new Set(active.flatMap(s => s.angle_group_ids));
  const independent = recipe.angle_groups.filter(g => referenced.has(g.id) && !g.fixed && g.mode !== 'fixed');
  return {
    sites: active.length,
    inner_magnets: active.reduce((sum, s) => sum + 2 * (profiles.get(s.depth_id)?.count || 0), 0),
    independent_angles: independent.length
  };
}

export function assignmentProblems(recipe) {
  const profiles = new Map(recipe.depth_profiles.map(p => [p.id, p]));
  const groups = new Set(recipe.angle_groups.map(g => g.id));
  return recipe.sites.filter(s => s.enabled).flatMap(site => {
    const profile = profiles.get(site.depth_id);
    if (!profile) return [{ site: site.id, message: '奥行プロファイルを選択してください。' }];
    const required = Math.ceil(profile.count / 2), actual = site.angle_group_ids?.length || 0;
    if (required !== actual) return [{ site: site.id, message: `共有角の割当は ${required} 個必要です（現在 ${actual} 個）。奥行位置を確認して割当を確定してください。` }];
    if (site.angle_group_ids.some(id => !groups.has(id))) return [{ site: site.id, message: '存在しない共有角を参照しています。' }];
    if (site.type_id_by_depth_group && (site.type_id_by_depth_group.length !== required || site.type_id_by_depth_group.some(id => !recipe.types.some(type => type.id === id)))) return [{ site: site.id, message: '奥行群ごとの磁石型の割当を確認してください。' }];
    return [];
  });
}

export function nextId(prefix, items) {
  const ids = new Set(items.map(item => item.id));
  let number = 1;
  while (ids.has(`${prefix}_${number}`)) number++;
  return `${prefix}_${number}`;
}

export function newAngle(id, name = id) {
  return { id, name, value_deg: 0, min_deg: -180, max_deg: 180, fixed: false,
    mode: 'coupled', right_shape_sign: 1, right_shape_offset_deg: 0,
    right_magnetization_sign: 1, right_magnetization_offset_deg: 0 };
}

export function changeAngleMode(group, mode) {
  const shape = group.right_shape_sign * group.value_deg + group.right_shape_offset_deg;
  const magnetic = group.right_magnetization_sign * group.value_deg + group.right_magnetization_offset_deg;
  if (mode === group.mode) return;
  const remembered = group.saved_rotation_rule || {};
  const magneticRule = group.mode === 'fixed'
    ? remembered.magnetization_sign ?? 1 : group.right_magnetization_sign;
  const shapeRule = group.mode === 'coupled'
    ? group.right_shape_sign : remembered.shape_sign ?? magneticRule;
  if (mode === 'coupled') {
    const magneticSign = magneticRule;
    const shapeSign = shapeRule;
    group.right_shape_sign = shapeSign;
    group.right_magnetization_sign = magneticSign;
    group.right_shape_offset_deg = shape - shapeSign * group.value_deg;
    group.right_magnetization_offset_deg = magnetic - magneticSign * group.value_deg;
  } else if (mode === 'magnetization') {
    group.saved_rotation_rule = {
      shape_sign: shapeRule,
      magnetization_sign: magneticRule
    };
    group.right_shape_sign = 0;
    group.right_shape_offset_deg = shape;
    const sign = magneticRule;
    group.right_magnetization_sign = sign;
    group.right_magnetization_offset_deg = magnetic - sign * group.value_deg;
  } else {
    group.saved_rotation_rule = {
      shape_sign: shapeRule,
      magnetization_sign: magneticRule
    };
    group.right_shape_sign = 0;
    group.right_magnetization_sign = 0;
    group.right_shape_offset_deg = shape;
    group.right_magnetization_offset_deg = magnetic;
  }
  group.mode = mode;
}

export function removeSite(recipe, id) {
  recipe.sites = recipe.sites.filter(site => site.id !== id);
  recipe.body_bindings = Object.fromEntries(Object.entries(recipe.body_bindings || {})
    .filter(([key]) => !key.startsWith(`${id}:L:`) && !key.startsWith(`${id}:R:`)));
  // managed_body_ids still refers to the original accepted bodies, including
  // this removed site's bodies, so Apply can actually replace/delete them.
}
