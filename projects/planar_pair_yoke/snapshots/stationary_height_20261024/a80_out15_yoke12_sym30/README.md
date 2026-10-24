# Fixed main-magnet outward15degree /same-steel wedges /A80 yoke12 /30 inner /15 LR pairs /5 layers

Selected final candidate z=65.312765089mm, independent base-cold center |B|=23.333743734mT.
Stop: Bounded trial 2700 s guard at evaluation boundary; optimizer success=False. Iteration cap is not convergence and local convergence is not global optimality.
Total optimizer callbacks=29 (phases={'feasibility': 1, 'height_optimizer': 28}), state evaluations=31, sensitivity evaluations=31.
Each sensitivity evaluation uses30 reduced tangent RHS with one consistent Jacobian factorization.
Additional post-optimizer projection: {"performed": true, "accepted": true, "additional_optimizer_iterations": 0, "original_maximum_strength": 3.0000019677587444, "maximum_strength_reduction": 1.967758744392256e-06, "elapsed_s": 18.276874399976805}.
Internal roundoff-only bound correction: {"applied": false, "original_maximum_strength": 3.0, "final_maximum_strength": 3.0, "maximum_strength_reduction": 0.0, "angle_and_height_unchanged": true, "additional_optimizer_iterations": 0, "extra_state_solve_included_in_optimizer_total": true}. It retains all angles and height, shortens only over-bound source vectors, and checks a new nonlinear state under unchanged tolerances.
Any over-bound intermediate candidate is not certified. Bounds and physical tolerances were not relaxed.

## Comparison

The lower24 retain saved final magnetization; the additional upper6 copy the fourth row. This initialized five-layer configuration is first evaluated at the old height, then its high stationary root is located. These are distinct from re-optimization.
ROI is a reference10x2mm ellipse centered at each listed height, uniform physical-area weights, mean-normalized CV, no linear-trend removal; ROI uniformity was not optimized.

|case|z mm|center mT|ROI mean mT|ROI CV ppm|
|---|---:|---:|---:|---:|
|previous_fourlayer_yoke12|54.13702213370226|41.97369596776049|42.35784866914743|9511.554693784366|
|five_layer_same_magnetization_at_previous_height|54.13702213370226|18.479737956411444|19.536072537786385|64163.88012937292|
|five_layer_same_magnetization_stationary_root|65.01393623134803|24.639184853467047|24.815271103588035|7447.135166127402|
|base|65.31276508919589|23.333743734393845|23.49741104132205|7311.594966755669|
|mesh_refined|65.31276508919589|23.333723453999983|23.497391155511174|7311.62029385055|
|boundary_expanded|65.31276508919589|23.273885951577157|23.437530054505025|7329.51123166789|

## Exact physical configuration

Main20x20mm left rectangle rotates+15deg about(-40,0); right rotates-15deg about(40,0). Main sources rotate with bodies:105deg and255deg, strength1.
Coordinates, wedges and single connected steel polygon are authoritative in config/case.json and config/layout.json.
Original upright outlines are reference metadata only; exactly two main magnets are meshed.
Yoke base x=-40..40,z=-12..0mm. Steel wedges each50mm2; total steel1060mm2.
Main edges share exact vertices with steel; no gap/overlap or duplicated wedge material. Main extents reach x=+-45.1763809021,zmax24.4948974278mm.
Inner30 bodies remain axis-parallel3x3mm, x=+-49/3,+-11.75,+-43/6mm in rows z=3,7.5,12,16.5,21mm. Minimum inner clearance1.5mm.
Geometry and connected-interface tests are in results/geometry_parameter_tests.json.
The previously displayed10-degree user image is byte-preserved as pivot/wedge context only. There is no new image; explicit15-degree numerical instructions define this run.
Source run: C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x20_out15_wedges_yoke12_24inner_sym12_stationary_height25_upper70_20261024_123217. Exact saved components from its validated final candidate initialize the lower24. New upper6 copy the fourth-row values at matching x. No previous solution vector was loaded.

Only fifth row of six3mm magnets at z21mm was added. Lower24, main15degree, wedges and yoke12 unchanged. N40 Hc969969A/m, recoil mur1.05, unchanged ma2015 nonlinear steel PCHIP and vacuum_c1 extension above1.91T/H15000A/m.
Tail transition0.05T; no new material identification or measured-lot validation. Strength0 retains mur1.05; strength3 is a virtual source multiplier, not a manufacturability claim.
Planar2D Ay infinite depth; depth60mm metadata does not make this a finite-length3D model.

