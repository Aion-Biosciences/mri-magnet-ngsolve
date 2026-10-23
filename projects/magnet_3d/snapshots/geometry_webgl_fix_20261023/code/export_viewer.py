"""Renderer adapter: reusable from plotting code without loading a solution.

export_viewer(scene_dict, output_html) writes a portable single HTML file.
No network libraries, dependency installation, geometry mutation or field solve.
"""
import json,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def export_viewer(scene,output):
    script=(Path(__file__).with_name('depth_renderer.js')).read_text(encoding='utf-8')
    rows=''.join(f'<tr><td><i style="background:{s["color"]}"></i>{s["label"]}</td><td>{s["cross_section_size_mm"][0]:g} × {s["cross_section_size_mm"][1]:g}</td><td>{s["angle_deg"]:.2f}°</td></tr>' for s in scene['solids'] if s['name']!='steel')
    html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>A60 — correct depth 3D geometry</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f7fa;color:#26384b;font-family:"Segoe UI",Arial,sans-serif}header{padding:26px 32px 18px;background:white;border-bottom:1px solid #dce3e9}h1{font-size:27px;margin:0 0 7px;font-weight:650;letter-spacing:-.3px}.sub{font-size:15px;color:#607080}.layout{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:22px;padding:20px 24px 10px}.viewport{position:relative;height:760px;border:1px solid #dce3e9;border-radius:10px;overflow:hidden;background:#f9fafc}canvas{position:absolute;width:100%;height:100%;left:0;top:0}#labels{pointer-events:none}aside{padding:18px 8px 10px}h2{font-size:16px;margin:0 0 12px}p{font-size:14px;line-height:1.5;margin:8px 0 18px}.tag{display:inline-block;font-size:12px;padding:5px 9px;background:#e6eeea;border-radius:5px;color:#30604b;margin-bottom:16px}table{font-size:13px;width:100%;border-collapse:collapse;margin:12px 0 20px}th,td{padding:7px 4px;text-align:left;border-bottom:1px solid #e0e5eb}th{color:#667586;font-size:11px}i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:7px;vertical-align:-1px}.note{border-left:3px solid #087e82;padding-left:10px}.controls{display:flex;gap:7px;flex-wrap:wrap;padding:0 24px 14px}button{font:13px "Segoe UI",sans-serif;border:1px solid #ccd5dd;background:white;color:#35485d;border-radius:5px;padding:7px 12px;cursor:pointer}button:hover{background:#e7edf4}footer{padding:8px 28px 16px;font-size:12px;color:#687787;display:flex;justify-content:space-between}.legend{font-size:14px;margin:14px 0}.status{font-size:12px;line-height:1.4;color:#657386}#qa-data{display:none}@media(max-width:900px){.layout{grid-template-columns:1fr}.viewport{height:650px}aside{display:none}}
