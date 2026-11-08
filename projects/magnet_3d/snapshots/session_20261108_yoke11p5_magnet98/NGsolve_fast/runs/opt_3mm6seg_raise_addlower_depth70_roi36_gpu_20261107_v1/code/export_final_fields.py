"""Read converged FINAL p4/p5 fields. No optimization, assembly or FEM solve."""
import os
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'
import sys, json, hashlib, time, datetime
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.occ import OCCGeometry
from scipy.optimize import brentq

RUN = Path(__file__).resolve().parents[1]
OUT = RUN/'output'
PROJECT = RUN.parents[1]
sys.path.insert(0, str(RUN / 'code'))
from forward3d import field
from material_inverse import InverseSteel, MU0
from roi_objective import analyze, roi_points

CPU_THREADS=__import__('runtime_threads').configure_ngsolve()
started = time.perf_counter()
utc = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
read = lambda p: json.loads(p.read_text(encoding='utf8'))
def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b''):
            h.update(block)
    return h.hexdigest()
def write(name, value):
    (OUT/name).write_text(json.dumps(value, indent=2, allow_nan=False)+'\n', encoding='utf8')

best = read(RUN/'best_feasible.json')
for check in ('cold','p5','outer'):
    assert read(RUN/'validation'/('final_'+check+'.json'))['passed']
assert read(RUN/'validation/final_ROI_quadrature.json')['passed']
cfg = read(RUN/'results/final_cold/case3d.json')
assert cfg['ROI']['center_xyz_mm'] == [0.,0.,36.]
assert cfg['ROI']['full_dimensions_xyz_mm'] == [15.,15.,3.]
source_names = ['config/experiment.json','best_feasible.json','optimization_summary.json']
for folder in ('final_cold','final_p5'):
    source_names += ['results/'+folder+'/'+n for n in ('case3d.json','mesh.vol','geometry.brep','potential.sol','result.json','ROI.npz')]
sources = {name: sha(RUN/name) for name in source_names}

# Exact cross-section intersection; the complete finite-difference stencil is air.
intersections, clearances = [], []
flat_solids=[]
for item in cfg['layout']['solids']:
    flat_solids.extend([dict(v,name='steel') for v in item['parts']] if item['kind']=='union' else [item])
for s in flat_solids:
    if not s['y_interval_mm'][0] <= 0 <= s['y_interval_mm'][1]:
        continue
    if s['kind']=='arc_support':
        clearances.append(dict(solid='steel',horizontal_clearance_mm=abs(s['pivot_x_mm'])))
        continue
    if s['kind'] == 'cylinder':
        x, zc = s['center_xz_mm']; radius = s['radius_mm']
        clearance = abs(x)-radius
        if clearance > 0:
            clearances.append(dict(solid=s['name'], horizontal_clearance_mm=clearance))
        else:
            half = np.sqrt(radius**2-x**2)
            intersections.append(dict(solid=s['name'], z_interval_mm=[zc-half, zc+half]))
    else:
        poly = np.asarray(s['vertices_mm']); lo, hi = poly[:,0].min(), poly[:,0].max()
        if lo > 0 or hi < 0:
            clearances.append(dict(solid=s['name'],horizontal_clearance_mm=float(min(abs(lo),abs(hi)))))
            continue
        zs=[]
        for a,b in zip(poly, np.roll(poly,-1,axis=0)):
            if a[0] == 0: zs.append(float(a[1]))
            if a[0]*b[0] < 0: zs.append(float(a[1]+(b[1]-a[1])*(-a[0])/(b[0]-a[0])))
        if zs: intersections.append(dict(solid=s['name'],z_interval_mm=[min(zs),max(zs)]))
assert all(s['z_interval_mm'][1] < 1.5 or s['z_interval_mm'][0] > 100.5 for s in intersections)
geometry = dict(axis='x=y=0', z_range_mm=[2,100], stencil_checked_range_mm=[1.5,100.5],
                axis_solid_intersections=intersections,
                minimum_magnet_horizontal_clearance_mm=min(s['horizontal_clearance_mm'] for s in clearances),
                ROI_axis_interval_mm=[34.5,37.5], z_zero='central yoke upper surface')

