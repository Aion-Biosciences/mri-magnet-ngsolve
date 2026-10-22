# Final result — angles and heights

Initial z5 RMS **2825.262468 ppm** → final cold **2747.956238 ppm** (2.7362% reduction).
Mean |B| **55.7273137 mT**, center |B| **55.7728916 mT**.
Center Bx/Bz **55.7728894 / -0.0157149 mT**.
Sampled p2p/mean **17982.54359 ppm**; quadrature-sampled extrema, not a certified continuum range.

Angles [deg], left to right: [-104.73892363055823, 60.08702208270839, -60.01183278799245, 104.65419428819467]

Heights [mm], left to right: [5.576500463998631, 4.515194641688552, 4.544734893506858, 5.558633179177131]

Sizes remain [5,3,3,5] mm; source factors remain 1. Actual yoke gaps [mm]: [2.5227251258735954, 2.466992790151462, 2.495810219485228, 2.507495968374186].

Stop: **Maximum 30 accepted optimizer iterations reached**. Reported optimizer success: False. Accepted iterations **30/30**, objective-and-gradient evaluations **48**, reference-mesh epochs **7**. Reinitialization after remeshing discards L-BFGS memory but does not reset the global iteration cap. The final cold evaluation uses the lowest saved observed candidate; it may differ from the last accepted point. No additional optimization was run during validation.

Optimization elapsed 7416.114 s; final accuracy checks elapsed 414.294 s. Gradient checks used 38 completed forward evaluations totaling 2504.781 s, plus 117.685 s of recorded predictor construction. The last successful validation resume alone elapsed 1067.477 s and reused earlier saved evaluations; it is not the total preparation time. Detailed non-additive stage timings are in `results/timing_summary.json`. Numerical runs use one thread and BELOW_NORMAL priority.

## Gradient evidence

Maximum final-step central-FD relative error among the four height components: 0.003953%. Angle-direction error: 0.017781%. Eight-variable physical mixed-direction error: 0.018983%. Scaled-coordinate mixed-direction error: 0.001113%. Final Taylor orders: 1.999878 to 2.000377. Full steps, units and retained coarse-step failures are in `validation/gradient8.json` and the raw logs.

All eight fixed-state residual derivatives were checked. Four physical height directions, an angle direction and mixed eight-variable directions were checked with converged forward solves. The first 0.04/0.02 mm pilot failed the strict small-step accuracy gate; its error fell by a factor of four, consistent with central-difference truncation. These records and raw failure logs were retained. Smaller steps passed before optimization was released. Tangent prediction only chooses an initial iterate; all solves retain the same residual tolerance. AD differentiates rotation, translation, source rotation and mean normalization. Height translation does not rotate or scale the source.

## Accuracy and limits

Final nonlinear relative residual: 1.35371e-14.
ROI 40,000 → 160,000 points: RMS change +0.002256 ppm.
Mesh h-factor 0.65 → 0.5: RMS change -0.103698 ppm.
Outer boundary ±960 → ±1920 mm: RMS change +0.491232 ppm.
Full component-field and mean-normalized ppm residual differences are recorded in `results/final_summary.json`; center values alone were not used to assess sensitivity.

The spatial ppm-residual difference RMS is 7.07158 ppm for mesh refinement and 10.67992 ppm for boundary expansion (maximum absolute differences 44.64199 / 52.40349 ppm). Boundary expansion changes the ROI mean by -0.0134292 mT and center magnitude by -0.0134896 mT. These are measured sensitivity differences, not rigorous error bounds; the reported reference model remains at +/-960 mm.

Steel sampled maximum 1.8596223 T; B-H table endpoint 1.910 T; 0/39333 samples above the endpoint. This is a sample count, not an area fraction. Corner maxima may vary with mesh. The provisional steel law was not altered. Planar infinite-depth results exclude real 60 mm depth end effects. No global optimum or 3D performance is claimed.

## Saved files

`figures/angle_height8_report.pdf`, `field_norm_whole.png`, `field_norm_ROI.png`, `ROI_center_normalized_ppm_final.png`, and `optimization_history.png` contain geometry, absolute |B|, ppm and progress. Whole-field colors clip above 250 mT explicitly. The ppm maps normalize to the fixed ROI center; the objective remains normalized to the ROI area mean and retains the first-order slope.

Code and config are included. Native final physical mesh/solution remain in `evaluations/final_cold/`; reference-map best checkpoints remain in `checkpoints/`. The light ZIP excludes raw meshes, solutions, dense arrays and duplicate individual PDFs. `file_manifest.json` indexes stable local files; volatile status/progress and the package's own verification are explicitly excluded. Source runs remain unchanged. No repository import, commit, push, Library upload or external transfer occurred.
