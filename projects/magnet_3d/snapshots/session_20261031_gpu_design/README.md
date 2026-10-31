# GPU acceleration and segmented magnet design archive

Private repository: Aion-Biosciences/mri-magnet-ngsolve. Authorized session archive, covering work across date boundaries.
The NGsolve_fast tree is frozen evidence. Do not execute writers inside this snapshot. Copy it to a new workspace and prepare unique runs with tools/manage.py.
Original local workspace: C:\dev\NGsolve_fast. SHA256/size/path and inclusion disposition are in catalog/session_20261031_gpu_design/source_inventory_*.json.
Large meshes, saved fields, arrays, compiled libraries and other omitted originals remain local; this Git archive is not their full backup.
CUDA/cuDSS extension source, run-local code/configuration, physical model, bounds, diagnostics, validation records, images and result tables are retained. See NGsolve_fast/GPU_HANDOFF.md and each design driver README for runtime/build/reproduction details.

## Scope

GPU assembly/BDDC/reuse benchmarks and optimizer validation; 3 segments at depth60; 5 segments at depth60/80; ROI z35 to z40; fixed +z2mm shift of all six 3x3mm inner parent magnets at depths60/80/100.
The three shifted conditions share the same initial28 angles, full15x10x3mm ellipsoid ROI centered at(0,0,40)mm and lambda4.562227340614752e-5. Raw RMS includes the fitted gradient; the optimized objective remains detrended variance/mean squared plus the weighted squared3D gradient.

| Depth mm | Initial raw ppm | Final raw ppm | Final mean mT | Final gradient T/m | Iterations | Stop |
|---:|---:|---:|---:|---:|---:|---|
| 60 | 12034.422 | 6829.622 | 32.551032 | 0.292441 | 12 | Numerical symmetry guard failure in eval_0013_86bab7bd6c3a3af7_linesearch; best converged feasible retained |
| 80 | 9675.288 | 5170.184 | 36.295140 | 0.227896 | 30 | Iteration limit reached |
| 100 | 7872.968 | 4794.002 | 40.397324 | 0.233472 | 30 | Iteration limit reached |

All adopted final fields passed independent cold/p5/outer-boundary/ROI checks. Numerical stops and iteration limits are not convergence certificates. The60mm trial13 was rejected by the unchanged1e-12 symmetry guard; its saved matrix confirms input BDDC coarse nonsymmetry before cuDSS factorization, while upstream root cause remains unresolved.
See NGsolve_fast/shift3mm_depth_sweep_design/output/ for the matched comparison and each run/output/ for figures and tables. Prior scientific results and source bytes remain unchanged. Credentials, authentication receipts and environment caches are excluded. No repository visibility/permission changes or force push are part of this archive.
