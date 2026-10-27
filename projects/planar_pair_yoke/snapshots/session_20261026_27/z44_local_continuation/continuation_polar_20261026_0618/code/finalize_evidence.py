"""Finalize small evidence tables and hash provenance, no FEM solve."""
import json,csv,ast,hashlib,datetime
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1]
def read(p):return json.loads((R/p).read_text(encoding='utf8'))
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def main():
    source_groups=['config/source_manifest.json','config/large_readonly_dependencies.json','config/validation_mesh_sources.json',
                   'config/continuation_source_hashes.json','reference/preparation_source_hashes.json']
    checked=[]
    for name in source_groups:
        for item in read(name):
            p=Path(item.get('source',item.get('path')))
            assert sha(p)==item['sha256'],str(p)
            checked.append(str(p))
    parsed=[]
    for p in (R/'code').glob('*.py'):
        ast.parse(p.read_text(encoding='utf8'));parsed.append(p.name)
    for folder in ('config','reference','results'):
        for p in (R/folder).glob('*.json'):json.loads(p.read_text(encoding='utf8'))
    c=read('config/case.json');opt=read('results/optimizer_result.json');selected=read('results/selected_candidate.json')
    baseline=read('results/initial_metrics.json')
    v=[read('results/validation_'+name+'.json') for name in ('base','refined','expanded')]
    q=np.asarray(selected['parameters']);s=np.hypot(q[:21],q[21:]);angles=np.degrees(np.arctan2(q[21:],q[:21]))
    assert np.max(s)<=3+1e-12 and np.min(s)>=0
    assert c['ROI']['center_mm']==[0,44] and not c['ROI']['remove_linear_trend']
    assert c['ROI']['width_mm']==10 and c['ROI']['thickness_mm']==2
    final=selected['record'];x=np.asarray(final['full_components_xz']);pairs=c['symmetry']['pairs']
    rows=[]
    for j,p in enumerate(pairs):
        l,r=p['left_index_0based'],p['right_index_0based']
        assert x[l]==x[r] and x[42+l]==-x[42+r]
        rows.append(dict(pair=j+1,abs_x_mm=p['abs_x_mm'],z_mm=p['z_mm'],left_id=l+1,right_id=r+1,
                         theta_right_deg=angles[j],theta_left_deg=-angles[j],strength=s[j]))
    with (R/'results/final_pairs.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    for item in v:
        assert item['state_solve']['final_relative_residual']<2e-14
        assert item['strength_constraints_passed'] and item['cold_start']
        assert item['stationarity_constraints_applied']==False and item['objective_is_height']==False
        assert item['denominator_clipped']==False and item['physical_mean_field_lower_bound'] is None
    cold_diff=dict(RMS_ppm=v[0]['RMS_ppm']-final['RMS_ppm'],
                   mean_mT=(v[0]['mean_B_T']-final['mean_B_T'])*1000,
                   center_mT=(v[0]['center_Bmag_T']-final['center_Bmag_T'])*1000)
    assert abs(cold_diff['RMS_ppm'])<.1
    table=[]
    for name,item in zip(['base','refined','expanded'],v):
        qr=item['quadrature_checks'];RMS=[z['RMS_ppm'] for z in qr]
        table.append(dict(case=name,ndof=item['ndof'],mean_mT=item['mean_B_T']*1000,center_mT=item['center_Bmag_T']*1000,
            RMS_ppm=item['RMS_ppm'],p2p_mean_ppm=item['sampled_p2p_mean_ppm'],Newton_updates=item['state_solve']['Newton_updates'],
            nonlinear_solve_s=item['state_solve']['wall_s'],validation_total_s=item['validation_wall_s'],
            peak_RAM_GiB=item['peak_working_set_bytes']/1024**3,relative_residual=item['state_solve']['final_relative_residual'],
            quadrature_points=[z['points'] for z in qr],quadrature_RMS_ppm=RMS,quadrature_spread_ppm=max(RMS)-min(RMS),
            steel_over_table=item['steel']['count_samples_above_table'],steel_samples=item['steel']['samples'],
            steel_max_B_T=item['steel']['max_sampled_B_T']))
    evidence=dict(passed=True,UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        originals_hash_unchanged=len(set(checked)),hash_checks=len(checked),parsed_Python_files=len(parsed),
        min_strength=float(min(s)),max_strength=float(max(s)),strength_disk_violation=float(max(0,np.max(s*s-9))),
        strength_disk_tolerance=1e-12,symmetry_exact=True,ROI_center_mm=[0,44],physical_conditions_unchanged=True,
        warm_cold_difference=cold_diff,validation=table,field_component_checks=read('results/validation_differences.json'),
        optimizer_success=opt['solver_success'],stop_reason=opt['stop_reason'],
        projected_polar_gradient_inf_scaled=opt.get('projected_polar_gradient_inf_scaled'),
        prior_iterations=opt['prior_callback_iterations'],continuation_iterations=opt['continuation_callback_iterations'],
        initial_RMS_ppm=baseline['RMS_ppm'],final_RMS_ppm=v[0]['RMS_ppm'])
    (R/'results/integrity_checks.json').write_text(json.dumps(evidence,indent=2)+'\n')
    final_status=dict(stage='complete',updated_utc=evidence['UTC'],optimization_running=False,validation_complete=True,
        original_optimizer_stop='45-minute guard',continuation_stop=opt['stop_reason'],solver_success=opt['solver_success'],
        RMS_ppm=v[0]['RMS_ppm'],mean_mT=v[0]['mean_B_T']*1000,max_strength=float(max(s)),
        prior_iterations=opt['prior_callback_iterations'],continuation_iterations=opt['continuation_callback_iterations'],
        projected_polar_gradient_inf_scaled=opt.get('projected_polar_gradient_inf_scaled'),
        source_files_unchanged=True,artifact_directory=str(R))
    (R/'results/status.json').write_text(json.dumps(final_status,indent=2)+'\n')
    print(json.dumps(evidence))
if __name__=='__main__':main()
