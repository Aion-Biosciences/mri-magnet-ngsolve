# Fixed 3D acceleration study — 2026-10-23

The design stays at the accepted 12-variable 2D solution extruded to 60 mm. This study does not select design variables, impose symmetry, run optimization, or choose a 3D objective volume. The fixed central ellipse (10 x 2 mm at x=0, y=0, z=18 mm) is used only to demonstrate an objective and its **state** adjoint.

Preserve N40 recoil mu_r=1.05, all six magnets, the inverse of the original nonlinear steel H(B), FP64, p4 H1, the saved 498,093-DOF mesh, the +/-480 mm exterior cube and Dirichlet scalar potential. No material smoothing, ROI thinning or tolerance-based physical changes.

1. Small saved p2 model: check exact FE point evaluation, objective directional derivative, split-domain residual/tangent and one adjoint.
2. Saved production p4 state: compare original compiled expression with separate linear air/magnet and nonlinear steel integrators. Measure 1 and 8 NGSolve threads in separate sequential processes, BLAS/OpenMP=1, BELOW_NORMAL priority. Two assembly measurements per variant distinguish first allocation and repeated structure use. Three residual measurements. ROI timings: one warmup, 30 repetitions.
3. Full cold solve with the verified split form. Same nonlinear target 1e-12 and strict CG 1e-12. Compare every ROI field component, CV, center field and original-form residual against saved independent cold reference.
4. If the above succeeds, one limited cold trial with BDDC refreshed every second Newton update and residual-controlled CG tolerance. The current Jacobian is always rebuilt; only the preconditioner may lag. Reject if final original residual/field agreement fails. This is an algorithm comparison, not a CPU speedup.
5. Preserve original files; save inputs with SHA256, logs, timings, cache requirements, exact measurement scope and failures. No installs, cloud calls, uploads or Git changes.

BDDC creates element-local contributions during assembly. The installed build's internal timers returned zeros and implausible elapsed values in a 739-DOF probe. Report paired wall times and their difference as an **estimated incremental BDDC cost**, not exact exclusive instrumentation.

The previous 250.674 s cold result included fresh mesh generation and basic depth diagnostics. New kernel benchmarks do not; new cold trials load that mesh and use the central ROI only. Normalize scopes before quoting speedups.
