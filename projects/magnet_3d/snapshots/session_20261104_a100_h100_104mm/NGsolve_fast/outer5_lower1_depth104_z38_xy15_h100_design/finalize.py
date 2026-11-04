"""Independent stock-assembly GPU solves, volume ROI checks, and local figures."""
import argparse, csv, hashlib, json, os, subprocess, sys, time, traceback
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--name',required=True)
p.add_argument('--case',choices=['cold','p5','outer']);p.add_argument('--plots-only',action='store_true')
args=p.parse_args();R=Path(__file__).resolve().parents[1]/'runs'/args.name;sys.path.insert(0,str(R/'code'))
from forward3d import dump,utc

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def run_case(case):
    import numpy as np
    import ngsolve as ng
    from accelerated_solver import Events,solve
    from geometry3d import make_geometry
    from design3d import build
    from forward3d import field
    from material_inverse import InverseSteel
    from roi_objective import roi_points,analyze
    ng.SetNumThreads(8)
    best=read(R/'results/selected_candidate.json');template=read(R/'config/geometry_template.json')
    cfg=build(template,best['angles_rad']);order=5 if case=='p5' else 4;extent=960. if case=='outer' else 480.
    ev=Events(R/'results'/('endpoint_'+case))
    try:
        dump(ev.folder/'case3d.json',cfg)
        with ng.TaskManager():
            mesh,geom=make_geometry(cfg,extent,1.3,ev.emit);mesh.ngmesh.Save(str(ev.folder/'mesh.vol'))
            dump(ev.folder/'geometry.json',geom);fes=ng.H1(mesh,order=order,dirichlet='outer')
            phi,result=solve(mesh,fes,cfg,backend='gpu',setup_backend='stock',events=ev,reuse_residual=False)
            row=dict(result['metrics'],case=case,order=order,extent_mm=extent,DOF=fes.ndof,
                     nonlinear_residual=result['nonlinear_relative_residual'],Newton_updates=result['Newton_updates'],
                     minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],geometry_guard=cfg['geometry_guard'],
                     angles_rad=cfg['angles_rad'],setup_backend='stock',linear_backend='gpu',residual_reuse=False)
            if case=='cold':
                source=Path(best['source_folder'])/'results/field';same=sha(source/'mesh.vol')==sha(ev.folder/'mesh.vol')
                row['same_mesh_as_selected']=same
                row['selected_metric_differences']=dict(relative_J=abs(row['J']/best['J']-1),
                    mean_mT=abs(row['mean_mT']-best['mean_mT']),
                    gradient_norm_T_m=abs(row['gradient_norm_T_m']-best['gradient_norm_T_m']))
                delta=row['selected_metric_differences']
                assert delta['relative_J']<.005 and delta['mean_mT']<.05 and delta['gradient_norm_T_m']<.005
                if same:
                    other=ng.GridFunction(fes);other.Load(str(source/'potential.sol'));free=np.asarray(fes.FreeDofs(),bool)
                    error=float(np.linalg.norm((phi.vec.FV().NumPy()-other.vec.FV().NumPy())[free])/np.linalg.norm(other.vec.FV().NumPy()[free]))
                    z=dict(np.load(source/'ROI.npz'));xyz=z['points_mm']*.001;mp=mesh(*xyz.T)
                    for key in ('x','y','z','nr','VorB','facetnr','eb'):mp[key]=z['mapped_'+key]
                    B=np.asarray(field(mesh,phi,cfg,InverseSteel())(mp)).reshape(-1,3)
                    delta=float(np.max(np.abs(B-z['B_T'])))
                    row['potential_relative_error']=error;row['ROI_component_max_error_T']=delta
                    assert error<1e-9 and delta<1e-10
            if case=='p5':
                pts,w=roi_points(cfg,[32,48,96]);xyz=pts*.001
                B=np.asarray(field(mesh,phi,cfg,InverseSteel())(mesh(*xyz.T))).reshape(-1,3)
                fine=analyze(B,w,pts,cfg['objective'])
                diff=dict(mean_T=abs(row['mean_mT']-fine['mean_mT'])*.001,
                    residual_relative=abs(row['residual_variance_normalized']/fine['residual_variance_normalized']-1),
                    gradient_vector_T_m=float(np.linalg.norm([row[k]-fine[k] for k in ('gx_T_m','gy_T_m','gz_T_m')])))
                row['refined_ROI_metrics']=fine;row['ROI_quadrature_difference']=diff
                assert diff['mean_T']<1e-6 and diff['residual_relative']<1e-3 and diff['gradient_vector_T_m']<1e-4
            row['accepted']=(row['nonlinear_residual']<1e-12 and row['mean_mT']>=28.
                and row['minimum_gap_mm']>=.5-1e-8 and row['geometry_guard']['outer_remaining_thickness_mm']>=3.-1e-12)
            dump(ev.folder/'endpoint.json',row)
            assert row['accepted']
    except BaseException:dump(ev.folder/'failure.json',dict(error=traceback.format_exc()));raise
    finally:ev.close()

