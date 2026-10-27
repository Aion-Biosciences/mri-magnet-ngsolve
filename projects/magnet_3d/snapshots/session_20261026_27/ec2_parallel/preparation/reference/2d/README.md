# Fixed main-magnet outward15degree /same-steel wedges /A80 yoke12 /42 inner /21 LR pairs

Selected final candidate z=90.000000000mm, independent base-cold center |B|=7.937098514mT.
Stop: Optimization terminated successfully; optimizer success=True. Iteration cap is not convergence and local convergence is not global optimality.
Total optimizer callbacks=6 (phases={'feasibility': 1, 'height_optimizer': 5}), state evaluations=7, sensitivity evaluations=7.
Each sensitivity evaluation uses42 reduced tangent RHS with one consistent Jacobian factorization.
Additional post-optimizer projection: null.
Internal roundoff-only bound correction: {"applied": false, "original_maximum_strength": 2.99278823668676, "final_maximum_strength": 2.99278823668676, "maximum_strength_reduction": 0.0, "angle_and_height_unchanged": true, "additional_optimizer_iterations": 0, "extra_state_solve_included_in_optimizer_total": false}. If applied, it retains angles and height, shortens only over-bound source vectors and checks a new state under unchanged tolerances; the applied flag records whether it actually occurred.
Any over-bound intermediate candidate is not certified. Bounds and physical tolerances were not relaxed.

## Comparison

All42 initial magnetizations and height70mm are copied exactly from the verified upper70 final. The initial cold result quantifies diagnostic-remesh differences; it is distinct from the later re-optimized result.
ROI is a reference10x2mm ellipse centered at each listed height, uniform physical-area weights, mean-normalized CV, no linear-trend removal; ROI uniformity was not optimized.

|case|z mm|center mT|ROI mean mT|ROI CV ppm|
|---|---:|---:|---:|---:|
|previous_upper70_yoke12|70.0|18.601092535321413|18.71671738508924|6488.086903160566|
|upper90_initial_at_saved_height70|70.0|18.60109504589457|18.716720005539933|6488.088983195801|
|base|90.0|7.937098513798327|7.96760289220581|4028.0585788202975|
|mesh_refined|90.0|7.937079557314914|7.967584055213247|4028.080855323659|
|boundary_expanded|90.0|7.887413292733784|7.917910137904657|4052.581078585072|

## Exact physical configuration

Main20x20mm left rectangle rotates+15deg about(-40,0); right rotates-15deg about(40,0). Main sources rotate with bodies:105deg and255deg, strength1.
Coordinates, wedges and single connected steel polygon are authoritative in config/case.json and config/layout.json.
Original upright outlines are reference metadata only; exactly two main magnets are meshed.
Yoke base x=-40..40,z=-12..0mm. Steel wedges each50mm2; total steel1060mm2.
Main edges share exact vertices with steel; no gap/overlap or duplicated wedge material. Main extents reach x=+-45.1763809021,zmax24.4948974278mm.
All42 inner bodies remain axis-parallel3x3mm. The inherited layout has30 original positions, outer columns x=+-125/6 at z16.5/21mm and top8 at z25.5mm; none moves in this run. Exact coordinates and pair identifiers are in config/pair_mapping.csv. Minimum clearance0.946975274mm.
Geometry and connected-interface tests are in results/geometry_parameter_tests.json.
The reference user image was displayed during the source run and its bytes are preserved here. That confirmed geometry remains unchanged; no new image interpretation is introduced by this height-bound change.
Source run: C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x20_out15_wedges_yoke12_42inner_sym21_stationary_height43_upper70_20261025_070747. Exact verified saved components initialize all42; seed height stays exactly70mm.
The new diagnostic mesh extends the local strip to91mm and near-air top to105mm. This numerical refinement changes neither material interfaces nor the outer boundary. Initial and final validation states are cold. No incompatible solution vector was loaded.

No magnets were added in this run. All42, main15degree, wedges and yoke12 are unchanged. N40 Hc969969A/m, recoil mur1.05, unchanged ma2015 nonlinear steel PCHIP and vacuum_c1 extension above1.91T/H15000A/m.
Tail transition0.05T; no new material identification or measured-lot validation. Strength0 retains mur1.05; strength3 is a virtual source multiplier, not a manufacturability claim.
Planar2D Ay infinite depth; depth60mm metadata does not make this a finite-length3D model.

## Variables and objective

