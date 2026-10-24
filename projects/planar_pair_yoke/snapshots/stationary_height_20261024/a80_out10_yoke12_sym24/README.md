# Fixed main-magnet outward10degree /same-steel wedges /A80 yoke12 /24 inner /12 LR pairs

Selected final candidate z=53.119291843mm, independent base-cold center |B|=39.973882919mT.
Stop: Iteration limit reached; optimizer success=False. Iteration cap is not convergence and local convergence is not global optimality.
Total optimizer callbacks=30 (phases={'feasibility': 1, 'height_optimizer': 29}), state evaluations=31, sensitivity evaluations=30.
Each sensitivity evaluation uses24 reduced tangent RHS with one consistent Jacobian factorization.
Additional post-optimizer projection: null.
Internal roundoff-only bound correction: {"applied": true, "original_maximum_strength": 3.000000004789924, "final_maximum_strength": 2.9999999999999996, "maximum_strength_reduction": 4.789924457071493e-09, "angle_and_height_unchanged": true, "additional_optimizer_iterations": 0, "extra_state_solve_included_in_optimizer_total": true}. It retains all angles and height, shortens only over-bound source vectors, and checks a new nonlinear state under unchanged tolerances.
Any over-bound intermediate candidate is not certified. Bounds and physical tolerances were not relaxed.

## Comparison

The same saved inner magnetization is first evaluated on the new geometry at the old height, then its high stationary root is located. These are distinct from re-optimization.
ROI is a reference10x2mm ellipse centered at each listed height, uniform physical-area weights, mean-normalized CV, no linear-trend removal; ROI uniformity was not optimized.

|case|z mm|center mT|ROI mean mT|ROI CV ppm|
|---|---:|---:|---:|---:|
|previous_untilted_yoke12|52.07994473767962|32.78840440585662|33.13705031881492|11019.814826485093|
|tilt10_same_magnetization_at_previous_height|52.07994473767962|39.79935190793869|40.25448731573131|11883.549306577448|
|tilt10_same_magnetization_stationary_root|53.07065406894593|39.86779370728382|40.256831220835664|10130.34153271093|
|base|53.11929184285697|39.97388291925721|40.36393255292188|10129.477791648305|
|mesh_refined|53.11929184285697|39.973754012097174|40.363805112639525|10129.54336542626|
|boundary_expanded|53.11929184285697|39.91769812250391|40.30770758720238|10142.871251121818|

## Exact physical configuration

Main20x20mm left rectangle rotates+10deg about(-40,0); right rotates-10deg about(40,0). Main sources rotate with bodies:100deg and260deg, strength1.
Coordinates, wedges and single connected steel polygon are authoritative in config/case.json and config/layout.json.
Original upright outlines are reference metadata only; exactly two main magnets are meshed.
Yoke base x=-40..40,z=-12..0mm. Steel wedges each34.2020143326mm2; total steel1028.4040286651mm2.
Main edges share exact vertices with steel; no gap/overlap or duplicated wedge material. Main extents reach x=+-43.4729635533,zmax23.1691186136mm.
Inner24 bodies remain axis-parallel3x3mm, x=+-49/3,+-11.75,+-43/6mm in rows z=3,7.5,12,16.5mm. Minimum inner clearance1.5mm.
Geometry and connected-interface tests are in results/geometry_parameter_tests.json.
The user image was actually displayed from the explicitly supplied local path and byte-preserved under inputs/reference_user_image.png.
Source run: C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x20_yoke12_24inner_sym12_stationary_height25_upper70_20261024_084052. Exact saved components from its validated final candidate initialize this run. No previous solution vector was loaded.

Only main fixed shape/source rotation and wedges changed. N40 Hc969969A/m, recoil mur1.05, unchanged ma2015 nonlinear steel PCHIP and vacuum_c1 extension above1.91T/H15000A/m.
Tail transition0.05T; no new material identification or measured-lot validation. Strength0 retains mur1.05; strength3 is a virtual source multiplier, not a manufacturability claim.
Planar2D Ay infinite depth; depth60mm metadata does not make this a finite-length3D model.

## Variables and objective

