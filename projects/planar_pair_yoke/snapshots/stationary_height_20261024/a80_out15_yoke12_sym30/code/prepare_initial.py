"""A80 fresh mesh/cold diagnosis; never load the incompatible_fourlayer yoke12 field."""
import os
from pathlib import Path
R=Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(R/'.mplconfig')
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json,time,argparse
import numpy as np
from case_spec import read_case,layout
from solve_initial import geometry
from symmetry import measure_field_symmetry
from height_engine import HeightEngine,emit,update_status

def plot_layout(c,plan,z,name):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon,Ellipse
    fig,ax=plt.subplots(figsize=(10,8.8),layout='constrained')
    for q in plan['solids']:
        p=np.array(q['vertices_mm']);ax.add_patch(Polygon(p,facecolor='gray' if q['name']=='steel' else 'orange',edgecolor='black'))
        if q['name'].startswith('mag_'):
            x,zz=p.mean(axis=0)
            if q['name'].startswith('mag_inner'):
                i=int(q['name'].split('_')[-1]);a=np.deg2rad(c['angles']['magnetization_angles_deg_initial'][i]);ss=c['strengths']['inner_initial'][i]
                ax.text(x,zz+1.05,str(i+1),ha='center',va='center',fontsize=6,color='black')
            else:a=np.deg2rad(c['magnet']['main_magnetization_angles_deg'][0 if q['name']=='mag_left' else 1]);ss=1
            if ss>0:ax.arrow(x-.6*np.cos(a),zz-.4-.45*np.sin(a),.9*np.cos(a),.9*np.sin(a),width=.08,head_width=.4,color='black',length_includes_head=True)
    if z is not None:ax.add_patch(Ellipse((0,z),10,2,fill=False,color='magenta'))
    ax.set(xlim=(-46,46),ylim=(-14,74),xlabel='x (mm)',ylabel='z (mm)')
    ax.set_title('80 mm yoke + steel wedges; mains outward15deg; yoke12; 30 fixed inner bodies in5 layers,15 LR pairs'+('\nReference ellipse at the diagnosed initial stationary point' if z is not None else '\nGeometry precheck; target height not yet diagnosed'),fontsize=11)
    ax.set_aspect('equal');fig.savefig(R/'figures'/name,dpi=160,bbox_inches='tight',pad_inches=.12);plt.close(fig)

