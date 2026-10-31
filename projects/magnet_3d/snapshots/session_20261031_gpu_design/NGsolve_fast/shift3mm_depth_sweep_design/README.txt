Fixed shift of3x3mm inner magnets;depth60/80/100;Deer RTX5090
============================================================
Parent IDs(1-based):3,4,9,10,15,16;left/right pairs3,6,9.
Only these centers move +z2.0mm:8.5->10.5,13.1->15.1,17.7->19.7.
Their x coordinates remain+-2.8mm. Six parents x5 slabs=30 moved prisms.
All5x5mm centers unchanged. Positions fixed during optimization.
Same28 starting angles from validated opt_segment5_depth80_z40_20261031_v1
selected result, same bounds, no angle repair needed. Minimum initial gap
0.506394479693074mm. All4275 actual prism distances checked per depth.
92 magnets,28 angles:left/right opposite signs;front/back same global angle.
All solids(outer magnets and yoke included) have the condition's depth.
Inner5 slabs with four1mm gaps: lengths11.2/15.2/19.2mm respectively.
Inner volume19824/26904/33984mm3;outer48000/64000/80000mm3.
Yoke volume is recorded for initial and final, since main angle changes it.
ROI full xyz15x10x3mm,center(0,0,40)mm,uniform-volume integration.
J=mean_volume((|B|-mu-g.dot(r-r0))^2)/mu^2
  +4.562227340614752e-5*dot(g,g)/(1T/m)^2.
Same objective/weight/material law/accuracies as prior.1T/m soft only.
Raw RMS(including gradient) is the PRIMARY REPORTED indicator; objective
is not silently replaced by raw RMS. Detrended/mean/gradient/J also reported.
Hard mean>=28mT,noncontact gap>=0.5mm,yoke>=3mm,original bounds.

Separate managed runs:
runs/opt_shift3mm_depth60_z40_20261031_v1
runs/opt_shift3mm_depth80_z40_20261031_v1
runs/opt_shift3mm_depth100_z40_20261031_v1
configure_run invokes tools/prepare_setup_optimization.py ->tools/manage.py.
Source latestz40 run; original reuse_accel lineage. Independent code copies,
generalized depth from template. Same cuDSS diagnostic binary/code retained.
No build/install required; exact hashes compared to prior validated source.
Symmetry threshold remains1e-12; failure matrices/scale/diff/indices retained.
Prior failure root cause remains unresolved; absence of recurrence is not a fix.

Production one worker8NGSolve threads,BLAS1,p4/scale1.3/extent+-480mm.
Local static/one-thread observations do not solve fields. No GPU concurrency.
Each condition:initial field,ROI quadrature check,limited gradient validation,
max30 SLSQP iterations,independent cold/p5/outer+-960/refined ROI,plots.
Gradient: CPU/GPU tangent action,volume observation derivative,5 residual
derivatives(low-center/mid-near/high-end3mm magnets,unmoved,main),one mixed28
Taylor direction with3steps. Fixed-topology ALE; remesher not differentiated.
Independent checks use stock CPU assembly/BDDC,GPU CG,zero initial state,
no residual reuse. p5 limitsJ0.5%,mean0.05mT,g0.005T/m;outer1%,0.1mT,0.01T/m.
Same meshes add cold potentialrel<1e-9,ROI component difference<1e-10T.
Nonlinear residual<1e-12. Iteration limit is not convergence.

Reproduction only in NEW unique managed runs with explicit authorization.
configure_run uses fixed unique names above and refuses existing runs;
adapt names explicitly for a fresh campaign rather than overwrite evidence.
Windows:python -B shift3mm_depth_sweep_design/configure_run.py --depth DEPTH
Windows:python -B shift3mm_depth_sweep_design/validate_static.py --name RUN
WSL existing environment:
bash runs/RUN/linux_python.sh shift3mm_depth_sweep_design/execute_condition.py --name RUN
This executes stages sequentially and stops on any failure. --from-stage
baseline is used only when initial was already separately completed.
Windows host audit:python -B shift3mm_depth_sweep_design/report_run.py --name RUN
Actually inspect all5PNG images, then:
python -B shift3mm_depth_sweep_design/complete_local.py --name RUN --images-reviewed
WSL read-only process check:
bash runs/RUN/linux_python.sh shift3mm_depth_sweep_design/check_job_completion.py --name RUN
After all3conditions complete and reviewed:
python -B shift3mm_depth_sweep_design/compare_conditions.py
Inspect output/depth_comparison.png and record final aggregate QA.
Each run contains fields/meshes/ROI.npz/angles.csv/metrics.csv/comparison.csv,
field/residual sections and actual-prism pixel-depth3D geometry figures.
Common final comparison lives in shift3mm_depth_sweep_design/output.
Original runs/drivers/reference evidence preserved by SHA256.
No Git/cloud/Library recovery/install/unrelated-job stop is part of this work.
