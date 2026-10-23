"""Prepared solver entry point. Release gate runs before importing numerical backends."""
import json,pathlib,sys,time,traceback,datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
def main():
    release=json.loads((ROOT/'inputs/execution_release.json').read_text(encoding='utf-8'))
    if release.get('released') is not True:raise SystemExit('NOT STARTED: waiting for parent CPU benchmark completion confirmation.')
    if len(sys.argv)!=2:raise SystemExit('Pass the unique output folder created by launch_after_release.py')
    dest=pathlib.Path(sys.argv[1]).resolve()
    if dest.parent!=(ROOT/'runs').resolve() or not dest.is_dir():raise SystemExit('Output must be an existing unique run directory within this case.')
    from comparison_support import np,ng,psutil,save,existing_law,inverse_law,roi_points,metrics,pm_field_numpy,pm_field_cf,source_preflight,MU0
    from netgen.geom2d import SplineGeometry
    from radia import vim
    from threadpoolctl import threadpool_info
    from fem_backend import run_fem
    started=time.perf_counter();case=json.loads((ROOT/'inputs/case.json').read_text(encoding='utf-8'));data={'status':'running','case_id':case['case_id'],'release':release}
    save(dest/'case.json',case);save(dest/'environment.json',{'threads':threadpool_info(),'ngsolve_threads':ng.GetNumThreads(),'python':sys.executable,'priority':str(psutil.Process().nice())})
    def phase(name):save(dest/'phase.json',{'phase':name,'elapsed_after_import_s':time.perf_counter()-started})
    try:
        phase('input_and_material')
        P,w,coords=roi_points(case);center=np.array(case['quadrature']['fixed_center_m']);PP=np.vstack([P,center]);np.savez_compressed(dest/'ROI_inputs.npz',points_m=P,weights=w,x_mm=coords[0],z_mm=coords[1])
        law=existing_law(case);mof,chi=inverse_law(law);spec=case['radia'];steel=next(s for s in case['solids'] if s['name']=='steel')
        phase('Radia_mesh');t=time.perf_counter();geo=SplineGeometry();ids=[geo.AppendPoint(*p) for p in steel['vertices_m']]
        for j in range(len(ids)):geo.Append(['line',ids[j],ids[(j+1)%len(ids)]],bc='iron_boundary')
        iron=ng.Mesh(geo.GenerateMesh(maxh=spec['iron_h_m']));mesh_s=time.perf_counter()-t;iron.ngmesh.Save(str(dest/'radia_iron.vol'))
        preview_fes=ng.HDiv(iron,order=spec['order'])
        if preview_fes.ndof>spec['max_dofs']:raise RuntimeError(f'Coarse Radia DOF cap exceeded before Gram build: {preview_fes.ndof}')
        # BDM1 planar triangles: one volume-divergence charge per cell,
        # two degree-1 boundary-charge coefficients per boundary edge.
        charge_estimate=iron.ne+2*sum(1 for _ in iron.Elements(ng.BND))
        if charge_estimate>spec['max_charges']:raise RuntimeError('Charge cap exceeded before Gram build')
        phase('source_preflight');t=time.perf_counter();Hcf=pm_field_cf(case);source_cf_s=time.perf_counter()-t;preflight=source_preflight(case,iron,Hcf);save(dest/'source_preflight.json',preflight)
        phase('Radia_body_build');t=time.perf_counter()
        with ng.TaskManager():body=vim.PlanarDemagBody(iron,order=spec['order'],cg_tol=spec['cg_tol'],cg_maxit=spec['cg_maxit'])
        build_s=time.perf_counter()-t
        if body.n_charge>spec['max_charges']:raise RuntimeError('Radia charge cap exceeded; no solve attempted')
        radia_data={'api':spec['api'],'mesh_s':mesh_s,'source_CF_build_s':source_cf_s,'body_build_s':build_s,'n_el':body.nel,'ndof':body.ndof,'n_charge':body.n_charge,
            'gram_stats':dict(body.G.stats()),'first':None,'repeated_same_configuration':[],'same_yoke_geometry_reused':True,
            'state_warm_start':False,'projection_inverse_can_be_reused':True,'identical_solved_state_may_reuse_field_evaluator':True}
        first_field=None;first_state=None
        # One physical candidate only. Every solve recomputes nonlinear state from cold material chi.
        for repeat in range(1+spec['repeated_same_configuration_evaluations']):
            phase('Radia_evaluation_'+str(repeat))
            stages={};t=time.perf_counter()
            with ng.TaskManager():ext=body.project(Hcf)
            stages['source_projection_s']=time.perf_counter()-t;t=time.perf_counter()
            with ng.TaskManager():state,_,iters,res=body.solve_nonlinear(mof,chi,ext,tol=spec['nl_tol'],maxit=spec['nl_maxit'])
            stages['nonlinear_solve_s']=time.perf_counter()-t;t=time.perf_counter();chunks=[];chunk=case['quadrature']['evaluation_chunk']
            with ng.TaskManager():
                for k in range(0,len(PP),chunk):
                    q=PP[k:k+chunk];chunks.append(MU0*(body.H_at(q,state)+pm_field_numpy(case,q)))
            total=np.vstack(chunks);stages['total_B_ROI_and_center_s']=time.perf_counter()-t
            row={'repeat':repeat,'timing_s':stages,'evaluation_total_s':sum(stages.values()),'iterations':iters,'residual':res,'metrics':metrics(total[:-1],w,total[-1])}
            if first_field is None:
                first_field=total.copy();first_state=state.copy();radia_data['first']=row
                np.savez_compressed(dest/'radia_ROI.npz',P_m=P,weights=w,B_T=total[:-1],center_B_T=total[-1],state=state)
            else:
                row['max_abs_total_B_difference_from_first_T']=float(np.max(np.abs(total-first_field)))
                row['state_exactly_equal_to_first']=bool(np.array_equal(state,first_state));radia_data['repeated_same_configuration'].append(row)
            save(dest/'radia.json',radia_data);print('Radia evaluation',repeat,row['evaluation_total_s'],row['metrics']['RMS_ppm'],flush=True)
        # Strictly sequential: no FEM process overlaps Radia, and no other candidates run.
        phase('FEM');fem_data,fem_B,fem_center=run_fem(case,dest,P,w,law)
        radB=first_field[:-1];difference=radB-fem_B;flatw=w.ravel();radnorm=np.linalg.norm(radB,axis=1);femnorm=np.linalg.norm(fem_B,axis=1)
        radmean=float(flatw@radnorm);femmean=float(flatw@femnorm)
        radppm=(radnorm-radmean)/radmean*1e6;femppm=(femnorm-femmean)/femmean*1e6
        comparison={'radia_metrics':radia_data['first']['metrics'],'fem_metrics':fem_data['metrics'],
            'mean_difference_T':radmean-femmean,'CV_difference_ppm':radia_data['first']['metrics']['RMS_ppm']-fem_data['metrics']['RMS_ppm'],
            'center_vector_difference_T':first_field[-1]-fem_center,
            'weighted_vector_difference_RMS_T':float(np.sqrt(flatw@np.sum(difference**2,axis=1))),
            'max_abs_component_difference_T':float(np.max(np.abs(difference))),
            'mean_normalized_residual_map_difference_RMS_ppm':float(np.sqrt(flatw@((radppm-femppm)**2))),
            'not_an_error_bound':True,'sources_of_difference':['Coarse independent discretizations','FEM finite outer boundary vs Radia open space','Nonlinear stopping/discretized constitutive treatment'],
            'production_mu1p05_result_is_not_reference_truth':True}
        save(dest/'comparison.json',comparison);np.savez_compressed(dest/'comparison_maps.npz',P_m=P,weights=w,B_difference_T=difference,radia_ppm=radppm,fem_ppm=femppm)
        data.update(status='completed',comparison=comparison)
    except BaseException:
        data.update(status='failed',error=traceback.format_exc());print(data['error'],flush=True)
    finally:
        data['elapsed_after_imports_s']=time.perf_counter()-started;data['memory']=psutil.Process().memory_info()._asdict();save(dest/'result.json',data)
    if data['status']!='completed':raise SystemExit(1)
if __name__=='__main__':main()

