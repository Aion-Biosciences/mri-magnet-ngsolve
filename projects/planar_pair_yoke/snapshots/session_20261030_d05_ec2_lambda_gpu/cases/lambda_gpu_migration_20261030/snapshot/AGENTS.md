# D05 CPU reference workspace

- Treat reference/ as frozen evidence. Never execute a writer there.
- Use tools/manage.py to prepare unique runs/. Default is a lightweight dry-run.
- No heavy solve, optimization, GPU installation, EC2 lifecycle or Git operation without a new explicit request.
- Preserve objective, units, geometry, material law, nonlinear/linear accuracy and all physical constraints during any future acceleration study.
- Keep heartbeat separate from numerical progress. Never accept unconverged fields.
- Use local profile (one worker, one NGSolve thread, BLAS1) for smoke tests; the EC2 profile is only for an explicitly allocated 96-vCPU environment.
- Original source folders outside this project remain unchanged. provenance/ records locations and SHA256; those paths are evidence, not runtime dependencies.
