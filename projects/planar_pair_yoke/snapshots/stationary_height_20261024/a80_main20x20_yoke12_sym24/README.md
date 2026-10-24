# A80 main20x20 / yoke12 /24 inner magnets /12 left-right pairs

Final local candidate: **z=52.079944738 mm**, cold center |B| **32.78840441 mT**.
Stop: Iteration limit reached. Total SLSQP callbacks=30; state evaluations=30.
Optimizer success=False; reaching the iteration cap is not convergence.
The total includes 1 initial-feasibility callbacks and 29 height-optimization callbacks.
Sensitivity evaluations=30, each containing24 reduced tangent right-hand sides. The final selection is a separately recorded one-shot bound projection after maxiter; see below. No additional optimizer iterations were run.
Upper70mm bound reached=False. No global maximum or absence of a better nonsymmetric design is claimed.
Native h=0.025mm checks all passed=True. Recovery-variation checks passed=True.

## Final bound correction, separate from optimizer convergence

The raw30-iteration result ended with maximum strength=3.000000224222, exceeding3 by 2.24221732e-07. The optimizer's strictly feasible stored best was still the initial point; the unmodified optimizer_result is retained separately.
The last candidate's12 source vectors were radially shortened to s<=3, preserving angles and target height. This is an explicit feasibility correction, not a tolerance relaxation or a claim of machine-roundoff-only error. One new warm state evaluation, zero additional optimizer iterations, took 16.950s and passed unchanged recovered-gradient and bound tests.
The projected candidate was then independently cold-validated on base/fine/expanded-boundary meshes. Original latest and feasible-best checkpoints are retained. Original SLSQP status remains iteration-limit, not convergence.
The correction helper confirmed NGSolve1thread, but imported NumPy before setting its thread environment; its actual BLAS thread count was not measured. The exact executed source is preserved in inputs/executed_project_final_candidate.py and the reproduction helper now sets the environment first. This correction timing is not a controlled thread benchmark. Main optimization/validations use1thread as specified.

## Exact geometry and initialization

