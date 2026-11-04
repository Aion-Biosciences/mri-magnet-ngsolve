# H100 / depth104 / ROI38 (15 x 15 x 3 mm)

This is a separate study. Do not overwrite this run or the prior ROI36 runs.

## Initial design and fixed physics

All 30 angles are the identity mapping of the independently validated ROI36 phase2 candidate106. The previous optimization was not certified converged. The present initial and final fields use the same new ellipsoid: full diameters x15, y15, z3 mm, center (0,0,38) mm. The center's z datum is the central yoke top.

Depth104 mm, outer five20mm cubes per side with four1mm gaps, inner five19.6mm segments with four1.5mm gaps,100 magnets. The lowest20 inner5mm magnets remain lowered1mm. The3mm magnets retain their earlier+z2mm shift. Inner27 plus outer end-pair/near-pair/center3 variables. Left-right and front-back symmetry are maintained. Upper yoke slits1mm and continuous bottom3mm remain unchanged.

The exact objective weight is4.562227340614752e-5. Mean field28mT, noncontact gap0.5mm, yoke residual thickness3mm and the original angle bounds are unchanged. See config/experiment.json and geometry_template.json for exact material and numerical definitions. The newly selected initial ceiling is30 major iterations with no automatic extension; convergence, documented practical stagnation or numerical failure may stop earlier. A feasible-field result is distinct from optimizer convergence.

## Numerical implementation

Native extensions are rebuilt on the target H100 environment. No A100 binary is reused. Stable local BDDC Cholesky/direct solve, FP64 assembly, cuDSS, resident CSR and exact-context reuse are retained. Numerical symmetry1e-12, nonlinear residual1e-12, adjoint and cold agreement gates are unchanged. CPU work still includes meshing, nonlinear residuals, BDDC construction/local algebra and shape sensitivity. ROI air-partition boxes now derive from the ROI axes; physical solids and mesh-size policy are unchanged.

One GPU worker,8 NGSolve threads,BLAS1 on the authenticated26-logical-CPU H100 host. This is not the96-vCPU EC2 profile. Local smoke/postprocessing uses one thread and no new FEM solve.

## Run sequence

Prepare a unique run with tools/manage.py. Copy only this run's source, material inputs, exact config and initial angles. Create an isolated matching Python/NGSolve environment, adjust linux_python.sh to that environment, then build cache_bddc, gpu_coarse, gpu_assembly and gpu_resident_csr. Use the source versions in code/ and the pinned environment record in reproduction/environment/.

The driver directory outer5_lower1_depth104_z38_xy15_h100_design contains run_preflight.py, run_study.py and run_optimization.py. The preflight requires smallp4/p5 CPU/GPU matrix/preconditioner checks, fresh initial field, independent cold agreement and limited physical sensitivity/Taylor tests. Only after all gates pass may optimization launch. Finalize performs independent cold/p5/outer-boundary and ROI-quadrature checks before figures are accepted. A reconstruction should not rerun stage markers in this archived run; use a fresh run name.

logs/iterations.jsonl and iterations.csv report major callback intervals; logs/worker_stages.jsonl separates field, gradient and boundary-FD evaluations. progress.jsonl includes rejected geometry callbacks too. GPU telemetry uses10-second samples. Timings distinguish setup/build, initial, verification, optimization, final verification and local artifacts; approval/transfer waits remain part of total elapsed time.

## Recovery and local artifacts

The recovery bundle covers all files within this task run except transient cache/tmp/bytecode, including intermediate candidate fields and failure diagnostics. Every included file has a SHA256 manifest. Server originals are preserved. Recovery is not an instance-wide backup and does not include credentials or unrelated projects.

Local-only scripts in the driver folder create CAD/field/axis figures from saved fields, then the self-contained PDF. The axis is x=y=0,z2..100mm; local d|B|/dz differs from the ROI3D volume-fit gradient. Near-field peaks below30mm remain accuracy-qualified. No Git push or Space upload is part of this task.