## Variables and objective

Full-domain FEM. Exactly15 independent LR pair angles/strengths and point height at x=0; s0..3, z10..70mm. No mean-field lower bound.
Angle0=+x, positive toward+z; theta_left=-theta_right, equal pair strength. Mx even, Mz odd. No coupling between rows or different|x|.
Internal source variables qx,qz are30 Cartesian pair components; source disks qx^2+qz^2<=9 avoid zero-strength angle degeneracy.
Expansion matrix60x30 and chain-rule tests are stored. This source reduction is not a half-domain FEM or guaranteed2x runtime gain.
Maximize the high, nonzero smooth stationary branch height. Recovered gz is the equality; recovered gx monitored. Native FEM gx/gz independently checked.
Fixed main15degree rotation is not an optimization variable; all inner bodies stay fixed.
No gradient norm equality or |B|^2 surrogate is used, and low-field cusps are not counted as smooth stationary points.

|pair|leftID|rightID|absx mm|z mm|right angle deg|left angle deg|strength|
|---|---|---|---:|---:|---:|---:|---:|
|1|1|6|16.333333333333332|3.0|89.49177177068086|-89.49177177068086|3.0|
|2|2|5|11.75|3.0|80.46887002222188|-80.46887002222188|2.9999999999999996|
|3|3|4|7.166666666666667|3.0|69.8020773436033|-69.8020773436033|2.9999999999999996|
|4|7|12|16.333333333333332|7.5|83.15957242831519|-83.15957242831519|2.9999999999999996|
|5|8|11|11.75|7.5|68.27160740352578|-68.27160740352578|2.9999999999999996|
|6|9|10|7.166666666666667|7.5|49.93485570757294|-49.93485570757294|2.9999999999999996|
|7|13|18|16.333333333333332|12.0|74.30501122326056|-74.30501122326056|2.9999999999999996|
|8|14|17|11.75|12.0|59.54902808129207|-59.54902808129207|2.9999999999999996|
|9|15|16|7.166666666666667|12.0|40.16869361479284|-40.16869361479284|2.9999999999999996|
|10|19|24|16.333333333333332|16.5|70.05142544733899|-70.05142544733899|2.9999999999999996|
|11|20|23|11.75|16.5|54.66757131307059|-54.66757131307059|2.9999999999999996|
|12|21|22|7.166666666666667|16.5|35.66260070393059|-35.66260070393059|2.9999999999999996|
|13|25|30|16.333333333333332|21.0|69.79041184902296|-69.79041184902296|3.0|
|14|26|29|11.75|21.0|53.29423191770811|-53.29423191770811|2.9999999999999996|
|15|27|28|7.166666666666667|21.0|33.95584234359488|-33.95584234359488|2.9999999999999996|

## Numerical validation

Unchanged p3, base boundary+-960mm; hfactor.65/local air.143mm, fine.50/.110mm; independent expanded+-1920mm uses base hfactor.
All final checks start from zero on current new meshes. Expanded-domain differences include remeshing error.
Implicit converged-residual derivatives use the nonlinear BH consistent tangent. No differentiation through Newton history.
Maximum directional relative error=4.02219448e-07; Taylor orders=[1.9996554178279315, 1.9997162023398403, 1.9984248226664738, 1.9992392239423424].
Native point tolerances gx=1.111774912,gz=1.805295332microT/mm, unchanged.
Recovery x radius.8mm/degree4 and quintic z spline knots.5mm, sampling.05mm. Other radii/degrees/knots and native FD half-widths.025/.05/.1/.2/.4/.8mm are retained.
Point acceptance uses preregistered h=.025mm, not every finite-span derivative; larger widths have truncation error.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|h.025 passed|local root dz mm|
|---|---:|---:|---:|---:|---|---:|
|base|594160|23.333743734393845|6.945548303161075e-05|0.004918181834012714|True|0.0|
|mesh_refined|986515|23.333723453999983|0.002556052453028812|0.0030173356868612444|True|2.7070295502085173e-05|
|boundary_expanded|1004305|23.273885951577157|0.0017220613129920181|-0.2695648193551392|True|-0.004949922541896967|

Native h.025 all passed=True; recovery variations all passed=True.
Raw FEM is not symmetrized. Native neighbors and Hessian eigenvalues distinguish a local saddle from simply small far-field gradients.
Numerical pass does not prove exact continuum-zero gradient or global maximum. Height70mm was not extended.
ROI quadrature50x200,100x400,160x640 is recorded. Mean-normalized CV and sampled p2p differ; ppm figure is center-normalized.

