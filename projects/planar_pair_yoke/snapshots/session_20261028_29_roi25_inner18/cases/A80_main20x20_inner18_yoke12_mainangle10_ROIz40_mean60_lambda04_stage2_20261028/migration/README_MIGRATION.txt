Case: yoke 12 mm, main 20 x 20 mm, inner 18 magnets, 10-angle stage 2.
Local completed evaluation 2026-10-28 14:48:08 UTC was preserved:
outer 23.946574149751758 deg, mean 60.15006350821159 mT,
weighted RMS 4181.69083877415 ppm. Initial 15 deg is not used for resume.
Local optimizer stopped at an evaluation boundary; automatic local validation
was stopped at 14:50:57 UTC. No local numerical continuation is authorized now.

Remote case:
/mnt/ngsolve/experiments/A80_main20x20_inner18_yoke12_mainangle10_ROIz40_mean60_lambda04_stage2_20261028_ec2resume
Instance: i-0db84507d8949bf28, ap-northeast-1; keep running after completion.
Environment reused: /mnt/ngsolve/experiments/ec2_parallel_20261025
Python 3.11.17, NGSolve 6.2.2608; 3 FEM processes x 24 NGSolve threads,
BLAS/OpenMP/NumExpr environment capped at 1; maximum 72 NGSolve threads.
All temporary/cache/data files reside on EBS.

Read-only status from Deer:
python migration/transport_ec2.py script migration/remote_status.py
Run from the case folder; the existing SSH key is referenced, never copied.
Heartbeat is not numerical advance. read_live.py records both independently.

Cross-platform gate reuses exactly the three saved local meshes and angles,
but solves cold. Windows VOL CRLF labels are normalized in memory for Linux;
indices, coordinates, material law, mesh file bytes and accuracy are unchanged.
The original first failed import logs remain in batches/consistency.
The corrected attempt is batches/consistency_after_crlf_fix.
The fresh EC2 objective/gradients seed continuation only after the consistency
gate passes. SLSQP Hessian history resets; accepted iteration history remains.
Independent cold/fine/expanded boundary final checks remain mandatory.
