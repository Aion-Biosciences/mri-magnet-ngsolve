# Reproducing the native validation

## 2026-10-19: zero-thickness failure policy

今回の停止仕様：評価候補のどこかで厚さ0（または下記の丸め範囲内で0と区別できない値）を検出した時点で、その最適化run全体を `FAILED` として停止する。負厚さも同様。正値へのクリップ、罰則を返しての続行、成功・収束への変換は行わない。物理制約 `厚さ >= 0` 自体は変更せず、ゼロ検出を実行上の失敗条件として明示する。

The user's current operational rule is: **when any evaluated optimization candidate reaches zero thickness, fail and stop the entire run**. The physical inequality remains `thickness >= 0 mm`; no positive thickness floor is introduced. Zero thickness is now an explicit terminal run failure, rather than a topology case to skip. Negative thickness also terminates the run. There is no clipping to a positive value, penalty return, retry, automatic remesh-and-continue, or conversion into optimizer success.

The actual FEM geometry has49 vertices and48 straight face segments above the fixed back `z=-5 mm`. The cubic spline generates those vertices; it is not an additional continuous curved face between them. Thickness is affine on every segment, so the minimum of its two endpoint thicknesses is the exact segment minimum. All segments, internal vertices, flat zero intervals, and sign-changing zero crossings are checked and recorded. This minimum rule must be replaced if the physical geometry is changed to true curved segments or a nonplanar back.

Numerical classification uses binary64 with `eps=2.220446049250313e-16`. For vertex i, `t_i = 5 + (M @ p)_i` in millimeters and `tau_i = 16*eps*(5 + sum_j(abs(M_ij*p_j)))`. Explicit profile inputs use `16*eps*(5+abs(front_i))`. Any `t_i < -tau_i` is negative. Otherwise, any `abs(t_i) <= tau_i` is zero or unresolved roundoff and also causes terminal failure; the raw signed thickness, every tolerance, and whether an exactly zero floating-point value was present are saved. Only `t_i > tau_i` at every vertex is classified as strictly positive. Near a -5 mm front, tau is approximately `3.55e-14 mm`. A representable positive thickness of `1e-13 mm` or `1e-10 mm` is distinguished from zero by this rule; a signed value around `1e-14 mm` is reported as roundoff-ambiguous, not silently clipped or claimed to be exact zero. This is a disclosed numerical classification, not a manufactured minimum-thickness constraint. Positive shapes can still fail the existing mesh-quality or ROI-support checks, with their own reasons.

The initial candidate is checked before Model/reference-mesh construction. Every objective, constraint, Jacobian, iteration callback, final candidate, and finite-difference perturbation is checked before solving or changing deformation state. Explicit-profile geometry and independent remeshing also reject nonpositive/ambiguous thickness before geometry/mesh creation. Exceptions propagate; uncaught failure exits with nonzero process status. A latched fatal failure cannot become success even if an optimizer catches a callback exception.

New optimizer output is isolated under `adjoint/runs/<UTC timestamp>_<method>_<unique id>/`; historical `adjoint/optimization_adjoint.json`, `optimization_fd.json`, reports, figures, and Library bundles remain unchanged. `status.json` and `failure.json` record `status=FAILED`, `optimizer_success=false`, reason, exception, evaluation phase, failed parameters and49-point profile. Separate `failed_candidate`, `last_valid`, `best_valid`, and `best_feasible` JSON/profile CSV files are saved. Last valid means the last successful supported forward evaluation. Best valid minimizes J over all such evaluations, including FD probes; best feasible additionally satisfies the nonpositive-gradient constraint (numerical tolerance1e-10 T/m). Missing histories are explicitly null, never replaced by the failed shape. Existing run directories are never overwritten.

Fast verification: `.venv/Scripts/python.exe -m pytest -q test_axisym.py test_boundary_diagnosis.py test_recovery.py test_shape_safety.py test_optimization_stop.py`. Lifecycle tests use synthetic objectives and injected failures; they do not launch a new physical optimization. The historical57.909/209.766 s benchmark predates this checkpoint policy and is not a timing claim for the changed implementation. Both historical methods used adjoint constraint derivatives; only objective-gradient computation differed.

Use the independent project and Python3.11 environment. Original FEMM and ClassE processes and files are not dependencies to change. NGSolve6.2.2608 and pinned packages are in requirements-lock.txt. Install from official PyPI in a separate venv. FEMM4.2 must be at C:/femm42/bin/femm.exe, or adjust boundary_diagnosis.py's executable path.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install --index-url https://pypi.org/simple -r requirements-lock.txt
.venv/Scripts/python.exe -m pytest -q test_axisym.py test_boundary_diagnosis.py test_recovery.py test_shape_safety.py
.venv/Scripts/python.exe candidate_recovery.py
.venv/Scripts/python.exe candidate_quadrature.py
.venv/Scripts/python.exe run_shape_safety.py
.venv/Scripts/python.exe candidate_report.py
```

The included ROI node caches permit independent FEMM recovery without huge ANS files. Native FEMM field.npz and field.csv preserve the actual readback, not recovered fields. For fresh native solves, preserve/rename the candidate_femm result directory and run candidate_femm_study.py then candidate_refine_roi.py. A result.json skips its finished solve. Each solve launches its own hidden Below Normal CLI Lua process, never COM. Do not delete or reuse files in the original optimization tree.

NGSolve fresh remeshing is remesh_candidate.py, using the saved six-step coefficients. It also performs a refined gradient check, and uses the unchanged flat source model. Physical sampling is taken from r_mm, z_mm and weight_mm3 of inputs/D80_H25_adjoint_candidate/femm_N.csv; those CSV field columns are inherited baseline values, NOT the native candidate results. Actual candidate fields are only under candidate_femm and results/D80_H25_candidate_remesh_*.

Native RMS <100 ppm is a measured result of the finest reported solve. The5 ppm allowance is empirical for scalar RMS only, not a bound on native pointwise residuals, maximum residual, material or manufacturing uncertainty. The six-step optimizer stopped at its iteration limit; it did not converge. The FD benchmark differs only in objective gradient; both methods use adjoint constraint derivatives. Wall57.909/209.766 s includes model setup0.312/0.322 s, excludes installation, validation, native solves and artifact work. One trial each.

Zero thickness is physically allowed but its topology is unsupported and rejected before state mutation. Large13 mm test forces a fresh forward mesh; no derivative transfer or optimizer continuation across remeshing is implemented. The guards are tested cases, not a certificate for all shapes. H17 old eval56 is a separate unchanged-shape reevaluation, with its own Library ZIP and report.
