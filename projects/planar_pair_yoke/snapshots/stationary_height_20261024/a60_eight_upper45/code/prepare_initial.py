"""Create a new mesh; never load an incompatible four-magnet solution."""
import os
os.environ['MPLCONFIGDIR']=str(__import__('pathlib').Path(__file__).resolve().parents[1]/'.mplconfig')
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json,time,argparse
from pathlib import Path
import numpy as np
from case_spec import read_case,layout
from solve_initial import geometry
from height_engine import HeightEngine,emit,update_status
R=Path(__file__).resolve().parents[1]
def main(name):
    start=time.perf_counter();c=read_case();plan=layout(c);h=.50 if name=='mesh_refined' else .65;L=1.920 if name=='boundary_expanded' else .960
    (R/'config/layout.json').write_text(json.dumps(plan,indent=2))
    if name=='base':
        import matplotlib;matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        from matplotlib.patches import Polygon,Ellipse
        fig,ax=plt.subplots(figsize=(11,6))
        for q in plan['solids']:
            p=np.array(q['vertices_mm']);ax.add_patch(Polygon(p,facecolor='gray' if q['name']=='steel' else 'orange',edgecolor='black'))
            if q['name'].startswith('mag_inner'):
                i=int(q['name'].split('_')[-1]);x,z=p.mean(axis=0);a=np.deg2rad(c['angles']['magnetization_angles_deg_initial'][i]);ss=c['strengths']['inner_initial'][i]
                ax.text(x,z+2,str(i+1),ha='center',fontsize=9)
                if ss>0:ax.arrow(x-.6*np.cos(a),z-.6*np.sin(a),1.2*np.cos(a),1.2*np.sin(a),width=.08,head_width=.4,color='black',length_includes_head=True)
                else:ax.text(x,z,'M=0',fontsize=7,ha='center')
        ax.add_patch(Ellipse((0,30.),10,2,fill=False,color='magenta'))
        ax.set(xlim=(-33,33),ylim=(-6,48),xlabel='x (mm)',ylabel='z (mm)',title='8 fixed 3 mm inner magnets; labels define parameter order. Ellipse is reference only.')
        ax.set_aspect('equal');fig.tight_layout();fig.savefig(R/'figures/initial_geometry.png',dpi=180);plt.close(fig)
    emit('new_mesh_start',case=name,h_factor=h,local_air_maxh_mm=.22*h,minimum_gap_mm=plan['minimum_inner_clearance_mm'])
    t=time.perf_counter();mesh,areas=geometry(c,plan,L,h);meshtime=time.perf_counter()-t
    dest=R/'meshes'/name/'mesh.vol';mesh.ngmesh.Save(str(dest))
    (R/'meshes'/name/'mesh_metadata.json').write_text(json.dumps(dict(mesh_s=meshtime,areas=areas,h_factor=h,local_air_maxh_mm=.22*h,new_geometry=False,outer_half_width_mm=L*1000,strip_z_mm=c['numerics']['local_air_strip_z_mm']),indent=2))
    emit('new_mesh_complete',case=name,mesh_s=meshtime,elements=mesh.ne)
    if name!='base':return
    eng=HeightEngine();eng.phase='new_geometry_initial';trial=json.loads((R/'config/trial.json').read_text());p=np.array(trial['initial_parameters'])
    q=eng.state(p,False,cold=True);roots=eng.fit.roots(q['coeff']);candidates=[z for z in roots if eng.fit.evaluate(q['coeff'],z)['hessian_T_per_mm2'][1,1]<0]
    if not candidates:raise RuntimeError('No negative-curvature stationary branch in10..45mm')
    z=trial['initial_z_mm'];g,j,rec=eng.evaluate17(np.r_[p,z/10],False)
    eng.save_candidate(rec,'new_geometry_initial');eng.g.Save(str(R/'inputs/new_initial.sol'))
    opt=json.loads((R/'config/optimization.json').read_text());opt['initial_solution']=str(R/'inputs/new_initial.sol');(R/'config/optimization.json').write_text(json.dumps(opt,indent=2))
    trial['initial_z_mm']=z;(R/'config/trial.json').write_text(json.dumps(trial,indent=2))
    out=dict(initial=rec,roots=roots,selected_branch='Exact previous corrected30mm physical state; nearby roots diagnosed separately',mesh_s=meshtime,total_s=time.perf_counter()-start)
    (R/'results/initial_diagnosis.json').write_text(json.dumps(out,indent=2));update_status(stage='initial_complete',initial=rec)
    emit('initial_complete',z_mm=z,B_mT=rec['B_native_T']*1000,gradient_T_per_mm=g.tolist(),ndof=eng.fes.ndof,mesh_s=meshtime,total_s=out['total_s'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--case',choices=['base','mesh_refined','boundary_expanded'],default='base');main(p.parse_args().case)
