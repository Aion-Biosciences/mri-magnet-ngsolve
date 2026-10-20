# D100 / H35, provisional 45# steel study

This independent study starts with a flat 5 mm pole. Its result is a local solution in a ten-coefficient [-3,+3] mm box, not an unconstrained or global optimum. No FEMM COM process, ClassE environment, Fusion model, vendor upload, or manufacturing file is modified. The old D80 project is preserved.

## Conditions and field model

- SI internally. Magnet and pole diameter 100 mm. Pole back z=-5 mm; N40 magnet z=-15..-5 mm. Pole initially flat at z=0. Outer front stays z=0.
- Fixed ellipsoidal ROI D10/T3 mm, centered at H=35 mm from outer front z=0. It does not follow the moving center surface.
- N40 recoil relative permeability 1.05, Hc=969969 A/m, +z magnetization; Br=mu0*1.05*Hc. These are the unchanged legacy material values.
- Axisymmetric Aphi=r*u, B=(-r*u_z,2*u+r*u_r). Regularity at r=0 is built into the ansatz; u is free on the axis. Finite outer rectangle r=0..L,z=-L..L with u=0 on the outer sides. L=4.8 and9.6 m are tested. This is not asserted to be a Kelvin boundary.
- Near-air rectangle increased from90 to112.5 mm for the larger diameter; actual material and ROI target element sizes remain explicit in axisym.geometry. Coarse optimizer h1/p3 and independently generated h0.5/p4, h0.25/p4 meshes.
- Weighted height-linear regression of |B|, then RMS residual divided by that candidate's own center |B|, reported in ppm. Optimizer J=(ppm/100)^2. No gradient-magnitude penalty, no center-field lower bound; g<=0 with numerical feasibility tolerance1e-10 T/m.
- Gauss t in[-1,1],q in[0,1]: r=5*sqrt((1-t^2)*q), z=35+1.5*t mm, w=pi*25*1.5*(1-t^2)*wt*wq. Total ellipsoid volume50*pi mm3. n24 optimization; n96/n192 validation. Every physical point/weight is saved.
- Ten coefficients generate12 clamped cubic controls [p0,p0,p1,...,p9,0]. The evaluated49 face vertices are connected by48 straight segments, as in the inherited geometry. No hidden smoothing after optimization.
- Physical thickness lower bound remains0 mm. A zero, roundoff-indistinguishable zero, or negative candidate terminates the entire run, including derivative/constraint probes. It is never clipped or silently skipped. The floating-point envelope and failed/last/best shapes are recorded by optimization_run.py. All ±3mm combinations have positive mesh Jacobian in the recorded audit.

## Material provenance and high-field assumption

Primary: Sensors2024, No.45 steel, Table2, DOI10.3390/s24113689, https://www.mdpi.com/1424-8220/24/11/3689 . Sensitivity: Ma2015, 45# steel, Table3 (not Table2 for20#), https://www.extrica.com/article/16015/pdf . Heat treatment and actual-lot measurements are unknown. These published analysis inputs are neither guaranteed uncertainty bounds nor a claim of unconditional S45C/AISI1045 equivalence.

The source B/H points are unchanged. Monotone PCHIP H(B) and its consistent derivative are used. In NGSolve, the PCHIP polynomial is represented by an algebraically equivalent cubic Bezier/B-spline; point values, AD tangent, and the preceding D80 result are regression-tested. This only reduces expression evaluation cost. A natural cubic for Sensors2024 is nonmonotone and is not substituted.

Above the final tabulated B, x=B-Bend:

    H = Hend + s_end*x + (1/mu0-s_end) * [x-delta*(1-exp(-x/delta))]

This C1 continuation matches the endpoint value/tangent and tends toward vacuum differential permeability. Standard delta=.05 T; delta=.1 T and unmodified endpoint-linear continuation are sensitivity cases. There is no B clamp. The sampled maximum B uses seven interior points per triangle and is mesh dependent at ideal sharp corners, not a certified maximum.

## Files

- deliverables/D100_H35_45steel_report.html: self-contained report and seven figures.
- deliverables/profile_D100_H35.csv: radius, front z, and thickness, all mm.
- study/conditions.json, gradient_validation.json, mesh_quality_box_audit.json, summary.json.
- study/opt_box3_flat/: complete optimizer history, candidate records, stop reason, last/best valid states.
- results/:13 independently meshed solves, native mesh.vol/solution.sol, nonlinear logs, all ROI field arrays, metrics and per-stage timings.
- verification/: unit-test XML and clean-extraction bundle test evidence.
- sources/: tabulated B/H values and source metadata only. Full publisher articles are not redistributed.
- inputs/D100*: generated profile and ROI sampling files. The copied initial_model.fem is a MATERIAL SOURCE ONLY; its legacy geometry is never used as D100 geometry. Zero Br/Bz columns in these sampling files are coordinate placeholders, not FEMM reference results. Real NGSolve fields are under results/.
- D80/D50 input files and the small adjoint JSON are retained regression fixtures. They do not select the new geometry.

## Reproduce

Recorded runtime: Windows, Python3.11, NGSolve6.2.2608; exact packages in requirements-lock.txt. A pre-existing independent NGSolve virtual environment was reused; setup was not repeated and no new install time is claimed. For a clean environment, use official PyPI:

    py -3.11 -m venv C:\dev\d100_reproduce_venv
    C:\dev\d100_reproduce_venv\Scripts\python.exe -m pip install -r requirements-lock.txt
    C:\dev\d100_reproduce_venv\Scripts\python.exe reproduce_d100.py C:\dev\d100_reproduced_NEW

The target must not exist. This copies code and fixtures, prepares a new case, runs55 tests, checks adjoint derivatives, optimizes from flat, executes13 independent validations and renders the report. A failed process stops the pipeline. Review success/stop reason and numerical values rather than requiring byte-identical floating-point outputs. The script uses one NGSolve/OpenBLAS thread and lowers only its own process priority.

For read-only regeneration of figures in an extracted evidence folder:

    python draw_conditions.py
    python report_d100.py

Run tests with `python -m pytest -q`. Full forward/optimization work is unnecessary for this regression check. package_d100.py writes a new archive only if its target does not exist; it excludes itself as output, virtual environments, caches, upload helpers, and credentials. Library receipt is stored separately after upload.

## Interpretation and remaining work

Use the fine independent-mesh values as the reported result. The coarse optimizer values are history, not a substitute for validation. Compare the complete residual distribution and Br/Bz/|B|, not center field alone. The finite-domain sensitivity also changes the mesh and is not a pure boundary-error estimate. Material variation is separate from numerical error. First-order box-constrained convergence does not prove global optimality; most coefficients reach their bounds. A wider-box study, actual-lot B-H measurement/heat-treatment identification, rounded-corner high-field assessment, and a fresh45# FEMM cross-check are separate future tasks.

Shape derivatives solve the converged nonlinear residual's consistent-tangent adjoint, pull back the deformed mesh while holding ROI and its volume weights fixed, and differentiate the candidate-center normalization. Validation covers all10 coordinate directions and two random directions at decreasing central-difference steps; g and center derivatives are stored alongside J. Never differentiate an unconverged Newton iterate or replace these derivatives with frozen permeability.
