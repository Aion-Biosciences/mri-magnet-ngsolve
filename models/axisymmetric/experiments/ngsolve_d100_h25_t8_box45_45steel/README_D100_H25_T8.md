# D100/H25, initial flat pole thickness 8 mm, coefficient box ±4.5 mm

This independent project changes only the requested fixed ROI center height from H30 to H25. The existing H30 project is preserved. Both runs start from a flat 8 mm pole with ten zero coefficients; the H30 optimized shape is used only as a separate forward-comparison case.

## Conditions

- N40 magnet and pole diameter 100 mm. Fixed initial/outer front z=0, pole back z=-8 mm, 10 mm magnet z=-18..-8 mm. Recoil relative permeability 1.05, Hc969969 A/m, magnetization +z.
- Fixed oblate ellipsoid ROI D10/T3 mm centered at H=25 mm from z=0. The center, points and volume weights do not follow shape deformation.
- Ten clamped cubic coefficients each in [-4.5,+4.5] mm. The 49 sampled vertices form 48 straight segments; the outer vertex stays at z=0. No smoothing after optimization.
- Objective: volume-weighted height-linear detrended |B| RMS divided by the candidate's own center |B|, ppm; J=(ppm/100)^2. g<=0 with numerical tolerance 1e-10 T/m. No slope-magnitude penalty or center-field lower bound.
- Physical minimum thickness remains 0. Any zero, roundoff-ambiguous zero or negative candidate stops the entire run as FAILED, including derivatives and constraints. No clipping or penalty continuation. The chosen coefficient box implies thickness>=3.5 mm; this is a search limit, not a modified physical thickness constraint.

## Physics and validation

SI axisymmetric Aphi=r*u, B=(-r*u_z,2*u+r*u_r); regularity at r=0 is built in. Finite outer rectangle r=0..L,z=-L..L imposes u=0. L4.8 and9.6 m are tested, without claiming Kelvin equivalence. Near-air extent112.5 mm remains unchanged.

Main No.45 steel: Sensors2024 Table2, https://www.mdpi.com/1424-8220/24/11/3689 . Sensitivity: Ma2015 Table3, https://www.extrica.com/article/16015/pdf . Heat treatment and actual-lot data are unknown. These are published analysis inputs, not guaranteed uncertainty bounds or an assertion of equivalence to S45C/AISI1045.

Unchanged points, monotone PCHIP H(B), consistent derivative through NGSolve AD. High-field continuation for x=B-Bend>=0:

    H = Hend + s_end*x + (1/mu0-s_end) [x-delta(1-exp(-x/delta))]

Standard delta=.05 T; delta=.1 T and endpoint-linear continuation are tested. B is not clamped. The maximum steel B is an interior-element sample maximum, not a certified sharp-corner peak.

Quadrature at n24/96/192:

    r=5*sqrt((1-t^2)*q), z=25+1.5*t mm
    w=pi*25*1.5*(1-t^2)*wt*wq, t in[-1,1], q in[0,1]

Total volume50*pi mm3. Weights and radial coordinates are bit-identical to H30; z is translated by -5 mm within float roundoff. Optimization uses h1/p3/n24, tol1e-11. All ten gradient directions plus two random directions pass decreasing-step central-difference checks before optimization. The nonlinear adjoint differentiates the converged residual, fixed ROI and candidate-center normalization.

Fifteen independent cases: flat for both materials; candidate h1/p3, h.5/p4 and h.25/p4; air-domain expansion; tighter nonlinear tolerance; both material tables and high-field tails; and the unchanged H30 optimized shape evaluated at H25 for both materials on h.25/p4. Meshes are regenerated. Br/Bz/|B|/residual distributions at identical H25 physical points and weights are compared, not just center B.

## Deliverables

- deliverables/D100_H25_T8_45steel_report.html: self-contained Japanese report.
- deliverables/conditions_D100_H25_T8.png: requested geometry before optimization.
- deliverables/profile_comparison_D100_H25_T8.png and profile_D100_H25_T8.csv: exact final piecewise linear surface and H30 comparison.
- deliverables/H30_shape_at_H25_comparison.png: both shapes evaluated at the same H25 ROI.
- study/: settings, gradients, full histories, last/best/failed states, final metrics.
- results/:15 native meshes, solutions, nonlinear and timing records, pointwise fields.
- fixtures/previous_H30*: immutable comparison snapshots. Legacy D80/D50 fixtures are regression-only.
- verification/: tests, H-only change audit, source preservation checks.
- sources/: material points and provenance, without republishing full articles.

## Reproduce

Existing Python3.11.9 / NGSolve6.2.2608 virtual environment is reused; no installation time is claimed. To install a new environment use official PyPI and the saved lock:

    py -3.11 -m venv C:\dev\h25_reproduce_venv
    C:\dev\h25_reproduce_venv\Scripts\python.exe -m pip install -r requirements-lock.txt
    C:\dev\h25_reproduce_venv\Scripts\python.exe reproduce_d100.py C:\dev\h25_reproduced_NEW

The new target must not exist. The script copies source/fixtures, prepares H25, runs77 tests, validates derivatives, draws conditions, optimizes flat8 with max120 iterations, performs15 independent solves, and renders the report. A nonzero process exit stops the pipeline. Each process uses one NGSolve/OpenBLAS thread and lowers only its own priority. No FEMM/COM or CAD actions are used.

The copied initial_model.fem supplies legacy material data only; its geometry is not used. Zero field columns in generated femm_*.csv are coordinate placeholders, not FEMM reference solutions. Actual fields are under results/.

The result is a bounded local optimum. H30-at-H30 and H25-at-H25 evaluate different physical positions; the extra H30-shape-at-H25 solves isolate the effect of reoptimization. Actual-lot B-H, corner rounding, and wider design studies remain future work.

Final stationarity is recomputed with a fresh nonlinear solve and adjoint at the exact final coefficients; the last SLSQP derivative evaluation may precede its final coefficient step. This extra check is timed separately and cached in study/final_stationarity.json.
