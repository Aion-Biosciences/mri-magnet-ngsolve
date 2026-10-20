# D100/H35, initial pole thickness8mm, coefficient box±4.5mm

This isolated study preserves the previous5mm/±3mm project. The coordinate definition was confirmed from executed code: the fixed initial/outer front is z=0 and the ROI center is z=35mm. Increasing initial pole thickness therefore moves its back and the magnet rearward. The front plane and ROI are unchanged.

## New geometry and objective

- Magnet/pole diameter100mm; initial flat pole thickness8mm; back z=-8mm; N40 magnet thickness10mm and z=-18..-8mm. Positive magnetization is +z, recoil mur1.05 and Hc969969A/m, unchanged.
- Fixed oblate ellipsoid ROI D10/T3mm, center H35mm. The optimizer does not move or renormalize its quadrature weights with the face.
- Ten clamped cubic coefficients, each in[-4.5,+4.5]mm, start at zero. The49 sampled vertices form48 straight face segments. No later smoothing is applied. The last outer vertex is fixed at z=0.
- Objective: volume-weighted height-linear detrended |B| RMS, normalized by each candidate's own center |B|, ppm. J=(ppm/100)^2. No slope-magnitude penalty and no positive field floor; gradient g<=0 with1e-10T/m numerical feasibility tolerance.
- Physical minimum thickness remains0. A zero, roundoff-ambiguous zero, or negative candidate fails the entire run, including derivative and constraint calls. No clipping or penalty continuation. With this coefficient box alone, the convex face parameterization implies thickness>=3.5mm; that is an experimental search limit, not a changed physical minimum.
- All active thickness checks, geometry boundaries, deformation fields, objective metrics, optimizer constraints and saved profile CSVs receive the thickness parameter8mm. Explicit5mm defaults are retained only to reproduce legacy fixtures and regression tests.

## Solver and validation

SI axisymmetric Aphi=r*u, B=(-r*u_z,2*u+r*u_r), axis regularity built into the ansatz. On the finite outer rectangle r=0..L,z=-L..L, u=0. L4.8m and9.6m are tested; no unconditional equivalence to Kelvin boundaries is claimed. The near-air region remains112.5mm; diameter and ROI size are unchanged.

Primary No.45 steel input: Sensors2024 Table2, https://www.mdpi.com/1424-8220/24/11/3689 . Sensitivity: Ma2015 Table3 (Table2 is20#), https://www.extrica.com/article/16015/pdf . Heat treatment and actual-lot B-H data remain unknown. These are two published analysis inputs, not guaranteed property bounds or an assertion of unconditional S45C/AISI1045 equivalence.

Unchanged tabulated points, monotone PCHIP H(B), consistent tangent through NGSolve AD. The equivalent cubic Bezier/B-spline representation is regression-tested. For x=B-Bend>=0, high-field continuation is

    H = Hend + s_end*x + (1/mu0-s_end) [x-delta(1-exp(-x/delta))]

with delta=.05T. This preserves endpoint value and tangent and tends to vacuum differential permeability. Endpoint-linear continuation and delta=.1T are sensitivity tests. B is never clamped. Maximum steel B is sampled at seven interior points per triangle; ideal sharp-corner peaks are mesh dependent, not certified maxima.

Gauss coordinates and physical weights, n24/96/192:

    r=5*sqrt((1-t^2)*q), z=35+1.5*t mm
    w=pi*25*1.5*(1-t^2)*wt*wq, t in[-1,1], q in[0,1]

The total weight is50*pi mm3. Optimization uses h1/p3/n24, tol1e-11;13 independent validation cases cover h0.5/p4 and0.25/p4, air-domain expansion, tol1e-13, both steel tables and high-field tail choices. The actual mesh is regenerated for each validation. Both RMS change and weighted differences of Br/Bz/|B|/residual distributions are recorded. The nonlinear adjoint differentiates the converged residual, fixed-ROI functional and candidate-center normalization, including the nonlinear tangent. All10 coordinate directions plus two random directions are checked against decreasing-step central differences before optimization.

## Files and reproduction

- deliverables/D100_H35_T8_45steel_report.html: self-contained Japanese report, conditions, cross-sections, field maps and convergence.
- deliverables/profile_D100_H35_T8.csv: r, front z and actual thickness in mm.
- deliverables/profile_comparison_D100_H35_T8.png: old/new front coordinates and actual thickness; geometric changes are explicit.
- study/: conditions, derivative gate, exact run histories, last/best/failed shape records, selected candidate, summary.
- results/:13 independent solves with mesh.vol, solution.sol, pointwise fields and nonlinear/per-stage timing records.
- fixtures/previous_T5*: immutable snapshot of the preceding5mm study for comparison. Old and new material names are identical; back and magnet positions and search bounds differ.
- verification/:73 regression tests and previous-project preservation check. bundle_validation.json is written beside the final ZIP after clean extraction.
- sources/: B-H data and source metadata only; full publisher articles are not redistributed.

Python3.11 and NGSolve6.2.2608 are reused from the existing independent virtual environment. No reinstall time is claimed. For a clean environment, use official PyPI and the recorded lock:

    py -3.11 -m venv C:\dev\t8_reproduce_venv
    C:\dev\t8_reproduce_venv\Scripts\python.exe -m pip install -r requirements-lock.txt
    C:\dev\t8_reproduce_venv\Scripts\python.exe reproduce_d100.py C:\dev\t8_reproduced_NEW

The new target must not exist. The script copies code/fixtures, prepares the8mm case, runs73 tests, validates derivatives, optimizes from flat (max120 iterations), performs independent validation and renders the report. Nonzero exit stops the pipeline. A separate convergence-confirmation run, if needed, is documented in the report and retains the initial stop reason. Each process uses one NGSolve/OpenBLAS thread and adjusts only its own priority. Existing FEMM/ClassE processes and CAD are not accessed or changed.

The copied initial_model.fem is a legacy MATERIAL SOURCE ONLY; its geometry is not used. Zero field columns in inputs/D100_H35_T8*/femm_*.csv are coordinate placeholders, not FEMM reference solutions. NGSolve fields are under results/. Older D80/D50 fixtures are for tests only.

Results are bounded local solutions. Since both initial geometry and coefficient range change, old/new differences must not be attributed only to optimizer performance. Actual-lot material characterization, corner rounding and wider-domain-of-design studies remain future work; no manufacturing operation is performed here.
