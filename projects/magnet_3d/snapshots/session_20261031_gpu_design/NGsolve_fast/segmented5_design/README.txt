Five-segment magnet design / Deer RTX 5090
=========================================
Run: runs/opt_segment5_ellipsoid_20261031_v1
GPU source: runs/reuse_accel_20261030_v1 (explicit gpu-assembly forward/adjoint).
Previous design: runs/opt_segment3_ellipsoid_20261031_v1, preserved in full.

Geometry and initialization
---------------------------
18 original inner bars become 90 pieces; the two outer 20x20x60 mm magnets
remain unsplit. 92 magnets total plus one steel yoke. Each inner piece is
11.2 mm long, with four 1 mm gaps in a 60 mm total envelope.
Exact y intervals (mm): [-30,-18.8],[-17.8,-6.6],[-5.6,5.6],
[6.6,17.8],[18.8,30]. Segment centers: -24.4,-12.2,0,12.2,24.4 mm.
Original x-z centers, cross sections, N40 law, strengths and steel law retained.

28 variables: [pair1_center,pair1_near,pair1_outer,...,pair9_center,
pair9_near,pair9_outer,main_alpha]. Front/back share the same global angle;
left/right use opposite signs. Geometry and magnetization rotate together.
All three copies retain the original D05 inner bounds, not recentered bounds.
Main alpha retains the previous coupled motion and bounds 7..26.74368395 deg.

Initial mapping uses the old material at each new segment's CENTER:
new center <- old center; new near pair <- old ends; new outer pair <- old ends.
This preserves feasible old cross sections and original angle bounds.
It is not an exact field/shape transplant: each near segment [6.6,17.8] crosses
the old central end at 9.6666667 and old axial gap [9.6666667,10.6666667] mm.
Its center 12.2 mm lies inside the old end magnet. All 28 variables can then vary.

Inner magnetic volume: 20,532 -> 19,824 mm^3 (56/58; decrease 3.448275862%).
Total magnet volume including the unchanged outer pair: 68,532 -> 67,824 mm^3.
Comparisons are NOT solely a change in degrees of freedom.

Objective and constraints
-------------------------
Same uniform-volume ellipsoid full dimensions x/y/z=15/10/3 mm at (0,0,35) mm.
For magnitude |B|, volume mean mu and 3D affine fitted gradient g:
J = volume_mean((|B|-mu-g.dot(r-r0))^2)/mu^2
    + 4.562227340614752e-5 * dot(g,g)/(1 T/m)^2.
Lambda is exactly retained from the THREE-segment study, not recalibrated.
1 T/m is a soft target. Hard mean >=28 mT, noncontact clearance >=0.5 mm,
yoke remaining thickness >=3 mm. Original intended main/yoke contact retained.
Three representative slab constraints (621) cover same-slab pairs; all 4,275
actual inner/prior-solid prism distances are also checked when building a case.
Cross-slab axial clearance is fixed at least 1 mm, independent of x-z angles.
The volume objective file is byte-identical to the validated three-segment file.
Inherited old 2D documentary template fields are inactive; active objective is
optimization_objective and ROI shape/center_xyz_mm/full_dimensions_xyz_mm.

Numerics and validation
-----------------------
p4, mesh scale1.3, outer box +-480 mm, unchanged Newton tolerance <1e-12.
One worker, 8 NGSolve threads, BLAS1; lightweight checks use one thread.
FP64 GPU assembly, native GPU CG/BDDC/cuDSS and persistent state reuse.
No installation, rebuild, Git operation or cloud compute is used.
Static checks: interval lengths, symmetry/28 mappings, volumes, original bounds,
3D separated/overlapping prism tests and constraint directional derivatives.
Changed geometry: all28 residual derivatives; six nonlinear Taylor solves in
two directions (new near variable and mixed28). GPU/CPU tangent and observation
consistency checks use the same initial mesh. No broad acceleration benchmark.

SLSQP budget30 iterations, unchanged ftol and stagnation policy, best feasible
retained. No automatic extension or claim of global optimality/strict KKT.
Final checks: fresh cold p4, independent p5, outer +-960 mm, refined ROI147456
points vs49152. Stock CPU assembly/BDDC construction + GPU CG; reuse disabled.
Predeclared p5-vs-p4 limits: relativeJ<0.5%, mean<0.05mT, g-norm<0.005T/m.
Outer limits: relativeJ<1%, mean<0.1mT, g-norm<0.01T/m. Failures are preserved.
Cold-vs-selected metrics must also satisfy the p5 limits; if the meshes match,
the strict potential-relative-error <1e-9 and ROI component error <1e-10 T
checks additionally apply. Mesh equality is recorded rather than assumed.

Reproduce in a NEW unique run only (explicit execution required)
----------------------------------------------------------------
python -B tools/prepare_setup_optimization.py --prepare UNIQUE --source-name reuse_accel_20261030_v1 --setup-backend gpu-assembly --adjoint-setup-backend gpu-assembly
python -B segmented5_design/configure_run.py UNIQUE
python -B segmented5_design/validate_static.py --name UNIQUE

In WSL, using the prepared wrapper:
bash runs/UNIQUE/linux_python.sh segmented5_design/run_study.py --name UNIQUE --stage initial
bash runs/UNIQUE/linux_python.sh segmented5_design/run_study.py --name UNIQUE --stage baseline
bash runs/UNIQUE/linux_python.sh segmented5_design/validate_gradient.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_design/run_study.py --name UNIQUE --stage optimize
bash runs/UNIQUE/linux_python.sh segmented5_design/finalize.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_design/render_geometry.py --name UNIQUE

Finally on Windows:
python -B segmented5_design/report_run.py --name UNIQUE

Windows marker LastWriteTimeUtc differences are authoritative wall times.
All numerical histories and selected/best feasible data remain inside the run.
comparison_3_vs_5.csv uses p4 and the same ROI/objective for both initial/final
designs; p5 is separate. Figures use matched initial/final color scales.
3D rendering uses exact saved prism vertices with per-pixel depth buffering;
the supplementary view explicitly hides the yoke and outer magnets only.
Library upload troubleshooting is outside this calculation's scope.
