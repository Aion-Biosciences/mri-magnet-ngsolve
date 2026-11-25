// plot27.py full_field_flux.png: linewidth=.55 pt, arrowsize=.8,
// color='#d9e4ee'. Canvas uses CSS px (96/72 px per point).
export const STREAMLINE_STYLES = Object.freeze({
  standard: Object.freeze({width:1.15, color:'#fff3c9', halo:3, arrowLength:9, arrowHalfWidth:3.5}),
  image: Object.freeze({width:.55 * 96 / 72, color:'#d9e4ee', halo:0,
    arrowLength:.4 * 8 * 96 / 72, arrowHalfWidth:.2 * 8 * 96 / 72})
});

export function streamlineArrows(points, imageStyle = false) {
  if (points.length < 2) return [];
  if (!imageStyle) return [.35,.7].flatMap(fraction => {
    const index = Math.min(points.length - 2, Math.floor(points.length * fraction));
    const a = points[index], b = points[index + 1], length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    return length > 0 ? [{u:a[0], v:a[1], du:(b[0]-a[0])/length, dv:(b[1]-a[1])/length}] : [];
  });
  // Like the saved streamplot: one arrow halfway along physical arc length,
  // rather than halfway through an adaptively sampled array of vertices.
  let total = 0;
  for (let i = 1; i < points.length; i++) total += Math.hypot(points[i][0]-points[i-1][0], points[i][1]-points[i-1][1]);
  if (!Number.isFinite(total) || total === 0) return [];
  const target = total / 2;
  let travelled = 0;
  for (let i = 1; i < points.length; i++) {
    const a = points[i-1], b = points[i], length = Math.hypot(b[0]-a[0], b[1]-a[1]);
    if (length > 0 && travelled + length >= target) {
      const t = (target-travelled)/length;
      return [{u:a[0]+(b[0]-a[0])*t, v:a[1]+(b[1]-a[1])*t, du:(b[0]-a[0])/length, dv:(b[1]-a[1])/length}];
    }
    travelled += length;
  }
  return [];
}
