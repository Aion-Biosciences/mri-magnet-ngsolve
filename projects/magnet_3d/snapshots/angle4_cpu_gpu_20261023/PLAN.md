# Four-angle 3D CPU/GPU evaluation

Independent experiment; no full optimization, no repository writes or external transfers. Four inner bodies and magnetizations rotate together about fixed y-axis centers. Positions/heights/sizes and 60 mm extrusion are unchanged. Original Br, recoil mur=1.05 and nonlinear steel inverse law are preserved. Central y=0 ellipse 10x2 mm at x=0,z=18 mm is a provisional performance/gradient objective only.

1. Local P1 tetrahedral deformation, exact rigid rotation inside each magnet; keep yoke/main magnets/ROI/outer fixed. Reference-domain pullback includes Jacobian, inverse gradient and Br rotation. No remeshing is differentiated. Collision and determinant checks precede every solve.
2. Validate small p2 model: residual derivatives, four objective components, mixed direction and Taylor remainder on identical connectivity. p2/ext160 is only a development test. Confirm representative p4/ext480 case with the same material and objective tolerances.
3. Compare CPU threading and limited independent FD processes, avoiding oversubscription. Keep final residual <1e-12, FP64; monitor background CPU/GPU use and memory. Compare warm nearby and cold evaluations explicitly.
4. Existing NGSolve is CUDA-off/host. WSL read returned E_ACCESSDENIED and is not retried. Existing Windows CUDA13.2/NVRTC/driver may allow an isolated FP64 sparse operator/hybrid-CG measurement without installing software. No promise of full GPU nonlinear FEM or A100 speed.
5. Record setup/forward/adjoint/4 residual derivatives/ROI/save separately. Preserve original hashes, raw failure logs and checkpoints. End-to-end GPU transfer and initialization costs must be included.
