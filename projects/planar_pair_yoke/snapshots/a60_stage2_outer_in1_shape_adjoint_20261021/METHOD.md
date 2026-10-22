# Coupled body and magnetization rotation: discrete shape AD and adjoint

This case retains the four fixed centers (-46/3, -43/6, 43/6, 46/3) mm at z=5 mm,
square sizes 5/3/3/5 mm, and N40 source multiplier 1. Positive angle is from +x to
+z. The square body and its magnetization rotate together by the same absolute
angle. Main magnets, yoke, material law and the fixed 10 x 2 mm elliptical ROI
centered at (0,18) mm are unchanged. No physical mean-field floor is imposed.

The reference is the saved initial cold solution, with 4026.63846356 ppm RMS and
55.2623051261 mT mean. A new run holds all changes; previous runs remain frozen.

## Geometry derivative

On a straight triangular mesh, a continuous, piecewise affine map is constructed
from nodal values of a compact radial extension around each moving magnet. All
nodes in a magnet receive its exact rigid rotation about the fixed center. The
supports are disjoint, do not reach the yoke or main magnets, and leave every
ROI quadrature element exactly fixed. This last property is asserted on the
element vertices, rather than inferred from the center alone.

For reference coordinates X, T(X)=X+d(X), F=dT/dX. The scalar vector-potential
gradient transforms by F^-T; B=(-dA/dz,dA/dx). The weak residual is pulled back
with det(F). Both this geometric map and the physical coercive-field direction
depend on the four NGSolve angle Parameters. NGSolve automatic differentiation
therefore differentiates the residual with respect to each angle, including
both effects once. The mesher itself is not differentiated.

The state Jacobian is assembled by NGSolve's consistent nonlinear linearization
of the same PCHIP steel law and its unchanged C1 high-field extension. The
relative nonlinear residual tolerance remains 2e-14. Failed solves do not return
approximate objective values or arbitrary penalties.

## Objective and adjoint

The objective is J=variance(|B|)/mean(|B|)^2 with 40,000 area-weighted ellipse
quadrature points. Neither a linear slope nor any other trend is removed.
The reported RMS is 1e6 sqrt(J). No denominator clipping is used. Undefined
zero mean or norm derivatives raise an explicit error.

A sparse basis-derivative matrix maps H1 coefficients to Bx/Bz at exactly the
same native-located points. Its transpose applies the derivative of the full
mean-normalized objective. Because the ROI elements are fixed, the objective
has no explicit geometric derivative at fixed state coefficients.

For R(u,theta)=0 and K=R_u, solve K^T p=J_u. The gradient is -p^T R_theta. K is
symmetric for the present material law, and one factorization and one adjoint
right hand side serve all four variables. Four tangent right hand sides are
used only for an independent algebraic cross-check.

## Validation and optimization release

Before optimization: compare the sparse ROI map to native field evaluation;
compare adjoint and four tangent sensitivities; check residual derivatives at
fixed state against central differences; then solve central-difference and
Taylor checks for each angle and a mixed direction on the same connectivity.
Only the fingerprint of the validated method can pass `release_optimizer.py`.
Saved checks distinguish residual AD accuracy from state-solve and mesh errors.

L-BFGS-B operates within a local +/-4 degree mesh-deformation box. This is not a
physical angle constraint: at 3.5 degrees, or an earlier mesh-quality threshold,
the current accepted shape is remeshed and the box recentered. The optimizer
history is reset explicitly. Global accepted iterations remain capped at 30.
Remesh objective jumps are recorded; a jump over max(10 ppm,1%) stops further
optimization for inspection. Angles are periodic, with unwrapped local values.

The numerical objective is scaled by 1e5. Gradient tolerance is 1e-5 in scaled
units (1e-10 per rad unscaled), ftol=1e-12. Convergence messages, iteration limits,
line-search failures and deadline/user stops remain distinct. A stop file named
`STOP` is checked at evaluation boundaries. No running state solve is killed.

## Scope and remaining limitations

This implementation is specific to straight 2D triangles and scalar H1 order 3
for the present magnetostatic formulation. Curved elements, 3D and other element
families are unverified. It is not a fixed-mesh magnetization-only sensitivity.
An accurate discrete gradient does not certify continuum or material accuracy.
Final cold remeshing, mesh/boundary/ROI checks remain separate requirements.
N40 and the published provisional steel law are unchanged. The 2D infinite-depth
model does not include end effects of the real 60 mm depth.

Reference methods:
- https://docu.ngsolve.org/latest/i-tutorials/unit-7-optimization/03b_Shape_Derivative_Laplace_FullyAuto.html
- https://arxiv.org/abs/2004.06783

Only local files are written. No remote push, installation, GPU/WSL change or
Library transfer is part of this run. NGSolve and BLAS environment thread limits
are one, with Windows BELOW_NORMAL process priority.
