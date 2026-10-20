"""Axisymmetric nonlinear magnetostatics, SI units, A_phi=r*u.

B=(-r*u_z,2*u+r*u_r). The r=0 regularity is built into this ansatz.
The outer rectangle imposes u=0; this is NOT a Kelvin boundary.
This solver module has no FEMM/COM dependency. Separate diagnostic scripts use
isolated native FEMM CLI processes and their own files.
"""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('OMP_NUM_THREADS','1')
from pathlib import Path
import re,json,time,math,argparse
import numpy as np
from scipy.interpolate import CubicSpline, BSpline as SciBSpline
import ngsolve as ng
from netgen.geom2d import SplineGeometry

ng.SetNumThreads(1)
if os.name=='nt':
    import ctypes
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x00004000)
    except OSError:
        pass  # Restricted read-only sandboxes may deny this optional priority hint.
MU0=4*np.pi*1e-7
BASE=Path(__file__).parent

def material_data(path):
    text=Path(path).read_text()
    blocks=re.findall(r'<BeginBlock>.*?<EndBlock>',text,re.S)
    steel=next(b for b in blocks if 'Carbon steel' in b)
    bh=np.array([list(map(float,l.split())) for l in steel.split('<BHPoints>')[1].splitlines()[1:-1] if l.strip()])
    mag=next(b for b in blocks if '"N40"' in b)
    val=lambda key:float(re.search(r'<'+key+r'>\s*=\s*([^\s]+)',mag)[1])
    return bh,val('Mu_x'),val('H_c')

def fit_metrics(data,br,bz,center,H):
    w=data['weight_mm3'];w=w/w.sum();dz=data['z_mm']-H
    bm=np.hypot(br,bz);X=np.c_[np.ones(len(dz)),dz]
    coef=np.linalg.lstsq(X*np.sqrt(w[:,None]),bm/center*np.sqrt(w),rcond=None)[0]
    residual=bm/center-X@coef
    return {'center_T':float(center),'intercept_T':float(coef[0]*center),'gradient_T_m':float(coef[1]*center*1000),'rms_ppm':float(np.sqrt(w@residual**2)*1e6),'rms_T':float(np.sqrt(w@residual**2)*center),'max_ppm':float(abs(residual).max()*1e6)},residual*1e6

def geometry(case,L,h,boundary='finite',order=3):
    ref=json.loads((case/'reference.json').read_text());R=ref['radius_mm']*.001;H=ref['H_mm']*.001
    T=float(ref.get('initial_pole_thickness_mm',5.));magnet_T=float(ref.get('magnet_thickness_mm',10.))
    if not np.isfinite(T) or T<=0 or not np.isfinite(magnet_T) or magnet_T<=0:raise ValueError('Invalid reference thickness')
    back=-T*.001;bottom=back-magnet_T*.001
    if (case/'profile.csv').exists():
        a=np.genfromtxt(case/'profile.csv',delimiter=',',names=True);face=np.c_[a['r_mm'],a['front_z_mm']]*.001
    else:face=np.c_[np.linspace(0,R,49),np.zeros(49)]
    from shape_safety import require_positive_profile
    require_positive_profile(face[:,0]*1000,face[:,1]*1000,back_z_mm=-T)
    geo=SplineGeometry();pids={}
    def pt(p):
        p=tuple(map(float,p))
        if p not in pids:pids[p]=geo.AppendPoint(*p)
        return pids[p]
    def line(a,b,left,right=0,bc='',mh=None):
        kw={'leftdomain':left,'rightdomain':right,'bc':bc or 'interface'}
        if mh is not None:kw['maxh']=mh
        geo.Append(['line',pt(a),pt(b)],**kw)
    # Domains: far air=1, steel=2, magnet=3, ROI air=4, near air=5.
    near=ref.get('near_air_m',.09);rb=float(ref.get('roi_refinement_radius_m',.008));zl=H-.004;zu=H+.004
    ri=ro=None
    if boundary=='femm_kelvin':
        text=(case/('best_model.fem' if 'best' in ref['name'] else 'initial_model.fem')).read_text()
        ri=float(re.search(r'\[extRi\]\s*=\s*(\S+)',text)[1])*.001;ro=float(re.search(r'\[extRo\]\s*=\s*(\S+)',text)[1])*.001
        L=ro;near=.7*ri
        for rad,left,right,bc in [(ro,6,0,'outer'),(ri,1,6,'kelvin_interface')]:
            geo.Append(['spline3',pt((0,-rad)),pt((rad,-rad)),pt((rad,0))],leftdomain=left,rightdomain=right,bc=bc,maxh=.004*h)
            geo.Append(['spline3',pt((rad,0)),pt((rad,rad)),pt((0,rad))],leftdomain=left,rightdomain=right,bc=bc,maxh=.004*h)
    else:
        line((0,-L),(L,-L),1,bc='outer');line((L,-L),(L,L),1,bc='outer');line((L,L),(0,L),1,bc='outer')
    line((0,-near),(near,-near),5,1,mh=.008*h);line((near,-near),(near,near),5,1,mh=.008*h);line((near,near),(0,near),5,1,mh=.008*h)
    line((0,bottom),(R,bottom),3,5,mh=.0015*h);line((R,bottom),(R,back),3,5,mh=.0015*h)
    line((R,back),(0,back),3,2,mh=.001*h)
    line((R,back),face[-1],2,5,mh=.001*h)
    for a,b in zip(face[:0:-1],face[-2::-1]):line(a,b,2,5,mh=.00075*h)
    line((0,zl),(rb,zl),4,5,mh=.00075*h);line((rb,zl),(rb,zu),4,5,mh=.00075*h);line((rb,zu),(0,zu),4,5,mh=.00075*h)
    # Axis downward: interior is on the left.
    levels=[L,near,zu,zl,float(face[0,1]),back,bottom,-near,-L]
    doms=[1,5,4,5,2,3,5,1]
    if boundary=='femm_kelvin':levels=[ro,ri]+levels[1:-1]+[-ri,-ro];doms=[6]+doms+[6]
    for top,bottom,dom in zip(levels[:-1],levels[1:],doms):
        line((0,top),(0,bottom),dom,bc='axis',mh={1:(.008*h if boundary=='femm_kelvin' else L/6),5:.004*h,4:.00075*h,2:.001*h,3:.0015*h,6:.004*h}[dom])
    for dom,mat,mh in [(1,'farair',L/6),(2,'steel',.0015*h),(3,'magnet',.002*h),(4,'roi',.00075*h),(5,'air',.006*h)]:geo.SetMaterial(dom,mat);geo.SetDomainMaxH(dom,mh)
    if boundary=='femm_kelvin':geo.SetMaterial(6,'kelvin');geo.SetDomainMaxH(6,.006*h)
    mesh=ng.Mesh(geo.GenerateMesh(maxh=L/6,grading=.25))
    if boundary=='femm_kelvin':mesh.Curve(order)
    ref.update(kelvin_ri_m=ri,kelvin_ro_m=ro)
    return mesh,ref