Full-domain FEM. Exactly21 independent LR pair angles/strengths and point height at x=0; s0..3, z10..90mm. No mean-field lower bound.
Angle0=+x, positive toward+z; theta_left=-theta_right, equal pair strength. Mx even, Mz odd. No coupling between rows or different|x|.
Internal source variables qx,qz are42 Cartesian pair components; source disks qx^2+qz^2<=9 avoid zero-strength angle degeneracy.
Expansion matrix84x42 and chain-rule tests are stored. This source reduction is not a half-domain FEM or guaranteed2x runtime gain.
Maximize the high, nonzero smooth stationary branch height. Recovered gz is the equality; recovered gx monitored. Native FEM gx/gz independently checked.
Fixed main15degree rotation is not an optimization variable; all inner bodies stay fixed.
No gradient norm equality or |B|^2 surrogate is used, and low-field cusps are not counted as smooth stationary points.

|pair|leftID|rightID|absx mm|z mm|right angle deg|left angle deg|strength|
|---|---|---|---:|---:|---:|---:|---:|
|1|1|6|16.333333333333332|3.0|89.2225366234694|-89.2225366234694|2.9864940552537673|
|2|2|5|11.75|3.0|80.35928175781655|-80.35928175781655|2.98895820769199|
|3|3|4|7.166666666666667|3.0|69.74601201518654|-69.74601201518654|2.99278823668676|
|4|7|12|16.333333333333332|7.5|82.77943328876775|-82.77943328876775|2.9832895617471684|
|5|8|11|11.75|7.5|68.01387711888637|-68.01387711888637|2.987159993203232|
|6|9|10|7.166666666666667|7.5|49.80720317429053|-49.80720317429053|2.990413384555845|
|7|13|18|16.333333333333332|12.0|73.31998228688397|-73.31998228688397|2.9805402261000777|
|8|14|17|11.75|12.0|58.90480582768627|-58.90480582768627|2.984476721730539|
|9|15|16|7.166666666666667|12.0|39.82931231907224|-39.82931231907224|2.987258380621425|
|10|19|24|16.333333333333332|16.5|68.40194825881298|-68.40194825881298|2.9788535892986823|
|11|20|23|11.75|16.5|53.49130305253683|-53.49130305253683|2.9819690581427802|
|12|21|22|7.166666666666667|16.5|34.95445964313992|-34.95445964313992|2.9842229186006466|
|13|25|30|16.333333333333332|21.0|67.10706786564747|-67.10706786564747|2.9782259493079013|
|14|26|29|11.75|21.0|51.25418947465056|-51.25418947465056|2.980483393448326|
|15|27|28|7.166666666666667|21.0|32.74014996266547|-32.74014996266547|2.9821055958168|
|16|31|32|20.833333333333332|16.5|75.82436181219714|-75.82436181219714|1.7261455994461048|
|17|33|34|20.833333333333332|21.0|76.27327872542789|-76.27327872542789|2.0100929686268403|
|18|35|42|20.833333333333332|25.5|78.63812346397278|-78.63812346397278|2.414795757729353|
|19|36|41|16.333333333333332|25.5|66.46053356103279|-66.46053356103279|2.526734198740444|
|20|37|40|11.75|25.5|50.085887910549395|-50.085887910549395|2.5969831692164433|
|21|38|39|7.166666666666667|25.5|31.60839351151873|-31.60839351151873|2.628896081660856|

## Numerical validation

Unchanged p3, base boundary+-960mm; hfactor.65/local air.143mm, fine.50/.110mm; independent expanded+-1920mm uses base hfactor.
All final checks start from zero on current new meshes. Expanded-domain differences include remeshing error.
Implicit converged-residual derivatives use the nonlinear BH consistent tangent. No differentiation through Newton history.
Maximum directional relative error=2.542397256e-06; Taylor orders=[2.000120204810503, 2.000643095522556, 2.0002427093606587, 2.0002340087177957].
Native point tolerances gx=1.111774912,gz=1.805295332microT/mm, unchanged.
Recovery x radius.8mm/degree4 and quintic z spline knots.5mm, sampling.05mm. Other radii/degrees/knots and native FD half-widths.025/.05/.1/.2/.4/.8mm are retained.
Point acceptance uses preregistered h=.025mm, not every finite-span derivative; larger widths have truncation error.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|h.025 passed|local root dz mm|
|---|---:|---:|---:|---:|---|---:|
|base|676060|7.937098513798327|-0.00012381953101714416|-0.0003525656155911605|True|0.0|
|mesh_refined|1133431|7.937079557314914|9.652719595854009e-05|0.0010573285649795316|True|6.96057655744653e-05|
|boundary_expanded|1088941|7.887413292733784|0.0007247139693911109|-0.10815530727958933|True|-0.010476697305492166|

