cuDSS coarse inverse integration (2026-10-30)

Runtime API:
  import gpu_coarse, cache_bddc
  gpu_coarse.load(); cache_bddc.load()
  pre = ng.Preconditioner(a, 'cache_bddc', inverse='cudss')
  a.AssembleLinearization(phi.vec)
  device_pre = pre.mat.CreateDeviceMatrix()

gpu_coarse.stats() reports constructors, analysis/factor/refactor/solve calls,
explicit host/device apply counters, coarse/factor nonzeros, CUDA memory info,
and timing. gpu_coarse.reset_stats() resets counters, not live solver state.
CUDA-event numeric timing is a GPU timeline duration; CLOCK_REALTIME timing is
diagnostic because the existing WSL clock has shown offsets from host time.
Use Windows markers for end-to-end/setup performance.

The plugin registers inverse='cudss' in NGSolve. It derives SparseFactorization
and advertises SupportsUpdate(). cache_bddc keeps the source matrix and symbolic
state on unchanged topology, then Update uploads current values and calls
CUDSS_PHASE_REFACTORIZATION without another analysis. Exact source graph and
free-mask checks reject invalid reuse. A different topology/subset gets a new
inverse from the enclosing cache_bddc invalidation mechanism.

The source CSR can be lower symmetric or full symmetric storage. The adapter
packs the free lower triangle into CSR once, retaining a value-offset map.
Full storage gets a symmetry check on every value update. The same original
matrix is used for true residual validation by the caller.

Numeric factorization and triangular solves execute on GPU. The reordered
analysis still contains CPU work: cuDSS explicitly documents that reordering
runs on CPU even in device-only mode. Subsequent refactors reuse that analysis.

Each application uses GPU gather -> cuDSS solve -> GPU scatter-add, all ordered
on the exported ngs_cuda::ngs_cuda_stream also used by NGSolve's GPU queue.
Device vectors incur no host vector copies or explicit per-application sync.
Host vectors are supported via DeviceVectorWrapper for verification; these
calls are counted separately. The source numerical arrays upload at refresh.

Numerics: CUDA_R_64F, SPD, lower triangle. Hybrid execution and memory disabled,
factor downcast disabled, FP64 emulation disabled, pivot epsilon zero,
iterative-refinement steps zero, matching disabled, deterministic mode on.
No tolerance relaxation, mixed precision, or CPU numeric fallback.

Dependencies (isolated from the existing known-good Python venv):
  /home/yashiro/.local/share/ngsolve-fast-deps/setup_accel_20261030_v1
  nvidia-cudss-cu12==1.0.0.35
  nvidia-cuda-nvcc-cu12==12.9.86 (header support for ordinary g++ compilation)
Existing CUDA runtime/cuBLAS/NVRTC dependencies are reused from the original
gpu_adjoint_20261029T123102Z environment. No Linux NVIDIA kernel driver added.

Build: linux_python.sh code/gpu_coarse_build.py
Test:  linux_python.sh code/gpu_coarse_smoke.py --cached --label UNIQUE_LABEL
Passing tiny test: results/gpu_coarse_smoke_v3/result.json, three changing
coefficient states; one analysis, three factors/two refactors, maximum BDDC
action relative difference 3.73e-16; GPU CG true residual <=9.55e-14.
Initial smoke attempts failed before numerical execution due to storage
assumption and a generated-kernel macro spelling; both were corrected.

Scope restrictions: scalar real symmetric positive-definite matrices only;
cluster subsets and NGSolve kernel-only graph recording are explicitly rejected.
One concurrent solve per factor state (work buffers are reused), matching the
current one-worker optimization. No general-purpose nonsymmetric solver claim.

Primary references:
https://docs.nvidia.com/cuda/cudss/latest/getting_started.html
https://docs.nvidia.com/cuda/cudss/latest/types.html
https://raw.githubusercontent.com/NGSolve/ngsolve/v6.2.2608/ngscuda/cuda_device.cpp
The installed NVIDIA cuDSS disclaimer and notice are copied to cudss_LICENSE.txt.
