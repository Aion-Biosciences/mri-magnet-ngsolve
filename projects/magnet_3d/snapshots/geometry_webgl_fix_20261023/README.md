# Corrected A60 finite-depth geometry display

The false occlusion in the original `Actual rotated solids` figure is repaired. Seven opaque WebGL2 views were rendered and checked. The original image, calculation geometry, mesh and results are preserved. No field solve, mesh generation, package installation, repository edit or push was performed.

## View the result

- [Default view](figures/geometry_corrected_default.png)
- [Opposite view](figures/geometry_corrected_opposite.png)
- [Original and seven corrected views](figures/geometry_views_QA.png)
- [Interactive local viewer](viewer/geometry_depthbuffer.html): open directly in a WebGL2-capable browser. Preset buttons and arrow keys rotate; the wheel zooms; pointer drag is implemented.
- [Preserved original](original/geometry_3d_legacy.png)

The HTML is self-contained, with no CDN, downloaded libraries or network requests. All six magnets, the iron yoke, magnetization arrows, millimetre axes and the ROI ellipse are retained. The ellipse is the single cross-section at y=0, centered at (x,z)=(0,18) mm with full width 10 mm and full thickness 2 mm. It does not define a 3D objective volume. Body rotation and magnetization direction are distinct quantities in the legend; main magnet bodies remain axis-aligned.

## Why the figure changed

The original plot uses a separate semi-transparent mplot3d collection for each solid (`alpha=.6`). Its sorted faces incorrectly put the yoke over near-end portions of the inner magnets. The new renderer uses opaque triangles, a real 24-bit depth buffer, depth testing and depth writes, with blending disabled. No transparent mode is supplied. The physical coordinates and equal orthographic scale are unchanged.

The existing Python environment did not contain PyVista/VTK or Python OpenGL packages. An existing Chrome installation supplied WebGL2 without installing software. Its graphics backend was ANGLE / RTX5090 / Direct3D11; this is graphics rendering, not GPU FEM.

## Geometry and occlusion checks

The audit rebuilt only the seven CAD prisms and read the saved mesh. It did not generate a mesh or solve a field. See [geometry_audit.json](results/geometry_audit.json).

| Check | Result |
|---|---:|
| Render vertices versus calculation OCC transforms | maximum 5.62e-15 mm |
| Saved-mesh vertices outside the corresponding solid | maximum 6.53e-14 mm |
| Saved material volume versus exact prism volume | maximum relative difference 2.07e-14 |
| Unintended interior overlaps in 21 solid pairs | 0 |
| Minimum inner-magnet clearance to another solid | 1.580741 mm |
| Inner-magnet clearance below the ROI's lower z=17 mm | 7.947942 mm |

The main magnets intentionally contact the yoke. Inner-magnet/yoke vertical gaps, left to right, are 2.898350, 2.295161, 2.286783 and 2.958303 mm. The image defect therefore does not indicate a collision in the calculation geometry.

For default, opposite, front, back, left, right and top views, an offscreen solid-ID framebuffer was tested against independent CPU ray/triangle intersections. Near-edge samples are excluded to avoid conflating rasterization conventions with an occlusion error. Labels, outlines and magnetization arrows are annotations and are not included in this solid-pass test.

- 21,964 sampled pixels: **0 wrong visible-solid IDs**.
- Reversing solid draw order: **0 changed pixels in all seven views**.
- 24-bit depth, depth testing enabled, blending disabled in every capture.
- Preset-button, keyboard rotation and wheel zoom checks passed in every view.
- Default, opposite and front PNGs were displayed individually; the contact sheet was displayed and inspected across all seven views. The false grey covering of the foreground inner magnets is absent.
- Pointer dragging has a handler but was not physically exercised by the automated interaction test. These are sampled and visual checks, not an exhaustive proof over every camera angle or browser.
- Eight source/copy SHA256 pairs remained unchanged. See [provenance.json](provenance.json) and [graphics_QA_summary.json](results/graphics_QA_summary.json).

## Reuse from scientific plotting code

`code/depth_renderer.js` implements the depth renderer. `code/export_viewer.py` embeds a scene and the renderer into one portable HTML file. Neither requires NGSolve to view an existing scene.

`code/geometry_view_adapter.py` accepts the existing 3D plot's `plan=layout(...)` result and saved magnetization directions. Its generated prism vertices and triangles were checked against all seven solids in this scene. Example after loading the same saved run:

```python
from geometry_view_adapter import export_geometry_view

export_geometry_view(
    plan,
    model["geometry"]["directions_xyz"],
    model["geometry"]["depth_mm"],
    new_output_dir / "geometry_depthbuffer.html",
    source_run=run_name,
)
```

Place the adapter, exporter and JavaScript module together on the import path. Use a new output directory. The frozen original plotting script was not edited; the adapter is ready for its geometry presentation block or a new plotting entry point. Other field plots and the original report were not revised.

The validated camera/axis framing is specific to this A60 apparatus and 60 mm extrusion. The adapter rejects a different depth. Review framing, bounds and geometry QA before using different apparatus dimensions; it is not a general CAD viewer. Geometry and magnetization must always come from the same saved case.

## Reproduce the saved graphics

From this independent case directory, using the existing environment:

```powershell
$py = 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe'
& $py -B -u -X utf8 .\code\export_viewer.py
& $py -B -u -X utf8 .\code\capture_views.py --views default opposite front back left right top
& $py -B -u -X utf8 .\code\finish_qa.py
```

The exporter uses `viewer/scene.json`. Captures use existing Chrome and separate profiles under `browser_profiles/`; they do not disable browser security or alter an existing profile. In the managed execution environment, browser launch required formal execution approval. Follow that approval mechanism rather than changing policies or sandbox flags. `finish_qa.py` also verifies source hashes, so the original local paths in `provenance.json` must still exist. Viewing the HTML does not need those source paths.

The portable package contains the renderer, scene, corrected PNGs, original PNG, small source/config copies, documentation and QA records. Raw mesh and browser runtime profiles are deliberately excluded. The original mesh remains preserved locally and identified by SHA256. Runtime stderr/DOM captures are retained locally outside the lightweight package.

## Execution and delivery status

An initial formal Chrome launch was denied before execution because an earlier stop instruction was applied. After the user clarified the later figure-repair authorization, the same operation was formally retried once, approved and completed. The historical denial record is preserved in `results/render_blocker.json`; the current resolved status is in `results/render_status.json`.

Local delivery is complete. A single formal Library batch-save attempt for the default and opposite PNGs failed before upload preparation with:

```text
library upload failed: hosted apps tools/list request failed: DNS
```

No `library_file_id` was returned and neither PNG was attached. No further retry or alternate transfer route was used. See `results/library_status.json`. The PDF was not regenerated, revised or independently redisplayed in this graphics-only repair.

Reference behavior: [WebGL depth testing](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/enable), [Chrome Headless](https://developer.chrome.com/docs/automation-and-testing/headless).