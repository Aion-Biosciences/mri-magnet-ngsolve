# 42-inner-magnet design: fixed 3D forward evaluation, depth 80 mm

This is an independent experiment. It does not modify the 2D design or run an optimizer. The user changed the primary extrusion depth from 60 to 80 mm on 2026-10-25; all solids now occupy y = -40..40 mm. Earlier 60 mm results are preserved in the adjacent `A80_3D_depth60_fixed42_upper90_20261025_130755` folder and are only comparison data.

## Exact input and physics

- Source: `A80_main20x20_out15_wedges_yoke12_42inner_sym21_stationary_height43_upper90_20261025_080013`. Exact polygons, angles and strengths are copied into `inputs_2d/` and `config/case3d.json`. Original files are audited by SHA256 in `config/source_preservation.json`.
- Two main magnets: 20 x 20 mm cross-sections, outward 15 degree rigid rotation about the outer bottom corners (-40,0) and (40,0) mm. Magnetization angles are 105 and 255 degrees, measured from +x toward +z. The original 80 x 12 mm yoke and connected steel wedges are retained.
- All 42 small bodies are fixed axis-aligned 3 x 3 mm squares. Their saved magnetization angles and strength factors are unchanged. No position, angle, strength or geometry optimization is performed.
- Reference Br = mu0 * 1.05 * 969969 A/m = 1.279843943536132 T. Inner Br is multiplied by the saved factor; main factors are 1. Recoil permeability is 1.05, including zero-source material if present. Large strength factors are virtual magnetic sources and are not claims about purchasable N40 magnets.
- Steel uses the original `ma2015` 45# steel input, Table 3 of https://www.extrica.com/article/16015/pdf, with monotone PCHIP H(B). This published curve is not a measurement of the purchased steel lot. The table ends at 1.91 T. The unchanged `vacuum_c1` tail with transition 0.05 T is used above it. Exact source and tail formula are retained in `inputs_2d/material_law.py`.
- Full-domain H1 scalar magnetic potential: H = -grad(phi), div(B) = 0. Air: B = mu0 H. Permanent magnets: B = mu0 mur H + Br. Steel: the numerical inverse of the same isotropic H(B) law, with its consistent tangent. The inverse value/derivative checks are in `validation/material_inverse.json`; this is not a different steel curve. Potential is zero on the remote cube boundary.
- No current, hysteresis, demagnetization irreversibility, forced symmetry, GPU or MPI is introduced.

## Evaluation definitions

The primary ROI is fixed at (x,y,z) = (0,0,90) mm, an x-z ellipse with full width 10 mm and full thickness 2 mm. The exact 100 x 400 area-weighted samples from the 2D result are used for the primary comparison. Gauss quadrature in squared radius gives correct area weights; uniform radial or node averaging is not used. No linear trend is removed.

CV is standard deviation divided by the mean of the named section or volume. Center-normalized ppm always uses the named reference field. Depth profiles use the one center field at (0,0,90), not a new reference at each y. Peak-to-peak and maximum absolute deviation are distinct from CV. Elliptical-cylinder volume statistics are explicitly separate from central-section statistics. The user has not specified a final objective volume or acceptance limit. The proton +/-5 kHz band uses gamma/2pi = 42.57747892 MHz/T and is auxiliary only. It is a fixed absolute field tolerance, so its relative ppm width increases when the center field becomes weaker. Similar band fractions do not imply similar relative uniformity.

Axial stationary-point searches use z = 10..140 mm for diagnostics, not for optimization. A recovered vector-field spline is checked against raw finite differences and local 3D polynomial fits. All three gradient components, step sensitivity, signs on either side, and fitted Hessian eigenvalues are retained. A root of the z derivative alone is not certification of zero full gradient; an axial maximum can be a 3D saddle. Field-reversal cusps are excluded from smooth nonzero stationary points. The original 90 mm ROI is never silently moved to the diagnosed point.

## Files and reproducibility

- `code/forward3d.py`: cold solve, unique run folder, live log, checkpoints, memory guard and exclusive timing blocks.
- `code/analyze_saved.py`, `stationary_saved.py`, `compare_2d.py`: saved-state diagnostics only.
- `code/plot_saved.py`: scientific field/depth plots from a saved solution.
- `code/export_viewer.py`, `render_static_depth.py`: exact triangulated solids, opaque depth-buffer rendering and draw-order QA. `viewer/geometry_depthbuffer.html` is an optional local WebGL view, not a verified browser deliverable in this session.
- `code/build_report.py`: report from saved results only. `results/summary.json` identifies the adopted solution and measured limits.
- `runs/<tag>/`: independent meshes, scalar potentials, solver logs, settings, timing, Newton/CG counts and peak memory. Large raw data remain local; this folder has not been committed, pushed or backed up by Git.
- `figures/`, `report_3D_fixed42_depth80.pdf`: reviewed deliverables. `validation/` and `artifact_manifest.json`: checks and hashes.

