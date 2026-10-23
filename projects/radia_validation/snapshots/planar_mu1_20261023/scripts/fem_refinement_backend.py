"""Same FEM equations as coarse comparison; load exact saved production mesh."""
from comparison_support import *
from netgen.geom2d import SplineGeometry
def build_mesh(case):
    spec=case['fem'];geo=SplineGeometry();points={}
    def point(p):
        p=tuple(round(float(q),13) for q in p)
        if p not in points:points[p]=geo.AppendPoint(*p)
        return points[p]
    def line(a,b,left,right,bc,maxh=None):
        kw=dict(leftdomain=left,rightdomain=right,bc=bc)
        if maxh is not None:kw['maxh']=maxh
        geo.Append(['line',point(a),point(b)],**kw)
    def box(bounds,left,right,bc,maxh=None):
        x0,z0,x1,z1=bounds;p=[(x0,z0),(x1,z0),(x1,z1),(x0,z1)]
        for a,b in zip(p,p[1:]+p[:1]):line(a,b,left,right,bc,maxh)
    L=spec['outer_halfwidth_m'];box([-L,-L,L,L],1,0,'outer')
    box(spec['near_air_bounds_m'],2,1,'near_air',.012)
    vertices=[tuple(p) for s in case['solids'] for p in s['vertices_m']];edges={}
    for solid in case['solids']:
        poly=[tuple(p) for p in solid['vertices_m']]
        for a,b in zip(poly,poly[1:]+poly[:1]):
            d=np.asarray(b)-a;den=float(d@d);candidates=[]
            for v in vertices:
                delta=np.asarray(v)-a;t=float(delta@d/den);cross=float(d[0]*delta[1]-d[1]*delta[0])
                if abs(cross)<1e-15 and -1e-12<=t<=1+1e-12:candidates.append((t,v))
            split=sorted(set(candidates))
            for (_,aa),(_,bb) in zip(split,split[1:]):
                if aa==bb:continue
                key=tuple(sorted((aa,bb)))
                if key in edges:
                    prev=edges[key]
                    if not(prev[0]==bb and prev[1]==aa and prev[3]==2):raise ValueError('Nonconforming shared edge')
                    prev[3]=solid['domain']
                else:edges[key]=[aa,bb,solid['domain'],2]
    for a,b,left,right in edges.values():line(a,b,left,right,'interface',spec['edge_h_m'])
    geo.SetMaterial(1,'air_far');geo.SetDomainMaxH(1,spec['air_far_h_m']);geo.SetMaterial(2,'air_near');geo.SetDomainMaxH(2,spec['air_near_h_m'])
    for solid in case['solids']:
        geo.SetMaterial(solid['domain'],solid['name']);geo.SetDomainMaxH(solid['domain'],spec['iron_h_m'] if solid['name']=='steel' else spec['magnet_h_m'])
    mesh=ng.Mesh(geo.GenerateMesh(maxh=spec['air_far_h_m']))
    areas={name:float(ng.Integrate(1,mesh,definedon=mesh.Materials(name))) for name in mesh.GetMaterials()}
    for s in case['solids']:
        p=np.asarray(s['vertices_m']);expected=abs(np.sum(p[:,0]*np.roll(p[:,1],-1)-p[:,1]*np.roll(p[:,0],-1)))/2
        if abs(areas[s['name']]-expected)>1e-12:raise RuntimeError('Material area mismatch '+s['name'])
    return mesh,areas
def run_fem(case,dest,P,w,law):
    spec=case['fem'];timing={};t=time.perf_counter();mesh=ng.Mesh(str(ROOT/'refinement_20261023/inputs/production_mesh.vol'));areas={name:float(ng.Integrate(1,mesh,definedon=mesh.Materials(name))) for name in mesh.GetMaterials()};timing['mesh_load_and_area_check_s']=time.perf_counter()-t
    mesh.ngmesh.Save(str(dest/'fem.vol'));t=time.perf_counter();fes=ng.H1(mesh,order=spec['order'],dirichlet='outer')
    if fes.ndof>spec['max_dofs']:raise RuntimeError(f'Coarse FEM DOF cap exceeded: {fes.ndof}')
    u,v=fes.TnT();g=ng.GridFunction(fes);g.vec[:]=0;bu,bv=Bcf(u),Bcf(v);mag=ng.sqrt(bu*bu+1e-24)
    nu=mesh.MaterialCF({'steel':law.cf(mag)/mag},default=1/MU0)
    sx=mesh.MaterialCF({s['name']:s['M_fixed_A_m'][0] for s in case['solids'] if 'M_fixed_A_m' in s},default=0)
    sz=mesh.MaterialCF({s['name']:s['M_fixed_A_m'][1] for s in case['solids'] if 'M_fixed_A_m' in s},default=0)
    form=ng.BilinearForm(fes,symmetric=True);form+=MU0*(nu*bu*bv-sx*bv[0]-sz*bv[1])*ng.dx(bonus_intorder=6)
    free=np.array(fes.FreeDofs(),dtype=bool);res=g.vec.CreateVector();delta=g.vec.CreateVector();trial=g.vec.CreateVector()
    form.Apply(g.vec,res);scale=float(np.linalg.norm(res.FV().NumPy()[free]))
    if not np.isfinite(scale) or scale<=0:raise RuntimeError('Invalid FEM source norm')
    timing['setup_s']=time.perf_counter()-t;t=time.perf_counter();history=[]
    with ng.TaskManager():
        for i in range(spec['max_iterations']):
            form.Apply(g.vec,res);norm=float(np.linalg.norm(res.FV().NumPy()[free]));relative=norm/scale;history.append({'iteration':i,'relative_residual':relative})
            print('FEM Newton',i,relative,flush=True)
            if relative<spec['nonlinear_relative_residual']:break
            form.AssembleLinearization(g.vec);inv=form.mat.Inverse(fes.FreeDofs(),inverse='sparsecholesky');delta.data=inv*res;old=g.vec.FV().NumPy().copy();alpha=1.
            for j in range(20):
                g.vec.FV().NumPy()[:]=old-alpha*delta.FV().NumPy();form.Apply(g.vec,trial)
                if float(np.linalg.norm(trial.FV().NumPy()[free]))<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('FEM line search failed')
            history[-1]['step']=alpha
        else:raise RuntimeError('FEM iteration limit; no comparable field returned')
    timing['nonlinear_solve_s']=time.perf_counter()-t;t=time.perf_counter();field=Bcf(g);values=[];chunk=case['quadrature']['evaluation_chunk']
    for k in range(0,len(P),chunk):
        q=P[k:k+chunk];values.append(np.asarray(field(mesh(q[:,0],q[:,1]))).reshape(-1,2))
    values=np.vstack(values);center=np.asarray(field(mesh(*case['quadrature']['fixed_center_m']))).reshape(2);timing['ROI_and_center_s']=time.perf_counter()-t
    g.Save(str(dest/'fem.sol'));np.savez_compressed(dest/'fem_ROI.npz',P_m=P,weights=w,B_T=values,center_B_T=center)
    result={'metrics':metrics(values,w,center),'timing_s':timing,'mesh':{'ne':mesh.ne,'ndof':fes.ndof,'areas_m2':areas},'nonlinear_history':history}
    save(dest/'fem.json',result);return result,values,center
