EC2 2D z44 homogeneity continuation - completed 2026-10-26

RESULT
Fixed-model local convergence: CV 38808.43645981589 ppm, mean 51.8499560074828 mT.
Independent cold projected polar gradient 4.404416224851667e-7 < 1e-6.
EC2: 6 accepted iterations / 7 evaluations / 89.651 seconds. Cumulative: 37 / 40.
All 21 source-strength variables at upper bound 3; no mean-field floor.
This is a 2D infinite-depth fixed-material result, not a global optimum or a 3D validation.
Base, refined and enlarged-boundary cold validations all completed from zero potential.
See report_2d_z44_ec2_final_ja.pdf, FINAL_SUMMARY.json, results/comparison.csv.

FILES
code/ + run_ec2.py: exact executed scientific solver and validation entry point.
config/: executed model and optimizer settings. inputs/: original checkpoint and meshes.
results/selected_candidate.json: final 42 reduced source coordinates and full magnet data.
results/final_selected_warm.sol and results/final_base_cold.sol: final solution vectors.
results/final_magnets.csv: 42 individual inner magnets; fixed_main_magnets.csv: fixed mains.
results/validation_*.json: independent zero-initialized solutions, residuals and diagnostics.
results/gradient_validation.json: inherited LOCAL directional finite-difference test.
results/polar_chain_validation.json: inherited polar derivative chain verification.
results/optimizer_history.csv: cumulative history; older local trials can be infeasible.
results/continuation_history.csv: only the six EC2 accepted iterations.
results/timing_phases.json: genuine timer scopes, with combined tangent solve + ROI timing.
results/plot_arrays.json and *.npz: numerical arrays supporting scientific figures.
plots/: five figures. No FEM solve was run for these plots.
reference/: original handoff candidate and prior local evidence.
SOURCE_PAYLOAD_FILES_SHA256.json: ORIGINAL payload hashes, not working-copy hashes.
FINAL_FILES_SHA256.json: final working deliverable hashes (generated after packaging).
Raw unmerged job directories are in ../returned and their return manifests.

ENVIRONMENT (existing; no new install)
Instance [EC2_INSTANCE_REDACTED] / ap-northeast-1.
Remote experiment /mnt/ngsolve/experiments/ec2_2d_z44_resume_20261026_065226
Existing environment /mnt/ngsolve/experiments/ec2_parallel_20261025
Python 3.11.17 / NGSolve 6.2.2608 / NumPy 2.4.6 / SciPy 1.17.1.
Netgen version reports 6.2.0 from source-tag metadata; official source submodule build
is retained in the existing environment records. No silent version downgrade.
Amazon Linux2/glibc2.26 unchanged. All temp/cache/output paths must remain on EBS.
Source mesh CRLF was normalized to LF in working copies only. Numeric mesh unchanged.

REPRODUCE FINAL VALIDATION (new copy, never overwrite preserved results)
On the same EC2, copy this entire directory into a NEW experiment directory on EBS.
Set J to that directory; E to /mnt/ngsolve/experiments/ec2_parallel_20261025.
Run only after checking for conflicting jobs and enough CPU/RAM:
  mkdir -p "$J/tmp" "$J/cache"
  export PATH="$E/env/bin:/usr/bin:/bin"
  export PYTHONPATH="$E/install/lib/python3.11/site-packages"
  export LD_LIBRARY_PATH="$E/install/lib:$E/env/lib"
  export TMPDIR="$J/tmp" XDG_CACHE_HOME="$J/cache" PYTHONDONTWRITEBYTECODE=1
  export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
  taskset -c 0-7 nice -n 5 "$E/env/bin/python" -B "$J/run_ec2.py" --mode validate --case base --threads 8
For refined/expanded use separate NEW copies with --case refined / --case expanded.
The launcher creates a RUNNING.lock and writes only in its own directory.
The final run directory intentionally refuses --mode optimize because its finished
optimizer_result.json already exists. Do not remove this guard to overwrite history.

REPRODUCE EC2 CONTINUATION
The preserved remote template/ holds the exact handoff checkpoint used before EC2.
Copy template into a new run using the retained worker_supervisor.py/controller plan.
Apply optimization_run_plan.json recorded config changes (8 threads, 200 iteration cap,
21600 s evaluation-boundary guard; unchanged gtol/ftol/objective/residual/bounds).
Run --mode check-start before --mode optimize; use a fresh run without completed results.
This starts from the 31-iteration handoff and resets L-BFGS history, matching this run.
It is not a new request to optimize: normal task result is already converged.

TIMING INTERPRETATION
Thread benchmark: one run each of same saved converged state, setup + warm forward +
42 tangent sensitivities. Mesh generation=0. Python startup/output serialization excluded.
NGSolve1/2/4/8: 34.9369/21.2189/13.5306/9.58345 seconds; measured best 8 threads.
Do not call this a 3.65x end-to-end optimizer or cold-solve speedup.
Three final validation jobs used 8 NGSolve threads each and BLAS1 simultaneously,
disjoint physical CPU sets 0-7,24-31,8-15, elapsed 111.820722 s.
Sum of individual elapsed times286.109375 s is not a separately measured serial baseline.
Supervisor enforced timeouts, 32 GiB per-job RSS ceiling, 64 GiB host RAM reserve,
2 GiB EBS free reserve, nice5, detached execution and separate log/checkpoint paths.

LIMITATIONS
All strengths at model upper bound3, virtual source scaling not a manufactured N40 grade.
Steel ma2015/vacuum_c1 extrapolation preserved; 29.88% sampled points exceed1.91T.
This is a sample fraction, not area fraction. Corner maxima are mesh dependent.
Refined/boundary cases are checks of the final parameters, not re-optimizations.
No stationary-point constraint, height optimization, multistart, shape or material change.
Raw point gradients are diagnostics only. Do not interpret them as enforced constraints.
No new all-coordinate finite-difference sweep; the inherited directional gradient test,
all42 warm thread-equivalence comparisons, and independent cold gradient were checked.

STOP STATE
All authorized numerical work completed. Parent coordinates normal StopInstances
after receipt/hash verification and no-other-jobs check. No shutdown performed here.
