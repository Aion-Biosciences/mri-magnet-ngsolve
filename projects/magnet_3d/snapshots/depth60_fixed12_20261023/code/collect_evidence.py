"""Read saved runs, check preserved inputs, and make non-overlapping timing tables."""
import json,csv,hashlib,sys,platform,importlib.metadata
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def csvwrite(p,rows):
    with p.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main():
    results=ROOT/'results';rows=[];times=[];failures=[]
    for p in sorted((ROOT/'runs').iterdir()):
        if not p.is_dir():continue
        if (p/'failure.json').exists():failures.append({'tag':p.name,**read(p/'failure.json')})
        if not (p/'result.json').exists():continue
        r=read(p/'result.json');m=r['metrics'];s=m.get('central_section',{})
        model=read(p/'model.json')
        rows.append(dict(tag=p.name,depth_mm=model['geometry']['depth_mm'],extent_mm=r['settings']['extent'],order=r['settings']['order'],scale=r['settings']['scale'],DOF=r['DOF'],elements=r['elements'],Newton_updates=r['Newton_updates'],Krylov_iterations=r.get('Krylov_iterations',0),solver=r.get('linear_solver','direct'),center_mT=1000*m['center_Bmag_T'],mean_mT=1000*s['mean_T'] if s else None,CV_ppm=s.get('CV_ppm'),nonlinear_relative_residual=r['nonlinear_residual'],total_s=r['total_Python_entry_wall_s'],peak_resident_GiB=r['memory']['peak_working_set_bytes']/1024**3,peak_commit_GiB=r['memory']['peak_private_commit_bytes']/1024**3,other_busy_logical_cores=r.get('mean_other_busy_logical_cores_estimate'),unit_validation_only=r['settings']['unit']))
        assert abs(sum(r['timing_s'].values())-r['total_Python_entry_wall_s'])<1e-6
        for key,value in r['timing_s'].items():times.append({'tag':p.name,'exclusive_category':key,'seconds':value,'percent_of_total':100*value/r['total_Python_entry_wall_s']})
    csvwrite(results/'run_comparison.csv',rows);csvwrite(results/'exclusive_timing.csv',times)
    write(results/'run_comparison.json',rows);write(results/'retained_failures.json',failures)
    # Compare identical 3D mesh, cold initial state and physical problem, different linear solvers.
    da=read(ROOT/'runs/depth60_p3/result.json');db=read(ROOT/'runs/depth60_p3_cg/result.json')
    a=np.load(ROOT/'runs/depth60_p3/ROI_data.npz');b=np.load(ROOT/'runs/depth60_p3_cg/ROI_data.npz')
    delta=a['B_y0']-b['B_y0']
    solver={'same_mesh_sha256':digest(ROOT/'runs/depth60_p3/mesh.vol')==digest(ROOT/'runs/depth60_p3_cg/mesh.vol'),
      'scope':'One cold zero-potential nonlinear forward evaluation per solver, identical mesh/order, 8 NGSolve threads, BLAS1. Direct NL tolerance 1e-11, CG 1e-12, both actually reached 1.12e-13. No objective adjoint was timed.',
      'direct_total_s':da['total_Python_entry_wall_s'],'BDDC_CG_total_s':db['total_Python_entry_wall_s'],
      'total_speedup':da['total_Python_entry_wall_s']/db['total_Python_entry_wall_s'],
      'max_ROI_vector_abs_difference_T':float(np.linalg.norm(delta,axis=1).max()),
      'ROI_vector_relative_L2_difference':float(np.linalg.norm(delta)/np.linalg.norm(a['B_y0'])),
      'mean_abs_difference_T':abs(da['metrics']['central_section']['mean_T']-db['metrics']['central_section']['mean_T']),
      'CV_abs_difference_ppm':abs(da['metrics']['central_section']['CV_ppm']-db['metrics']['central_section']['CV_ppm'])}
    assert solver['same_mesh_sha256'] and solver['ROI_vector_relative_L2_difference']<1e-9
    write(results/'solver_comparison.json',solver)
    # Validate every original file against a previously captured whole-run baseline.
    prior=ROOT.parent/'parallel_gpu_feasibility_20261023_0553'
    baseline=read(prior/'source_baseline.json');source=Path(baseline['source']);mismatches=[];missing=[]
    for item in baseline['files']:
        path=source/item['path']
        if not path.exists():missing.append(item['path'])
        elif digest(path)!=item['sha256']:mismatches.append(item['path'])
    copied=[]
    for item in read(ROOT/'inputs_2d/source_manifest.json')+read(ROOT/'inputs_2d/reference_2d_manifest.json'):
        ok=digest(Path(item['source']))==digest(ROOT/item['copy'])==item['sha256']
        copied.append({'copy':item['copy'],'original_and_copy_match_baseline':ok})
    preservation={'checked_utc':datetime.now(timezone.utc).isoformat(),'baseline':str(prior/'source_baseline.json'),'original_files_checked':len(baseline['files']),'missing':missing,'modified':mismatches,'copied_inputs':copied}
    write(results/'source_preservation.json',preservation)
    assert not missing and not mismatches and all(x['original_and_copy_match_baseline'] for x in copied)
    # Preserve earlier read-only host capability evidence with explicit timestamp.
    env=read(prior/'results/environment.json')
    env['evidence_scope']='Read-only environment inspection earlier on the same day. Not a fresh GPU benchmark.'
    env['current_python']=sys.version;env['current_executable']=sys.executable
    env['current_package_versions']={n:importlib.metadata.version(n) for n in ['ngsolve','netgen-mesher','numpy','scipy','matplotlib','psutil']}
    env['current_run_policy']={'NGSolve_threads':8,'BLAS_threads':1,'priority':'BELOW_NORMAL','heavy_workers':'sequential','GPU_used':False,'MPI_used':False}
    write(results/'environment.json',env)
    print(json.dumps({'runs':len(rows),'failures_retained':len(failures),'solver_comparison':solver,'source_files_preserved':len(baseline['files'])},indent=2))
if __name__=='__main__':main()
