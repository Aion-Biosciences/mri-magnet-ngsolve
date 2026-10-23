# Twelve-variable result

Saved eight-variable RMS **2747.956238 ppm** to final cold **2543.841190 ppm** (7.4279% reduction).
Mean |B| **55.9622936 mT**; fixed-center |B| **55.9956354 mT**.
Center Bx/Bz **55.9956115 / 0.0517615 mT**.
Sampled p2p/mean **17982.54359 -> 15608.63458 ppm**.
RMS is area-weighted; p2p is a sampled range, not the optimized objective or a certified continuum range. RMS improvement need not improve p2p.

Left-to-right angles [deg]: [-104.47898731362635, 60.140360579458815, -60.150778981830655, 104.51783011223341]

Heights [mm]: [5.944010724148452, 4.342847514696742, 4.334368948226267, 6.005180213666619]

Horizontal centers [mm]: [-15.373598560828228, -7.765900385239858, 7.815932795260865, 15.341176367602593]

Sizes [5,3,3,5] mm and N40 factors all 1. Minimum solid distance **1.5807406 mm**; required numerical clearance 0.020 mm. All pair distances and bound margins are saved.

Stop **Maximum 30 accepted optimizer iterations reached**; optimizer success flag False.
Accepted iterations **30/30**; objective-gradient evaluations **56**; mesh epochs **8**.
Remeshing restarts L-BFGS memory, not the global cap. The cold result uses the best saved observed candidate; it may differ from the last accepted point. No extra optimizer steps were used for final validation.

## Measured timing

Initial reproduction 49.650 s.
Validation: 30 saved forward evaluations, 2306.348 s total; successful validation stage 2618.279 s.
Optimization including remeshing 11001.509 s (183.36 min).
Final checks 398.819 s; drawing 21.709 s.
Stages overlap child timings; do not add. Detailed non-additive measurements are in results/timing_summary.json. One thread and BELOW_NORMAL priority were used.

## Validation

All 12 fixed-state residual AD derivatives: maximum relative L2 error 5.16076e-10.
Four NEW horizontal objective-gradient directions: maximum final central-FD relative error 6.75497e-06.
Mixed12 physical error 0.000235984; scaled-coordinate mixed error 0.000239215.
Final Taylor orders: [2.0006089853145013, 2.0001041784536664, 1.9998947480507638, 1.999389178144119, 1.9981215919797357].
Independent remeshed perturbation RMS difference -0.160261 ppm.
Existing angle/height tests are explicitly reused from reference/prior_gradient8.json; the new residual/horizontal/mixed tests were run here.

The exact 45-degree face switch has unequal one-sided derivatives. A symmetric conservative smooth support minimum is used for coordinates; its derivative is not claimed to equal the exact kink derivative. Its one-sided extrapolation and Taylor tests passed, and every physical candidate still passes exact polygon-distance checks before FEM. The smoothing sampled conservatism was below 0.001 mm over 150 comparisons (sample maximum, not a proven global bound). 2,024 corner/random layouts and deliberate collisions were checked. All early failure logs remain available.

Final cold nonlinear residual 1.02176e-14.
Cold vs optimizer RMS +0.373406 ppm.
ROI 40k -> 160k RMS +0.006294 ppm.
Mesh h 0.65 -> 0.5 RMS -0.173885 ppm.
Boundary +/-960->+/-1920mm RMS +1.572977 ppm.

Spatial mean-normalized ppm-residual difference RMS: mesh 7.974024 ppm; boundary 10.247904 ppm.
Maximum absolute spatial differences: 50.240102 / 65.870272 ppm.
Full Bx/Bz and center-component differences are saved; boundary mean change -0.0133990 mT. These are sensitivity measurements, not rigorous error bounds. Reference boundary remains +/-960mm.

Steel sample maximum 1.8549780 T; table endpoint 1.910 T; 0/39333 samples above it (sample count, not area fraction; corner values vary with mesh). The provisional law is unchanged. The planar infinite-depth model excludes 60 mm depth end effects. No global optimum or 3D performance is claimed.

## Saved outputs

figures/angle_x_height12_report.pdf contains actual geometry, absolute |B|, fixed-ROI ppm and history. Whole-field color clips above 250 mT explicitly. Ppm maps normalize to fixed center; the objective uses area mean and retains linear slope.

Final native mesh/solution: evaluations/final_cold/. Best/accepted checkpoints: checkpoints/. Code/config/reports/figures/logs: angle_x_height12_light.zip. Raw meshes/solutions/dense arrays remain local, indexed by file_manifest.json. The light ZIP is not a full raw-data backup. Source originals and copies were SHA-256 checked. No original run, repository snapshot, commit/push, Library or external destination was modified.
