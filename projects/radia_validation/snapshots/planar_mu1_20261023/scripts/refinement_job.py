"""Bounded preflight, FEM, or Radia job. No optimization and no further refinement."""
import pathlib,json,sys,time,traceback
ROOT=pathlib.Path(__file__).resolve().parents[1];ADD=ROOT/'refinement_20261023'
def main():
    mode,dest=sys.argv[1],pathlib.Path(sys.argv[2]).resolve()
    if mode not in ('preflight','fem','radia'):raise SystemExit('Unknown job')
    if dest.parent!=(ADD/'runs').resolve():raise SystemExit('Output outside added validation directory')
    from comparison_support import np,ng,psutil,save,existing_law,inverse_law,roi_points,metrics,pm_field_numpy,pm_field_cf,MU0
    from threadpoolctl import threadpool_info
    from netgen.geom2d import SplineGeometry
    from radia import vim
    case=json.loads((ADD/'inputs/case.json').read_text());ng.SetNumThreads(8)
    started=time.perf_counter();data={'status':'running','mode':mode,'requested_ngsolve_threads':8,'ngsolve_threads_outside_TaskManager':ng.GetNumThreads(),'BLAS':threadpool_info(),'cold_start':True}
    with ng.TaskManager():data['ngsolve_threads_inside_TaskManager']=ng.GetNumThreads()
    if data['ngsolve_threads_inside_TaskManager']>8:raise RuntimeError('Worker count exceeded authorized budget')
    save(dest/'case.json',case)
    def phase(p):save(dest/'phase.json',{'phase':p,'elapsed_s':time.perf_counter()-started})
    try:
        if mode=='preflight':
            phase('FEM_mesh_and_FES_only');t=time.perf_counter();fmesh=ng.Mesh(str(ADD/'inputs/production_mesh.vol'));ff=ng.H1(fmesh,order=3,dirichlet='outer')
            if ff.ndof>400000:raise RuntimeError('FEM DOF budget exceeded')
            # Repeated local-pair nnz count is a conservative assembly-storage proxy, not an exact factor-memory bound.
            local_pairs=sum(len(ff.GetDofNrs(el))**2 for el in fmesh.Elements(ng.VOL));f_sparse=local_pairs*16
            f_budget=30*f_sparse+512*2**20
            data['FEM']={'ne':fmesh.ne,'ndof':ff.ndof,'order':3,'mesh_sha256_expected':case['fem']['mesh_source'],
                'sparse_nnz_local_pair_upper_count':local_pairs,'one_matrix_storage_proxy_bytes':f_sparse,
                'memory_planning_budget_bytes':f_budget,'estimate_method':'30 times duplicate-inclusive local pair count times 16 bytes, plus 512MiB base/workspace. Conservative planning allowance, not a mathematical peak bound; only sparse Cholesky is used.',
                'preflight_s':time.perf_counter()-t}
            phase('Radia_mesh_and_FES_only');t=time.perf_counter();geo=SplineGeometry();geo.AddRectangle((-.03,-.005),(.03,0),bc='iron_boundary');rmesh=ng.Mesh(geo.GenerateMesh(maxh=.0005));rf=ng.HDiv(rmesh,order=1,RT=False)
            boundary_edges=sum(1 for _ in rmesh.Elements(ng.BND));charge=rmesh.ne+2*boundary_edges;dense=8*charge**2;r_budget=8*dense+512*2**20
            data['Radia']={'ne':rmesh.ne,'ndof':rf.ndof,'boundary_edges':boundary_edges,'expected_n_charge':charge,'order':1,'maxh_m':.0005,
                'full_charge_gram_dense_equivalent_bytes':dense,'memory_planning_budget_bytes':r_budget,
                'estimate_method':'8 times dense-equivalent charge Gram plus 512MiB baseline/workspace. Execution uses compressed blocks and matrix-free demag; no full ndof squared matrix. Planning estimate, not guaranteed peak.',
                'preflight_s':time.perf_counter()-t}
            rmesh.ngmesh.Save(str(ADD/'inputs/radia_0p5mm.vol'))
            if rf.ndof>14000 or charge>6000:raise RuntimeError('Radia DOF or charge budget exceeded')
            if max(f_budget,r_budget)>8*2**30:raise RuntimeError('Projected memory budget exceeds 8GiB; stop before assembly')
            data['safe_to_run_sequentially']=True
        else:
            pre=json.loads((ADD/'inputs/preflight.json').read_text())
            if not pre.get('safe_to_run_sequentially'):raise RuntimeError('Preflight did not release assembly')
            P,w,_=roi_points(case);PP=np.vstack([P,case['quadrature']['fixed_center_m']]);law=existing_law(case)
            if mode=='fem':
                from fem_refinement_backend import run_fem
                phase('FEM_production_mesh_forward');answer,_,_=run_fem(case,dest,P,w,law);data['FEM']=answer
            else:
                phase('Radia_load_mesh');t=time.perf_counter();mesh=ng.Mesh(str(ADD/'inputs/radia_0p5mm.vol'));timing={'mesh_load_s':time.perf_counter()-t};mof,chi=inverse_law(law)
                phase('Radia_body_build');t=time.perf_counter()
                with ng.TaskManager():body=vim.PlanarDemagBody(mesh,order=1,cg_tol=1e-10,cg_maxit=1500)
                timing['body_build_s']=time.perf_counter()-t;save(dest/'body_built.json',{'ne':body.nel,'ndof':body.ndof,'n_charge':body.n_charge,'gram_stats':dict(body.G.stats()),'timing_s':timing})
                phase('Radia_source_and_projection');t=time.perf_counter();cf=pm_field_cf(case);timing['source_CF_s']=time.perf_counter()-t;t=time.perf_counter()
                with ng.TaskManager():ext=body.project(cf)
                timing['projection_s']=time.perf_counter()-t;phase('Radia_nonlinear');t=time.perf_counter()
                with ng.TaskManager():state,_,iters,res=body.solve_nonlinear(mof,chi,ext,tol=1e-7,maxit=120)
                timing['nonlinear_solve_s']=time.perf_counter()-t;phase('Radia_total_ROI');t=time.perf_counter();out=[]
                with ng.TaskManager():
                    for k in range(0,len(PP),2048):
                        q=PP[k:k+2048];out.append(MU0*(body.H_at(q,state)+pm_field_numpy(case,q)))
                field=np.vstack(out);timing['ROI_and_center_s']=time.perf_counter()-t
                np.savez_compressed(dest/'radia_ROI.npz',P_m=P,weights=w,B_T=field[:-1],center_B_T=field[-1],state=state)
                data['Radia']={'metrics':metrics(field[:-1],w,field[-1]),'mesh':{'ne':body.nel,'ndof':body.ndof,'n_charge':body.n_charge},'timing_s':timing,'nonlinear_iterations':iters,'nonlinear_residual':res,'gram_stats':dict(body.G.stats())}
        data['status']='completed'
        if mode=='preflight':save(ADD/'inputs/preflight.json',data)
    except BaseException:data.update(status='failed',error=traceback.format_exc());print(data['error'],flush=True)
    finally:
        data['elapsed_after_import_s']=time.perf_counter()-started;data['memory']=psutil.Process().memory_info()._asdict();save(dest/'result.json',data)
    print(json.dumps({'status':data['status'],'mode':mode,'elapsed_after_import_s':data['elapsed_after_import_s'],'output':str(dest)},indent=2))
    if data['status']!='completed':raise SystemExit(1)
if __name__=='__main__':main()
