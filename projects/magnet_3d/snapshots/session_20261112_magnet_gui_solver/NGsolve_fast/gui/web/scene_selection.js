// Pure scene helpers: millimetres, X/Y/Z world coordinates, no WebGL or DOM.
const radians = value => Number(value) * Math.PI / 180;

export function localToWorld(recipe, x, z) {
  const grid = recipe.grid;
  const phi = radians(grid.rotation_deg), shear = Math.tan(radians(grid.shear_deg));
  const u = x + z * shear;
  return [grid.origin_x_mm + Math.cos(phi) * u - Math.sin(phi) * z,
    0, grid.origin_z_mm + Math.sin(phi) * u + Math.cos(phi) * z];
}

export function gridPoint(recipe, i, j) {
  return localToWorld(recipe, i * recipe.grid.pitch_x_mm, j * recipe.grid.pitch_z_mm);
}

export function sitePoint(recipe, site) {
  if (site.position_mode === 'grid') return gridPoint(recipe, site.i, site.j);
  if (site.position_mode === 'local') return localToWorld(recipe, site.x_mm, site.z_mm);
  return [site.x_mm, 0, site.z_mm];
}

export function buildArrayOverlay(recipe) {
  const empty = {segments: [], markers: [], points: new Map()};
  if (!recipe?.grid) return empty;
  const g = recipe.grid;
  if (!Number.isInteger(g.columns) || !Number.isInteger(g.rows) ||
      g.columns < 1 || g.rows < 1 || g.columns * g.rows > 10000 ||
      ![g.pitch_x_mm, g.pitch_z_mm, g.origin_x_mm, g.origin_z_mm,
        g.rotation_deg, g.shear_deg].every(Number.isFinite)) return empty;
  const sites = recipe.sites || [], cells = new Map();
  const result = {segments: [], markers: [], points: new Map()};
  for (const site of sites) {
    const point = sitePoint(recipe, site);
    if (!point.every(Number.isFinite)) continue;
    result.points.set(site.id, point);
    if (site.position_mode === 'grid') cells.set(`${site.i},${site.j}`, site);
    // An inactive site remains selectable, including one outside resized grid bounds.
    if (site.enabled === false) result.markers.push({siteId: site.id, position: point, disabled: true});
  }
  for (let j = 0; j < g.rows; j++) for (let i = 0; i < g.columns; i++) {
    const position = gridPoint(recipe, i, j);
    if (i + 1 < g.columns) result.segments.push([position, gridPoint(recipe, i + 1, j)]);
    if (j + 1 < g.rows) result.segments.push([position, gridPoint(recipe, i, j + 1)]);
    if (!cells.has(`${i},${j}`)) result.markers.push({i, j, position, disabled: false});
  }
  return result;
}

export function bodySiteMap(project, recipe) {
  const result = new Map(), bodies = new Map((project?.bodies || []).map(b => [b.id, b]));
  if (!recipe) return result;
  const sites = new Set((recipe.sites || []).map(s => s.id));
  for (const [key, id] of Object.entries(recipe.body_bindings || {})) {
    const match = /^(.*):[LR]:\d+$/.exec(key);
    if (match && sites.has(match[1]) && bodies.has(id)) result.set(id, match[1]);
  }
  for (const body of bodies.values()) {
    if (body.array_recipe_id === recipe.id && sites.has(body.array_site_id)) {
      result.set(body.id, body.array_site_id);
    }
  }
  return result;
}

export function visibleIntersection(hits, {hidden = new Set(), clipPlane = null, clipEnabled = false} = {}) {
  return hits.find(hit => {
    const object = hit.object;
    if (!object?.isMesh || hidden.has(object.userData?.bodyId)) return false;
    for (let node = object; node; node = node.parent) if (node.visible === false) return false;
    const material = Array.isArray(object.material)
      ? object.material[hit.face?.materialIndex || 0] : object.material;
    if (material?.visible === false) return false;
    // Three.js local clipping removes the negative half-space. Raycaster does not.
    if (clipEnabled && clipPlane && clipPlane.distanceToPoint(hit.point) < -1e-8) return false;
    return true;
  }) || null;
}

export function createClickGesture(threshold = 4) {
  let start = null;
  const primary = e => e.button === 0 && e.isPrimary !== false &&
    !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey;
  return {
    down(e) {
      // A second pointer cancels the first; a pinch must never end as a click.
      if (start || !primary(e)) { start = null; return; }
      start = {id: e.pointerId, x: e.clientX, y: e.clientY, moved: false};
    },
    move(e) {
      if (start && e.pointerId === start.id &&
          Math.hypot(e.clientX - start.x, e.clientY - start.y) > threshold) start.moved = true;
    },
    up(e) {
      const previous = start; start = null;
      return Boolean(previous && primary(e) && previous.id === e.pointerId && !previous.moved &&
        Math.hypot(e.clientX - previous.x, e.clientY - previous.y) <= threshold);
    },
    cancel() { start = null; },
  };
}
