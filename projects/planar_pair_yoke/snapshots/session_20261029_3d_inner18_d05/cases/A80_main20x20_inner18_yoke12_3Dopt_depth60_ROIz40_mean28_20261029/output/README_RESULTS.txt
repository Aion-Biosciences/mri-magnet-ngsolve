Constrained 3D optimization, 20x20mm main magnets +18 inner magnets
Depth60mm, central y=0 ROI ellipse15x3mm at z40mm, fixed central yoke topz0.
Mean|B| >=28mT is a per-case area-mean constraint, not center or volume mean.
config/experiment.json and output/final_config.json define this3D28mT constraint.
The inherited geometry_template retains source2D metadata (including its60mT floor)
only as provenance; that source floor is not the constraint used in this3D run.
J=(area mean affine residual squared +0.4*slope variance)/area mean(|B|)^2.
Ten symmetric angles:9 inner pairs +1 outer tilt; all strengths1; centers fixed.
Outer7deg..asin(.45), yoke central thickness12mm, edge>=3mm, polygon gaps>=.5mm.
Outer geometry and magnetization follow the exact inherited coupled recessed cut.
Initial source: corrected final 2D adopted design, then independently solved3D.
The initial3D field was reused exactly; no previous20x10mm design was substituted.
FEM: H1 scalar potential, original ma2015 H(B) + vacuum_c1 0.05T tail.
NGSolve6.2.2608/Python3.11.17, BLAS1, up to6 separate16-thread workers.
No state-dependent tangent/preconditioner is shared across different geometries.
Newton relative tolerance1e-12; unconverged fields are rejected.
Optimization uses feasible one-sided0.25deg (or reduced for geometry) finite differences.
Line-search objective values and derivative batches are separate; angle scale0.1rad.
The initial combined-function phase and its costly rejected trial are retained in phase_archive.
A subsequent scaled-variable phase omitted the objective-gradient chain-rule factor0.1.
That optimizer-only defect caused unnecessary line-search evaluations; it was corrected and
verified by a quadratic regression (maximum gradient error1.831e-9) before continuing.
All field evaluations retained from these phases independently met the same FEM residual criteria.
Callback iteration records are SLSQP major-iteration trial points, not necessarily finally
accepted line-search points. Best-feasible checkpoints are selected from converged fields.
Actual termination: {'reason': 'Practical stagnation: <0.1% J improvement over five accepted steps; strict KKT not certified', 'optimizer_success': False, 'strict_KKT_certified': False}
Strict KKT and global optimality are not certified.
Independent cold p4, p5 accuracy, and doubled outer-boundary checks are saved separately.
Final map/CSV use the p5 independent field on the adopted parameters.
For a subsequent warm start use output/adopted_angles.json, not the raw selected_candidate.json.
Any angular feasibility margin restoration is explicit in final_validation.json.
The raw practical endpoint was on the28mT boundary. The adopted design uses
a minimum-angular-displacement projection with a linear mean prediction, exact
polygon clearance constraints, then three fresh converged FEM validations.
The first interpolation-to-initial attempt is retained as superseded_large_margin;
its unnecessarily large change was rejected and is NOT used for final outputs.
Physical mean lower bound remains28mT; a numerical margin is not a relaxed constraint.
Height scans move the same15x3mm ROI throughz25..55, every1mm, on ONE final field.
Only z40 was optimized. Axis derivatives are local d|B|/dz, not ROI affine gz.
All RMS subtract the constant area mean; detrended RMS additionally removes affine slope.
Map white streamlines follow(Bx,Bz) on y=0, not complete3D field lines.
Provisional steel input is not measured for a purchased lot; high-field tail extrapolates.
Full per-evaluation meshes/potentials remain on EC2 and Deer; see heavy_data_index.json.
SSH credentials, transport helpers and Library receipts are excluded from this ZIP.
Read status.json for numerical events and heartbeat.json for liveness/worker Newton updates.
Rerun only in a new isolated directory, with config/code/inputs_2d/baseline preserved.
No EC2 stop or Git operation is part of this case.