def main(name):
    start=time.perf_counter();c=read_case();plan=layout(c);h=.50 if name=='mesh_refined' else .65;L=1.920 if name=='boundary_expanded' else .960
    (R/'config/layout.json').write_text(json.dumps(plan,indent=2))
    if name=='base':plot_layout(c,plan,None,'geometry_precheck.png')
    emit('new_mesh_start',case=name,h_factor=h,local_air_maxh_mm=.22*h,minimum_gap_mm=plan['minimum_inner_clearance_mm'],yoke_width_mm=80,main_width_mm=20)
    t=time.perf_counter();mesh,areas=geometry(c,plan,L,h);meshtime=time.perf_counter()-t
    dest=R/'meshes'/name/'mesh.vol';mesh.ngmesh.Save(str(dest))
    (R/'meshes'/name/'mesh_metadata.json').write_text(json.dumps(dict(mesh_s=meshtime,areas=areas,h_factor=h,local_air_maxh_mm=.22*h,new_geometry=True,outer_half_width_mm=L*1000,strip_z_mm=c['numerics']['local_air_strip_z_mm'],near_air_half_width_mm=c['numerics']['near_air_half_width_mm']),indent=2))
    emit('new_mesh_complete',case=name,mesh_s=meshtime,elements=mesh.ne)
    if name!='base':return
    eng=HeightEngine();eng.phase='A80_geometry_initial';trial=json.loads((R/'config/trial.json').read_text());p=np.array(trial['initial_parameters'])
    q=eng.state(p,False,cold=True);eng.g.Save(str(R/'inputs/new_initial.sol'))
    opt=json.loads((R/'config/optimization.json').read_text());opt['initial_solution']=str(R/'inputs/new_initial.sol');(R/'config/optimization.json').write_text(json.dumps(opt,indent=2))
    previous_z=trial['previous_z_mm'];_,_,previous=eng.evaluate31(np.r_[p,previous_z/10],False)
    (R/'results/geometry_only_previous_height.json').write_text(json.dumps(previous,indent=2))
    roots=eng.fit.roots(q['coeff']);candidates=[]
    for z in roots:
        _,_,rec=eng.evaluate31(np.r_[p,z/10],False)
        hfd=.025;v=eng.locations.evaluate(eng.b,eng.mesh,(np.array([hfd,-hfd,0,0]),np.array([z,z,z+hfd,z-hfd])),eng.revision,.001);m=np.linalg.norm(v,axis=-1)
        rec['native_gradient_h025_T_per_mm']=((m[[0,2]]-m[[1,3]])/(2*hfd)).tolist()
        rec['kind']='vertical_maximum' if rec['hessian_T_per_mm2'][1][1]<0 else 'vertical_minimum_or_cusp'
        candidates.append(rec)
    # Diagnose the entire permitted central line without changing the design.
    zs=np.linspace(10,70,2401);xx=np.zeros_like(zs);vv=eng.locations.evaluate(eng.b,eng.mesh,(xx,zs),eng.revision,.001);bb=np.linalg.norm(vv,axis=-1)
    grads=[]
    for dx,dz in [(.025,0),(0,.025)]:
        vp=eng.locations.evaluate(eng.b,eng.mesh,(xx+dx,zs+dz),eng.revision,.001);vm=eng.locations.evaluate(eng.b,eng.mesh,(xx-dx,zs-dz),eng.revision,.001)
        grads.append((np.linalg.norm(vp,axis=-1)-np.linalg.norm(vm,axis=-1))/.05)
    np.savetxt(R/'results/geometry_only_central_line.csv',np.column_stack([zs,bb,*grads]),delimiter=',',header='z_mm,B_native_T,gx_native_T_per_mm,gz_native_T_per_mm',comments='')
    tol=np.array(trial['provisional_physical_gradient_tolerance_T_per_mm'])
    valid=[v for v in candidates if v['kind']=='vertical_maximum' and v['B_native_T']>1e-10 and np.all(abs(np.array(v['native_gradient_h025_T_per_mm']))<=tol)]
    out=dict(previous_fourlayer_height_on_tilted_geometry=previous,roots=roots,branch_candidates=candidates,mesh_s=meshtime,new_geometry=True)
    if not valid:
        out.update(initial=None,selected_branch=None,total_s=time.perf_counter()-start)
        (R/'results/initial_diagnosis.json').write_text(json.dumps(out,indent=2));raise RuntimeError('No nonzero negative-curvature stationary branch in10..70mm; saved cold/scan must be reviewed before optimization')
    rec=min(valid,key=lambda v:abs(v['z_mm']-previous_z));z=rec['z_mm']
    trial['initial_z_mm']=z;trial['initial_branch_rule']='Native-checked nonzero negative-curvature root closest to the previous_fourlayer high branch within10..70mm. All roots saved; no global or nonsymmetric optimality claim.';(R/'config/trial.json').write_text(json.dumps(trial,indent=2))
    eng.evaluate31(np.r_[p,z/10],False);eng.save_candidate(rec,'new_geometry_initial')
    plot_layout(c,plan,z,'initial_geometry.png')
    out.update(initial=rec,selected_branch=trial['initial_branch_rule'],field_symmetry=measure_field_symmetry(eng,z),total_s=time.perf_counter()-start)
    (R/'results/initial_diagnosis.json').write_text(json.dumps(out,indent=2));update_status(stage='initial_complete',initial=rec)
    emit('initial_complete',z_mm=z,previous_z_mm=previous_z,B_mT=rec['B_native_T']*1000,gradient_T_per_mm=rec['gradient_T_per_mm'],native_gradient_h025_T_per_mm=rec['native_gradient_h025_T_per_mm'],ndof=eng.fes.ndof,roots=roots,mesh_s=meshtime,total_s=out['total_s'])
    from annotate_initial_diagnosis import main as annotate_saved_diagnosis
    annotate_saved_diagnosis()
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--case',choices=['base','mesh_refined','boundary_expanded'],default='base');main(ap.parse_args().case)
