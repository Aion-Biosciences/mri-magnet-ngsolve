# ROI z25 mm case: completed handoff

Depth60 optimization, independent p3/p4 cold and expanded-boundary checks, figures, axis and ROI-height scans are complete.
Depth80 was explicitly stopped by the user; its best converged candidate, interrupted status and full history are preserved. Do not restart it without a new instruction.

Final numeric summary: output/comparison.json and output/numerical_QA.json.
Full verified data: remote_snapshot/ (14,716 files); exact EBS counterpart is recorded in transfer/backup_verified.json.
Final PNGs and the 2.62 MB reproduction ZIP: output/.
Library IDs and final job/EC2 state: completion.json.
All final deliverables were also returned to EBS and verified: delivery_verification.json.

EC2 i-0db84507d8949bf28 remains running intentionally. No compute jobs or logged-in user sessions were found at 2026-10-28T05:15:53 UTC. No stop, restart, new compute, or new-case Git push was performed during closure.

Important interpretation: the depth60 mean field decreased from 37.39463 to 32.45328 mT. Residual RMS improved in both ppm and mT. No 3D 50 mT constraint was imposed. The result is a locally optimized candidate under the documented practical criterion, not a strict KKT/global certificate.
ROI height scan points z10 and z11 mm intersect magnetic material and are invalid as air-ROI statistics. Axis derivatives near z11.4 mm have visible step-size sensitivity; ROI-band derivative comparisons are much more stable. See the graph/CSV and quality record.
