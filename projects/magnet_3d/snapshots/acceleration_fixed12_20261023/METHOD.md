# Measurement and mathematical definitions

The fixed H1 scalar-potential state is phi, H=-grad(phi), B=mu(H)H+Br. The residual is scaled by mu0 exactly as in the source evaluator. The steel law is the existing numerical inverse of the unchanged monotone H(B) PCHIP and vacuum_c1 tail, with its consistent derivative. Air and magnet recoil are linear; only steel is nonlinear.

The original compiled all-material expression is preserved as an independent comparison. The candidate splits its integration into (1) linear air/magnet materials and (2) steel. It uses the same tetrahedra, H1 order, bonus integration order 2, physical parameters and ordinary Compile(). It does not lower quadrature or refit the constitutive curve. This avoids evaluating a nonlinear coefficient expression in regions that do not need it. Original and split residuals are compared, followed by tangent action and cold field checks.

## State objective and adjoint

Use the **central plane** ellipse only for this proof: x=5r cos(a) mm, z=18+r sin(a) mm, y=0. Gauss quadrature in r^2 (30 nodes) and 144 azimuths gives 4,320 points with normalized physical area weights. All points lie in air. This is not a selected 3D objective volume and no first-order trend is removed.

On the unchanged affine tetrahedral mesh, build G from exact H1 basis derivatives such that stacked B=G phi at the ROI points. In air B=-mu0 grad(phi); no permanent-magnet term is present at these points. Cross-check G against native field evaluation before use. A production cache is 453,600 sparse entries (~5.50 MB), not a change in point density. The current implementation retains it in memory. Rebuild on mesh coordinates/connectivity, element order/FES, ROI points or material-region changes. Curved elements require their full element transformation; this implementation does not claim support for them.

Let b_i=|B_i|, m=sum(w_i b_i), V=sum(w_i (b_i-m)^2), J=V/m^2. Report sqrt(J)*1e6 as CV ppm. The derivative is

    dJ/db_i = 2 w_i [(b_i-m)/m^2 - V/m^3]
    g_phi = G^T [ (dJ/db_i) B_i/b_i ]
    K^T lambda = g_phi,  K = dR/dphi at the converged state.

Nonpositive means/point norms are rejected; there is no silent denominator clipping. Check central differences and second-order Taylor remainder against g_phi, then lambda^T K d = g_phi^T d and the actual unpreconditioned linear residual. This verifies an objective **state** adjoint. It is not a geometry/design derivative. Future parameters still require their direct objective and residual derivatives. A scalar objective needs one adjoint RHS, but mesh motion and design derivative contractions are additional work. The full-volume objective will need volume weights after the user chooses its domain.

## Timing boundaries

- `benchmark.py`: saved converged state, no forward Newton iterations; setup and ROI cache construction separate from residual/assembly/adjoint kernels. Matrix-only assembly has first allocation and second same-structure timings. Combined BDDC assembly is another form. Their difference estimates added preconditioner work; it is not exactly independent instrumentation. NGSolve's internal timers produced impossible values on this Windows build; preserve `results/api_probe.json` as evidence and do not use those timer values.
- The two benchmark processes change only NGSolve threads (1 vs 8), both with BLAS/OpenMP=1 and BELOW_NORMAL priority. Same mesh/state/RHS, no model differences. There is no concurrent heavy worker owned by this study. Whole-host minus process CPU time estimates background busy cores; it is not an exact per-phase interference correction.
- Residual: 3 measurements, first can include startup; report median. Assembly: 2 measurements (first allocation, repeated structure). ROI: one warmup then 30 repetitions per method. Adjoint: one solve per tolerance, zero initial Krylov solution; shared already-built converged-state K/BDDC. No multirun statistical confidence interval is claimed.
- `forward.py`: phi is explicitly zeroed after reference load. Loading the old potential is solely for accuracy comparison. Solver loop includes residual, assembly/preconditioner, Krylov, line search, checkpoints and progress logging. Python total adds imports, mesh load, FES/material/ROI setup, validation and saved output; excludes interpreter startup and final result JSON write. No new mesh generation or dense depth/plot diagnostics. Previous 250.674 s included those different operations; compare common solver kernels before stating an overall speedup.
- Optional lagged BDDC trial always assembles the **current exact Jacobian**, refreshing BDDC every second Newton iteration or after >160 Krylov iterations. Its source matrix remains alive. This is not reusing an old Jacobian as Newton's current tangent. Residual checks gate each step. Inexact CG starts at at most 1e-4 and tightens to 1e-12 as nonlinear residual falls; final nonlinear target remains 1e-12 and the original-form residual is checked independently.

## GPU/MPI scope and implementation choices

The installed NGSolve is 6.2.2608, Python 3.11.9, CUDA build false, MPI build false, ngsolve.gpu backend host. A successful gpu import is not CUDA execution. The native JIT wrapper expects missing vcvarsall.bat and C:/Python311/include; no compiler invocation, installation or repair was attempted. Ordinary Compile() is already in the baseline.

The official matrix-free tutorial demonstrates H1 operators and device kernels, not convergence or FP64 accuracy for this nonlinear magnet/steel model. A candidate GPU path would keep vectors and the repeated Krylov operator on device; a frozen Newton tangent can be written as anisotropic H1 diffusion with tensor eigenvalues B/H transverse and dB/dH longitudinal (scaled by mu0). The steel inverse and its derivative must stay identical. Compare GPU and CPU FP64 residual actions, Jacobian actions, objective/adjoint and final cold fields before acceptance. Benchmark total solves including synchronization and transfers, not only matrix-vector throughput.

BDDC's element subproblems and wirebasket solve are part of the current CPU stack. Offloading a matrix-vector product while applying the preconditioner on the CPU every iteration can erase benefits through transfers. A device-compatible preconditioner or a verified hybrid design is a separate implementation project. High-order matrix-free kernels, low-order/AMG auxiliary preconditioning and sparse GPU algebra are candidates, not measured results here. Deer's independent full cold FP64 verification must remain within its RAM budget. The 40 GB GPU and 200 GiB host RAM of the proposed Lambda node do not justify adopting a certification mesh that Deer cannot solve.

Sources checked 2026-10-23:

- https://docu.ngsolve.org/latest/i-tutorials/unit-5.6-gpu/matrixfree.html
- https://raw.githubusercontent.com/NGSolve/ngsolve/v6.2.2608/comp/bddc.cpp
- https://docu.ngsolve.org/latest/i-tutorials/unit-1.2-coefficient/coefficientfunction.html

No cloud instance, external file upload, authentication/configuration change, repo edit, commit or push is part of this study.
