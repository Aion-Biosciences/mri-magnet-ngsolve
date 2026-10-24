# Fixed main-magnet outward15degree /same-steel wedges /A80 yoke12 /24 inner /12 LR pairs

Selected final candidate z=54.137022134mm, independent base-cold center |B|=41.973695968mT.
Stop: Iteration limit reached; optimizer success=False. Iteration cap is not convergence and local convergence is not global optimality.
Total optimizer callbacks=30 (phases={'feasibility': 1, 'height_optimizer': 29}), state evaluations=31, sensitivity evaluations=30.
Each sensitivity evaluation uses24 reduced tangent RHS with one consistent Jacobian factorization.
Additional post-optimizer projection: null.
Internal roundoff-only bound correction: {"applied": true, "original_maximum_strength": 3.0000000020089885, "final_maximum_strength": 3.0, "maximum_strength_reduction": 2.008988975177317e-09, "angle_and_height_unchanged": true, "additional_optimizer_iterations": 0, "extra_state_solve_included_in_optimizer_total": true}. It retains all angles and height, shortens only over-bound source vectors, and checks a new nonlinear state under unchanged tolerances.
Any over-bound intermediate candidate is not certified. Bounds and physical tolerances were not relaxed.

## Comparison

The same saved inner magnetization is first evaluated on the new geometry at the old height, then its high stationary root is located. These are distinct from re-optimization.
ROI is a reference10x2mm ellipse centered at each listed height, uniform physical-area weights, mean-normalized CV, no linear-trend removal; ROI uniformity was not optimized.

|case|z mm|center mT|ROI mean mT|ROI CV ppm|
|---|---:|---:|---:|---:|
|previous_tilt10_yoke12|53.11929184285697|39.97388291926001|40.36393255292188|10129.477791648305|
|tilt15_same_magnetization_at_previous_height|53.11929184285697|41.8320761558892|42.27940346158872|11131.94562108789|
|tilt15_same_magnetization_stationary_root|54.126624744867|41.901645768258376|42.28500381782209|9508.361650452123|
|base|54.13702213370226|41.973695967763284|42.35784866914743|9511.554693784366|
|mesh_refined|54.13702213370226|41.973545949336604|42.357699135451675|9511.620688950787|
|boundary_expanded|54.13702213370226|41.91005975647547|42.29416682684051|9525.055367734665|

## Exact physical configuration

Main20x20mm left rectangle rotates+15deg about(-40,0); right rotates-15deg about(40,0). Main sources rotate with bodies:105deg and255deg, strength1.
Coordinates, wedges and single connected steel polygon are authoritative in config/case.json and config/layout.json.
Original upright outlines are reference metadata only; exactly two main magnets are meshed.
Yoke base x=-40..40,z=-12..0mm. Steel wedges each50mm2; total steel1060mm2.
Main edges share exact vertices with steel; no gap/overlap or duplicated wedge material. Main extents reach x=+-45.1763809021,zmax24.4948974278mm.
Inner24 bodies remain axis-parallel3x3mm, x=+-49/3,+-11.75,+-43/6mm in rows z=3,7.5,12,16.5mm. Minimum inner clearance1.5mm.
Geometry and connected-interface tests are in results/geometry_parameter_tests.json.
The previously displayed10-degree user image is byte-preserved as pivot/wedge context only. There is no new image; explicit15-degree numerical instructions define this run.
Source run: C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x20_out10_wedges_yoke12_24inner_sym12_stationary_height25_upper70_20261024_104235. Exact saved components from its validated final candidate initialize this run. No previous solution vector was loaded.

Only fixed main tilt10to15degrees and corresponding wedge geometry changed. N40 Hc969969A/m, recoil mur1.05, unchanged ma2015 nonlinear steel PCHIP and vacuum_c1 extension above1.91T/H15000A/m.
Tail transition0.05T; no new material identification or measured-lot validation. Strength0 retains mur1.05; strength3 is a virtual source multiplier, not a manufacturability claim.
Planar2D Ay infinite depth; depth60mm metadata does not make this a finite-length3D model.

## Variables and objective

Full-domain FEM. Exactly12 independent LR pair angles/strengths and point height at x=0; s0..3, z10..70mm. No mean-field lower bound.
Angle0=+x, positive toward+z; theta_left=-theta_right, equal pair strength. Mx even, Mz odd. No coupling between rows or different|x|.
Internal source variables qx,qz are24 Cartesian pair components; source disks qx^2+qz^2<=9 avoid zero-strength angle degeneracy.
Expansion matrix48x24 and chain-rule tests are stored. This source reduction is not a half-domain FEM or guaranteed2x runtime gain.
Maximize the high, nonzero smooth stationary branch height. Recovered gz is the equality; recovered gx monitored. Native FEM gx/gz independently checked.
Fixed main15degree rotation is not an optimization variable; all inner bodies stay fixed.
No gradient norm equality or |B|^2 surrogate is used, and low-field cusps are not counted as smooth stationary points.

