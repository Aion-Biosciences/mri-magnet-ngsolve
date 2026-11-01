# Depth62: five inner segments and three independently rotated outer segments

Authorized run: `runs/opt_outer3_depth62_z36_20261101_v2`.
Baseline preserved: `runs/opt_shift3mm_depth60_z36_20261101_v1`.

## Fixed conditions

- Inner magnets: 60 pieces with 5 x 5 mm cross section and 30 pieces with 3 x 3 mm cross section. The latter retain the previously applied +z 2 mm center shift. All other x-z centers are unchanged.
- Inner depth intervals (mm): [-31,-19.8], [-18.3,-7.1], [-5.6,5.6], [7.1,18.3], [19.8,31]. Each length is 11.2 mm; four gaps are 1.5 mm.
- Outer magnets: three 20 x 20 x 20 mm cubes per side, six total. Depth intervals (mm): [-31,-11], [-10,10], [11,31]. The two gaps are 1 mm.
- 30 angular variables: inner 9 left-right pairs x 3 front/back groups, then independent outer front, center and back angles. Left-right symmetry is retained. No equality constraint is imposed between the outer front and back angles. The full model therefore is not constrained to front-back symmetry.
- Rotation remains about the y direction. Each outer angle couples rigid body geometry, magnetization, x-z position and the corresponding yoke contact profile. It is not magnetization-only rotation.
- Yoke: width 80 mm, central thickness 12 mm, depth 62 mm; one connected steel material. Three constant 20 mm profiles are connected across the two 1 mm gaps with continuous, piecewise-planar triangular surfaces. A conforming tetrahedral partition represents these connections; its internal interfaces do not represent physical air gaps.
- Full ellipsoid diameters xyz = 15 x 10 x 3 mm, center (0,0,36) mm. The central yoke upper surface defines z=0.
- N40 parameters and nonlinear provisional steel law are inherited unchanged: Br = 1.279843943536132 T, relative magnet permeability 1.05, magnet strength multiplier 1; steel ma2015 / vacuum_c1. This is not a measured material characterization of the manufactured yoke.
- Objective: volume mean squared detrended |B| residual divided by mean(|B|)^2, plus 4.562227340614752e-5 times the squared magnitude of the 3D fitted gradient divided by (1 T/m)^2. The gradient target is soft. The weight is not recalibrated.
- Mean |B| >= 28 mT; noncontact gap >= 0.5 mm; yoke remaining thickness >= 3 mm. Previous inner bounds and outer bounds 7 to 26.74368395040301 degrees are retained.

## Initialization and geometry verification

The baseline's validated final inner27 angles initialize this run. Its outer angle, 13.392341459150723 degrees, initializes all three new outer angles. No initial-angle feasibility repair was required.

`validation/geometry_static.json` verifies all 4,650 noncontact pairs (4,560 magnet pairs plus 90 inner-yoke certificates), exact initial minimum gap, dimensions, objective, materials and unchanged critical numerical code. The six intended outer-yoke contacts are excluded from the noncontact rule. Inner-yoke distance has a rigorous inactive lower bound from yoke z <= 0 and the inner magnets' minimum possible height. Actual magnet-pair distances determine the initial global minimum.

`validation/geometry_mesh.json` records initial equal-angle and unequal-outer-angle mesh volume tests and analytic versus finite-difference solid motion. It also exercises shared-node compatibility and fixed ROI nodes. Connection tetrahedra are checked at extreme neighboring outer-angle combinations for positive relative Jacobians. These numerical geometry checks do not certify manufacturability.

The first mesh-only validation attempt passed meshing but failed because the test did not provide ROI elements to a production assertion. The test was corrected to provide a central ROI element; no production threshold or assertion was changed. The attempt disposition is retained in `validation/geometry_mesh_attempt1`.

## Execution and evidence

The isolated run was created with `tools.prepare_setup_optimization.prepare`, which uses the project's run preparation mechanism. Do not rerun `prepare.py` over an existing run.

From Windows PowerShell, the authorized sequential pipeline is:

```powershell
wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/dev/NGsolve_fast/runs/opt_outer3_depth62_z36_20261101_v2/linux_python.sh /mnt/c/dev/NGsolve_fast/outer3_depth62_z36_design_v2/execute_condition.py --name opt_outer3_depth62_z36_20261101_v2
```

Stages: initial field, volume ROI quadrature assessment, gradient validation, at most 30 SLSQP iterations, independent cold/p5/expanded-boundary solves, figures. A failed stage halts the pipeline; existing results are not automatically overwritten. Numerical progress is recorded in stage and solver JSON files separately from heartbeat.

New sensitivity validation covers all three outer angles separately, including coupled body/Br/yoke motion, and a mixed 30-variable direction. It uses independently converged perturbation fields in addition to residual and state derivatives and GPU/CPU tangent action comparisons. The unchanged relative symmetry guard remains 1e-12; failures must retain diagnostics and must not become adopted unconverged candidates.

Independent cold solves use stock CPU assembly with GPU linear solves and no residual reuse. Polynomial order 5, expanded outer boundary and finer volume ROI quadrature are separate checks. Reported matched initial/final metrics use p4; p5 metrics are retained separately.

Final evidence is written to the run's `output/FINAL_SUMMARY.json`, `output/comparison.csv`, `output/angles.csv`, `independent_checks/results.json` and `validation/final_audit.json`. Images require actual visual review before `complete_local.py --images-reviewed` is used. Termination must distinguish convergence, iteration limit and numerical failure. Neither successful SLSQP termination nor these accuracy checks certify a global optimum or strict KKT conditions.

No Git or Library upload is authorized as part of this run.

## Corrected v2 geometry

The first depth62 attempt (v1) is preserved as invalid for adoption: its unequal-angle connecting faces did not retain exact left-right mirror symmetry. Only its own verification processes were stopped. The v2 connection uses mirror-invariant vertex ranks for the boundary diagonals; `validation/yoke_symmetry.json` verifies mirrored boundary distances at extreme and unequal angles and detects the old construction as a regression. Its mesh volumes and contact-motion checks also pass. The numerical cuDSS symmetry guard is a separate unresolved issue; its threshold and solver code are unchanged.

The same authorized initial angles are used again; no v1 optimized candidate initializes v2. This repair was prepared by the original driver directory's `prepare_symmetry_repair.py`. The v2 sensitivity regression repeats all three affected outer directions with six independently converged perturbation solves (factor-four step ratio), retaining the original Taylor ratio > 8 and final relative error < 3% gates. Four residual derivatives, state derivatives and GPU/CPU tangent comparisons remain. The unchanged inner mapping is not subjected to a second full mixed-direction field sweep.