def B(u):return ng.CF((-ng.x*ng.grad(u)[1],2*u+ng.x*ng.grad(u)[0]))

def solve(case_name,L=.24,h=1.,order=3,tol=1e-9,maxit=50,tag=None,save=True,boundary='finite',sample_sizes=(24,96,192),steel_law=None):
    t0=time.perf_counter();case=BASE/'inputs'/case_name
    mesh,ref=geometry(case,L,h,boundary,order);tmesh=time.perf_counter()-t0
    bh,mur,hc=material_data(case/('best_model.fem' if 'best' in case_name else 'initial_model.fem'))
    curve=make_curve(bh)
    spl=SciBSpline.from_power_basis(curve,bc_type='natural')
    spline=ng.BSpline(4,spl.t.tolist(),spl.c.tolist())
    fes=ng.H1(mesh,order=order,dirichlet='outer');u,v=fes.TnT();g=ng.GridFunction(fes)
    bu=B(u);bv=B(v);mag=ng.sqrt(bu*bu+1e-24)
    Hs=ng.IfPos(mag-bh[-1,0],bh[-1,1]+float(curve(bh[-1,0],1))*(mag-bh[-1,0]),spline(mag))
    if steel_law is not None:Hs=steel_law.cf(mag)
    material_nu={'steel':Hs/mag,'magnet':1/(MU0*mur)}
    if boundary=='femm_kelvin':material_nu['kelvin']=(ng.x**2+ng.y**2)*ref['kelvin_ri_m']/ref['kelvin_ro_m']**3/MU0
    nu=mesh.MaterialCF(material_nu,default=1/MU0)
    source=mesh.MaterialCF({'magnet':hc},default=0)
    # Scale by mu0 / (2*pi) without changing the stationary field.
    a=ng.BilinearForm(fes,symmetric=True);a+=(MU0*ng.x*(nu*bu*bv-source*bv[1]))*ng.dx(bonus_intorder=4)
    residual=g.vec.CreateVector();delta=g.vec.CreateVector();trial=g.vec.CreateVector();hist=[]
    free=np.array(fes.FreeDofs(),dtype=bool)
    tsolve=time.perf_counter();r0=None
    for k in range(maxit):
        a.Apply(g.vec,residual);rn=np.linalg.norm(residual.FV().NumPy()[free]);r0=rn if r0 is None else r0
        rel=rn/r0;hist.append({'iteration':k,'relative_residual':float(rel)})
        print(f'{case_name} L={L} h={h} p={order} iter={k} residual={rel:.3e}',flush=True)
        if rel<tol:break
        a.AssembleLinearization(g.vec)
        delta.data=a.mat.Inverse(fes.FreeDofs(),inverse='sparsecholesky')*residual
        old=g.vec.FV().NumPy().copy();alpha=1.
        for ls in range(18):
            g.vec.FV().NumPy()[:]=old-alpha*delta.FV().NumPy();a.Apply(g.vec,trial)
            nxt=np.linalg.norm(trial.FV().NumPy()[free])
            if nxt<rn*(1-1e-4*alpha):break
            alpha*=.5
        else:raise RuntimeError('Newton line search failed')
        hist[-1]['step']=alpha
    else:raise RuntimeError('Nonlinear solve did not converge')
    nonlinear_s=time.perf_counter()-tsolve
    field=B(g);center=float(field(mesh(0,ref['H_mm']*.001))[1]);results={};arrays={};sample_t=time.perf_counter()
    for n in sample_sizes:
        data=np.genfromtxt(case/f'femm_{n}.csv',names=True,delimiter=',')
        pts=mesh(data['r_mm']*.001,data['z_mm']*.001);vals=np.asarray(field(pts));br,bz=vals[:,0],vals[:,1]
        metrics,resp=fit_metrics(data,br,bz,abs(center),ref['H_mm']);results[str(n)]=metrics
        arrays[str(n)]={'r_mm':data['r_mm'],'z_mm':data['z_mm'],'weight_mm3':data['weight_mm3'],'Br_T':br,'Bz_T':bz,'Bmag_T':np.hypot(br,bz),'residual_ppm':resp}
    # r->0 regularity, independently of the built-in exact Br(0)=0.
    axis=[]
    for r in [0,1e-8,1e-7,1e-6,1e-5]:axis.append({'r_m':r,'B':list(field(mesh(r,ref['H_mm']*.001)))})
    out={'case':case_name,'L_m':L,'h_factor':h,'order':order,'tol':tol,'ngsolve':ng.__version__,'ne':mesh.ne,'ndof':fes.ndof,'nonlinear':hist,'metrics':results,'axis_probe':axis,'times_s':{'mesh':tmesh,'nonlinear':nonlinear_s,'sampling':time.perf_counter()-sample_t,'wall':time.perf_counter()-t0},'material':{'mu0':MU0,'mur':mur,'Hc_A_m':hc,'Br_T':MU0*mur*hc,'BH_points':len(bh),'interpolation':CURVE_NAME},'boundary':boundary,'kelvin_ri_m':ref['kelvin_ri_m'],'kelvin_ro_m':ref['kelvin_ro_m']}
    if steel_law is not None:
        from material_law import steel_statistics
        out['material']['legacy_import_for_N40_only']={'steel_name':'Carbon steel forgings, annealed','BH_points':len(bh),'steel_curve_used':False}
        out['material']['BH_points']=len(steel_law.bh)
        out['material']['interpolation']=steel_law.metadata['interpolation']
        out['material']['steel_override']=steel_law.metadata
        out['steel_B_statistics']=steel_statistics(mesh,field,steel_law.bh[-1,0])
        out['times_s']['wall']=time.perf_counter()-t0
    if save:
        name=tag or f'{case_name}_{boundary}_L{L:g}_h{h:g}_p{order}_tol{tol:g}';dest=BASE/'results'/name;dest.mkdir(parents=True,exist_ok=True)
        (dest/'result.json').write_text(json.dumps(out,indent=2))
        for n,d in arrays.items():np.savez_compressed(dest/f'field_{n}.npz',**d)
        mesh.ngmesh.Save(str(dest/'mesh.vol'));g.Save(str(dest/'solution.sol'))
    print(json.dumps({'case':case_name,'result':results['192'],'time':out['times_s'],'ndof':fes.ndof}),flush=True)
    return out

CURVE_NAME='FEMM natural cubic H(B), audited monotonicity; linear endpoint extrapolation'
def make_curve(bh):
    curve=CubicSpline(bh[:,0],bh[:,1],bc_type='natural')
    # FEMM GetSlopes smooths input points if any interval has a stationary H.
    # The supplied, already smoothed 29-point material passes without changes.
    for i,width in enumerate(np.diff(bh[:,0])):
        roots=np.roots([3*curve.c[0,i],2*curve.c[1,i],curve.c[2,i]])
        if any(abs(x.imag)<1e-12 and 0<=x.real<=width for x in roots):
            raise ValueError('FEMM would smooth this B-H table; implement that preprocessing before solving')
    return curve

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--case',default='D80_H40_flat');p.add_argument('--L',type=float,default=.24);p.add_argument('--h',type=float,default=1.);p.add_argument('--order',type=int,default=3);p.add_argument('--tol',type=float,default=1e-9);p.add_argument('--tag');p.add_argument('--boundary',choices=['finite','femm_kelvin'],default='finite');a=p.parse_args()
    solve(a.case,a.L,a.h,a.order,a.tol,tag=a.tag,boundary=a.boundary)
