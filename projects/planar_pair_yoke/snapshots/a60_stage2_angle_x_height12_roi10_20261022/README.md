# A60 stage 2: four angles, four heights, four horizontal positions

Optimization and final validation are complete; see RESULTS.md.
This is a new case under the authorized task directory. The source eight-variable run and all older data are preserved.

## Physical case

The source is A60_stage2_angle_height8_ROI10x2_opt30_20261022, its independently cold-verified optimum.
Exact source copies and SHA-256 values are in reference/provenance.json.

Left-to-right side lengths are [5,3,3,5] mm, all the same N40 with source factor1, mur1.05 and Hc969969A/m.
Body and magnetization rotate together about each center. Angle0 is +x; positive rotation points toward +z.
Angles are periodic and independent. Positions are independent; no reflection symmetry is imposed.

Original horizontal centers are [-46/3,-43/6,43/6,46/3] mm, each allowed +/-2mm.
All heights lie within [3,7]mm based on the original z5; the bounds are not shifted around the previous optimized heights.
The main magnets remain x[-30,-20] and [20,30], z[0,10]mm, with +z and -z sources.
The yoke remains x[-30,30], z[-5,0]mm. There is no center magnet.

The fixed ellipse has center(0,18)mm, full width10mm, full thickness2mm.
The objective is J=variance(|B|)/mean(|B|)^2, with uniform physical-area weights. Reported RMSppm=sqrt(J)*1e6.
First-order slope is retained. There is no mean-field lower bound and no denominator clip.
The reference uses40,000 ellipse quadrature points; final integration checks160,000.
P2p is a sampled extreme-to-extreme range normalized by mean, and is not the optimized objective.
Center-normalized ppm plots are clearly separate from the mean-normalized objective.

The provisional ma2015/PCHIP steel law and vacuum_c1 extension are unchanged. The domain is +/-960mm, with a final +/-1920mm sensitivity check.
The formulation is planar2D infinite depth; real60mm depth end effects are excluded. No3D model or material re-identification is performed.

## Collision handling and the45-degree switch

Every actual rotated polygon must have at least0.020mm distance to another movable/fixed solid before meshing or field evaluation. Known fixed main/yoke contacts are preserved.
The20µm is a positive numerical air gap for conforming FEM, not a manufacturing allowance.
The ROI, steel, main magnets and outer boundary stay fixed.

Height coordinates use an angle-dependent conservative smooth lower envelope max(3mm,half-height+0.020mm).
Outer horizontal coordinates use the actual rotated half-width and main-magnet side clearance.
Adjacent moving pairs use separating-support normals of the two rotated squares, with a symmetric smooth upper approximation of the minimum sufficient horizontal separation.
This is angle- and position-dependent; no all-angle circle envelope restricts the whole user range.
The current smoothing sample excess over exact separation is below0.001mm over150 tested configurations, not a global bound.

The exact minimum-distance threshold can be nonsmooth when the active separating face changes, including45degrees. The exact test shows unequal left/right derivatives.
The smooth surrogate has its own derivative. Its one-sided extrapolation and quadratic Taylor remainder were tested separately; a small central-FD step is not used to pretend the exact kink is smooth.
The exact polygon gate remains mandatory regardless of the surrogate. See validation/exact_face_switch_probe.json, smooth_face12.json and geometry12.json.
Early failed attempts and raw tracebacks remain in logs; they are not confused with the final passed validation.

## Numerical method and release

For each current reference mesh, harmonic displacement bases perform rigid rotation and x/z translation on each magnet while vanishing on fixed solids, ROI and far boundary.
Geometry and source rotation are differentiated together by NGSolve AD. Translations do not rotate or scale magnetization.
A consistent nonlinear B-H tangent and one scalar adjoint provide the objective gradient. Twelve tangent RHS also build a warm predictor and verify the adjoint contraction.
Warm starts do not relax the nonlinear residual tolerance2e-14.
No derivative of a remeshing algorithm is claimed.

