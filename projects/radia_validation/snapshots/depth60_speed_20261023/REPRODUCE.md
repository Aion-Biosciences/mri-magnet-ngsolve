# Reproduction

Run from `C:\Users\shiro\Documents\Codex\2026-10-23\task` with the existing isolated environment. No install or update is needed. Every launcher call creates a new timestamped output directory and copies the code used into it. Run the numerical jobs sequentially.

```powershell
$py = 'radia_validation_20261023\.venv\Scripts\python.exe'
# Successful baseline and one geometry-cache reuse diagnostic (two solves):
& $py -B 'radia_3d_depth60_speed_20261023\code\launch.py' reuse 20 20 forward-newton
# Successful one-step iron refinement, fixed PM meshes; one cold solve:
& $py -B 'radia_3d_depth60_speed_20261023\code\launch.py' solve 10 20 forward-newton
# Target 1mm: geometry/FES counts only. Do NOT substitute solve for preflight.
& $py -B 'radia_3d_depth60_speed_20261023\code\launch.py' preflight 1 3
# Read saved outputs only:
& $py -B 'radia_3d_depth60_speed_20261023\code\summarize.py'
```

The arguments are mode, iron `maxh` in mm, PM `maxh` in mm, and nonlinear solver. These are OCC/Netgen maximum mesh-size controls, not cuboid cell lengths. The full shape is independently meshed for every body. All are tetrahedral HDiv order 1 (BDM1), with no air mesh and an open-boundary interaction kernel.

Resource policy: 8 NGSolve workers inside TaskManager, BLAS/OpenMP environment limits 1, BELOW_NORMAL priority. The launcher samples RSS/private commit/host CPU every 0.25 seconds; stops its owned tree at 16 GiB RSS, 24 GiB private commit, less than 12 GiB available RAM, or 900 seconds. A conservative pre-assembly guard also rejects cases where three times the sum of dense charge matrices plus 2 GiB exceeds 16 GiB. Dense matrices are not actually allocated for the estimate. The H-matrix backend remains selected.

`STOP_REQUESTED` in a new run directory requests termination via the monitor. Do not modify old runs. Failed historical scripts are preserved in each run's `code_snapshot`; the first failed preflight predates code snapshots, and its logging-name error is in `error.json`.

The standard BH-table interpolation is not used for the accepted nonlinear runs. `reference_material_inverse.py` is a copy of the existing FEM's validated inverse of authoritative H(B). `worker.py` supplies it to Radia's private forward-Newton material factory in process memory only. The actual coupled-body and field solvers remain the installed Radia implementation. This is a reproducible application adapter, not an unmodified out-of-the-box BH-table benchmark. No package files are edited.

The `reuse` diagnostic preserves all seven geometries and solver-owned operators, starts block iteration afresh, and changes **only mag_inner_0 Br by +0.1%** to test source update. This perturbed load is not the accepted physical baseline or an optimization benchmark. The `first` result and the 10mm case retain original Br exactly. No timing of moving/rotating a PM body was measured.

Common-point comparison uses the copied, saved FEM `ROI_data.npz`: y=0, 1,920 physical-area quadrature points (20 radial Gauss in r² × 96 azimuth), plus nine centerline depths. It does not define an ROI volume. CV includes all variation and subtracts no linear trend. The copied reference FEM is the p4, 498,093 DOF, 480mm-half-extent solution. No FEM solve is necessary to reproduce the comparison.
