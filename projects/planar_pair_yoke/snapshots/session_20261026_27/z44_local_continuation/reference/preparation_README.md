# 42 inner magnets: fixed-ROI first-stage homogeneity preparation

Prepared on 2026-10-26. **No FEM evaluation, FEM sensitivity validation, or optimizer run has been performed in this folder.** The parent is awaiting the user's interpretation of “ROI 44 mm.” This is a preparation folder, not a completed numerical result.

## Coordinate decision still pending

The model origin is the top plane of the yoke, z = 0 mm. The highest magnet surface is z = 27 mm. The two interpretations are therefore:

| Interpretation | Fixed ellipse center (x,z), mm | Height above magnet top, mm |
|---|---:|---:|
| Absolute model height 44 mm | (0,44) | 17 |
| 44 mm above magnet top, as in the recent 3D volume graph | (0,71) | 44 |

Neither interpretation is selected. `config/case.json` contains a null ROI height and false execution-release flags. `HomogeneityEngine` rejects an unresolved center before constructing the FEM evaluator. The algebra tests at both possible coordinates do not constitute field evaluations or an implicit coordinate choice.

## Verified sources

The geometry, materials, reduced magnetization mapping, mesh and converged state come from the saved 42-inner-magnet run:

`../A80_main20x20_out15_wedges_yoke12_42inner_sym21_stationary_height43_upper90_20261025_080013`

The original fixed-ellipse homogeneity formulation was checked against:

`../A60_four_inner3_outer2_inner_original_z7p5_ROI10x2_strength300_opt30_20261022/code/objective.py`

That earlier study had four independent magnets and eight variables, with an absolute ROI center (0,18) mm. It supplies the objective definition, not the geometry or variable count for the new run.

The latest 42-magnet source was itself a fixed-body first-stage calculation, but its objective was stationary-point height maximization. Its 43 variables comprised 42 reduced magnetization components and one height. Its final reference ellipse at z = 90 mm had center |B| = 7.9370985 mT, mean |B| = 7.9676029 mT and CV = 4028.0586 ppm. Those numbers are saved source results; they are not the initial values at either new ROI height.

The source case's legacy ROI center (0,18) mm was explicitly inactive metadata: that run evaluated a reference ellipse at the candidate stationary height. This preparation replaces it with an active fixed-ROI objective and an unresolved center.

Source copies and SHA256 values are in `config/source_manifest.json`. The 17 source files remained unchanged during preparation. The large mesh and solution remain at their original locations and are read-only dependencies, not copied or newly backed up here.

## Fixed geometry and variables

- 42 inner magnets: 3 by 3 mm squares, fixed centers, bodies aligned to the x-z axes. Full-domain planar 2D FEM with infinite depth.
- Thirty magnets occupy six columns x = +/-49/3, +/-11.75, +/-43/6 mm at each of z = 3, 7.5, 12, 16.5, 21 mm. Four additional magnets have x = +/-125/6 mm at z = 16.5 and 21 mm. Eight top magnets have z = 25.5 mm at the preceding six columns plus x = +/-125/6 mm.
- Main magnets remain 20 by 20 mm, rotated outward by 15 degrees about (-40,0) and (40,0) mm. Their fixed magnetic angles are 105 and 255 degrees. There are exactly two main magnets.
- The yoke base is x = -40..40 mm, z = -12..0 mm; the same-steel wedges below the tilted main magnets remain connected to it. Actual main-magnet horizontal extent is about +/-45.1764 mm.
- Minimum clearance involving inner magnets is 0.9469752743 mm.
- Preserve the latest 21 left/right pairs: Mx(-x,z) = Mx(x,z), Mz(-x,z) = -Mz(x,z), equal pair strengths. Do not impose relations between different rows or columns, or average away numerical asymmetry.
- **42 optimization variables:** 21 pair directions and 21 pair strengths, with the ROI height fixed. Angle zero is +x and positive angles rotate toward +z. For a pair, left angle is minus right angle modulo 360 degrees.
- The implementation uses qx = s cos(theta), qz = s sin(theta) for the right member of each pair, with 21 disk constraints qx^2 + qz^2 <= 9. This represents exactly the same s in [0,3] and arbitrary directions, avoiding an undefined direction sensitivity at s = 0. It is not 84 independent magnetization variables.
- No point-gradient equalities, stationary-point constraint, field-strength lower bound, shape rotation or magnet-position variables are included.

The inherited `physical_depth_mm=60` metadata is not an active finite-depth model. This task is 2D infinite depth and does not inherit the separate 80 mm 3D extrusion.

## Objective and ROI

For the fixed 10 mm wide by 2 mm thick ellipse, let b = |B|, mu = sum(w*b), and sum(w) = 1. The objective is:

`J = sum(w * (b - mu)^2) / mu^2`

The reported RMS/CV is `1e6 * sqrt(J)` ppm. No fitted constant other than the actual area mean, and no linear spatial trend, is removed. In particular, a linear field gradient contributes to the objective. Center-normalized ppm, p2p and center field are separate diagnostics, not the optimized RMS definition.

