# Depth 62 mm, three independent outer angles, bottom-connected slits

This is the authorized successor of the continuous-yoke study. The user stopped
the old verification on 2026-11-01 at 15:27:54 UTC and requested local 1 mm slits
while retaining the bottom steel. The new run is
`runs/opt_outer3_slit_depth62_z36_20261101_v1`.

Four local cutouts occupy the two outer-magnet gaps, on both chamfered sides:
`y=[-11,-10]` and `[10,11]` mm. The floor is `z=-9` mm and the bottom is `z=-12`
mm, leaving 3 mm continuously connected steel. The central flat-top yoke remains.
The inner slit edge follows `abs(x)=40-20*cos(alpha)` at each contact endpoint
and interpolates linearly across the gap. There is no sloped upper connection
between different outer angles. The yoke is one fused CAD solid.

Inner27/outer3 variables,96 magnets,depth62,ROI full xyz15x10x3 centered z36,
fixed lambda4.562227340614752e-5,materials,bounds and solver accuracy are unchanged.
Initial angles come from the validated depth60/z36 model, not either stopped
continuous-yoke candidate. The slit floor at -9 corresponds to the original
maximum outer angle and 3 mm minimum thickness. At that angle its depth vanishes
at the outermost edge; geometry extrema and final motion are checked explicitly.

`inputs_2d/material_law.py` is an essential runtime steel-law dependency despite
its historical directory name; it is included with each run's archived code.

`prepare.py` creates a new managed run and preserves old hashes. `implement_slit.py`
edits only the new run's design/CAD/motion definitions. `validate_static.py` and
`validate_geometry.py` check dimensions,materials,motion,CAD topology,mirror
symmetry,volume,contacts and slit air. `export_surface.py` and
`render_slit_detail.py` draw the actual fused CAD surface.

Numerical order: initial -> baseline/ROI -> six outer-angle Taylor fields ->
optimization (maximum30) -> independent cold/p5/outer/ROI checks. Use
`execute_condition.py --name <run>` with the run's existing `linux_python.sh`.
Production is one worker/NGSolve8/BLAS1; geometry smoke checks use one NGSolve
thread. No install or cloud resource is required. Existing-stage guards prevent
overwriting evidence. Prepare a unique run for reproduction, copy the active
configuration and initial provenance, and update hardcoded helper paths before
execution. Never run writers inside Git snapshots.

After numerical completion, run `audit_final_geometry.py`, `export_surface.py`,
`render_geometry.py --name <run>`, `render_slit_detail.py`; actually inspect images.
Then run `check_job_completion.py`, Windows `report_run.py`, `complete_local.py
--images-reviewed`, and `build_report.py`. Archive only after these gates.

Old continuous-yoke v1 is invalid due to a mirrored-face diagonal defect. Oldv2
fixed that geometry, but stopped at a numerical symmetry guard and had its outer
verification interrupted by the user. Its best field and cold/p5 results remain
preserved. Neither old result is conflated with this slit study. An unchanged
1e-12 coarse-matrix symmetry guard remains; no failure is hidden by symmetrizing
or relaxing it. Machining and mechanical strength are not certified.
