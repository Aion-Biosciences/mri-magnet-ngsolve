"""Resolve failed h-pair convergence only by testing a higher polynomial order."""
from pathlib import Path
import copy,json,shutil,time
import axisym as a
from material_law import SteelLaw
from optimization_run import write_json
from run_flat20 import load
from validate_flat20 import arrays,differences
ROOT=a.BASE

def main():
    start=time.perf_counter();path=ROOT/'study/final_summary.json';summary=load(path)
    if summary['validation_passed']:
        print('All original convergence checks passed; no extra solve needed.',flush=True);return
    archive=ROOT/'study/validation_before_order_refinement.json'
    if archive.exists():raise FileExistsError('Refinement already attempted; inspect retained results before retry')
    shutil.copyfile(path,archive);checks=summary['checks'];extra=[]
    for check in checks:
        if check['passed']:continue
        if check.get('case')!='flat_initial' or 'material' not in check:
            raise RuntimeError('Failure is not a flat-shape h-pair convergence issue; diagnose explicitly')
        assert abs(check['common_minus_independent_fine_RMS_ppm'])<.02
        assert check['common_vs_independent_weighted_field_difference_RMS']['residual_ppm']<.05
        assert abs(check['fine_n96_to_n192_RMS_change_ppm'])<.01
        mat=check['material'];prefix='primary' if mat=='sensors2024' else 'sensitivity'
        tag=f'flat_initial_{prefix}_extra_order';saved=ROOT/'results'/tag/'result.json'
        fine_dir=ROOT/'results'/f'flat_initial_{prefix}_fine'
        original_geometry=a.geometry
        def fixed_geometry(case,L,h,boundary='finite',order=5):
            assert case.name=='flat_initial' and L==4.8 and h==.25 and boundary=='finite' and order==5
            ref=load(case/'reference.json');ref.update(kelvin_ri_m=None,kelvin_ro_m=None)
            return a.ng.Mesh(str(fine_dir/'mesh.vol')),ref
        a.geometry=fixed_geometry
        try:result=load(saved) if saved.exists() else a.solve('flat_initial',L=4.8,h=.25,order=5,tol=1e-11,tag=tag,steel_law=SteelLaw(mat))
        finally:a.geometry=original_geometry
        assert result['order']==5 and result['h_factor']==.25 and result['case']=='flat_initial'
        fine=load(ROOT/'results'/f'flat_initial_{prefix}_fine'/'result.json')
        delta=result['metrics']['192']['rms_ppm']-fine['metrics']['192']['rms_ppm']
        field=differences(arrays(f'flat_initial_{prefix}_fine'),arrays(tag))
        quad=result['metrics']['192']['rms_ppm']-result['metrics']['96']['rms_ppm']
        from common_precision import signature
        old_sig=signature(a.ng.Mesh(str(fine_dir/'mesh.vol')));new_sig=signature(a.ng.Mesh(str(saved.parent/'mesh.vol')))
        assert old_sig==new_sig
        row={'case':'flat_initial','material':mat,'h_factor':.25,'old_order':4,'new_order':5,'identical_spatial_mesh_sha256':old_sig,
             'p5_minus_p4_RMS_ppm':delta,'p5_minus_p4_weighted_field_difference_RMS':field,
             'p5_n96_to_n192_RMS_change_ppm':quad,'passed':abs(delta)<.01 and field['residual_ppm']<.02 and abs(quad)<.01}
        extra.append(row);summary['independent_jobs'].append({'case':'flat_initial','material':mat,'name':prefix+'_extra_order','tag':tag,'reused_previous_study':False,'result':result})
        check['original_medium_to_fine_gate_passed']=False
        check['additional_order_check']=row
        check['passed']=row['passed']
        check['resolution']='Retain the original h-pair failure. Accept the p4 fine comparison only if an additional p5 solve meets the unchanged 0.01 ppm scalar and 0.02 ppm residual-map criteria.'
        write_json(ROOT/'study/order_refinement_progress.json',{'checks':extra,'elapsed_s':time.perf_counter()-start})
        print('ORDER REFINEMENT',json.dumps(row),flush=True)
    summary['preliminary_validation_passed']=False
    summary['additional_order_checks']=extra
    summary['validation_passed']=all(v['passed'] for v in checks)
    elapsed=time.perf_counter()-start;summary['timing_s']['validation_initial_pass']=summary['timing_s']['validation_current_run']
    summary['timing_s']['validation_order_refinement']=elapsed
    summary['timing_s']['validation_current_run']+=elapsed
    summary['fresh_independent_solves']+=len(extra)
    write_json(path,summary)
    if not summary['validation_passed']:raise RuntimeError('Additional polynomial order did not establish fine-result convergence; preserve and diagnose')
    print('ADDITIONAL VALIDATION PASSED',flush=True)
if __name__=='__main__':main()
