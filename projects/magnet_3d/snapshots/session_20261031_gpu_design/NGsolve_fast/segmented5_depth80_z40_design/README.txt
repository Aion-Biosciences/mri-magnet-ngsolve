Depth80 / five segments / ROI center40mm / Deer RTX5090
====================================================
Run: runs/opt_segment5_depth80_z40_20261031_v1
Managed source: opt_segment5_depth80_20261031_v1, latest reuse_accel lineage.
Initial28 angles exactly from independently validated z35 trial27.
The only physical condition changed is ROI center z35->40mm.
92 magnets: inner15.2mm x5 plus four1mm gaps over80mm; outer20x20x80;
yoke80mm. Left/right opposite angles, front/back equal global angles.
Fixed bounds, materials, minimum gap0.5mm, mean>=28mT, yoke>=3mm.
Uniform volume ellipsoid full xyz15x10x3mm,center(0,0,40)mm.
J=mean_volume((|B|-mu-g.dot(r-r0))^2)/mu^2
  +4.562227340614752e-5*dot(g,g)/(1T/m)^2.
Lambda fixed;1T/m soft target, no hard gradient limit.
Production p4,scale1.3,outer+-480mm,one worker8NGSolve threads,BLAS1.
Smoke tests one thread. Newton<1e-12 and original linear accuracy preserved.

cuDSS change: diagnostics only, relative asymmetry guard remains1e-12.
Every check logs diff/norm/indices/values. Failure saves full CSR/free mask.
No symmetrization, precision relaxation or root-cause fix claimed.
Synthetic3x3 negative test distinguishes deliberate failure from real solves.
gpu_coarse.cpp/py here reproduce instrumentation; build uses existing deps.
Reporting-only center point now follows config rather than hardcoded35mm.
Initial execution discovered that legacy reporting value after the solve;
center_reporting_before preserves old records, correction uses saved axis40.
Volume objective, field and constraints were already correctly at40mm.
Inactive legacy case_spec command-line assertions and old export scripts
retain their historical35mm assumptions; these drivers do not invoke them.

New-run reproduction, only with explicit execution authorization:
python -B tools/prepare_setup_optimization.py --prepare UNIQUE --source-name opt_segment5_depth80_20261031_v1 --setup-backend gpu-assembly --adjoint-setup-backend gpu-assembly
python -B segmented5_depth80_z40_design/configure_run.py UNIQUE
WSL existing installed environment, project cwd:
bash runs/UNIQUE/linux_python.sh runs/UNIQUE/code/gpu_coarse_build.py
bash runs/UNIQUE/linux_python.sh runs/UNIQUE/code/gpu_coarse_smoke.py --label diagnostic_smoke --cached
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/validate_preflight.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/run_study.py --name UNIQUE --stage initial
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/run_study.py --name UNIQUE --stage baseline
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/validate_gradient.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/run_study.py --name UNIQUE --stage optimize
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/finalize.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/cross_evaluate.py --name UNIQUE
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/render_geometry.py --name UNIQUE
Windows host timing/provenance audit:
python -B segmented5_depth80_z40_design/report_run.py --name UNIQUE
Inspect images before delivery. Max30 optimizer iterations, no automatic extension.
Failure must be diagnosed and best converged feasible selected explicitly;
do not run finalize blindly after optimization failure.

Independent coldp4,p5,outer+-960mm: fresh zero initial field, stock CPU
assembly/BDDC, GPU CG, no reuse. Same acceptance thresholds as prior run.
p5: relativeJ<0.5%,mean<0.05mT,gradientnorm<0.005T/m;
outer: <1%,<0.1mT,<0.01T/m. ROI49152 vs147456 volume points.
Cross-observation: both saved p4/p5 final fields at both35/40 ROIs;
checks reported separately because meshes refined near native ROI.
No extra field solves for cross evaluation. Native comparison figures have
row-specific centers; use cross_ROI_comparison.csv for fixed-ROI comparison.
Static actual-prism images use pixel depth buffer and translucent ROI.
Original and previous runs/drivers preserved by SHA256; no Git/cloud/install.

Recorded outcome:30 iteration limit, no numerical-error stop, no convergence
or global-optimum certification. Cold/p5/outer/refined-ROI checks accepted.
J1.8645432046153338e-4 ->2.057869649663335e-5 at z40 (-88.9631%).
Mean55.7148 ->42.4060mT; detrendedRMS12701.6 ->2986.3ppm;
gradient0.74210 ->0.50556T/m. Minimum gap0.50639448mm,yoke3.251129mm.
At fixed z35,new/old J is41.1787: z35 uniformity was not constrained.
Real coarse checks159,failures0,max relative asymmetry1.32095e-15.
Previous z35 trial28 root cause remains unresolved; no fix claimed.
7 generated images visually reviewed. All execution jobs finished.
Final records:validation/final_audit.json,deliverables_QA.json,
coarse_symmetry_summary.json,job_completion.json;output/artifact_manifest.json.
Final process check (read only):
bash runs/UNIQUE/linux_python.sh segmented5_depth80_z40_design/check_job_completion.py --name UNIQUE
After actual image inspection, Windows completion record:
python -B segmented5_depth80_z40_design/complete_local.py --name UNIQUE --images-reviewed
