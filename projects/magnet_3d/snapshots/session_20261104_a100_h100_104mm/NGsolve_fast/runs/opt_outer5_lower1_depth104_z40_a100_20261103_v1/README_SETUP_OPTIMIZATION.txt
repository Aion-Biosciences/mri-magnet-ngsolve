GPU optimization prepared from opt_outer2_lower1_depth62_z40_20261102_v1; field setup: gpu-assembly; adjoint setup: gpu-assembly.
No solver or optimization was started by preparation.
Use this run/linux_python.sh with tools/run_end_to_end.py --name opt_outer5_lower1_depth104_z40_a100_20261103_v1 --method gpu-adjoint only after validation.
The wrapper defaults to the existing validated environment; it performs no installation.
Use Windows host timestamps for end-to-end wall time; guest clocks are diagnostic.
Field and adjoint setup selections are recorded in config/experiment.json and every worker request.json.
When not specified at preparation, the adjoint setup explicitly defaults to the field setup.
CUDA CG is required. Unsupported setup variants and missing libraries raise errors; there is no CPU fallback.
The original SLSQP optimizer is preserved as code/run_optimize_cpu.py.
Source hashes, runtime dependency paths and the cuDSS notice are recorded in validation/ and code/.