Full-domain FEM. Exactly12 independent LR pair angles/strengths and point height at x=0; s0..3, z10..70mm. No mean-field lower bound.
Angle0=+x, positive toward+z; theta_left=-theta_right, equal pair strength. Mx even, Mz odd. No coupling between rows or different|x|.
Internal source variables qx,qz are24 Cartesian pair components; source disks qx^2+qz^2<=9 avoid zero-strength angle degeneracy.
Expansion matrix48x24 and chain-rule tests are stored. This source reduction is not a half-domain FEM or guaranteed2x runtime gain.
Maximize the high, nonzero smooth stationary branch height. Recovered gz is the equality; recovered gx monitored. Native FEM gx/gz independently checked.
Fixed main10degree rotation is not an optimization variable; all inner bodies stay fixed.
No gradient norm equality or |B|^2 surrogate is used, and low-field cusps are not counted as smooth stationary points.

|pair|leftID|rightID|absx mm|z mm|right angle deg|left angle deg|strength|
|---|---|---|---:|---:|---:|---:|---:|
|1|1|6|16.333333333333332|3.0|97.88282842174635|-97.88282842174635|2.9999999999999996|
|2|2|5|11.75|3.0|82.97552072907884|-82.97552072907884|2.9999999999999996|
|3|3|4|7.166666666666667|3.0|70.97756774941892|-70.97756774941892|2.9999999999999996|
|4|7|12|16.333333333333332|7.5|87.83686416217708|-87.83686416217708|2.9999999999999996|
|5|8|11|11.75|7.5|72.69951110329458|-72.69951110329458|2.9999999999999996|
|6|9|10|7.166666666666667|7.5|52.744461213852716|-52.744461213852716|2.9999999999999996|
|7|13|18|16.333333333333332|12.0|82.01765501220864|-82.01765501220864|2.999999999999999|
|8|14|17|11.75|12.0|65.88259695987476|-65.88259695987476|2.9999999999999996|
|9|15|16|7.166666666666667|12.0|44.371808085222185|-44.371808085222185|2.9999999999999987|
|10|19|24|16.333333333333332|16.5|82.04075810119366|-82.04075810119366|2.9999999999999996|
|11|20|23|11.75|16.5|63.97341429048554|-63.97341429048554|2.9999999999999996|
|12|21|22|7.166666666666667|16.5|41.580865466171744|-41.580865466171744|2.9999999999999996|

## Numerical validation

Unchanged p3, base boundary+-960mm; hfactor.65/local air.143mm, fine.50/.110mm; independent expanded+-1920mm uses base hfactor.
All final checks start from zero on current new meshes. Expanded-domain differences include remeshing error.
Implicit converged-residual derivatives use the nonlinear BH consistent tangent. No differentiation through Newton history.
Maximum directional relative error=2.4667992e-06; Taylor orders=[1.9997565744598491, 1.9995479457242444, 2.000243798149227, 1.9996569263536206].
Native point tolerances gx=1.111774912,gz=1.805295332microT/mm, unchanged.
Recovery x radius.8mm/degree4 and quintic z spline knots.5mm, sampling.05mm. Other radii/degrees/knots and native FD half-widths.025/.05/.1/.2/.4/.8mm are retained.
Point acceptance uses preregistered h=.025mm, not every finite-span derivative; larger widths have truncation error.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|h.025 passed|local root dz mm|
|---|---:|---:|---:|---:|---|---:|
|base|583972|39.97388291925721|0.004029247213654941|0.002105400576102312|True|0.0|
|mesh_refined|979189|39.973754012097174|0.008315043237283604|0.006556589299266946|True|3.139954974784587e-05|
|boundary_expanded|994351|39.91769812250391|0.004961335231534747|-0.4459823629843207|True|-0.003365428894163358|

Native h.025 all passed=True; recovery variations all passed=True.
Raw FEM is not symmetrized. Native neighbors and Hessian eigenvalues distinguish a local saddle from simply small far-field gradients.
Numerical pass does not prove exact continuum-zero gradient or global maximum. Height70mm was not extended.
ROI quadrature50x200,100x400,160x640 is recorded. Mean-normalized CV and sampled p2p differ; ppm figure is center-normalized.