|steel case|above1.91T /samples|sample fraction|maximum sampled T|
|---|---:|---:|---:|
|previous_fourlayer_fine|62/219499|0.0282461%|2.162586797|
|five_layer_initial|20/131915|0.0151613%|2.047623241|
|base|417/131915|0.3161126%|2.356287455|
|mesh_refined|742/219499|0.3380425%|2.392538041|
|boundary_expanded|452/126945|0.3560597%|2.368142483|

Seven interior barycentric points per steel triangle; sample ratio is NOT area fraction. Corner maximum is mesh dependent.
The same vacuum_c1 extension remains a material-model caveat.

## Measured time and execution

Sequential heavy solves,1 NGSolve/BLAS thread, BELOW_NORMAL, following the repository AGENTS resource policy. No thread-count benchmark or mid-run resource change was introduced. New run no GPU/MPI/external resource.
|nonoverlapping timed scope|seconds|
|---|---:|
|initial_mesh_cold_diagnosis_s|215.44550409994554|
|initial_saved_state_ROI_steel_s|5.531663500005379|
|gradient_validation_calibration_s|393.7060723999748|
|optimizer_total_s|2728.2861895000096|
|post_optimizer_projection_s|18.276874399976805|
|base_cold_checks_s|196.38146770000458|
|mesh_refined_cold_checks_s|380.4679962999653|
|boundary_expanded_cold_checks_s|335.6003273000242|
|mesh_refined_mesh_s|11.572339300066233|
|boundary_expanded_mesh_s|12.27874039998278|
|main_figures_PDF_s|66.57145639997907|
|local_plot_s|0.28034649998880923|
|comparison_plot_s|0.216200300026685|
|layout_plot_s|1.7477422999218106|
|PDF_independent_render_s|1.24577020003926|

Total measured sections=4367.609s; editing, startup not captured by timers, transfer waits and orchestration excluded.
Optimizer breakdown (included in optimizer total, do not add twice): {'nonlinear_s': 1791.9898656002479, 'sensitivity_s': 925.4753380002221, 'other_s': 10.820985899539664}.
Cold versus warm is preserved in each state log. Final cold checks include ROI/steel/gradient diagnostics; mesh creation is separately listed for fine/expanded cases.
All owned execution sessions have exited. No further search was started after the limit.

## Deliverables and reproduction

- [comparison.csv](results/comparison.csv)
- [optimal_magnets.csv](results/optimal_magnets.csv)
- [optimal_pairs.csv](results/optimal_pairs.csv)
- [summary.json](results/summary.json)
- [branch_history_audit.json](results/branch_history_audit.json)
- [Initial/final geometry](figures/configuration_initial_final.png)
- [30 magnet identifiers](figures/configuration_magnets_detail.png)
- [Absolute field](figures/Bnorm_initial_final.png)
- [Spatial gradient](figures/spatial_gradient_initial_final.png)
- [Centerline](figures/central_line_comparison.png)
- [Local branch](figures/stationary_local_profiles.png)
- [ROI center ppm](figures/final_ROI_center_ppm.png)
- [History](figures/optimization_history.png)
- [Four-layer final versus five-layer initial/final](figures/previous_four_vs_five_layers.png)
- [Figure report](stationary_height_trial_report.pdf)

Create a new unique case for reproduction; never rerun into a completed/frozen case.
Copy code/config/input provenance; update optimization.json mesh_file and set initial_solution null before new mesh creation.
Run verify_contract.py, prepare_initial.py, diagnose_saved_initial.py, validate_extended_height31.py, optimize_height.py.
Inspect optimizer stop/best/bounds before any explicitly recorded small feasibility correction. This run stopped at the inherited2700s guard after29 callbacks and31 states, before the30-callback cap. A single fixed-angle/fixed-height strength-bound restoration is recorded by project_final_candidate_five_layer.py; it does not restart optimization. Its case-specific guards must not be reused blindly. The unmodified optimizer output remains saved.
Then run_final_pipeline.py, render_saved_outputs.py, actual visual QA, finalize_report.py, check_artifacts.py.
All material/source/ROI conventions and numerical tolerances must remain together. Heavy meshes/solutions are local, not backed up by Git here.
Source bytes and user image are preserved by SHA256; artifact_manifest.json indexes current outputs. No repo edit, push, external transfer, environment/security change or paid resources.