</style>
<header><h1>A60 · actual rotated solids</h1><div class="sub">Finite depth 60 mm · fixed saved design · orthographic projection, true millimetre proportions</div></header>
<div class="layout"><div class="viewport"><canvas id="solid"></canvas><canvas id="labels"></canvas></div><aside>
<div class="tag">Opaque faces · depth-tested</div><h2>Six permanent magnets</h2><p>ML / MR: main magnets<br>I1–I4: inner magnets, left to right</p>
<table><thead><tr><th>BODY</th><th>SIZE [mm]</th><th>ANGLE</th></tr></thead><tbody>__ROWS__</tbody></table>
<div class="legend"><i style="background:#8995a4"></i>Iron yoke · 60 × 60 × 5 mm</div>
<p>All seven solids extend from<br><b>y = −30 to +30 mm.</b><br>Dark arrows indicate magnetization.</p>
<div class="note"><h2 style="color:#087e82">ROI is a cross-section</h2><p>Ellipse 10 × 2 mm at y = 0<br>Center (x, y, z) = (0, 0, 18) mm.<br><b>No objective volume is defined.</b></p></div>
<p>Inner magnets are above the yoke:<br>minimum vertical gap <b>2.287 mm</b>.<br>Minimum inner-solid gap <b>1.581 mm</b>.</p>
<div class="status">Geometry matches the saved CAD and mesh. Main magnets intentionally contact the yoke. No field solve or geometry change.</div>
</aside></div>
<div class="controls"><button data-view="default">Default</button><button data-view="opposite">Opposite</button><button data-view="front">Front −y</button><button data-view="back">Back +y</button><button data-view="left">Left −x</button><button data-view="right">Right +x</button><button data-view="top">Top</button><span style="font-size:13px;padding:7px 10px;color:#657386">Drag to rotate · scroll to zoom</span></div>
<footer><span id="view-name"></span><span>Source: depth60_boundary480_p4 · corrected geometry view</span></footer>
<pre id="qa-data"></pre><script>__RENDERER__
const scene=__SCENE__;
try {const viewer=new DepthSolidViewer(document.getElementById('solid'),document.getElementById('labels'),scene);window.viewer=viewer;
const view=new URLSearchParams(location.hash.slice(1)).get('view')||'default';viewer.setView(view);
for(const btn of document.querySelectorAll('[data-view]'))btn.onclick=()=>viewer.setView(btn.dataset.view);
const qa=viewer.qa();
// Test real DOM handlers for presets, keyboard rotation and wheel zoom, then restore.
document.querySelector('[data-view="opposite"]').click();const buttonOK=viewer.viewName==='opposite';
const oldAz=viewer.az;window.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));const keyboardOK=viewer.az===oldAz+5;
const oldZoom=viewer.zoom;viewer.canvas.dispatchEvent(new WheelEvent('wheel',{deltaY:-30,bubbles:true,cancelable:true}));const wheelOK=viewer.zoom>oldZoom;
qa.interaction={presetButton:buttonOK,keyboardRotate:keyboardOK,wheelZoom:wheelOK,pointerDrag:'handler provided; not automatically synthesized'};viewer.setView(view);
document.getElementById('qa-data').textContent=JSON.stringify(qa);window.renderQA=qa;document.documentElement.dataset.renderReady='true';}
catch(e){document.getElementById('qa-data').textContent=JSON.stringify({error:String(e),stack:e.stack});document.querySelector('.viewport').innerHTML='<p style="padding:32px">Cannot render: '+String(e)+'</p>';document.documentElement.dataset.renderReady='failed';}
</script></html>'''
    depth=scene['depth_mm'];roi=scene['roi'];cx,cy,cz=roi['center_mm'];ax,az=roi['semiaxes_xz_mm']
    yoke=next(s for s in scene['solids'] if s['name']=='steel');sx,sz=yoke['cross_section_size_mm']
    html=html.replace('Finite depth 60 mm',f'Finite depth {depth:g} mm').replace('y = −30 to +30 mm',f'y = −{depth/2:g} to +{depth/2:g} mm')
    html=html.replace('Iron yoke · 60 × 60 × 5 mm',f'Iron yoke · {sx:g} × {depth:g} × {sz:g} mm')
    html=html.replace('Ellipse 10 × 2 mm at y = 0',f'Ellipse {2*ax:g} × {2*az:g} mm at y = {cy:g}').replace('(0, 0, 18) mm',f'({cx:g}, {cy:g}, {cz:g}) mm')
    html=html.replace('2.287 mm',f'{min(scene["inner_yoke_gaps_mm"]):.3f} mm').replace('1.581 mm',f'{scene["minimum_inner_clearance_mm"]:.3f} mm')
    html=html.replace('<th>ANGLE</th>','<th>BODY θ</th>').replace('Drag to rotate · scroll to zoom','Drag / arrow keys: rotate · scroll: zoom')
    html=html.replace('__ROWS__',rows).replace('__RENDERER__',script).replace('__SCENE__',json.dumps(scene).replace('</','<\\/'))
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(html,encoding='utf-8');return output
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--scene',type=Path,default=ROOT/'viewer/scene.json');ap.add_argument('--output',type=Path,default=ROOT/'viewer/geometry_depthbuffer.html');a=ap.parse_args()
    print(export_viewer(json.loads(a.scene.read_text()),a.output))
if __name__=='__main__':main()
