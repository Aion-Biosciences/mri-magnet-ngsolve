GPU element tangent evaluation and sparse assembly
=================================================

Implementation: gpu_assembly.py + gpu_assembly_ext.cpp/.so.
Build: gpu_assembly_build.py, using the exact installed NGSolve wheel ABI flags.
No CuPy/PyTorch dependency. CUDA compilation/buffers/queues are supplied by ngsolve.gpu.

Supported scope
---------------
Real scalar H1, uniform polynomial order, affine tetrahedral geometry, original D05
air/magnet/steel law. Tested p4 and p5. Curved/non-tetrahedral/mixed-order geometry
and additional FE vector transforms are rejected. A changed mesh timestamp or
global DOF count rejects reuse; create a fresh assembler for a new optimization mesh.

CPU once per mesh: original NGSolve reference gradients for each vertex-order class,
quadrature weights, inverse Jacobians, determinants, material IDs, element-to-DOF
maps, and local-entry-to-CSR scatter maps. This avoids storing physical basis values
for every integration point in every element. Preprocessing must be included in
whole-solve/optimization timings because each design candidate is re-meshed.

GPU per tangent: evaluate gradient(phi), the same inverse cubic-Hermite material
law and its derivative, transform the material tangent, integrate local matrices
in FP64, and scatter-add into full or symmetric native CSR storage in FP64.
The quadrature order is 2*p, matching the original gradient-gradient symbolic
forms with bonus_intorder=2. p4 uses 46 quadrature points; p5 uses 216 points in
this NGSolve build. No reduced integration or mixed precision is used.

Air and magnet element tangents are unchanged on a fixed mesh, so their first GPU
integration is cached. Subsequent updates recompute steel elements. This cache
contributes to the speedup and must not be described as GPU arithmetic alone.

The original nonlinear residual/line search remain CPU operations. Local BDDC
factorization/scatter remain CPU operations. GPU element matrices are downloaded
only when BDDC refresh is needed. CSR values are downloaded for the native host
matrix, including host residual checks; the existing GPU linear backend may
upload that matrix again. Those transfers are included in the parent benchmark.

Lifecycle
---------
g = GpuElementAssembler(fes, cfg, inverse)
a = ng.BilinearForm(fes, symmetric=True)
a += g.bfi
a.Assemble()                  # zero storage only, before any preconditioner
g.attach_sparse_graph(a.mat)
pre = ng.Preconditioner(a, 'cache_bddc', inverse='cudss')

For each accepted tangent state:
  mats, times = g.element_matrices(phi.vec, download=refresh)
  times.update(g.scatter_to_host_matrix(a.mat))
  if refresh:
      g.build_preconditioner(pre, a.mat, mats)

Run assembly/build operations inside ng.TaskManager() at the desired thread count.
The direct BDDC builder uses NGSolve IterateElements and its element coloring.
Plain ParallelFor is unsafe because the native BDDC sparse/weight updates are
not atomic. The initial full-size v1 attempt exposed this and failed closed at
cuDSS's symmetry check; it was not accepted. The colored implementation passed
the 8-thread CPU/cuDSS diagnostics without relaxing tolerances.

Validation
----------
results/gpu_assembly_smoke_p4_t1.json: 1-thread local smoke, unchanged tolerances.
results/gpu_assembly_smoke_p4_t8_cudss.json and p5_t8_cudss.json:
  explicit 8-thread race/numerical regression with air+magnet+steel, four states
  spanning zero/low/transition/high field, GPU scatter and direct BDDC build.
Matrix/action errors < 6e-15, preconditioner-action errors < 3e-15 in tiny tests.
These tests do not establish full-size performance; use the parent's fixed-state
and cold-solve benchmark outputs for numerical acceptance and actual timings.

Original native symbolic-integrator source used to verify quadrature semantics:
https://github.com/NGSolve/ngsolve/blob/v6.2.2608/fem/symbolicintegrator.cpp
Read-only snapshot: gpu_assembly_symbolicintegrator.cpp.