mesh = ng.Mesh(str(RUN/'results/final_cold/mesh.vol'))
mesh.ngmesh.SetGeometry(OCCGeometry(str(RUN/'results/final_cold/geometry.brep')))
mesh.Curve(7)
materials = list(mesh.GetMaterials())
matcf = mesh.MaterialCF({name:i for i,name in enumerate(materials)}, default=-1)
z = np.linspace(2,100,1961)
datasets, details = {}, {}
for tag, order, folder in [('p4',4,'final_cold'),('p5',5,'final_p5')]:
    source = RUN/'results'/folder
    result = read(source/'result.json')
    assert result['complete'] and result['nonlinear_relative_residual'] < 1e-12
    assert read(source/'case3d.json') == cfg
    fes=ng.H1(mesh, order=order, dirichlet='outer')
    phi=ng.GridFunction(fes); phi.Load(str(source/'potential.sol'))
    Bcf=field(mesh,phi,cfg,InverseSteel()); Hcf=phi.Operator('hesse')
    def mapped(t):
        t=np.asarray(t,dtype=float).reshape(-1)
        return mesh(t*0,t*0,t*.001)
    def vector(t):
        return np.asarray(Bcf(mapped(t))).reshape(-1,3)
    def magnitude(t):
        return np.linalg.norm(vector(t),axis=1)
    def direct(t):
        points=mapped(t); B=np.asarray(Bcf(points)).reshape(-1,3)
        H=np.asarray(Hcf(points)).reshape(-1,3,3)
        return np.einsum('ij,ij->i',B,-MU0*H[:,:,2])/np.linalg.norm(B,axis=1)
    def difference(t,h):
        t=np.asarray(t,dtype=float).reshape(-1)
        return (magnitude(t-2*h)-8*magnitude(t-h)+8*magnitude(t+h)-magnitude(t+2*h))/(12*h*.001)
    with ng.TaskManager():
        sample_z=np.linspace(1.5,100.5,7921)
        matids=np.rint(np.asarray(matcf(mapped(sample_z))).reshape(-1)).astype(int)
        seen=sorted(set(matids.tolist()))
        assert all(materials[i].startswith('air') for i in seen)
        B=vector(z); mag=np.linalg.norm(B,axis=1); gd=direct(z)
        el=np.asarray(mapped(z)['nr'],dtype=int)
        finite={str(h):difference(z,h) for h in (.025,.05,.1,.2)}
        probes=np.array([2.123,13.123,27.123,37.123,38.123,79.123,99.123])
        h=1e-4
        probe_elements=np.array([np.asarray(mapped(probes+k*h)['nr'],int) for k in (-2,-1,0,1,2)])
        same=np.all(probe_elements == probe_elements[2],axis=0)
        assert np.count_nonzero(same) >= 4
        probe_error=abs(direct(probes)-difference(probes,h))
        assert max(probe_error[same]) < 1e-5, probe_error.tolist()
        roots=[]; skipped=[]
        for i in range(len(z)-1):
            if gd[i]*gd[i+1] >= 0: continue
            if el[i]!=el[i+1]:
                skipped.append([float(z[i]),float(z[i+1])]);continue
            root=float(brentq(lambda t:float(direct([t])[0]),z[i],z[i+1],xtol=1e-10))
            gr=float(direct([root])[0])
            if abs(gr)>1e-5: continue
            roots.append(dict(z_mm=root,B_mT=float(magnitude([root])[0]*1000),gradient_T_m=gr,
                              kind='maximum' if gd[i]>0 else 'minimum',element=int(el[i])))
        center=dict(z_mm=36.,Bxyz_mT=(vector([36.])[0]*1000).tolist(),B_mT=float(magnitude([36.])[0]*1000),
                    direct_gradient_T_m=float(direct([36.])[0]),
                    finite_difference_T_m={str(h):float(difference([36.],h)[0]) for h in (.025,.05,.1,.2)})
        arrays=dict(z_mm=z,B_T=B,magnitude_T=mag,direct_gradient_T_m=gd,element=el,
                    **{'gradient_h'+str(h).replace('.','p'):v for h,v in finite.items()})
        np.savez_compressed(OUT/(tag+'_axis_samples.npz'),**arrays)
        # Re-evaluate precisely the saved ROI coordinates to verify source identity.
        roi=np.load(source/'ROI.npz'); p=roi['points_mm']*.001
        rb=np.asarray(Bcf(mesh(p[:,0],p[:,1],p[:,2]))).reshape(-1,3)
        roi_error=float(np.max(abs(rb-roi['B_T'])))
        assert roi_error < 1e-11, roi_error
        metrics=analyze(rb,roi['weights'],roi['points_mm'],cfg['objective'])
        for key in ('J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m'):
            assert abs(metrics[key]-result['metrics'][key]) < 1e-8*max(1,abs(metrics[key]))
        rm=np.linalg.norm(rb,axis=1); w=roi['weights']/roi['weights'].sum()
        metrics.update(sample_count=len(rm),sample_min_mT=float(min(rm)*1000),sample_max_mT=float(max(rm)*1000),
                       sample_peak_to_peak_mT=float(np.ptp(rm)*1000),sample_peak_to_peak_ppm=float(np.ptp(rm)/(w@rm)*1e6),
                       sample_extrema_note='Interior volume quadrature samples only; not certified continuous extrema')
        if tag=='p5':
            gx=np.linspace(-60,60,601);gz=np.linspace(-35,85,601);xx,zz=np.meshgrid(gx,gz)
            mm=mesh(xx.ravel()*.001,np.zeros(xx.size),zz.ravel()*.001)
            gb=np.asarray(Bcf(mm)).reshape(*xx.shape,3)
            assert np.isfinite(gb).all()
            np.savez_compressed(OUT/'full_field_p5.npz',x_mm=gx,z_mm=gz,B_T=gb)
            grids={} 
            half=np.array([7.5,7.5,1.5]); c=np.array([0.,0.,36.])
            for name,axes in [('xz',(0,2)),('yz',(1,2)),('xy',(0,1))]:
                a,b=np.meshgrid(np.linspace(-half[axes[0]],half[axes[0]],181),np.linspace(-half[axes[1]],half[axes[1]],121))
                pts=np.tile(c,(a.size,1));pts[:,axes[0]]+=a.ravel();pts[:,axes[1]]+=b.ravel()
                pp=pts*.001;bb=np.asarray(Bcf(mesh(pp[:,0],pp[:,1],pp[:,2]))).reshape(*a.shape,3)
                grids.update({name+'_B_T':bb,name+'_points_mm':pts.reshape(*a.shape,3),
                              name+'_mask':(a/half[axes[0]])**2+(b/half[axes[1]])**2<=1})
            np.savez_compressed(OUT/'p5_roi_sections.npz',**grids)
        stepcheck={}
        for region,mask in [('all',(z>=2)),('near2_30',(z<=30)),('ROI34p5_37p5',(z>=34.5)&(z<=37.5)),('far30_100',(z>=30))]:
            stepcheck[region]={h:dict(maximum_T_m=float(max(abs(v[mask]-gd[mask]))),
                                      RMS_T_m=float(np.sqrt(np.mean((v[mask]-gd[mask])**2)))) for h,v in finite.items()}
        details[tag]=dict(order=order,DOF=fes.ndof,source_folder=folder,nonlinear_residual=result['nonlinear_relative_residual'],
                          center=center,uniformity=metrics,axis_materials=[materials[i] for i in seen],
                          saved_ROI_max_vector_error_T=roi_error,element_local_roots=roots,skipped_discontinuous_root_brackets_mm=skipped,
                          direct_vs_FD_probe=dict(z_mm=probes.tolist(),same_element=same.tolist(),absolute_difference_T_m=probe_error.tolist()),
                          finite_step_vs_direct=stepcheck)
        datasets[tag]=arrays
        print(json.dumps(dict(stage=tag,center=center,roots=roots,ROI_reproduction_error_T=roi_error)),flush=True)

