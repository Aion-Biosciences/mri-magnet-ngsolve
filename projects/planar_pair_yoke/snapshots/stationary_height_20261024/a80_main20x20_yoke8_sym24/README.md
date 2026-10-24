# A80 main20x20 / yoke8 /24 inner magnets /12 left-right pairs

Final local candidate: **z=53.927958770 mm**, cold center |B| **23.71080423 mT**.
Stop: Iteration limit reached. Total SLSQP callbacks=30; state evaluations=31.
Optimizer success=False; reaching the iteration cap is not convergence.
The total includes 1 initial-feasibility callbacks and 29 height-optimization callbacks.
Sensitivity evaluations=30, each containing24 reduced tangent right-hand sides. Final roundoff projection applied=True; the projected design was re-evaluated before independent cold checks.
Upper70mm bound reached=False. No global maximum or absence of a better nonsymmetric design is claimed.
Native h=0.025mm checks all passed=True. Recovery-variation checks passed=True.

## Exact geometry and initialization

Source retained unchanged: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x10_twelve_inner_stationary_height25_upper70_20261024_054601`. Its final candidate was z=47.984833830mm.
Main left x[-40,-20],z[0,20]mm,+z; main right x[20,40],z[0,20]mm,-z. Fixed main strength1.
Yoke x[-40,40],z[-8,0]mm. Inner bodies are24 fixed axis-parallel3x3mm squares.
Rows z=3,7.5,12,16.5mm; each has x=[-49/3,-11.75,-43/6,43/6,11.75,49/3]mm.
Minimum inner-to-solid gap1.5mm. Full-domain FEM at +/-960mm, no half-domain boundary condition.
The previous twelve-magnet configuration has main20x10mm and yoke5mm. Multiple geometry changes and a new LR symmetry restriction are combined; no individual causal attribution is made.

Existing lower rows use the periodic circular mean of old right angle and negative old left angle, with mean strength.
New rows copy the symmetrized old z7.5mm row at nonzero strength, preserving angular continuity without tying different rows together.
No previous mesh/solution vector was loaded. New base/fine/expanded meshes and states belong only to this case.
All initialization sources, pair membership and raw previous values are saved in config/initialization.json and config/pair_mapping.csv.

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
|1|1|6|16.333333333333332|3.0|61.803260420913055|-61.803260420913055|2.9999999999999996|
|2|2|5|11.75|3.0|73.09539573277557|-73.09539573277557|3.0|
|3|3|4|7.166666666666667|3.0|67.88023444486355|-67.88023444486355|3.0|
|4|7|12|16.333333333333332|7.5|66.85464084827603|-66.85464084827603|2.999999999999999|
|5|8|11|11.75|7.5|60.961600069441396|-60.961600069441396|2.9999999999999996|
|6|9|10|7.166666666666667|7.5|47.41103486306809|-47.41103486306809|2.9999999999999996|
|7|13|18|16.333333333333332|12.0|70.29099113938723|-70.29099113938723|2.999999999999999|
|8|14|17|11.75|12.0|57.11090974836572|-57.11090974836572|2.9999999999999996|
|9|15|16|7.166666666666667|12.0|39.400311003656725|-39.400311003656725|3.0|
|10|19|24|16.333333333333332|16.5|74.90496387800465|-74.90496387800465|2.9999999999999996|
|11|20|23|11.75|16.5|57.89873555007166|-57.89873555007166|3.0|
|12|21|22|7.166666666666667|16.5|37.690050508357324|-37.690050508357324|2.9999999999999996|

## Objective, branch, numerical validation

Maximize the nonzero smooth stationary-point height at x=0 within10..70mm. Only recovered gz=0 is constrained.
Raw gx remains monitored in every candidate and independently checked; FEM values are never reflected or averaged.
Geometry/material/outer box/refinement regions are symmetric; unstructured mesh connectivity need not be mirrored.
Raw Bx even and Bz odd defects are reported under field_symmetry, including center Bz.
The initial central-line scan identified all sign-change candidates; the highest native-checked nonzero negative-curvature root was selected.
A low-field cusp is not a smooth stationary solution. Branch logs retain vertical curvature and both-side signs.
No existence/uniqueness proof outside this local branch or symmetric design subspace is made.

Gradient recovery: x radius0.8mm,9 samples,degree4; z samples9..71mm at0.05mm; quintic B-spline knots0.5mm.
The70..71mm margin is diagnostic only. No candidate above70mm was optimized.
Reduced Cartesian and pair-angle/strength mixed directions were checked at the initial root and69mm.
Maximum directional relative error=2.82908012e-05; Taylor orders=[1.9997255531989728, 1.9995376934480948, 2.0012776473005696, 1.99949425137731].
No AD through Newton history: implicit converged residual sensitivities plus analytic recovery/height derivatives.
Internal recovered gz target1e-9T/mm, SLSQP ftol1e-10, nonlinear relative residual2e-14, maximum55Newton updates.
Physical native acceptance tolerances stay gx=1.111774912,gz=1.805295332 microT/mm.
The new pre-optimization calibration never changes these tolerances to fit a result.

Base p3 mesh hfactor0.65/localh0.143mm; fine hfactor0.50/localh0.110mm; separate expanded boundary+/-1920mm uses base hfactor0.65.
All final states are independently cold-started from zero. A new mesh is generated before each fine/boundary check; the raw mesh_regenerated=false flag means final_checks itself loads the prepared mesh.
Expanded-boundary differences also include independent-remeshing error; they are not pure boundary-error bounds.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|recovered2D root z mm|
|---|---:|---:|---:|---:|---:|
|base|563,470|23.71080423|-0.000123|0.003845|53.92795875|
|mesh_refined|937,438|23.71058238|-0.001303|0.005516|53.92802990|
|boundary_expanded|973,318|23.68550537|-0.000632|-0.062332|53.92720260|

Boundary-expanded center change=-25.298853 microT; recovered root dz=-0.000756154mm.

|case|FD halfwidth mm|gx microT/mm|gz microT/mm|
|---|---:|---:|---:|
|base|0.025|-0.000123|0.003845|
|base|0.050|0.000068|0.003845|
|base|0.100|0.000889|0.022890|
|base|0.200|0.000345|0.095492|
|base|0.400|0.000288|0.385928|
|base|0.800|0.000223|1.547553|
|mesh_refined|0.025|-0.001303|0.005516|
|mesh_refined|0.050|-0.000252|0.014013|
|mesh_refined|0.100|0.000110|0.031085|
|mesh_refined|0.200|0.000451|0.102516|
|mesh_refined|0.400|0.000314|0.392189|
|mesh_refined|0.800|-0.000058|1.554016|
|boundary_expanded|0.025|-0.000632|-0.062332|
|boundary_expanded|0.050|0.000010|-0.062332|
|boundary_expanded|0.100|0.000700|-0.043941|
|boundary_expanded|0.200|0.000106|0.029103|
|boundary_expanded|0.400|0.000306|0.319259|
|boundary_expanded|0.800|-0.000012|1.480960|

Large finite-span differences have truncation error. Point acceptance uses preregistered h=0.025mm, with independent meshes and multiple fit settings.
Recovery radii0.4/0.8/1.2mm, knot0.25/0.5mm, x degree4/6 and z step0.025/0.05mm are recorded.
Numerical pass does not certify exactly zero continuum gradients or eliminate material uncertainty.

|case|sample maximum T|samples above1.91T /total|sample fraction|
|---|---:|---:|---:|
|base|2.5756616|19397/84707|22.898934%|
|mesh_refined|2.6059408|32082/141099|22.737227%|
|boundary_expanded|2.5991908|19404/84889|22.858085%|

Previous twelve-magnet fine result:17436/93429 samples(18.6623%),maximum2.6321504296T.
Seven interior barycentric samples per steel triangle; sample fraction is NOT area fraction, and corner sample maximum is mesh dependent.
The unchanged vacuum_c1 tail preserves endpoint value/slope and approaches vacuum differential reluctivity. No alternate-tail optimization or measured-lot validation was performed.

## Reference ROI and timing

The10x2mm ellipse is centered at this candidate height; it is a reference diagnostic, not the active objective.
Uniform physical-area weights, no linear-trend subtraction. Mean=23.96850405mT,
mean-normalized RMS/CV=11262.59450ppm; sampled p2p=45919.56341ppm.
50x200,100x400 and160x640 area quadrature convergence is recorded. Plot ppm is center-normalized, unlike mean-normalized CV.

One NGSolve/BLAS CPU thread, BELOW_NORMAL, sequential heavy solves follows the repository resource policy.
The full domain remains solved; halving source variables is not asserted to halve runtime.

|timed scope|seconds|
|---|---:|
|initial_total_s|176.592|
|initial_mesh_s|6.428|
|initial_nonlinear_s|165.684|
|gradient_validation_and_calibration_s|324.767|
|optimizer_total_s|1912.443|
|optimizer_nonlinear_s|1188.359|
|optimizer_sensitivity_s|712.281|
|optimizer_other_s|11.802|
|final_base_checks_s|163.155|
|final_mesh_refined_checks_s|276.163|
|final_boundary_expanded_checks_s|272.261|
|mesh_refined_generation_s|10.866|
|boundary_expanded_generation_s|12.113|
|figures_and_PDF_s|120.208|
|final_figure_pass_s|60.065|
|local_profile_PNG_from_CSV_s|0.292|
|geometry_label_plot_s|1.446|
|previous_comparison_PNG_s|0.218|
|independent_PDF_render_s|1.679|

Measured nonoverlapping sections total=3272.202s. initial_total includes its mesh/cold/diagnosis;
optimizer_total includes nonlinear/sensitivity/other and must not be summed again with them. Startup, editing, connection waits and orchestration are excluded.

## Saved outputs and reproduction

- [Comparison table](results/comparison.csv)
- [Previous12/new24 comparison](figures/previous_twelve_vs24.png)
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
Run verify_contract.py before the initial mesh; prepare_initial.py; validate_extended_height25.py; optimize_height.py (max30total); run_final_pipeline.py; render_saved_outputs.py; finalization/QA.
Do not rerun an optimizer into this completed folder. Do not load old solutions on a new mesh. Final workflow sessions and visual QA are recorded in results/.
