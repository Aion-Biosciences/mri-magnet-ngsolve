Initial 3D evaluation only — 2026-10-29
Source: corrected final adopted 2D stage2 design, not the raw optimizer endpoint.
20x20 mm main magnets; 18 inner magnets, strength=1; yoke central thickness12 mm.
Main angle26.677818118309602 deg, minimum polygon gap0.5025523335590933 mm.
Extrusion60 mm (y=-30..30). ROI: y=0 area ellipse15x3 mm, center x=0,z=40 mm.
J=(area mean affine-residual squared + 0.4*slope variance)/mean(|B|)^2.
No 3D mean-field constraint is set. 3D optimization has NOT started.
Wait for the user's mean-field-floor decision before optimization.
One cold solve, H1 order4, mesh scale1.3, outer half-extent480 mm,
16 NGSolve threads/BLAS1; BDDC refresh every2 Newton steps or early if CG>160.
Original nonlinear relative tolerance1e-12 was met, no fallback required.
Mesh/boundary sensitivity is not yet evaluated; not a final optimized 3D result.
Steel: inherited provisional ma2015 45# table, PCHIP H(B), vacuum_c1 tail0.05T.
Material is not measured lot-specific data; high-field extrapolation is retained.
PNG uses |B| on the y=0 plane and streamlines of (Bx,Bz), not 3D field-line paths.
Heavy mesh/potential/map data remain on EC2 and Deer; see heavy_data_index.json.

Reproduction: use Python3.11.17, NGSolve6.2.2608, NumPy2.4.6, SciPy1.17.1.
Place code/, config/, inputs_2d/, request.json in an isolated case directory.
Create runs/ and output/. Run code/run_initial.py only for a deliberate rerun.
Existing runs/initial is never overwritten. Plotting from saved samples only:
python code/plot_initial.py. Full map NPZ path is in heavy_data_index.json.
Progress: status.json/progress.jsonl = numerical stage updates;
runs/initial/live.json = 5-second heartbeat while FEM is active, not numerical progress.
On completion live.json stops; final status records initial_evaluation_complete_waiting_for_mean_floor.
SSH key/credentials/transport helpers are deliberately excluded from this reusable ZIP.
