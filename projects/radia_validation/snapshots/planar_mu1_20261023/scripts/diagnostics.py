"""Bounded diagnostics of the one physical comparison geometry; no optimization."""
import pathlib,json,sys,copy,traceback,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASELINE=ROOT/'runs/20261023T064754449729Z'
def main():
    release=json.loads((ROOT/'inputs/execution_release.json').read_text())
    if release.get('released') is not True:raise SystemExit('Not released')
    dest=pathlib.Path(sys.argv[1]).resolve()
    if dest.parent!=(ROOT/'runs').resolve():raise SystemExit('Output outside case')
    from comparison_support import np,ng,psutil,save,existing_law,inverse_law,roi_points,metrics,pm_field_numpy,pm_field_cf,MU0
    from fem_backend import run_fem
    from netgen.geom2d import SplineGeometry
    from radia import vim
    case=json.loads((ROOT/'inputs/case.json').read_text(encoding='utf-8'));P,w,_=roi_points(case);PP=np.vstack([P,case['quadrature']['fixed_center_m']]);law=existing_law(case);mof,chi=inverse_law(law);start=time.perf_counter()
    result={'baseline':str(BASELINE),'status':'running','checks':{}}
    def phase(name):save(dest/'phase.json',{'phase':name})
    def save_result():
        result['elapsed_s']=time.perf_counter()-start;result['memory']=psutil.Process().memory_info()._asdict();save(dest/'result.json',result)
    try:
        # Air law isolates permanent-source sign/units and finite FEM discretization.
        class AirLaw:
            def cf(self,b):return b/MU0
        phase('FEM_PM_only');d=dest/'fem_PM_only';d.mkdir();fem,fb,fc=run_fem(case,d,P,w,AirLaw());analytic=MU0*pm_field_numpy(case,PP)
        diff=fb-analytic[:-1];den=float(w.ravel()@np.linalg.norm(analytic[:-1],axis=1))
        result['checks']['PM_only']={'FEM':fem['metrics'],'analytic':metrics(analytic[:-1],w,analytic[-1]),'weighted_vector_RMS_difference_T':float(np.sqrt(w.ravel()@np.sum(diff*diff,axis=1))),
            'relative_vector_RMS_to_mean':float(np.sqrt(w.ravel()@np.sum(diff*diff,axis=1)))/den,'center_vector_difference_T':fc-analytic[-1]};save_result()
        phase('FEM_same_coarse_geometry_order3');d=dest/'fem_order3';d.mkdir();c3=copy.deepcopy(case);c3['fem']['order']=3;fem3,fb3,fc3=run_fem(c3,d,P,w,law);result['checks']['FEM_order3']=fem3;save_result()
        # Higher resolution remains a small iron-only solve, no dense backend.
        phase('Radia_iron_1mm');geo=SplineGeometry();geo.AddRectangle((-.03,-.005),(.03,0),bc='iron_boundary');mesh=ng.Mesh(geo.GenerateMesh(maxh=.001));mesh.ngmesh.Save(str(dest/'iron_1mm.vol'))
        fes=ng.HDiv(mesh,order=1)
        if fes.ndof>2500 or mesh.ne+2*sum(1 for _ in mesh.Elements(ng.BND))>1500:raise RuntimeError('Diagnostic mesh exceeded small cap')
        t=time.perf_counter()
        with ng.TaskManager():body=vim.PlanarDemagBody(mesh,order=1,cg_tol=1e-10,cg_maxit=1500)
        build=time.perf_counter()-t
        def evaluate(b,c,tol=1e-7):
            timer={};t=time.perf_counter();cf=pm_field_cf(c);timer['source_CF_s']=time.perf_counter()-t;t=time.perf_counter()
            with ng.TaskManager():ext=b.project(cf)
            timer['projection_s']=time.perf_counter()-t;t=time.perf_counter()
            with ng.TaskManager():state,_,it,res=b.solve_nonlinear(mof,chi,ext,tol=tol,maxit=120)
            timer['solve_s']=time.perf_counter()-t;t=time.perf_counter();out=[]
            with ng.TaskManager():
                for k in range(0,len(PP),2048):
                    q=PP[k:k+2048];out.append(MU0*(b.H_at(q,state)+pm_field_numpy(c,q)))
            out=np.vstack(out);timer['ROI_s']=time.perf_counter()-t
            return {'timing_s':timer,'iterations':it,'residual':res,'metrics':metrics(out[:-1],w,out[-1])},state,out
        refined,state,fields=evaluate(body,case);refined.update(body_build_s=build,n_el=body.nel,ndof=body.ndof,n_charge=body.n_charge,gram_stats=dict(body.G.stats()))
        np.savez_compressed(dest/'radia_1mm_ROI.npz',P_m=P,weights=w,B_T=fields[:-1],center_B_T=fields[-1],state=state)
        result['checks']['Radia_1mm']=refined;save_result()
        # Condition update on the ORIGINAL coarse body: full body+M rotation and translation.
        phase('reuse_condition_update');mesh0=ng.Mesh(str(BASELINE/'radia_iron.vol'))
        with ng.TaskManager():oldbody=vim.PlanarDemagBody(mesh0,order=1,cg_tol=1e-10,cg_maxit=1500)
        basecheck,ms,bs=evaluate(oldbody,case)
        changed=copy.deepcopy(case);pm=next(s for s in changed['solids'] if s['name']=='mag_inner_0');verts=np.asarray(pm['vertices_m']);center=verts.mean(axis=0);angle=np.deg2rad(.25);R=np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
        pm['vertices_m']=((verts-center)@R.T+center+[.0001,0]).tolist();pm['vertices_mm']=(np.array(pm['vertices_m'])*1000).tolist();pm['M_fixed_A_m']=(R@np.array(pm['M_fixed_A_m'])).tolist();pm['Br_vector_T']=(R@np.array(pm['Br_vector_T'])).tolist()
        save(dest/'changed_source_case.json',changed);changedrow,cm,cb=evaluate(oldbody,changed)
        phase('reuse_fresh_comparison');t=time.perf_counter()
        with ng.TaskManager():freshbody=vim.PlanarDemagBody(mesh0,order=1,cg_tol=1e-10,cg_maxit=1500)
        fresh_build=time.perf_counter()-t;freshrow,fm,ff=evaluate(freshbody,changed)
        phase('reuse_restore_baseline');restored,rm,rf=evaluate(oldbody,case)
        maxchange=float(np.max(np.abs(cb-bs)));agreement=float(np.max(np.abs(cb-ff)));restore=float(np.max(np.abs(rf-bs)))
        check={'description':'inner_0 body+M rotated +0.25 deg and translated +0.1mm in x; isolated diagnostic, not optimization',
            'baseline':basecheck,'updated_reused':changedrow,'updated_fresh':freshrow,'restored':restored,'fresh_body_build_s':fresh_build,
            'max_abs_updated_minus_baseline_T':maxchange,'max_abs_updated_reuse_minus_fresh_T':agreement,'max_abs_restored_minus_baseline_T':restore,
            'field_state_changed':not np.array_equal(cm,ms),'updated_field_evaluator_matches_fresh':agreement<1e-10,
            'no_state_warm_start':True,'same_scope_evaluation_timings':'source CF + projection + nonlinear solve + 40000 ROI and center; body construction separate'}
        np.savez_compressed(dest/'reuse_update_fields.npz',P_m=P,weights=w,baseline_B=bs,updated_reused_B=cb,updated_fresh_B=ff,restored_B=rf)
        if maxchange<=1e-8 or agreement>1e-10 or restore>1e-10:raise RuntimeError('Reuse update/restore check failed')
        result['checks']['reuse_update']=check;result['status']='completed'
    except BaseException:result.update(status='failed',error=traceback.format_exc());print(result['error'],flush=True)
    finally:save_result()
    if result['status']!='completed':raise SystemExit(1)
if __name__=='__main__':main()
