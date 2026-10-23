# Working in this repository

- The existing model's exact display name is `NGsolve軸対象磁極最適化プロジェクト`. Its implementation namespace is `models/axisymmetric/` (axisymmetric r-z).
- `models/axisymmetric/experiments/` contains frozen historical copies. Do not run scripts that write inside them. Preserve bytes and provenance; use `tools/create_experiment.py` to create a unique folder under `models/axisymmetric/runs/`.
- Different dimensions/ROIs within this formulation are experiments of the same model. `models/planar2d/` and `models/3d/` are reserved for separate future formulations; do not implement or run them during repository organization.
- `projects/planar_pair_yoke` is the separately authorized planar model. The 2026-10-21 migration explicitly permits curated snapshot/report/catalog imports and scoped Git rules there. Preserve existing raw runs. Treat `snapshots/` and `reports/` as frozen: never run scripts that write inside them; prepare a unique `runs/` folder and review case-specific paths/dimensions first.
- Keep every experiment's magnet/pole dimensions, ROI position/shape, sampling/weights, B-H law, normalization and objective together. Do not silently mix different studies.
- `tools/create_experiment.py` currently prepares the exact D50/T3/H18 experiment with D100 magnet/pole and initial pole thickness8 mm. Changing dimensions requires code/input/figure/test review; this is not a generic parametric generator.
- The historical `deliverables/SHAPE_GRADIENT_NEXT_STAGE.json` is executable shape-basis input. Do not replace it with prose.
- Preserve core physics and all validation criteria unless a change is explicitly requested. Check field components and ppm residual convergence, not only center B.
- Long numerical runs must be requested explicitly. The default runner phase is the short smoke suite. Heavy solvers stay sequential, 1 NGSolve/BLAS thread, BELOW_NORMAL process priority unless the user changes the resource policy.
- Do not modify the original `C:\dev\ngsolve_*` folders, FEMM, ClassE, KiCad or CAD projects. Do not start FEMM/COM from archive scripts without checking isolation.
- Large local results are Git-ignored. Index/hash new results before committing summaries. Git alone is not the full data backup.
- Never stage credentials or token-bearing receipts. The user explicitly authorized the private `Aion-Biosciences/mri-magnet-ngsolve` remote and initial push on 2026-10-21. Do not change visibility, grant new permissions, publish elsewhere, rewrite history or force-push without separate authorization.
- Keep raw failure logs and distinguish prior saved validation from newly run checks.
