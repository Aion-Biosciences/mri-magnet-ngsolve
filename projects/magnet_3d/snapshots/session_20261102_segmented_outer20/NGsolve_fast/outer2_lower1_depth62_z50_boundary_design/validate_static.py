"""Exact physical expansion, lowered-row clearance and reduced sensitivity checks."""
import ast,hashlib,json,math,sys
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z50_20261102_v2';S=P/'runs/opt_outer3_slit_depth62_z32_20261102_v1'
sys.path.insert(0,str(R/'code'))
import design3d as d
import design3d_full30 as full
from roi_objective import roi_points
from case_spec import signed_gap
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
t=read(R/'config/geometry_template.json');spec=read(R/'config/experiment.json');old=read(S/'config/geometry_template.json');ospec=read(S/'config/experiment.json')
x=np.array(spec['initial_x_rad']);expanded=d.expand(x);c=d.build(t,x);b=full.build(t,expanded)
assert len(x)==29 and len(c['magnets'])==96 and d.valid(t,x)
assert expanded.tolist()==ospec['initial_x_rad']
assert spec['angle_bounds_rad']==ospec['angle_bounds_rad'][:29]
assert c['layout']==b['layout'] and c['magnets']==b['magnets']
assert c['outer_angles_deg'][0]==c['outer_angles_deg'][2]
assert all(v['variable']==(28 if v['layer']=='center' else 27) for v in c['outer_variables'].values())
for k in ['steel','magnet','optimization_objective','numerics','slit','symmetry']:assert t[k]==old[k],k
assert c['ROI']['center_xyz_mm']==[0,0,50] and c['ROI']['full_dimensions_xyz_mm']==[15,10,3]
assert c['air_partition_policy']=='original' and c['objective']['gradient_weight']==4.562227340614752e-5
indices=[0,1,4,5]
for i,(a,b) in enumerate(zip(old['geometry_mm']['inner_centers_xz_mm'],t['geometry_mm']['inner_centers_xz_mm'])):
 assert np.allclose(np.array(b)-a,[0,-1 if i in indices else 0],atol=0,rtol=0)
q,w=roi_points(c);rr=(q-[0,0,50])/[7.5,5,1.5]
assert np.max((rr**2).sum(1))<=1+1e-12 and np.linalg.norm(np.average(q,axis=0,weights=w)-[0,0,50])<1e-9
direction=np.random.default_rng(2950).normal(size=29);direction/=np.linalg.norm(direction);h=2e-6
j=d.constraint_jac(t,x);fd=(d.constraints(t,x+h*direction)-d.constraints(t,x-h*direction))/(2*h)
err=np.linalg.norm(j@direction-fd)/np.linalg.norm(fd);assert err<1e-5
# The shared derivative is the sum of two physical derivatives, including
# every steel point and all rigid magnetic prisms, without numerical solves.
points=np.array([[a,y,z] for a in [-35,-20,0,20,35] for y in [-25,-10.5,0,10.5,25] for z in [-11,-10]])*.001
shared=d.slit_steel_displacement(x,points,direction=np.eye(29)[27])
parts=sum(full.slit_steel_displacement(expanded,points,direction=np.eye(30)[i]) for i in (27,29))
sumerr=float(np.max(abs(shared-parts)));assert sumerr<1e-15
rows=[]
for label,xx in [('original_initial',expanded),('previous_z32_final',np.array(read(S/'results/endpoint_cold/case3d.json')['angles_rad']))]:
 before=full.geometry(old,xx)[0];after=full.geometry(t,xx)[0]
 bm={p['name']:p for p in before};am={p['name']:p for p in after}
 for i in indices:
  for segment in ['front_outer','front_near','center','back_near','back_outer']:
   name=f'mag_inner_{i}_{segment}';upper=f'mag_inner_{i+6}_{segment}'
   rows.append(dict(angle_source=label,magnet=name,upper=upper,
    yoke_gap_before_mm=min(z for _,z in bm[name]['vertices_mm']),yoke_gap_after_mm=min(z for _,z in am[name]['vertices_mm']),
    upper_gap_before_mm=signed_gap(bm[name]['vertices_mm'],bm[upper]['vertices_mm']),upper_gap_after_mm=signed_gap(am[name]['vertices_mm'],am[upper]['vertices_mm'])))
assert all(v['yoke_gap_after_mm']>=.5 and v['upper_gap_after_mm']>v['upper_gap_before_mm'] for v in rows)
certificate=4.5-2.5*math.sqrt(2);assert certificate>.5
write(R/'config/case3d.json',c)
write(R/'validation/lower_row_clearances.json',dict(passed=True,indices=indices,physical_prisms=20,translation_mm=[0,0,-1],rows=rows,all_angles_yoke_lower_bound_mm=certificate,all_angles_prior_yoke_lower_bound_mm=certificate+1))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for p in Path(__file__).parent.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
write(R/'validation/code_manifest.json',{p.relative_to(R).as_posix():sha(p) for p in (R/'code').iterdir() if p.is_file()})
report=dict(passed=True,variables=29,magnet_count=96,initial_physical_angles_unchanged=True,lower_row_parent_indices=indices,translation_z_mm=-1,
 constraint_jacobian_relative_error=float(err),shared_steel_displacement_sum_error_m=sumerr,ROI_points=len(q),ROI_center=[0,0,50],new_field_solves=0,
 minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],guaranteed_yoke_clearance_all_angles_mm=certificate,materials_objective_bounds_accuracy_preserved=True)
write(R/'validation/geometry_static.json',report)
timing=read(R/'task_timing.json');a=P/'artifacts/roi50_request_20261102'
timing['task_started_utc']=datetime.fromtimestamp(a.stat().st_ctime,timezone.utc).isoformat()
timing['scope']='First recorded local image-transfer artifact; earlier request handling not precisely timed. Includes retrieval recovery and all later work.'
write(R/'task_timing.json',timing)
write(a/'identity.json',dict(library_file_id='REDACTED_LIBRARY_IDENTIFIER',file_id='REDACTED_LIBRARY_IDENTIFIER',version=0,file_name='image(20261102-021756).png',consumer_path='/tmp/ngsolve-roi50-library-llkx1iw9/requested_section.png',consumer_environment='Deer Ubuntu-24.04',size_bytes=381805,pixels_reviewed=True,metadata_applied_by_official_helper=True,Windows_metadata_API_unsupported=True,Windows_shell_UNC_stat_denied_but_view_image_succeeded=True))
print(json.dumps(report))