Source retained unchanged: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x20_yoke8_24inner_sym12_stationary_height25_upper70_20261024_070633`. Its final candidate was z=53.927958770mm.
Main left x[-40,-20],z[0,20]mm,+z; main right x[20,40],z[0,20]mm,-z. Fixed main strength1.
Yoke x[-40,40],z[-12,0]mm. Inner bodies are24 fixed axis-parallel3x3mm squares.
Rows z=3,7.5,12,16.5mm; each has x=[-49/3,-11.75,-43/6,43/6,11.75,49/3]mm.
Minimum inner-to-solid gap1.5mm. Full-domain FEM at +/-960mm, no half-domain boundary condition.
The previous configuration has the same24magnets, main20x20mm, positions, pairing and materials. Only yoke thickness8->12mm changed, with its upper face fixed at z=0.

All24 initial magnetizations use the exact saved feasible yoke8 best components. No new angular averaging, row copying, source rescaling or position change is performed. The unchanged pair map ties only left/right counterparts.
No previous mesh/solution vector was loaded. New base/fine/expanded meshes and states belong only to this case.
All initialization sources, pair membership and raw previous values are saved in config/initialization.json and config/pair_mapping.csv.

## Yoke-thickness comparison

|state|targetzmm|center mT|ROI mean mT|ROI CV ppm|
|---|---:|---:|---:|---:|
|previous_A80_yoke8_upper70|53.9279588|23.7108042|23.9685041|11262.595|
|A80_24_initial_at_previous_height|53.9279588|31.9768831|32.2188188|8679.768|
|A80_24_initial_stationary_root|51.7633962|32.2202802|32.5632502|11033.433|
|final_base_cold|52.0799447|32.7884044|33.1370503|11019.815|
|final_mesh_refined|52.0799447|32.7881059|33.1367527|11019.937|
|final_boundary_expanded|52.0799447|32.7459300|33.0945467|11033.328|

At the old yoke8 target height, the unchanged magnetization on yoke12 has native gx/gz=[0.00042621878248993994, -211.88976036937146] microT/mm; it is not a stationary point there.
The same field's high stationary root is diagnosed separately before magnetization is optimized. Initial steel diagnostics are a saved-state read, not an additional solve.
Previous yoke8 optimizer time=1912.443s; current yoke12 optimizer time=2391.455s. Both use one CPU thread, but independent meshes/workload differ, so this is not a controlled hardware speedup comparison.

## Material, source convention and reduced variables

2D Ay, infinite-depth approximation; physical_depth60mm is metadata, not a finite-length3D calculation.
N40 Hc=969969 A/m, recoil mur=1.05; strength s multiplies the original magnetic source and remains0..3.
At s=0, the magnet material region remains mur1.05. Strength3 is a virtual source multiplier, not a claim about manufacturable N40.
Steel uses unchanged ma2015 PCHIP H(B), table endpoint1.91T/H15000A/m, vacuum_c1 extension with0.05T transition.

Angle0=+x, positive toward+z. For each row and |x|, theta_left=-theta_right modulo360deg and strength_left=strength_right.
The reduced vector contains12 right-pair Mx/Hc values qx,12 right-pair Mz/Hc values qz and height/10.
Reconstruction: Mx_left=Mx_right=Hc*qx; Mz_left=-Hc*qz, Mz_right=Hc*qz.
The48x24 expansion matrix E is in config/full_source_expansion_matrix.csv; each column has two signed material supports.
Chain rule: dR/dq=(dR/dfull)E. One consistent converged Jacobian factorization is shared by24 reduced tangent solves.
Both mirror contributions are assembled into each RHS; this is not48 independent state tangents or one scalar adjoint solve.
Cartesian disks qx^2+qz^2<=9 avoid undefined angle sensitivity at zero strength. No field lower bound or denominator clipping is added.
Pair metadata is separate from the24 full magnet values in every checkpoint and iteration record.

|pair|left ID|right ID|abs x mm|z mm|right angle deg|left angle deg|strength|
|---|---|---|---|---|---|---|---|
|1|1|6|16.333333333333332|3.0|84.79347165196141|-84.79347165196141|2.9999999999999996|
|2|2|5|11.75|3.0|80.01043426923164|-80.01043426923164|2.9999999999999996|
|3|3|4|7.166666666666667|3.0|70.06897697460272|-70.06897697460272|2.9999999999999996|
|4|7|12|16.333333333333332|7.5|80.64918593301711|-80.64918593301711|2.9999999999999996|
|5|8|11|11.75|7.5|69.1397786844311|-69.1397786844311|2.9999999999999996|
|6|9|10|7.166666666666667|7.5|51.30839354451399|-51.30839354451399|2.9999999999999996|
|7|13|18|16.333333333333332|12.0|79.57533029390281|-79.57533029390281|3.0|
|8|14|17|11.75|12.0|63.95233674326341|-63.95233674326341|2.9999999999999996|
|9|15|16|7.166666666666667|12.0|43.35829604772885|-43.35829604772885|2.9999999999999996|
|10|19|24|16.333333333333332|16.5|81.97024168781236|-81.97024168781236|3.0|
|11|20|23|11.75|16.5|63.60291478410961|-63.60291478410961|2.999999999999999|
|12|21|22|7.166666666666667|16.5|41.320991961408566|-41.320991961408566|2.9999999999999996|

## Objective, branch, numerical validation

Maximize the nonzero smooth stationary-point height at x=0 within10..70mm. Only recovered gz=0 is constrained.
Recovered gx is monitored in every candidate. Native FEM gx/gz are independently checked in the initial diagnosis and final cold/fine/boundary validation; native gradients are not evaluated at every optimizer candidate. FEM values are never reflected or averaged.
Geometry/material/outer box/refinement regions are symmetric; unstructured mesh connectivity need not be mirrored.
Raw Bx even and Bz odd defects are reported under field_symmetry, including center Bz.
The initial central-line scan identified all sign-change candidates. The native-checked nonzero negative-curvature root closest to the previous yoke8 high branch was selected; all roots are retained.
A low-field cusp is not a smooth stationary solution. Branch logs retain vertical curvature and both-side signs.
No existence/uniqueness proof outside this local branch or symmetric design subspace is made.

Gradient recovery: x radius0.8mm,9 samples,degree4; z samples9..71mm at0.05mm; quintic B-spline knots0.5mm.
The70..71mm margin is diagnostic only. No candidate above70mm was optimized.
Reduced Cartesian and pair-angle/strength mixed directions were checked at the initial root and69mm.
Maximum directional relative error=2.08647187e-06; Taylor orders=[1.9996455926320358, 1.9994379269638727, 2.000524837678144, 1.9995409438012408].
No AD through Newton history: implicit converged residual sensitivities plus analytic recovery/height derivatives.
Internal recovered gz target1e-9T/mm, SLSQP ftol1e-10, nonlinear relative residual2e-14, maximum55Newton updates.
Physical native acceptance tolerances stay gx=1.111774912,gz=1.805295332 microT/mm.
The new pre-optimization calibration never changes these tolerances to fit a result.

Base p3 mesh hfactor0.65/localh0.143mm; fine hfactor0.50/localh0.110mm; separate expanded boundary+/-1920mm uses base hfactor0.65.
All final states are independently cold-started from zero. A new mesh is generated before each fine/boundary check; the raw mesh_regenerated=false flag means final_checks itself loads the prepared mesh.
Expanded-boundary differences also include independent-remeshing error; they are not pure boundary-error bounds.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|recovered2D root z mm|
|---|---:|---:|---:|---:|---:|
|base|582,478|32.78840441|0.001386|0.000265|52.07994449|
|mesh_refined|972,052|32.78810593|-0.007192|0.009749|52.08002221|
|boundary_expanded|991,327|32.74593002|0.001077|-0.325607|52.07720240|

Boundary-expanded center change=-42.474386 microT; recovered root dz=-0.002742095mm.

|case|FD halfwidth mm|gx microT/mm|gz microT/mm|
|---|---:|---:|---:|
|base|0.025|0.001386|0.000265|
|base|0.050|0.000928|0.004619|
|base|0.100|0.001044|0.034011|
|base|0.200|0.001805|0.130515|
|base|0.400|0.000898|0.527097|
|base|0.800|0.001178|2.109718|
|mesh_refined|0.025|-0.007192|0.009749|
|mesh_refined|0.050|-0.001166|0.016000|
|mesh_refined|0.100|-0.000666|0.040363|
|mesh_refined|0.200|0.000163|0.140682|
|mesh_refined|0.400|0.000125|0.536231|
|mesh_refined|0.800|0.000168|2.118968|
|boundary_expanded|0.025|0.001077|-0.325607|
|boundary_expanded|0.050|0.000449|-0.320978|
|boundary_expanded|0.100|0.000384|-0.291862|
|boundary_expanded|0.200|0.000423|-0.195287|
|boundary_expanded|0.400|0.000225|0.201229|
|boundary_expanded|0.800|0.000341|1.783798|

Large finite-span differences have truncation error. Point acceptance uses preregistered h=0.025mm, with independent meshes and multiple fit settings.
Recovery radii0.4/0.8/1.2mm, knot0.25/0.5mm, x degree4/6 and z step0.025/0.05mm are recorded.
Numerical pass does not certify exactly zero continuum gradients or eliminate material uncertainty.

|case|sample maximum T|samples above1.91T /total|sample fraction|
|---|---:|---:|---:|
|yoke12 initial base|2.0444162|427/125769|0.339511%|
|base|2.0008546|17/125769|0.013517%|
|mesh_refined|2.0133309|33/206087|0.016013%|
|boundary_expanded|2.0032440|18/118419|0.015200%|

Previous yoke8 fine result:32082/141099 samples(22.7372%),maximum2.6059407666T.
Seven interior barycentric samples per steel triangle; sample fraction is NOT area fraction, and corner sample maximum is mesh dependent.
The unchanged vacuum_c1 tail preserves endpoint value/slope and approaches vacuum differential reluctivity. No alternate-tail optimization or measured-lot validation was performed.

## Reference ROI and timing

The10x2mm ellipse is centered at this candidate height; it is a reference diagnostic, not the active objective.
Uniform physical-area weights, no linear-trend subtraction. Mean=33.13705032mT,
mean-normalized RMS/CV=11019.81483ppm; sampled p2p=44926.21691ppm.
50x200,100x400 and160x640 area quadrature convergence is recorded. Plot ppm is center-normalized, unlike mean-normalized CV.

One NGSolve/BLAS CPU thread, BELOW_NORMAL, sequential heavy solves follows the repository resource policy.
The full domain remains solved; halving source variables is not asserted to halve runtime.

|timed scope|seconds|
|---|---:|
|initial_total_s|198.541|
|initial_mesh_s|7.102|
|initial_nonlinear_s|186.942|
|gradient_validation_and_calibration_s|386.322|
|optimizer_total_s|2391.455|
|optimizer_nonlinear_s|1614.557|
|optimizer_sensitivity_s|765.663|
|post_optimizer_bound_projection_s|16.950|
|initial_saved_state_ROI_and_steel_s|5.371|
|optimizer_other_s|11.235|
|final_base_checks_s|200.135|
|final_mesh_refined_checks_s|360.564|
|final_boundary_expanded_checks_s|296.175|
|mesh_refined_generation_s|11.679|
|boundary_expanded_generation_s|12.371|
|figures_and_PDF_s|63.001|
|final_figure_pass_s|63.001|
|local_profile_PNG_from_CSV_s|0.288|
|geometry_label_plot_s|1.552|
|previous_comparison_PNG_s|0.211|
|independent_PDF_render_s|0.826|

Measured nonoverlapping sections total=3945.443s. initial_total includes its mesh/cold/diagnosis;
optimizer_total includes nonlinear/sensitivity/other and must not be summed again with them. Startup, editing, connection waits and orchestration are excluded.

## Saved outputs and reproduction

- [Comparison table](results/comparison.csv)
- [Yoke8/yoke12 comparison](figures/previous_yoke8_vs12.png)
- [All24 final magnets](results/optimal_magnets.csv)
- [Twelve final pairs](results/optimal_pairs.csv)
- [Initial/final layout](figures/configuration_initial_final.png)
- [Numbered four-row detail](figures/configuration_magnets_detail.png)
- [Absolute |B|](figures/Bnorm_initial_final.png)
- [Spatial gradient](figures/spatial_gradient_initial_final.png)
- [Central line](figures/central_line_comparison.png)
- [Local branch profile](figures/stationary_local_profiles.png)
- [Reference ROI ppm](figures/final_ROI_center_ppm.png)
- [Iteration history](figures/optimization_history.png)
- [Figure PDF](stationary_height_trial_report.pdf)

Source preservation hashes are checked before/after; outputs are indexed by artifact_manifest.json. No source deletion, repo edit, new push, external transfer, GPU or installation.
Local raw meshes/solutions are retained and are not backed up by Git in this task.
To reproduce, create another unique case, copy code/config, update config/optimization.json mesh_file and initial_solution (null before creating its initial mesh).
Run verify_contract.py before the initial mesh; prepare_initial.py; diagnose_saved_initial.py (read-only saved-state metrics); validate_extended_height25.py; optimize_height.py (max30total); if the same tiny final violation is reproduced, project_final_candidate.py once (no optimizer); run_final_pipeline.py; render_saved_outputs.py; finalization/QA.
Do not rerun an optimizer into this completed folder. Do not load old solutions on a new mesh. Final workflow sessions and visual QA are recorded in results/.
