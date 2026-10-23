"""Audit material response on SAVED states. No new nonlinear solve or meshing."""
import pathlib,json,sys,time,traceback
ROOT=pathlib.Path(__file__).resolve().parents[1]
MAIN=ROOT/'runs/20261023T064754449729Z'
DIAG=ROOT/'runs/20261023T065031279744Z'
def main():
    if json.loads((ROOT/'inputs/execution_release.json').read_text())['released'] is not True:raise SystemExit('Not released')
    dest=pathlib.Path(sys.argv[1]).resolve()
    if dest.parent!=(ROOT/'runs').resolve():raise SystemExit('Unexpected destination')
    from comparison_support import np,ng,psutil,save,existing_law,inverse_law,pm_field_cf,MU0,Bcf
    from radia import vim
    from scipy.sparse.linalg import spsolve
    case=json.loads((ROOT/'inputs/case.json').read_text());law=existing_law(case);mof,chi=inverse_law(law);start=time.perf_counter()
    result={'status':'running','scope':'Saved FEM and Radia state material-law audit; no nonlinear solve or new mesh','checks':{}}
    def phase(name):save(dest/'phase.json',{'phase':name})
    try:
        for name,meshpath,statepath in [('Radia_2mm',MAIN/'radia_iron.vol',MAIN/'radia_ROI.npz'),('Radia_1mm',DIAG/'iron_1mm.vol',DIAG/'radia_1mm_ROI.npz')]:
            phase(name);mesh=ng.Mesh(str(meshpath));state=np.load(statepath)['state']
            with ng.TaskManager():
                body=vim.PlanarDemagBody(mesh,order=1,cg_tol=1e-10,cg_maxit=1500)
                ext=body.project(pm_field_cf(case));demag=body.apply_demag(state)
                # Recover projected H using the geometric mass matrix. This is not a material solve.
                hvec=body._element_average(ext-spsolve(body.Mm,demag))
            h=np.linalg.norm(hvec,axis=1);m=mof(h);b=MU0*(h+m);hback=law.evaluate(b)
            p=ng.Parameter(0.);native=law.cf(p);mp=mesh(0,-.0025);hcf=[]
            for bb in b:p.Set(float(bb));hcf.append(float(native(mp)))
            hcf=np.asarray(hcf)
            # Preserve all per-element responses; do not replace solved M by mean M for exterior fields.
            np.savez_compressed(dest/(name+'_material.npz'),element_H_A_m=hvec,Hmag_A_m=h,B_law_T=b,M_law_A_m=m,H_original_A_m=hback,H_native_CF_A_m=hcf)
            result['checks'][name]={'samples':len(h),'source_state':str(statepath),'H_range_A_m':[float(h.min()),float(h.max())],
                'B_law_range_T':[float(b.min()),float(b.max())],'n_above_table_endpoint':int(np.count_nonzero(b>law.bh[-1,0])),
                'max_H_roundtrip_abs_A_m':float(np.max(abs(hback-h))),'max_H_native_CF_vs_original_A_m':float(np.max(abs(hcf-hback))),
                'max_H_native_CF_vs_input_A_m':float(np.max(abs(hcf-h))),
                'H_recovery':'element average of projected H_ext - Mm^{-1} B^T G B m; saved full BDM coefficients',
                'constitutive_adapter':'comparison_support.inverse_law(existing_law(case)), used in original nonlinear solve'}
        for name,d,order in [('FEM_P2',MAIN,2),('FEM_P3',DIAG/'fem_order3',3)]:
            phase(name);mesh=ng.Mesh(str(d/'fem.vol'));fes=ng.H1(mesh,order=order,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(d/'fem.sol'));field=Bcf(g)
            bary=np.array([[1/3,1/3,1/3],[.8,.1,.1],[.1,.8,.1],[.1,.1,.8],[.05,.475,.475],[.475,.05,.475],[.475,.475,.05]])
            vertices=np.array([[mesh[v].point for v in el.vertices] for el in mesh.Elements() if el.mat=='steel']);pts=np.einsum('ij,kjl->kil',bary,vertices).reshape(-1,2);mp=mesh(pts[:,0],pts[:,1])
            B=np.asarray(field(mp)).reshape(-1,2);b=np.linalg.norm(B,axis=1);h=law.evaluate(b);hcf=np.asarray(law.cf(ng.sqrt(field*field+1e-24))(mp)).reshape(-1);brecovered=MU0*(h+mof(h))
            if hcf.shape!=h.shape:raise RuntimeError('Native CF and original law sample shape mismatch')
            np.savez_compressed(dest/(name+'_material.npz'),points_m=pts,B_saved_T=B,Bmag_T=b,H_original_A_m=h,H_native_CF_A_m=hcf,B_Radia_inverse_T=brecovered)
            result['checks'][name]={'samples':len(b),'B_saved_sample_range_T':[float(b.min()),float(b.max())],'H_range_A_m':[float(h.min()),float(h.max())],
                'n_above_table_endpoint':int(np.count_nonzero(b>law.bh[-1,0])),
                'max_H_native_CF_vs_original_A_m':float(np.max(abs(hcf-h))),
                'max_B_Radia_adapter_roundtrip_T':float(np.max(abs(brecovered-b))),
                'sampling':'Seven interior points per steel triangle, not a corner supremum or quadrature error bound'}
        result['field_path_audit']={'source':'Exact polygon edge CF and NumPy integral; planar_charges.magnet_field/ngauss path unused',
            'iron':'body.H_at(P, saved full coefficient state), never exterior_field(mesh, element-average M, P)',
            'combination':'MU0 * (body.H_at(q,state) + pm_field_numpy(case,q)); applied once, no separate external uniform field',
            'stock_bh_table':'Not called; inversion adapter preserves original PCHIP H(B) and C1 tail',
            'limitations':'Material function equivalence does not eliminate the difference between FEM quadrature-point constitutive evaluation and Radia element-average secant-chi discretization.'}
        result['status']='completed'
    except BaseException:result.update(status='failed',error=traceback.format_exc());print(result['error'],flush=True)
    finally:result['elapsed_after_import_s']=time.perf_counter()-start;result['memory']=psutil.Process().memory_info()._asdict();save(dest/'result.json',result)
    print(json.dumps(result,indent=2));
    if result['status']!='completed':raise SystemExit(1)
if __name__=='__main__':main()