An interval enclosure bounds local mesh-map deformation; actual determinant and condition checks are still applied. Floating-point interval arithmetic has a numerical margin, not formal directed-rounding proof.
Quality/box thresholds trigger a fresh physical mesh, cold solve, objective-jump check and updated reference. L-BFGS history restarts then; the global accepted-iteration limit does not reset.
L-BFGS-B uses a smooth feasible coordinate map and scaled relative variance. The maximum is30 accepted iterations total for this case.
A limit stop is not reported as convergence. Best observed and last accepted results are preserved separately.

Before optimizer release:
- Exact8-variable saved initial field is reproduced.
- All12 fixed-state residual derivatives are checked.
- Four NEW horizontal components and a mixed12 direction are checked with converged central differences and Taylor remainders.
- The scaled-coordinate chain rule gets its own mixed-direction FD test.
- A fresh remeshed perturbation checks the fixed-connectivity result.
- Prior verified angle/height tests are reused explicitly from reference/prior_gradient8.json.
- Geometry corner/random/intentional-collision tests and slope-retention smoke checks pass.

Final checks use cold native geometry, finer h-factor0.5, expanded boundary and denser ROI integration. Full Bx/Bz and spatial ppm residual differences are saved, as well as center and summary metrics.
B-H endpoint exceedance counts are sampled diagnostics, not area fractions or proofs of material validity.

## Execution and preservation

Numerical interpreter used:
C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe

Observed environment: Python3.11.9; NGSolve/Netgen6.2.2608; NumPy2.4.6; SciPy1.17.1; Matplotlib3.11.2.
No packages are installed by these scripts. Use1 NGSolve/BLAS thread and BELOW_NORMAL process priority.
Run scripts with -B -u -X utf8. Heavy stages remain sequential.

For this owned case, run_preparation12.py performs geometry/smoke/initial/gradient validation and stops before optimization.
After inspecting validation/optimization_release.json, run_remaining12.py performs optimize12.py, final_validate12.py and draw12.py sequentially.
The optimizer verifies released method hashes, refuses existing optimizer history and uses a lock.
Do not rerun the pipeline on an active or completed case. Reproduction needs a unique authorized copy and reviewed case-specific paths.
Safe interruption: create a file named STOP in this case; it is checked at safe evaluation/stage boundaries. Do not delete it or restart without an authorized continuation decision.
A checkpoint can reconstruct the physical design and FEM state, but current scripts do not serialize L-BFGS internal history. Resuming requires explicit reviewed count accounting and may reinitialize optimizer memory.

Live state: status.json and logs/progress.jsonl. A solver stage may take a few minutes between completed-event records.
Histories: results/iterations.csv and iterations.jsonl; best results and accepted checkpoints: checkpoints/.
Final native solution: evaluations/final_cold/. Field figures are generated from saved solutions without resolving.
The report package requires explicit visual_review.json confirmation; file and archive hashes are verified.
The light ZIP excludes large meshes/solutions/dense arrays. Full raw data remain in the task folder; Git or the light ZIP alone is not a backup.

No repository writes, snapshot imports, commit/push, Library retries or external transfers are part of this task.

Reproduction caveat: code/prepare_case.py records the original one-time copy from the eight-variable case before the twelve-variable edits. It is retained as provenance and is not a turnkey generator of the final implementation. Do not rerun it on a result folder. Reproduction requires restoring the full raw reference mesh/solution (or deliberately generating and validating a fresh reference) in a unique authorized case, retaining the final code/config together, and reviewing all case-specific paths. The small ZIP alone intentionally omits those raw files.

Failure provenance: logs/geometry12_initial_jacobian_failure.log is explicitly a diagnostic summary of the first coordinate check, not a raw traceback. Later smooth-face/preparation failures retain raw tracebacks in their timestamped log files. Passed final tests are kept separately from these earlier records.

Optional PDF display inspection: code/inspect_pdf12.py uses PyMuPDF in the separately available Python311 report environment. It renders two saved PDF pages and performs no FEM calculations. This helper is not a dependency of the numerical solver. No new packages were installed.