def checks():
    import psutil
    out=R/'independent_checks';out.mkdir(exist_ok=False)
    (out/'validation.begin').write_text(utc());rows={}
    try:
        for case in ('cold','p5','outer'):
            print(json.dumps(dict(stage='independent_check',case=case)),flush=True)
            with (out/(case+'.log')).open('x') as f:
                p=subprocess.Popen([sys.executable,'-u','-B',__file__,'--name',args.name,'--case',case],stdout=f,stderr=subprocess.STDOUT)
                started=time.monotonic();peak=0
                while p.poll() is None:
                    try:peak=max(peak,psutil.Process(p.pid).memory_info().rss)
                    except psutil.NoSuchProcess:pass
                    if peak>64*2**30 or psutil.virtual_memory().available<24*2**30 or time.monotonic()-started>7200:
                        p.terminate();p.wait(timeout=30);raise RuntimeError('Independent worker resource guard')
                    time.sleep(.5)
                if p.returncode:raise RuntimeError('Failed independent '+case+'; inspect log')
            rows[case]=read(R/'results'/('endpoint_'+case)/'endpoint.json')
            rows[case]['peak_RSS_bytes']=peak
        cold=rows['cold'];comparisons={}
        for case in ('p5','outer'):
            row=rows[case]
            delta=dict(relative_J=abs(row['J']/cold['J']-1),mean_mT=abs(row['mean_mT']-cold['mean_mT']),
                       gradient_norm_T_m=abs(row['gradient_norm_T_m']-cold['gradient_norm_T_m']))
            limits=dict(relative_J=.005 if case=='p5' else .01,mean_mT=.05 if case=='p5' else .1,
                        gradient_norm_T_m=.005 if case=='p5' else .01)
            comparisons[case]=dict(differences=delta,limits=limits,passed=all(delta[k]<limits[k] for k in delta))
        result=dict(complete=True,accepted=all(v['accepted'] for v in rows.values()) and all(v['passed'] for v in comparisons.values()),
                    checks=rows,discretization_comparisons=comparisons,gradient_limit_is_hard_constraint=False,
                    design_adjustment=False,strict_KKT_certified=False,
                    figure_reference='cold p4 for matched initial/final comparison; p5 stored separately')
        dump(out/'results.json',result)
        assert result['accepted'], 'Final accuracy/physical acceptance failed'
    except BaseException:dump(out/'failure.json',dict(error=traceback.format_exc()));raise
    finally:(out/'validation.end').write_text(utc())