Quadrature is uniform physical area: 100 Gauss points in squared radius and 400 uniform azimuths, or 40,000 weighted points. This is not a uniform-radius or unweighted nodal average. A zero, non-finite or numerically underflowing mean is detected; the denominator is not silently clipped. A zero |B| quadrature point makes the chosen norm derivative undefined and is reported.

## Materials and numerical baseline

N40 uses recoil relative permeability 1.05 and Hc = 969969 A/m, corresponding to Br = 1.2798439435 T. Inner strengths are absolute multipliers of that baseline source. Main multipliers stay one. At zero strength the inner material region and its permeability remain, while its source is zero. Strength up to three is a virtual magnetization model, not a claim that such N40 magnets can be manufactured.

Steel is the unchanged provisional published 45# steel `ma2015` table, with monotone PCHIP H(B), last tabulated B = 1.91 T and `vacuum_c1` continuation over a 0.05 T transition. The table source is Table 3, page 3602, https://www.extrica.com/article/16015/pdf . The continuation approaches vacuum differential permeability; it is not measured material identification. Final validation must report out-of-table sample counts and maxima.

Reuse the source p3 mesh only after verifying its identity. Baseline exterior half-width is 960 mm; final exterior sensitivity uses 1920 mm. The saved base space has 676060 DOF. Newton uses the consistent material tangent, sparse Cholesky, relative residual tolerance 2e-14 and at most 55 updates. Resource policy is sequential execution, one NGSolve/BLAS thread and BELOW_NORMAL priority.

The source refined the central x = +/-1.6 mm strip through z = 10..91 mm. Both candidate ROIs extend to x = +/-5 mm, so centerline resolution alone does not certify whole-ellipse objective accuracy. Quadrature and mesh checks are still required.

## Initialization and prepared code

Initial magnetizations are the exact 42 reduced components in the source `results/optimizer_result.json -> best_feasible -> components_xz`, also checked against its `checkpoints/best.json`. They are not the older seed from the source configuration. Initial pair strengths range from 1.7261455994 to 2.9927882367. Exact components and reconstructed angles/strengths are saved in `config/initialization.json` and `config/case.json`.

The compatible source `results/final_cold_base.sol` can initialize the unchanged geometry and mesh. The ROI point-location cache must be rebuilt for the confirmed new center. Final independent validation starts from zero.

`code/homogeneity_engine.py` adds the fixed-ROI objective to the copied source engine. It reuses one consistent Jacobian factorization for 42 reduced source tangent equations, each including both members of its mirror pair, and differentiates the norm and mean normalization. This code is prepared but has not yet passed a new FEM directional-derivative test. It does not call the stationary-height approximation. There is deliberately no optimizer launch script while the height is pending.

## Completed lightweight checks

`results/preparation_tests.json` records the completed non-FEM checks:

- 45 solid regions: 42 inner magnets, two main magnets and one connected steel region; geometry and minimum clearance checked.
- 21-pair expansion has shape 84 by 42, rank 42, correct reflection signs and chain rule.
- Disk-constraint Jacobian versus directional central difference: maximum absolute difference 1.75e-10.
- Both potential ROI coordinates retain correct area moments and 40,000 weights.
- A synthetic linear field gives 5000 ppm RMS, confirming that no first-order trend is removed.
- Scalar objective derivative versus central difference differs by about 2.26e-14 in the synthetic test. This is an algebra test, not FEM-gradient validation.
- Zero mean raises explicitly. Copied sources retain their SHA256 values. Python sources parse successfully.

To repeat the small preparation test on Deer, from this folder:

```powershell
& 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe' -B -X utf8 '.\code\test_preparation.py'
```

This test writes only its local test JSON. Do not rerun `code/prepare.py`; it created this unique folder's initial copies/configuration.

## Next steps after coordinate clarification

1. Record the parent-provided coordinate choice, set the fixed ROI center, and explicitly release the evaluator. No numerical run is allowed before that.
2. Verify the source mesh/state identity and evaluate the unchanged latest magnetization at the new ROI. Record initial center field, mean, RMS/CV, p2p, nonlinear residual and timing.
3. Check the new objective's implicit sensitivities with a representative mixed source direction, central differences and a Taylor test. Check quadrature stability before using the gradient for optimization.
4. Finish and run the bounded optimizer with analytic objective/constraint derivatives. The prepared choice is SLSQP for 21 smooth source disks; this differs from the old four-magnet angle/strength L-BFGS-B driver but preserves the physical feasible set. Proposed limits are at most 30 accepted iterations and the inherited 45 minute guard, with safe evaluation-boundary stopping, flushed status/history and feasible best checkpoints. A normal convergence report must be distinguished from iteration/time limits.
5. Validate the selected best candidate with an independent cold solve, whole-ROI mesh/integration checks and exterior-boundary sensitivity. Record B-H extrapolation samples, magnetic strengths, center field and symmetry errors.
6. Save initial/final magnetic configurations, absolute |B| and separate center-normalized ppm maps, objective history, comparison tables and the actual measured costs. No push or external compute is authorized here.

There is no new runtime measurement or trustworthy 30-iteration estimate yet. The first objective/gradient evaluations will provide that estimate. Coordinate clarification is pending; no permission denial or numerical failure has occurred in this preparation.