Native h.025 all passed=True; recovery variations all passed=True.
Raw FEM is not symmetrized. Native neighbors and Hessian eigenvalues distinguish a local saddle from simply small far-field gradients.
Numerical pass does not prove exact continuum-zero gradient or global maximum. The current height90mm cap is not extended. An upper-bound candidate is not an unconstrained physical maximum.
ROI quadrature50x200,100x400,160x640 is recorded. Mean-normalized CV and sampled p2p differ; ppm figure is center-normalized.

|steel case|above1.91T /samples|sample fraction|maximum sampled T|
|---|---:|---:|---:|
|previous_upper70_fine|608/219499|0.2769944%|2.365499530|
|forty_two_initial|334/131915|0.2531933%|2.329411329|
|base|201/131915|0.1523708%|2.246676166|
|mesh_refined|365/219499|0.1662878%|2.283316407|
|boundary_expanded|222/126945|0.1748789%|2.257544260|

Seven interior barycentric points per steel triangle; sample ratio is NOT area fraction. Corner maximum is mesh dependent.
The same vacuum_c1 extension remains a material-model caveat.

## Measured time and execution

Sequential heavy solves,1 NGSolve/BLAS thread, BELOW_NORMAL, following the repository AGENTS resource policy. No thread-count benchmark or mid-run resource change was introduced. New run no GPU/MPI/external resource.
|nonoverlapping timed scope|seconds|
|---|---:|
|initial_new_evaluation_mesh_cold_s|242.80489430006128|
|initial_saved_state_ROI_steel_s|4.749348800047301|
|gradient_validation_calibration_s|410.6842369999504|
|optimizer_total_s|474.0308594999369|
|post_optimizer_projection_s|0|
|base_cold_checks_s|250.02011059992947|
|mesh_refined_cold_checks_s|406.3681460999651|
|boundary_expanded_cold_checks_s|401.2997696000384|
|mesh_refined_mesh_s|18.520208700094372|
|boundary_expanded_mesh_s|13.979543099994771|
|main_figures_PDF_s|82.81394280004315|
|local_plot_s|0.2868500999175012|
|comparison_plot_s|0.2015669000102207|
|layout_plot_s|1.4417539000278339|
|PDF_independent_render_s|0.9259561999933794|

Total measured sections=2308.127s; editing, startup not captured by timers, transfer waits and orchestration excluded.
Optimizer breakdown (included in optimizer total, do not add twice): {'nonlinear_s': 229.58493290026672, 'sensitivity_s': 240.34959580015857, 'other_s': 4.096330799511634}.
Cold versus warm is preserved in each state log. Final cold checks include ROI/steel/gradient diagnostics; mesh creation is separately listed for fine/expanded cases.
Different stopping conditions and numbers of evaluations make these run times unsuitable as a direct speed benchmark against the previous upper70 run.
All owned execution sessions have exited. No further search was started after the limit.

## Deliverables and reproduction

- [comparison.csv](results/comparison.csv)
- [optimal_magnets.csv](results/optimal_magnets.csv)
- [optimal_pairs.csv](results/optimal_pairs.csv)
- [summary.json](results/summary.json)
- [branch_history_audit.json](results/branch_history_audit.json)
- [Initial/final geometry](figures/configuration_initial_final.png)
- [42 magnet identifiers](figures/configuration_magnets_detail.png)
- [Absolute field](figures/Bnorm_initial_final.png)
- [Spatial gradient](figures/spatial_gradient_initial_final.png)
- [Centerline](figures/central_line_comparison.png)
- [Local branch](figures/stationary_local_profiles.png)
- [ROI center ppm](figures/final_ROI_center_ppm.png)
- [History](figures/optimization_history.png)
- [Upper70 final versus upper90 initial/final](figures/previous70_vs90.png)
- [Figure report](stationary_height_trial_report.pdf)
- [Reproduction procedure](REPRODUCE.md)

Create a new unique case for reproduction; never rerun into a completed/frozen case.
Copy code/config/input provenance; update optimization.json mesh_file and set initial_solution null before new mesh creation.
Run verify_contract.py, prepare_initial.py, diagnose_saved_initial.py, validate_extended_height43.py, optimize_height.py.
Inspect optimizer stop/best/bounds before any separately recorded roundoff correction. The actual stop, callback count, state evaluations and any correction are reported above; do not infer convergence from an iteration or time limit.
Then run_final_pipeline.py, render_saved_outputs.py, actual visual QA, finalize_report.py, check_artifacts.py.
All material/source/ROI conventions and numerical tolerances must remain together. Heavy meshes/solutions are local, not backed up by Git here.
Source bytes and user image are preserved by SHA256; artifact_manifest.json indexes current outputs. No repo edit, push, external transfer, environment/security change or paid resources.