def plots():
    import numpy as np
    import ngsolve as ng
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon,Ellipse
    from material_inverse import InverseSteel
    from forward3d import field
    ng.SetNumThreads(1)
    datasets=[]
    planes=[('x-z at y=0',0,2,(-7.5,7.5),(-1.5,1.5)),
            ('x-y at ROI center',0,1,(-7.5,7.5),(-7.5,7.5)),
            ('y-z at x=0',1,2,(-7.5,7.5),(-1.5,1.5))]
    for label,folder,cfgpath,order,metrics in [
        ('Initial',R/'initial_evaluation/results/field',R/'initial_evaluation/config/case3d.json',4,read(R/'initial_evaluation/fit_result.json')),
        ('Final',R/'results/endpoint_cold',R/'results/endpoint_cold/case3d.json',4,read(R/'results/endpoint_cold/endpoint.json')),
]:
        cfg=read(cfgpath);label=f"Depth{cfg['depth_mm']:g} {label}";mesh=ng.Mesh(str(folder/'mesh.vol'));fes=ng.H1(mesh,order=order,dirichlet='outer')
        phi=ng.GridFunction(fes);phi.Load(str(folder/'potential.sol'));Bcf=field(mesh,phi,cfg,InverseSteel())
        views=[]
        with ng.TaskManager():
            for title,i,j,ir,jr in planes:
                a,b=np.meshgrid(np.linspace(*ir,181),np.linspace(*jr,141));mask=(a/(ir[1]))**2+(b/(jr[1]))**2<=1
                center=np.array(cfg['ROI']['center_xyz_mm']);pts=np.tile(center,(mask.sum(),1));pts[:,i]+=a[mask];pts[:,j]+=b[mask]
                B=np.asarray(Bcf(mesh(*(pts*.001).T))).reshape(-1,3);mag=np.linalg.norm(B,axis=1)
                g=np.array([metrics[k] for k in ('gx_T_m','gy_T_m','gz_T_m')]);mu=metrics['mean_mT']*.001
                residual=(mag-mu-(pts-center)*.001@g)/mu*1e6
                value=np.full(a.shape,np.nan);value[mask]=mag*1000
                res=np.full(a.shape,np.nan);res[mask]=residual
                views.append((a,b,value,res))
                tag=label.lower().replace(' ','_')+'_'+str(i)+str(j)
                np.savez_compressed(R/'output'/('slice_'+tag+'.npz'),points_mm=pts,B_T=B,detrended_ppm=residual)
        datasets.append((label,metrics,views))
    def draw_sections(data,kind,index,cmap,unit,filename):
        arrays=[v[index] for _,_,views in data for v in views]
        vmin=min(np.nanmin(v) for v in arrays);vmax=max(np.nanmax(v) for v in arrays)
        if index==3:vmax=max(abs(vmin),abs(vmax));vmin=-vmax
        fig,axes=plt.subplots(2,3,figsize=(13,7),layout='constrained')
        for row,(label,metrics,views) in enumerate(data):
            for col,(plane,v) in enumerate(zip(planes,views)):
                im=axes[row,col].pcolormesh(v[0],v[1],v[index],shading='auto',cmap=cmap,vmin=vmin,vmax=vmax,rasterized=True)
                axes[row,col].set_title(label+' | '+plane[0]);axes[row,col].set_xlabel('xyz'[plane[1]]+' [mm]')
                axes[row,col].set_ylabel(('z - ROI center' if plane[2]==2 else 'xyz'[plane[2]])+' [mm]')
                axes[row,col].set_aspect('equal')
        fig.colorbar(im,ax=axes.ravel().tolist(),label=unit,shrink=.8)
        fig.suptitle(kind+' | ROI z38, 15x15x3 mm; lowest5mm row -1mm; common scale')
        fig.savefig(R/'output'/filename,dpi=170);plt.close(fig)
    depth=read(R/'config/geometry_template.json')['physical_depth_mm']
    for kind,index,cmap,unit,stem in [('Magnitude',2,'viridis','mT','field'),('Detrended residual',3,'coolwarm','ppm','residual')]:
        draw_sections(datasets[:2],kind,index,cmap,unit,stem+'_sections.png')
    cfg=read(R/'results/endpoint_p5/case3d.json');fig,axes=plt.subplots(1,5,figsize=(20,4),layout='constrained')
    from design3d import yoke_profile_at
    for ax,y,layer in zip(axes,(-42,-21,0,21,42),('front_outer','front_near','center','back_near','back_outer')):
        ax.add_patch(Polygon(yoke_profile_at(cfg['angles_rad'],y)[0],closed=True,facecolor='gray',edgecolor='black',alpha=.7))
        for solid in cfg['layout']['solids'][1:]:
            if not solid['y_interval_mm'][0]<=y<=solid['y_interval_mm'][1]:continue
            color='tab:orange' if 'inner' in solid['name'] else 'tab:red'
            ax.add_patch(Polygon(solid['vertices_mm'],closed=True,facecolor=color,edgecolor='black',alpha=.7))
        if abs(y)<cfg['ROI']['full_dimensions_xyz_mm'][1]/2:
            q=(1-(y/(cfg['ROI']['full_dimensions_xyz_mm'][1]/2))**2)**.5
            ax.add_patch(Ellipse((0,cfg['ROI']['center_xyz_mm'][2]),15*q,3*q,facecolor='seagreen',edgecolor='green',alpha=.3))
        ax.set(xlim=(-55,55),ylim=(-15,55),xlabel='x [mm]',ylabel='z [mm]',title=f'{layer}: y={y:g} mm')
        ax.set_aspect('equal');ax.grid(alpha=.2)
    fig.savefig(R/'output/geometry_sections.png',dpi=170);plt.close(fig)
    result=read(R/'results/optimization_result.json')
    candidate_rows=[result['initial']]+[read(p) for p in sorted((R/'evaluations').glob('*/fit_result.json'))]
    best_values=[];best_J=result['initial']['J']
    for row in candidate_rows:
        if row['mean_mT']>=28.-1e-9 and row['minimum_gap_mm']>=.5-1e-8:
            best_J=min(best_J,row['J'])
        best_values.append(best_J)
    fig,ax=plt.subplots(figsize=(8,4),layout='constrained')
    ax.plot(range(len(best_values)),best_values,marker='o',ms=3)
    plot_title=('Best feasible J; failed trials excluded (see termination record)' if result['termination'].get('optimization_ended_with_error') else 'Fixed soft-gradient weight; best feasible objective')
    ax.set(xlabel='Converged candidate field (0 = initial)',ylabel='Best feasible composite J',yscale='log',title=plot_title)
    ax.grid(alpha=.3);fig.savefig(R/'output/optimization_progress.png',dpi=170);plt.close(fig)
    with (R/'output/angles.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['variable','initial_deg','final_deg','lower_bound_deg','upper_bound_deg'])
        spec=read(R/'config/experiment.json')
        for j,(a,b,limits) in enumerate(zip(spec['initial_x_rad'],cfg['angles_rad'],spec['angle_bounds_rad'])):
            name='main_'+('endpair','nearpair','center')[j-27] if j>=27 else f'pair_{j//3+1}_'+('center','near','outer')[j%3]
            w.writerow([name,np.degrees(a),np.degrees(b),*np.degrees(limits)])
    rows=[{**read(R/'output/initial_evaluation_fixed_weight.json')['initial_metrics'], 'label':'initial', 'order':4, 'extent_mm':480.}]
    rows += [{**v, 'label':k} for k,v in read(R/'independent_checks/results.json')['checks'].items()]
    keys=['label','order','extent_mm','mean_mT','total_RMS_ppm','residual_RMS_ppm','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','J','gradient_weight']
    with (R/'output/metrics.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(rows)
    print(json.dumps(dict(stage='figures_and_data_complete',output=str(R/'output'))),flush=True)

if args.case:run_case(args.case)
else:
    if not args.plots_only:checks()
    plots()