All run paths are relative to this experiment folder. Absolute source paths in metadata are provenance only; copied input files permit a new solve elsewhere. The 2D comparison uses the copied exact sample array and verifies its hash when the original path is unavailable. No 2D state is loaded into the 3D finite element space.

Recorded solver runtime: Python 3.11.9, NGSolve 6.2.2608, NumPy 2.4.6, SciPy 1.17.1, Matplotlib 3.11.2, psutil 7.2.2, Windows 10 build 26200. PDF generation uses a separate existing runtime with ReportLab 4.4.9; Poppler is used for visual QA. This experiment did not install or alter packages.

Run these in the experiment folder with the existing NGSolve Python. Choose NEW tags; the solver intentionally refuses to overwrite an existing run directory. Heavy solves must run sequentially. The script sets NGSolve/BLAS to 1 thread and BELOW_NORMAL priority in accordance with repository instructions.

```powershell
$ngPython = 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe'
& $ngPython -B -X utf8 code\test_fixed_design.py
& $ngPython -B -X utf8 code\forward3d.py --tag reproduction_p3_L480 --order 3 --scale 1.6 --extent 480
& $ngPython -B -X utf8 code\forward3d.py --tag reproduction_p4_L480 --order 4 --scale 1.6 --extent 480 --mesh-from reproduction_p3_L480
& $ngPython -B -X utf8 code\forward3d.py --tag reproduction_p3_L960 --order 3 --scale 1.6 --extent 960
& $ngPython -B -X utf8 code\analyze_saved.py --tag reproduction_p4_L480 --full
& $ngPython -B -X utf8 code\stationary_saved.py --tag reproduction_p4_L480
& $ngPython -B -X utf8 code\compare_2d.py --tag reproduction_p4_L480
& $ngPython -B -X utf8 code\plot_saved.py --tag reproduction_p4_L480
```

Do not execute reproduction commands merely to inspect existing logs. Diagnostic output folders are also protected against accidental overwrite where appropriate. A file `stop_after_update.request` in the experiment root requests a cooperative stop after a checkpoint. It is absent for normal runs. Private memory above 24 GiB, available host memory below 3 GiB, more than 2 million DOF, failed nonlinear convergence or inconsistent linear solves trigger an explicit failure rather than a silent approximate result.

## Timing and scope

Each forward run begins with zero scalar potential, not a stored warm start. `Python_entry_total_s` includes Python imports/setup, geometry/mesh, FES, forms, nonlinear solve, checkpoint writes, basic ROI/axis evaluation and state saving. Detailed depth/volume diagnostics, plots and PDF rendering have separate timings. Tangent assembly plus BDDC refresh is one measured block; these two costs were not measured separately in this experiment. Do not add nested totals to obtain an end-to-end time.

The polynomial-degree and boundary comparisons are independent cold runs of the same physical model. The p3-to-p4 comparison uses the same geometric tetrahedral mesh to isolate enrichment of the finite element space. An independent h-refinement study for 80 mm is not claimed. A changed outer boundary also causes a new unstructured mesh, so that comparison includes remeshing differences. Residual convergence alone is not a field-discretization error estimate. The large-boundary p3 field still has unstable small-step point gradients near tetrahedron interfaces. Its local fitted axial roots agree near 95.81 mm, but a discretization-independent full raw-gradient zero is not certified. The adopted p4 point-gradient results and this remaining limit are reported separately.

## Display and transfer status

The earlier 60 mm Chrome screenshot attempt exited during Crashpad startup without creating a PNG. The browser tool then denied the local file URL by protocol/security policy. That operation was stopped; no local server, other browser, security override or indirect route was used. Instead the exact same scientific triangle geometry is rendered directly to PNG by an offline depth buffer. Default, opposite, front and top views and draw-order tests are saved; actual visual inspection is recorded separately. The HTML remains unverified.

The official Library batch helper was attempted once after visual/integrity checks. It exited before prepare/transfer with `hosted apps tools/list request failed: DNS`. No upload started and no Library ID was returned. See `validation/library_delivery.json`. No alternate transfer or retry was used. Local deliverables are complete. No Git commit/push or paid/external computation is part of this task.