|pair|leftID|rightID|absx mm|z mm|right angle deg|left angle deg|strength|
|---|---|---|---:|---:|---:|---:|---:|
|1|1|6|16.333333333333332|3.0|101.96123741252825|-101.96123741252825|2.9999999999999996|
|2|2|5|11.75|3.0|84.33241016654245|-84.33241016654245|2.9999999999999996|
|3|3|4|7.166666666666667|3.0|71.44124954471638|-71.44124954471638|2.9999999999999996|
|4|7|12|16.333333333333332|7.5|93.073347456983|-93.073347456983|2.999999999999999|
|5|8|11|11.75|7.5|74.76345796762425|-74.76345796762425|2.9999999999999996|
|6|9|10|7.166666666666667|7.5|53.529565924006405|-53.529565924006405|2.9999999999999996|
|7|13|18|16.333333333333332|12.0|83.67091595903342|-83.67091595903342|2.9999999999999996|
|8|14|17|11.75|12.0|67.01917207212978|-67.01917207212978|2.9999999999999996|
|9|15|16|7.166666666666667|12.0|44.903539615038255|-44.903539615038255|2.9999999999999996|
|10|19|24|16.333333333333332|16.5|81.8539832452818|-81.8539832452818|2.9999999999999996|
|11|20|23|11.75|16.5|64.00612412772999|-64.00612412772999|2.9999999999999996|
|12|21|22|7.166666666666667|16.5|41.59123022952022|-41.59123022952022|3.0|

## Numerical validation

Unchanged p3, base boundary+-960mm; hfactor.65/local air.143mm, fine.50/.110mm; independent expanded+-1920mm uses base hfactor.
All final checks start from zero on current new meshes. Expanded-domain differences include remeshing error.
Implicit converged-residual derivatives use the nonlinear BH consistent tangent. No differentiation through Newton history.
Maximum directional relative error=1.300951843e-05; Taylor orders=[1.9995666018446532, 1.9994134552320846, 1.9998302851017977, 1.9993982143656412].
Native point tolerances gx=1.111774912,gz=1.805295332microT/mm, unchanged.
Recovery x radius.8mm/degree4 and quintic z spline knots.5mm, sampling.05mm. Other radii/degrees/knots and native FD half-widths.025/.05/.1/.2/.4/.8mm are retained.
Point acceptance uses preregistered h=.025mm, not every finite-span derivative; larger widths have truncation error.

|case|DOF|center mT|native gx microT/mm|native gz microT/mm|h.025 passed|local root dz mm|
|---|---:|---:|---:|---:|---|---:|
|base|586555|41.973695967763284|0.0013956159838901527|0.00039880793112345714|True|0.0|
|mesh_refined|974284|41.973545949336604|-0.009386470350980503|0.004606570125353926|True|4.138869462622097e-05|
|boundary_expanded|995584|41.91005975647547|0.0014571228945658987|-0.5002086037042552|True|-0.003831548506916249|

Native h.025 all passed=True; recovery variations all passed=True.
Raw FEM is not symmetrized. Native neighbors and Hessian eigenvalues distinguish a local saddle from simply small far-field gradients.
Numerical pass does not prove exact continuum-zero gradient or global maximum. Height70mm was not extended.
ROI quadrature50x200,100x400,160x640 is recorded. Mean-normalized CV and sampled p2p differ; ppm figure is center-normalized.

|steel case|above1.91T /samples|sample fraction|maximum sampled T|
|---|---:|---:|---:|
|previous_tilt10_fine|39/217042|0.0179689%|2.066686739|
|tilt_initial|70/131915|0.0530645%|2.223832833|
|base|29/131915|0.0219839%|2.125486019|
|mesh_refined|62/219499|0.0282461%|2.162586797|
|boundary_expanded|35/126945|0.0275710%|2.137863947|

Seven interior barycentric points per steel triangle; sample ratio is NOT area fraction. Corner maximum is mesh dependent.
The same vacuum_c1 extension remains a material-model caveat.

## Measured time and execution

Sequential heavy solves,1 NGSolve/BLAS thread, BELOW_NORMAL, following the repository AGENTS resource policy. No thread-count benchmark or mid-run resource change was introduced. New run no GPU/MPI/external resource.
|nonoverlapping timed scope|seconds|
|---|---:|
|initial_mesh_cold_diagnosis_s|209.9767861000728|
|initial_saved_state_ROI_steel_s|5.204771999968216|
|gradient_validation_calibration_s|372.2185076000169|
|optimizer_total_s|2170.849540299969|
|post_optimizer_projection_s|0|
|base_cold_checks_s|229.3213667999953|
|mesh_refined_cold_checks_s|372.54326969990507|
|boundary_expanded_cold_checks_s|291.7099803000456|
|mesh_refined_mesh_s|11.164215299999341|
|boundary_expanded_mesh_s|12.32009030005429|
|main_figures_PDF_s|64.5329135999782|
|local_plot_s|0.3094319000374526|
|comparison_plot_s|0.21378310001455247|
|layout_plot_s|1.5065947000402957|
|PDF_independent_render_s|0.8264711999800056|

Total measured sections=3742.698s; editing, startup not captured by timers, transfer waits and orchestration excluded.
Optimizer breakdown (included in optimizer total, do not add twice): {'nonlinear_s': 1391.1741328004282, 'sensitivity_s': 766.4040011999896, 'other_s': 13.271406299551018}.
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
- [Previous versus tilted](figures/previous_tilt10_vs_tilt15.png)
- [Figure report](stationary_height_trial_report.pdf)

Create a new unique case for reproduction; never rerun into a completed/frozen case.
Copy code/config/input provenance; update optimization.json mesh_file and set initial_solution null before new mesh creation.
Run verify_contract.py, prepare_initial.py, diagnose_saved_initial.py, validate_extended_height25.py, optimize_height.py.
Inspect optimizer stop/best/bounds before any explicitly recorded small feasibility correction; do not blindly execute project_final_candidate.py.
Then run_final_pipeline.py, render_saved_outputs.py, actual visual QA, finalize_report.py, check_artifacts.py.
All material/source/ROI conventions and numerical tolerances must remain together. Heavy meshes/solutions are local, not backed up by Git here.
Source bytes and user image are preserved by SHA256; artifact_manifest.json indexes current outputs. No repo edit, push, external transfer, environment/security change or paid resources.
