"""Summarize preserved measurements without running a solver."""
import pathlib,json,csv,hashlib
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def phasesum(calls):
    out={'calls':len(calls)}
    for key in ['fes_wall_s','charge_gram_wall_s','charge_basis_wall_s','charge_gram_cpp_wall_s','projection_wall_s','demag_probe_wall_s','solve_wall_s','post_wall_s','total_wall_s_internal']:
        out[key]=sum((c['result'].get(key) or 0.) for c in calls)
    out['nonlinear_steel_solve_s']=sum(c['result']['solve_wall_s'] for c in calls if c['body']=='steel')
    out['linear_PM_solve_s']=sum(c['result']['solve_wall_s'] for c in calls if c['body']!='steel')
    out['total_steel_Newton_iterations']=sum(c['result'].get('nonlinear_newton_iters',0) for c in calls if c['body']=='steel')
    out['operator_new_builds']=sum(not c['result']['operator_reused'] for c in calls)
    out['all_operators_reused']=all(c['result']['operator_reused'] for c in calls)
    return out
rows=[]
for d in sorted((ROOT/'runs').iterdir()):
    row={'run':d.name}
    for name,key in [('process.json','process'),('preflight.json','preflight'),('result.json','result'),('error.json','error'),('interruption.json','interruption')]:
        if (d/name).exists():row[key]=read(d/name)
    if (d/'body_calls.json').exists():
        calls=read(d/'body_calls.json');n=row.get('result',{}).get('first_call_count',len(calls))
        row['first_phase_sums']=phasesum(calls[:n]);row['last_successful_body_call']=calls[-1]['body']
        if n<len(calls):row['reuse_phase_sums']=phasesum(calls[n:])
        row['final_body_results']={c['body']:c['result'] for c in calls[:n]}
    if (d/'host_load.json').exists():
        load=read(d/'host_load.json');ss=load['samples'];row['host_load']={'logical_CPUs':load['logical_CPUs'],'mean_host_CPU_percent':float(np.mean([s['host_CPU_percent'] for s in ss])),'min_available_RAM_GiB':min(s['available_RAM'] for s in ss)/2**30,'other_process_CPU_deltas':load['other_process_CPU_deltas']}
    rows.append(row)
pres=[]
for r in read(ROOT/'metadata/source_manifest.json'):
    actual=hashlib.sha256(pathlib.Path(r['Path']).read_bytes()).hexdigest().upper();pres.append({'path':r['Path'],'unchanged':actual==r['Hash']})
assert all(r['unchanged'] for r in pres)
out={'runs':rows,'source_preservation':pres,'unit':'SI; geometry m, H/M A/m, B T','scope':'fixed accepted_030, all six recoil PM mu_r=1.05, depth60mm, unchanged authoritative H(B), central area ROI only; no optimization','nonlinear_vs_mesh':'A converged nonlinear/block solve is not a mesh-accuracy certificate','reference_FEM':'saved depth60_boundary480_p4; same 1920 points, 4837.93995879ppm; denser FEM quadrature reference is about4838.60ppm'}
(ROOT/'results/summary.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps([{'run':r['run'],'wall_s':r.get('process',{}).get('wall_s'),'exit':r.get('process',{}).get('exit_code'),'mean_T':r.get('result',{}).get('first_metrics',{}).get('mean_T'),'CV_ppm':r.get('result',{}).get('first_metrics',{}).get('CV_ppm')} for r in rows],indent=2))
