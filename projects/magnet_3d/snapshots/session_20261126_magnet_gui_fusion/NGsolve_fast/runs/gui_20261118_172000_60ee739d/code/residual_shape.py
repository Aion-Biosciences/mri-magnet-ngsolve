"""ALE residual derivative reused verbatim; curved-cylinder field validation pending."""
import ngsolve as ng
from material_inverse import MU0
def residual_shape(mesh, fes, cfg, inv, phi, velocity, dbr):
    """dR/dtheta in a fixed reference FE basis; original tetra rule order 2p."""
    g=ng.grad(phi);G=ng.grad(velocity);dg=-G.trans*g
    v=fes.TestFunction();gv=ng.grad(v)
    br=mesh.MaterialCF({n:ng.CF(tuple(d['Br_xyz_T'])) for n,d in cfg['magnets'].items()},default=ng.CF((0,0,0)))
    mr=mesh.MaterialCF({n:cfg['mur'] for n in cfg['magnets']},default=1.)
    flux=mr*g-br/MU0
    q=mr*dg-G*flux+ng.Trace(G)*flux-dbr/MU0
    h=ng.sqrt(g*g+1e-16).MakeVariable()
    rho=inv.cf(h)/(MU0*h)
    flux_s=rho*g
    q_s=rho*dg+rho.Diff(h)*(g*dg)/h*g-G*flux_s+ng.Trace(G)*flux_s
    # LFI's default order differs from the residual BFI. Force the same rule.
    ir={ng.ET.TET:ng.IntegrationRule(ng.ET.TET,2*fes.globalorder)}
    f=ng.LinearForm(fes)
    linear='|'.join(n for n in mesh.GetMaterials() if n!='steel')
    f+=(q*gv).Compile()*ng.dx(definedon=mesh.Materials(linear),intrules=ir)
    f+=(q_s*gv).Compile()*ng.dx(definedon=mesh.Materials('steel'),intrules=ir)
    f.Assemble()
    return f.vec


