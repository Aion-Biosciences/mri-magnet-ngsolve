ACTIVE stage2 continuation, 2026-10-28 12:15 UTC.
Do not duplicate launch. Read .progress/*/status.json or run read_live.py first.
Current run optimize_continuation-20261028T121532-fecb2e3d, monitor child47728, numerical worker45620. Exec session81891.
Earlier optimize_recovered numerical PID46540 was stopped for implementation correction and confirmed absent.
Initial stage2 solved mean64.4523666979mT, center64.2705212666mT, weighted6403.274753ppm, residual1.79750004e-14.
Best before continuation mean65.7462964193mT weighted6311.245469ppm. Best physical mesh and field are hashed in evaluations/resume_seed and results/resume_seed.json.
Source stage1 remains untouched. M3/M4 strength0 became fixed1 with stored direction0deg convention. Initial angle projection changed2pairs by0.80871/3.81395deg to gap0.50001mm.
All9 mirror-pair body/magnetization angles vary; all inner strength1 fixed. Main20x20 at15deg and yoke/centers fixed. ROI40 full15x3mm, mean>=60mT, lambda0.4. Exact polygon gap>=0.5mm checked before every FEM. No EC2/Git/3D.
Recovery: invalid geometry SQP trials use explicitly non-FEM Taylor extension; no invalid field accepted. Rebase moved from major-iteration callback to AFTER local SLSQP completion to avoid interrupting merit line search. Small tests in results/rebase_fix_test.json.
Exact fixed/moving domain form split passed residual and Jacobian action comparison with difference0; assembly10.34->4.82s. Map assignment tested difference0. Shape adjoint/tangent algebra test passed, no routine PDE finite differences.
Once optimizer completes inspect results/optimization_result.json and selected_candidate.json. Do not call strict convergence unless recorded passed.
Next: prepare_validations.py (once), then in validation/base,refined,expanded run monitor.py with4NGthreads/BLAS1 and code/run_stage2.py validate --label cold,fine,outer respectively. These are independent and may run3concurrently. Verify mean>=.060T, geometrygap, residual. If floor violation, report and narrowly restore; do not relax physical floor.
Then export_final.py, finish_light.py; inspect PNG via view_image. ZIP must stay<10MB; heavydata local withSHA index. Gather progress evidence, source hashes unchanged. Library currenthelpers are in transfer_helpers. Preparedupload helper batch first; only formal unavailable fallback directcreate permitted. Save returned IDs/receipts; Windowsxattrs failure aftersuccess must NOT cause reupload.
Parent task01a172a9-5a17-7270-a374-64b5f526400d expects concise actual progress and final IDs; commentary is the progress route. Continue through complete verification/delivery, not merely background launch.
