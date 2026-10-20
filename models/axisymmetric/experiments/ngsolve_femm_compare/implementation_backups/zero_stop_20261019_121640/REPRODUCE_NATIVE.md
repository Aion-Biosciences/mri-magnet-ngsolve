# Reproducing the native validation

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
