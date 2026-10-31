Segmented inner magnets / volume-ROI design study (Deer RTX 5090)
================================================================

Current run: runs/opt_segment3_ellipsoid_20261031_v1
Preserved implementation source: runs/reuse_accel_20261030_v1
Initial angles: runs/opt_reuse_gpu_20261030_v1/results/best_feasible.json

Authorized model
----------------
The 18 original inner magnets become 54 prisms. Each has length 58/3 mm;
the two axial gaps are exactly 1 mm and the total envelope stays 60 mm.
The central interval is [-29/3,29/3] mm. End intervals are [-30,-32/3]
and [32/3,30] mm. The outer pair remains 20 x 20 x 60 mm.
The original 5 x 5 and 3 x 3 mm inner cross sections and center positions remain.
56 magnets total; strength=1 throughout. N40 and original nonlinear steel law.

Variables: [pair1_center,pair1_ends,...,pair9_center,pair9_ends,main_alpha].
Right angle=+theta, left=-theta. Front and back have the same global x-z angle.
Bodies and magnetization rotate together around the y direction.
The main angle retains its coupled position/magnetization/yoke-cut geometry.
Both copies of each inner bound retain the ORIGINAL D05 initial angle +/- pi;
the bounds are not recentered on the adopted design. Main: 7 to 26.74368395 degrees
(the upper bound in radians is asin(0.45)).

ROI: uniform-volume ellipsoid, full dimensions x/y/z=15/10/3 mm,
center (0,0,35) mm. 24 radial x32 polar x64 azimuthal points =49,152 samples.
Radial weights include r^2. A 147,456-point rule verifies sampling convergence.
The objective uses the magnitude |B|, its volume mean mu, and the full 3D
least-squares affine gradient g (T/m):
  D = volume_mean((|B|-mu-g.dot(position-center))^2)/mu^2
  J = D + lambda * dot(g,g)/(1 T/m)^2
The gradient target is SOFT. Fields above 1 T/m are not rejected.
lambda is fixed after the first converged field: lambda=D_initial.
Thus a gradient of 1 T/m costs the same as the initial detrended variance.
The run's output/initial_evaluation_and_weight.json is authoritative.

The old template's 2D ROI documentary keys (e.g. slope_weight=0.4) are inherited
metadata, not active parameters. config/geometry_template.json:
  ROI.shape / center_xyz_mm / full_dimensions_xyz_mm / volume_quadrature
  optimization_objective.gradient_weight / gradient_reference_T_m
and case3d.json objective are the active definitions. No 0.4 slope term is used.
objective_score_ppm = sqrt(J)*1e6 is a COMPOSITE score, not a field RMS.
Report total_RMS_ppm and residual_RMS_ppm for physical field inhomogeneity.

Hard requirements: mean >=28 mT, noncontact 3D gap >=0.5 mm, yoke remaining
thickness >=3 mm. The main-yoke intentional contact is retained. Axial gaps
are fixed >=1 mm; constraints need only the two distinct slab geometries.
The full 1,593 prism-pair distances are also checked when constructing a case.

Implementation and acceptance
-----------------------------
Geometry, 19-variable constraints, volume observation, its analytic state
derivative, and material/shape motion were extended inside the new run only.
Original GPU numerical libraries are reused without rebuild/install.
Forward and adjoint use gpu-assembly, cuDSS, native FP64 CSR and GPU CG.
The final adjoint tangent/numerical factors are refreshed at the converged phi.
No precision relaxation: p4/scale1.3/extent480, Newton <1e-12, original CG checks.
One worker, 8 NGSolve threads, BLAS1. No EC2 profile or cloud job.
New math checks: volume moments; objective derivative; all 19 residual shape
derivatives; native CPU vs GPU tangent action; two directions x3 nonlinear
Taylor perturbations (independent middle segment and mixed 19-variable direction).
Optimization starts only after validation/segmented_gradient_validation.json passes.
SLSQP: maximum30 iterations, ftol1e-5; original <0.1% improvement over five
callback intervals stagnation stop. Best feasible result is always retained.
No automatic second 10-iteration phase. No global/KKT certification.

Independent final checks: unchanged selected angles, new cold field with
original CPU assembly/BDDC construction + GPU CG, residual reuse disabled;
p5 and extent960 checks, refined volume sampling. See independent_checks/results.json.
Predeclared p5-vs-p4 sensitivity limits: relativeJ<0.5%, mean difference<0.05 mT,
gradient-norm difference<0.005 T/m; outer: <1%, <0.1 mT, <0.01 T/m.

Reproduction (explicit execution only)
-------------------------------------
From project root, with a UNIQUE name:
python -B tools/prepare_setup_optimization.py --prepare UNIQUE --source-name reuse_accel_20261030_v1 --setup-backend gpu-assembly --adjoint-setup-backend gpu-assembly
python -B segmented_design/configure_run.py UNIQUE

Then, in WSL, use the new run wrapper for each command:
bash runs/UNIQUE/linux_python.sh segmented_design/run_study.py --name UNIQUE --stage initial
bash runs/UNIQUE/linux_python.sh segmented_design/run_study.py --name UNIQUE --stage weight
bash runs/UNIQUE/linux_python.sh segmented_design/validate_gradient.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented_design/run_study.py --name UNIQUE --stage optimize
bash runs/UNIQUE/linux_python.sh segmented_design/finalize.py --name UNIQUE

Finally, from Windows Python, audit saved results and write the concise report:
python -B segmented_design/report_run.py --name UNIQUE

Existing results are not overwritten. Review failure.json/logs on any failure;
never interpret a heartbeat as numerical convergence. Timing markers live in
validation/stage_*.begin/.end and independent_checks/validation.begin/.end.
Use their Windows LastWriteTimeUtc differences; WSL clocks are diagnostic.

The compiled plugins depend on the existing NGSolve6.2.2608 wheel ABI and
the validated Python3.11/CUDA12.9/cuDSS1.0.0.35 environment. They are not a
portable arbitrary-model GPU backend. No installed environment was modified.
