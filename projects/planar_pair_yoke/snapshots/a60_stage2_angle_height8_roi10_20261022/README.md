# Stage 2: four angles and four independent heights

This new case starts from the saved z=5 mm stage-2 cold solution. It does not resume or alter the paused z=7 mm case. Optimization and final numerical checks are complete; see `RESULTS.md` and consult `status.json`, `logs/progress.jsonl`, and `results/iterations.csv` for current measured results.

## Physical problem

Left to right centers x = [-46/3, -43/6, 43/6, 46/3] mm. Independent center heights z_i are in [3,7] mm. Square sides are [5,3,3,5] mm. Bodies and magnetization rotate together; zero angle means +x and positive angles point toward +z. All four magnets use the original N40 Hc=969969 A/m, relative permeability 1.05, source multiplier 1. The main magnets and A60 yoke remain fixed. No center magnet. No symmetry constraint.

The fixed ellipse at (0,18) mm has full width 10 mm and thickness 2 mm. Uniform physical-area weights evaluate |B|. The objective is variance(|B|)/mean(|B|)^2, reported as RMS ppm. No linear slope is subtracted; no mean-field lower bound or denominator clipping is introduced. Zero/nonfinite fields are errors. This is the same planar infinite-depth model; real 60 mm depth end effects are not modeled. The provisional ma2015 steel B-H law, PCHIP interpolation and vacuum-C1 tail remain unchanged.

## Interference and numerical clearance

An outer 5 mm square has angle-dependent half-height 2.5*(|cos(theta)|+|sin(theta)|) mm. Its center at z=3 mm is feasible near axis-aligned orientations but not at all angles. We therefore retain the requested height range and enforce the actual polygon bottom above the yoke, with a 0.02 mm positive numerical clearance. This 20 micrometre clearance avoids a zero-width air region; it is not a manufacturing allowance. It is 0.5% of the full 4 mm height interval and applies only when the yoke is close. There is no blanket z>=3.5355 mm constraint.

The optimizer uses u_i in [0,1] with z_i=ell(theta_i)+(7-ell(theta_i))*u_i. ell is a smooth conservative approximation of max(3, half-height+0.02). Smooth absolute-value delta=1e-6 and smooth-max eta=1e-6 mm add only a few nanometres beyond the exact constraint. Both the chain derivative and actual rotated polygons are checked. Magnet boundaries approaching within 0.3 mm of the yoke are locally refined to edge size no larger than gap/3; clearance itself is not increased.

For all angles and heights, other separations have positive envelope bounds: outer/main 1.131133 mm, adjacent moving pair 2.509812 mm, and any moving square/ROI 6.464466 mm. The inner 3 mm magnets have at least 0.878680 mm yoke clearance at z=3 mm. These geometric statements do not certify manufacturing tolerances.

## Shape/translation gradient and mesh safety

On each straight-triangle reference mesh, piecewise-affine displacements exactly rotate and translate the moving magnet domains. A scalar H1 harmonic extension into surrounding air fixes steel, main magnets, far-air vertices and all ROI-element vertices. Magnetization rotates with the angle and is unchanged by translation. The nonlinear residual includes the inverse-transpose map and determinant. NGSolve differentiates both shape and magnetic-source dependence; a consistent nonlinear B-H tangent and one implicit adjoint produce all eight derivatives. Remeshing is outside AD.

Physical gradient units are per radian for the first four components and per metre for the last four. Optimizer angles are scaled by 4 degrees; heights use dimensionless u. The angle-dependent height chain rule is included. Each mesh epoch has a conservatively certified local box with ||F-I||_2 <= 0.4, guaranteeing positive elements and bounding distortion. These local boxes are recentered by fresh meshing; they do not replace the physical parameter bounds. Remesh jumps are logged and a discrepancy above max(10 ppm,1% of RMS) stops further optimization. Optimizer memory is discarded on remeshing and accepted iterations remain globally capped at 30.

One consistent tangent factorization is reused for the adjoint right-hand side and eight supplementary linear right-hand sides that build a warm-start predictor. These are linear solves, not eight additional nonlinear field solves. The predictor is used only when it reduces the candidate residual; the same nonlinear convergence tolerance is always enforced. Timing of the eight predictor solves is included in the recorded partial/contraction time.

## Reproducibility and progress

Runtime: existing `C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe` (Python 3.11.9, NGSolve/Netgen 6.2.2608). No new installations. Sequential solvers, one NGSolve/OMP/OpenBLAS/MKL thread, Windows BELOW_NORMAL priority. Use `-B -u -X utf8`. Run scripts only in this unique case, never in frozen repository snapshots or prior runs.

1. `code/prepare_case.py` has already copied and hashed the selected saved reference; do not rerun it.
2. `code/initial8.py` has reproduced the initial RMS and computed the adjoint/tangent identity.
3. `code/validate8.py` validates residual AD, four height central differences, angle and mixed-direction Taylor tests, optimizer-coordinate chain rule and an independent remesh comparison. It creates a method-hash release only on success.
4. `code/optimize8.py` requires that release and creates distinct histories/checkpoints. It refuses to overwrite existing optimizer history.
5. Final validation and figures use the saved best candidate; they are separate from optimizer iterations.

`status.json` is atomically replaced, and JSONL/CSV logs are flushed. `checkpoints/best_observed` retains reference-mesh coefficients plus the exact reference/physical design; evaluate physical gradients through F^-T. A raw checkpoint solution must not be interpreted as a native undeformed physical mesh solution. Final cold solution files are ordinary physical-mesh solutions. A `STOP` file halts new work at safe checks and blocks subsequent validation/plot stages. Preserve failure logs and partial outputs.

Initial reference selection: z5 RMS=2825.262468 ppm is lower than saved z7 cold RMS=4544.138476 ppm, with the same materials, sizes, horizontal positions, ROI and boundary. Source mesh/solution/ROI hashes and comparison are in `reference/provenance.json`. Initial reproduction RMS difference is approximately -3.1e-10 ppm. This is a saved-solution reproduction, not a new cold benchmark. First state correction took 39.9 s; factor+adjoint+eight partial contractions including tangent checks took 38.3 s. Later timing must be measured separately.

No source-run overwrite, repository import, commit, push, Library upload or external transfer is performed for this task. Large mesh/solution files stay local; a lightweight deliverable index will identify them and hashes. Git alone is not a backup.