|steel case|above1.91T /samples|sample fraction|maximum sampled T|
|---|---:|---:|---:|
|previous_untilted_fine|33/206087|0.0160127%|2.013330877|
|tilt_initial|68/124733|0.0545164%|2.231985309|
|base|18/124733|0.0144308%|2.031276350|
|mesh_refined|39/217042|0.0179689%|2.066686739|
|boundary_expanded|22/124278|0.0177022%|2.049433648|

Seven interior barycentric points per steel triangle; sample ratio is NOT area fraction. Corner maximum is mesh dependent.
The same vacuum_c1 extension remains a material-model caveat.

## Measured time and execution

Sequential heavy solves,1 NGSolve/BLAS thread, BELOW_NORMAL, following the repository AGENTS resource policy. No thread-count benchmark or mid-run resource change was introduced. New run no GPU/MPI/external resource.
|nonoverlapping timed scope|seconds|
|---|---:|
|initial_mesh_cold_diagnosis_s|194.9764501999598|
|initial_saved_state_ROI_steel_s|5.085653200047091|
|gradient_validation_calibration_s|395.70167550002225|
|optimizer_total_s|2125.1232052000705|
|post_optimizer_projection_s|0|
|base_cold_checks_s|219.344295399962|
|mesh_refined_cold_checks_s|391.61415999999736|
|boundary_expanded_cold_checks_s|314.2174996000249|
|mesh_refined_mesh_s|11.658040400012396|
|boundary_expanded_mesh_s|12.439960399991833|
|main_figures_PDF_s|63.835350499954075|
|local_plot_s|0.29361470008734614|
|comparison_plot_s|0.21970190003048629|
|layout_plot_s|1.4223380000330508|
|PDF_independent_render_s|0.8246794000733644|

Total measured sections=3736.757s; editing, startup not captured by timers, transfer waits and orchestration excluded.
Optimizer breakdown (included in optimizer total, do not add twice): {'nonlinear_s': 1361.6945217998, 'sensitivity_s': 750.4330016999738, 'other_s': 12.9956817002967}.
Cold versus warm is preserved in each state log. Final cold checks include ROI/steel/gradient diagnostics; mesh creation is separately listed for fine/expanded cases.
All owned execution sessions have exited. No further search was started after the limit.

## Deliverables and reproduction

- [comparison.csv](results/comparison.csv)
- [optimal_magnets.csv](results/optimal_magnets.csv)
- [optimal_pairs.csv](results/optimal_pairs.csv)
- [summary.json](results/summary.json)
- [branch_history_audit.json](results/branch_history_audit.json)
- [Initial/final geometry](figures/configuration_initial_final.png)
- [24 magnet identifiers](figures/configuration_magnets_detail.png)
- [Absolute field](figures/Bnorm_initial_final.png)
- [Spatial gradient](figures/spatial_gradient_initial_final.png)
- [Centerline](figures/central_line_comparison.png)
- [Local branch](figures/stationary_local_profiles.png)
- [ROI center ppm](figures/final_ROI_center_ppm.png)
- [History](figures/optimization_history.png)
- [Previous versus tilted](figures/previous_untilted_vs_tilt10.png)
- [Figure report](stationary_height_trial_report.pdf)

Create a new unique case for reproduction; never rerun into a completed/frozen case.
Copy code/config/input provenance; update optimization.json mesh_file and set initial_solution null before new mesh creation.
Run verify_contract.py, prepare_initial.py, diagnose_saved_initial.py, validate_extended_height25.py, optimize_height.py.
Inspect optimizer stop/best/bounds before any explicitly recorded small feasibility correction; do not blindly execute project_final_candidate.py.
Then run_final_pipeline.py, render_saved_outputs.py, actual visual QA, finalize_report.py, check_artifacts.py.
All material/source/ROI conventions and numerical tolerances must remain together. Heavy meshes/solutions are local, not backed up by Git here.
Source bytes and user image are preserved by SHA256; artifact_manifest.json indexes current outputs. No repo edit, push, external transfer, environment/security change or paid resources.
