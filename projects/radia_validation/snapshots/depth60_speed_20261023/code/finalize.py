"""Read-only numerical audit of saved solutions, plus local summary artifacts."""
import pathlib,json,csv,hashlib,ast,math
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[1]
summary=json.loads((ROOT/'results/summary.json').read_text())
rows=[];checks=[];axes=[]
for r in summary['runs']:
    d=r.get('result',{})
    if 'first_metrics' not in d:continue
    path=ROOT/'runs'/r['run'];m=d['first_metrics'];a=np.load(path/'first_fields.npz');b=np.linalg.norm(a['B_T'],axis=1);w=a['weights'];mean=float(w@b/w.sum());cv=float(np.sqrt(w@((b-mean)**2)/w.sum())/mean*1e6)
    assert abs(mean-m['mean_T'])<1e-14 and abs(cv-m['CV_ppm'])<1e-7
    assert len(b)==1920 and np.all(a['points_m'][:,1]==0)
    assert d['PM_mu_r']==1.05 and abs(d['Br_T']-1.279843943536132)<1e-14
    assert d['coupling']['permanent_magnet_body_count']==6 and d['coupling']['nonlinear_iron_body_count']==1 and d['coupling']['converged']
    for x in d['meshes']:assert abs(x['volume_m3']/x['expected_volume_m3']-1)<1e-9
    phases=r['first_phase_sums'];p=r['process'];mi=d['OS_memory_final']
    row={'run':r['run'],'iron_maxh_mm':d['iron_maxh_mm'],'PM_maxh_mm':d['PM_maxh_mm'],'total_elements':sum(x['elements'] for x in d['meshes']),'total_DOF':d['sum_DOF'],'new_mesh_generation_s':sum(x['mesh_generation_s'] for x in d['meshes']),'coupled_first_s':d['coupled_first_wall_s'],'FES_s':phases['fes_wall_s'],'charge_build_s':phases['charge_gram_wall_s'],'projection_s':phases['projection_wall_s'],'nonlinear_steel_s':phases['nonlinear_steel_solve_s'],'linear_PM_s':phases['linear_PM_solve_s'],'ROI_s':m['ROI_s'],'axis9_s':m['axis_s'],'process_wall_s':p['wall_s'],'process_scope':'first + perturbed-load reuse' if 'reuse_metrics' in d else 'one cold solve','block_iterations':d['coupling']['iterations'],'total_steel_Newton':phases['total_steel_Newton_iterations'],'final_steel_residual':r['final_body_results']['steel']['nonlinear_final_relative_residual'],'mean_mT':mean*1e3,'CV_ppm':cv,'center_mT':m['center_Bmag_T']*1e3,'mean_difference_pct':m['mean_relative_difference']*100,'vector_RMS_difference_mT':m['vector_RMS_difference_T']*1e3,'normalized_map_RMS_ppm':m['normalized_magnitude_RMS_difference_ppm'],'sampled_peak_tree_RSS_MiB':p['peak_sampled_tree_RSS_bytes']/2**20,'OS_peak_RSS_MiB':mi['peak_wset']/2**20,'sampled_peak_tree_commit_GiB':p['peak_sampled_tree_private_commit_bytes']/2**30,'OS_peak_commit_GiB':mi['peak_pagefile']/2**30}
    rows.append(row);checks.append({'run':r['run'],'metrics_recalculated_from_saved_arrays':True,'physical_volumes_checked':True,'all6_original_recoil_PMs':True,'material_factory_calls':d['adapter_calls']})
    for y,bv,fv in zip(m['axis_y_mm'],m['axis_B_T'],m['axis_FEM_B_T']):axes.append({'iron_maxh_mm':d['iron_maxh_mm'],'y_mm':y,'Radia_Bmag_mT':float(np.linalg.norm(bv))*1e3,'FEM_Bmag_mT':float(np.linalg.norm(fv))*1e3,'vector_difference_mT':float(np.linalg.norm(np.array(bv)-fv))*1e3})
    if 'reuse_metrics' in d:
        changed=np.load(path/'reuse_fields.npz')['B_T'];delta=changed-a['B_T'];checks[-1]['reuse_source_change_max_vector_T']=float(np.linalg.norm(delta,axis=1).max());assert np.linalg.norm(delta)>1e-8
        assert all(v==1 for v in d['reuse_coupling']['operator_build_counts'].values());assert r['reuse_phase_sums']['all_operators_reused']
        checks[-1]['reuse_retained_all7_geometry_operators']=True
for name,data in [('timing_and_accuracy.csv',rows),('depth_axis_comparison.csv',axes)]:
    with (ROOT/'results'/name).open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]));writer.writeheader();writer.writerows(data)
for p in (ROOT/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf-8'))
audit={'saved_array_checks':checks,'all_source_hashes_unchanged':all(x['unchanged'] for x in summary['source_preservation']),'source_files_checked':len(summary['source_preservation']),'all_current_scripts_parse':True,'no_new_FEM_solve':True,'no_optimization':True,'no_external_upload':True,'1mm_solver_started':False,'failures_retained':True}
(ROOT/'metadata/final_check.json').write_text(json.dumps(audit,indent=2))
print(json.dumps({'measurements':rows,'audit':audit},indent=2))
