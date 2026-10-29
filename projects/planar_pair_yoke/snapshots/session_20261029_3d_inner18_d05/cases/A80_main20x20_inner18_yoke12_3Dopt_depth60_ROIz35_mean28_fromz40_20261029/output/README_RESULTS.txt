Constrained 3D optimization, 20x20mm main magnets +18 inner magnets
Depth60mm, central y=0 ROI ellipse15x3mm at z35mm, fixed central yoke topz0.
Mean|B| >=28mT is a per-case area-mean constraint, not center or volume mean.
config/experiment.json and output/final_config.json define this3D28mT constraint.
The geometry template now records this3D case explicitly; its floor is28mT.
J=(area mean affine residual squared +0.4*slope variance)/area mean(|B|)^2.
Ten symmetric angles:9 inner pairs +1 outer tilt; all strengths1; centers fixed.
Outer7deg..asin(.45), yoke central thickness12mm, edge>=3mm, polygon gaps>=.5mm.
Outer geometry and magnetization follow the exact inherited coupled recessed cut.
Initial source: corrected final3D z40 adopted design; only ROI changes toz35.
The newz35 initial field is freshly solved with ROI-local meshing; no20x10mm design is used.
FEM: H1 scalar potential, original ma2015 H(B) + vacuum_c1 0.05T tail.
NGSolve6.2.2608/Python3.11.17, BLAS1, up to6 separate16-thread workers.
No state-dependent tangent/preconditioner is shared across different geometries.
Newton relative tolerance1e-12; unconverged fields are rejected.
Optimization uses feasible one-sided0.25deg (or reduced for geometry) finite differences.
Line-search objective values and derivative batches are separate; angle scale0.1rad.
The corrected separate-value/Jacobian scaled-variable driver from the prior case is reused.
The only physical/objective change is ROI center40->35mm. No routine FEM gradient test was repeated.
Callback iteration records are SLSQP major-iteration trial points, not necessarily finally
accepted line-search points. Best-feasible checkpoints are selected from converged fields.
Actual termination: {'reason': 'Optimization terminated successfully', 'optimizer_success': True, 'strict_KKT_certified': False}
Strict KKT and global optimality are not certified.
Independent cold p4, p5 accuracy, and doubled outer-boundary checks are saved separately.
Final map/CSV use the p5 independent field on the adopted parameters.
For a subsequent warm start use output/adopted_angles.json, not the raw selected_candidate.json.
Any angular feasibility margin restoration is explicit in final_validation.json.
Raw endpoint mean: 52.616517754mT.
Angular margin restoration records: []
If restoration was needed, it uses minimum angular displacement, a linear mean
prediction and exact polygon constraints followed by fresh FEM validation.
With no restoration records, the raw parameters are adopted without correction.
Physical mean lower bound remains28mT; a numerical margin is not a relaxed constraint.
Height scans move the same15x3mm ROI throughz20..50, every1mm, on ONE final field.
Any ROI intersecting magnetic material is marked invalid/NaN, not treated as an air ROI.
Only z35 was optimized. Axis derivatives are local d|B|/dz, not ROI affine gz.
All RMS subtract the constant area mean; detrended RMS additionally removes affine slope.
Map white streamlines follow(Bx,Bz) on y=0, not complete3D field lines.
Provisional steel input is not measured for a purchased lot; high-field tail extrapolates.
Full per-evaluation meshes/potentials remain on EC2 and Deer; see heavy_data_index.json.
SSH credentials, transport helpers and Library receipts are excluded from this ZIP.
Read status.json for numerical events and heartbeat.json for liveness/worker Newton updates.
Rerun only in a new isolated directory, with config/code/inputs_2d/baseline preserved.
No EC2 stop or Git operation is part of this case.
