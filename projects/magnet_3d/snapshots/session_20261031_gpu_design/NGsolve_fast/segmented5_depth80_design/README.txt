Five-segment depth80 study / Deer RTX 5090
========================================
Run: runs/opt_segment5_depth80_20261031_v1
Prepared by tools/prepare_setup_optimization.py -> tools/manage.py.
Explicit GPU source reuse_accel_20261030_v1; forward/adjoint gpu-assembly.
Previous 3seg60 and 5seg60 runs and drivers preserved by SHA256 snapshots.

Geometry: 90 inner pieces +2 unsplit outer magnets +steel yoke; 28 angles.
All solid envelopes80mm. Inner pieces15.2mm, four1mm gaps. y intervals(mm):
[-40,-24.8],[-23.8,-8.6],[-7.6,7.6],[8.6,23.8],[24.8,40].
Outer magnets20x20x80mm; yoke extrusion80mm; near-air extent follows depth.
Initial28 angles copy the5seg60 best feasible with group identities preserved.
Left/right opposite signs, front/back same global angle. Original bounds,
x-z dimensions/centers/material laws/strengths unchanged.
Inner volume19824->26904mm3(+35.7143%); outer48000->64000mm3(+33.3333%).
Yoke volume at same angle multiplies80/60; final shape follows main angle.
This compares depth/volume, not segmentation count.

ROI uniform physical-volume ellipsoid full xyz15x10x3mm,center(0,0,35).
mu=volume mean|B|; g=3D affine least-squares fitted gradient(T/m).
J=volume_mean((|B|-mu-g.dot(r-r0))^2)/mu^2
 +4.562227340614752e-5*dot(g,g)/(1T/m)^2.
Lambda exactly inherited, no recalibration. 1T/m is soft only.
Hard mean>=28mT, noncontact gap>=0.5mm, yoke remaining thickness>=3mm.
Intended main/yoke contact retained.621 representative-slab constraints;
all4275 actual prism distances checked; cross-slab gaps>=1mm.
Production p4,scale1.3,outer+-480mm,Newton<1e-12,original CG accuracy.
One worker,8 NGSolve threads,BLAS1; lightweight checks use1thread.
FP64 GPU assembly/native GPU CG/BDDC/cuDSS,persistent state reuse.

Static validation: all solid intervals/volumes/Br/mapping/bounds/ROI/gaps and
constraint directional derivative. Depth-change numerical validation:
10 representative residual shape derivatives(center/near/end in3pairs and
main/yoke),one mixed28 Taylor direction with3 steps,observation/CPU-GPU
consistency. Unchanged derivative formulas; no broad previous benchmark.
Maximum30 SLSQP iterations; best feasible retained. Limit is not convergence.
Strict KKT/global optimum not certified. No automatic extension.
Independent fresh coldp4,p5,outer+-960mm with stock CPU assembly/BDDC and
GPU CG,zero initial potential,reuse disabled. p5 limits:relativeJ<0.5%,
mean<0.05mT,gradientnorm<0.005T/m; outer:<1%,<0.1mT,<0.01T/m.
Cold-vs-selected uses p5 limits; matching mesh adds potentialrel<1e-9,
ROIcomponenterror<1e-10T. ROI49152 vs147456 points with unchanged limits.

Reproduce in NEW unique run only with explicit execution authorization:
python -B tools/prepare_setup_optimization.py --prepare UNIQUE --source-name reuse_accel_20261030_v1 --setup-backend gpu-assembly --adjoint-setup-backend gpu-assembly
python -B segmented5_depth80_design/configure_run.py UNIQUE
python -B segmented5_depth80_design/validate_static.py --name UNIQUE
WSL existing environment:
bash runs/UNIQUE/linux_python.sh segmented5_depth80_design/run_study.py --name UNIQUE --stage initial
bash runs/UNIQUE/linux_python.sh segmented5_depth80_design/run_study.py --name UNIQUE --stage baseline
bash runs/UNIQUE/linux_python.sh segmented5_depth80_design/validate_gradient.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_depth80_design/run_study.py --name UNIQUE --stage optimize
bash runs/UNIQUE/linux_python.sh segmented5_depth80_design/finalize.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_depth80_design/render_geometry.py --name UNIQUE
Windows host timing and provenance audit:
python -B segmented5_depth80_design/report_run.py --name UNIQUE

Outputs: initial/final and60/80 field/residual sections,pixel-depth actual
prism3D with translucentROI,angles.csv,metrics.csv,comparison_60_vs_80.csv,
FINAL_SUMMARY.json,slice_*.npz,meshes and solution data.
No installation,Git,cloud or Library recovery. prepare_depth80.py records
one-time driver adaptation; do not rerun that script.

Recorded execution exception (this run):
At trial28 the existing cuDSS coarse-matrix symmetry guard (relative1e-12)
raised an error. Trial28 remains excluded/unconverged; best converged27 was
sealed by seal_best_after_failure.py, with full traceback retained. No solver
code/tolerance/backend changes or search restart. Independent endpoint checks
validate that selected27. This is a numerical-error stop, not convergence or
the iteration limit. Root numerical cause remains unresolved.