comparison={}
for region,mask in [('all',(z>=2)),('near2_30',(z<=30)),('ROI34p5_37p5',(z>=34.5)&(z<=37.5)),('far30_100',(z>=30))]:
    dm=(datasets['p5']['magnitude_T']-datasets['p4']['magnitude_T'])[mask]*1000
    dg=(datasets['p5']['direct_gradient_T_m']-datasets['p4']['direct_gradient_T_m'])[mask]
    comparison[region]=dict(maximum_field_delta_mT=float(max(abs(dm))),RMS_field_delta_mT=float(np.sqrt(np.mean(dm**2))),
                            maximum_gradient_delta_T_m=float(max(abs(dg))),RMS_gradient_delta_T_m=float(np.sqrt(np.mean(dg**2))))
matches=[]
for a in details['p4']['element_local_roots']:
    candidates=[b for b in details['p5']['element_local_roots'] if b['kind']==a['kind']]
    if candidates:
        b=min(candidates,key=lambda q:abs(q['z_mm']-a['z_mm']))
        matches.append(dict(p4=a,p5=b,position_delta_mm=abs(a['z_mm']-b['z_mm']),field_delta_mT=abs(a['B_mT']-b['B_mT'])))
for name,digest in sources.items(): assert sha(RUN/name)==digest
termination=read(RUN/'optimization_summary.json')
result=dict(status='VALIDATED_CANDIDATE',source_run=RUN.name,optimization_termination=termination,selected_label=best['label'],outer_angles_deg=np.rad2deg(cfg['outer_angle_rad']).tolist(),
            final_angles_deg=np.rad2deg(cfg['angle_rad']).tolist(),final_strengths=[m['strength'] for m in cfg['magnets'].values()],ROI=cfg['ROI'],geometry=geometry,datasets=details,
            p4_p5_axis_comparison=comparison,root_comparison=matches,source_sha256=sources,source_hashes_unchanged=True,
            new_FEM_solves=0,new_optimizations=0,new_meshes=0,threads=CPU_THREADS,BLAS_threads=1,
            completed_utc=utc(),postprocessing_wall_s=time.perf_counter()-started,
            gradient_definition='d|B(0,0,z)|/dz, direct element Hessian in air. Distinct from 3D volume linear fit.',
            root_limit='Only element-local roots, excluding derivative jumps. Near-magnet roots require p/mesh convergence before precision claims.')
write('evaluation.json',result)
header=['z_mm'];columns=[z]
for tag in ('p4','p5'):
    d=datasets[tag]
    for j,name in enumerate(('Bx_T','By_T','Bz_T')):header.append(tag+'_'+name);columns.append(d['B_T'][:,j])
    for key in ('magnitude_T','direct_gradient_T_m','gradient_h0p025','gradient_h0p05','gradient_h0p1','gradient_h0p2'):
        header.append(tag+'_'+key);columns.append(d[key])
np.savetxt(OUT/'center_axis.csv',np.column_stack(columns),delimiter=',',header=','.join(header),comments='')
print(json.dumps(dict(complete=True,wall_s=result['postprocessing_wall_s'],comparison=comparison)),flush=True)
