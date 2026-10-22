"""Plot saved A60 fields. Loads the existing solution; never meshes, solves or optimizes."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import json,time,hashlib,ctypes
R=Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(R/'.mplconfig')
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.patheffects as pe
from case_spec import read_case,layout
from native_backend import PointLocationCache
ng.SetNumThreads(1)
if os.name=='nt':
    ctypes.windll.kernel32.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_uint]
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    start=time.perf_counter();config=read_case()
    (R/'results/plot_data').mkdir(exist_ok=True)
    assert config['ROI']['width_mm']==10. and config['ROI']['thickness_mm']==2.
    result=json.loads((R/'results/cold_verification.json').read_text())['cold']
    assert result['shape_angles_deg']==[0]*4 and result['central_magnet_removed']
    plan=layout(config,shape_angles_deg=[0]*4,magnetization_angles_deg=result['theta_deg'])
    source_paths={'mesh.vol':R/'results/base_mesh/mesh.vol','solution.sol':R/'results/final_cold.sol'}
    before={name:digest(p) for name,p in source_paths.items()}
    previous=json.loads((R/'results/plot_metadata.json').read_text()) if (R/'results/plot_metadata.json').exists() else {}
    reusable=previous.get('source_SHA256')==before
    nm=NGMesh(dim=2);nm.Load(str(R/'results/base_mesh/mesh.vol'));mesh=ng.Mesh(nm)
    fes=ng.H1(mesh,order=3,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(R/'results/final_cold.sol'))
    d=ng.grad(g);field=ng.CoefficientFunction((-d[1],d[0]))
    center=np.asarray(field(mesh(0,.018)));assert np.max(abs(center-np.array(result['center_Bx_Bz_T'])))<1e-12
    loaded=time.perf_counter();cache=PointLocationCache()
    x=np.linspace(-40,40,801);z=np.linspace(-10,40,501);xx,zz=np.meshgrid(x,z)
    if reusable and (R/'results/plot_data/overview_field.npz').exists():
        with np.load(R/'results/plot_data/overview_field.npz') as saved:
            assert np.array_equal(saved['x_mm'],x) and np.array_equal(saved['z_mm'],z)
            values=saved['Bx_Bz_T']
    else:values=cache.evaluate(field,mesh,(xx,zz),before['mesh.vol'],.001)
    mag=np.linalg.norm(values,axis=-1)*1000;assert np.all(np.isfinite(mag))
    solid_mask=np.zeros(xx.shape,dtype=bool)
    for solid in plan['solids']:
        vertices=np.asarray(solid['vertices_mm']);lo=vertices.min(axis=0);hi=vertices.max(axis=0)
        assert np.all(np.isin(vertices[:,0],lo[0:1].tolist()+hi[0:1].tolist()))
        solid_mask|=(xx>=lo[0])&(xx<=hi[0])&(zz>=lo[1])&(zz<=hi[1])
    np.savez_compressed(R/'results/plot_data/overview_field.npz',x_mm=x,z_mm=z,Bx_Bz_T=values,Bmag_mT=mag,material_mask=solid_mask)
    overview_done=time.perf_counter()
    rx=np.linspace(-5,5,801);rz=np.linspace(17,19,161);rxx,rzz=np.meshgrid(rx,rz)
    roi_mask=(rxx/5)**2+(rzz-18)**2<=1+1e-14
    if reusable and (R/'results/plot_data/ROI_field.npz').exists():
        with np.load(R/'results/plot_data/ROI_field.npz') as saved:
            assert np.array_equal(saved['x_mm'],rx) and np.array_equal(saved['z_mm'],rz)
            rv=saved['Bx_Bz_T']
    else:rv=cache.evaluate(field,mesh,(rxx,rzz),before['mesh.vol'],.001)
    rm=np.linalg.norm(rv,axis=-1)*1000
    np.savez_compressed(R/'results/plot_data/ROI_field.npz',x_mm=rx,z_mm=rz,Bx_Bz_T=rv,Bmag_mT=rm,inside_ellipse=roi_mask)
    roi_done=time.perf_counter()
    color_lo=float(np.floor(rm[roi_mask].min()*100)/100);color_hi=float(np.ceil(rm[roi_mask].max()*100)/100)
    assert color_hi>color_lo
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False,
        'figure.constrained_layout.w_pad':.15,'figure.constrained_layout.h_pad':.15})
    fig,ax=plt.subplots(figsize=(11,7.4));fig.subplots_adjust(left=.075,right=.87,bottom=.24,top=.88)
    image=ax.pcolormesh(x,z,np.ma.array(mag,mask=solid_mask),vmin=0,vmax=500,cmap='viridis',shading='auto',rasterized=True)
    ax.streamplot(x[::4],z[::4],np.ma.array(values[...,0],mask=solid_mask)[::4,::4],
        np.ma.array(values[...,1],mask=solid_mask)[::4,::4],density=.90,color='#eeeeee',linewidth=.55,arrowsize=.65,zorder=2)
    for solid in plan['solids']:
        name=solid['name'];vertices=np.asarray(solid['vertices_mm']);mid=vertices.mean(axis=0)
        color='#85919a' if name=='steel' else '#e99a98' if name=='mag_left' else '#93b4d5' if name=='mag_right' else '#edb46b'
        ax.add_patch(Polygon(vertices,facecolor=color,edgecolor='#242b33',linewidth=1.2,zorder=4))
        if name=='steel':continue
        if name=='mag_left':direction=np.array([0.,5.])
        elif name=='mag_right':direction=np.array([0.,-5.])
        else:
            i=int(name.rsplit('_',1)[1]);a=np.deg2rad(result['theta_deg'][i]);direction=2.1*np.array([np.cos(a),np.sin(a)])
            ax.text(mid[0],5.0,str(i+1),color='white',ha='center',va='center',fontsize=9,zorder=6,
                path_effects=[pe.withStroke(linewidth=2,foreground='#222')])
        arrow=ax.annotate('',xy=mid+direction/2,xytext=mid-direction/2,zorder=6,
            arrowprops=dict(arrowstyle='-|>',lw=1.6,color='#151b20',mutation_scale=12))
        arrow.arrow_patch.set_path_effects([pe.withStroke(linewidth=3.2,foreground='white')])
    ellipse=Ellipse((0,18),10,2,fill=False,edgecolor='white',linestyle='--',lw=1.8,zorder=7)
    ellipse.set_path_effects([pe.withStroke(linewidth=3,foreground='#252525')]);ax.add_patch(ellipse)
    ax.plot(0,18,'w+',ms=5,zorder=8)
    ax.annotate('Fixed elliptical ROI\n10 x 2 mm, center (0, 18)',xy=(3.0,18.6),xytext=(7,25),color='white',fontsize=9,
        arrowprops=dict(arrowstyle='->',color='white',lw=.8),ha='left',zorder=7,
        bbox=dict(facecolor='#253247',alpha=.65,edgecolor='none',pad=3))
    ax.set(xlim=(-40,40),ylim=(-10,40),xlabel='x [mm]',ylabel='z [mm]');ax.set_aspect('equal')
    colorbar=fig.colorbar(image,ax=ax,pad=.025,fraction=.04,extend='max');colorbar.set_label('Air |B| [mT]')
    fig.suptitle('A60 | magnetic flux density magnitude |B|',fontsize=16,y=.965)
    fig.text(.5,.915,'All four centers at z = 7.5 mm | Strengths 0-3 | Stage 1: fixed 3 mm square bodies | No center magnet',ha='center',fontsize=11)
    angles=', '.join(f'{v:.2f}' for v in result['theta_deg']);strengths=', '.join(f'{v:.6f}' for v in result['strengths'])
    fig.text(.075,.13,'Air color range: 0-500 mT; values above 500 mT use the top color. Material interiors are schematic fills.',fontsize=9)
    fig.text(.075,.10,'White curves: B streamlines. Black arrows: magnetization direction (schematic lengths).',fontsize=9)
    fig.text(.075,.07,f'Inner magnets 1-4: angles [{angles}] deg; strengths [{strengths}].',fontsize=9)
    fig.text(.075,.035,f"ROI mean |B| = {result['mean_B_T']*1000:.6f} mT | Planar infinite-depth approximation; saved L = +/-960 mm solution.",fontsize=9)
    overview=fig
    fig,ax=plt.subplots(figsize=(10,5.5),layout='constrained')
    image=ax.pcolormesh(rx,rz,np.ma.array(rm,mask=~roi_mask),vmin=color_lo,vmax=color_hi,cmap='viridis',shading='auto',rasterized=True)
    ax.add_patch(Ellipse((0,18),10,2,fill=False,edgecolor='#222',lw=1.3));ax.plot(0,18,'k+',ms=6)
    ax.set(xlim=(-5.1,5.1),ylim=(16.9,19.1),xlabel='x [mm]',ylabel='z [mm]',
        title=f"Fixed elliptical ROI | absolute |B| [mT]\nMean {result['mean_B_T']*1000:.6f} mT; center {result['center_Bmag_T']*1000:.6f} mT")
    ax.set_aspect('equal');fig.colorbar(image,ax=ax,shrink=.8,label='|B| [mT]; separate ROI color scale')
    fig.supxlabel(f'10 x 2 mm ellipse at (0,18) mm | {color_lo:.2f}-{color_hi:.2f} mT; no ROI clipping | absolute field, not ppm',fontsize=9)
    assert rm[roi_mask].min()>=color_lo and rm[roi_mask].max()<=color_hi
    roi=fig
    with PdfPages(R/'A60_z7p5_ROI10_Bnorm.pdf') as pdf:
        for name,f in [('A60_z7p5_ROI10_Bnorm_overview',overview),('A60_z7p5_ROI10_Bnorm_ROI',roi)]:
            f.savefig(R/'figures'/f'{name}.png',dpi=200);pdf.savefig(f);plt.close(f)
    for name,sha in before.items():assert digest(source_paths[name])==sha
    air=mag[~solid_mask]
    metadata=dict(source_solution='results/final_cold.sol',source_mesh='results/base_mesh/mesh.vol',source_SHA256=before,
        source_run=str(R),ndof=fes.ndof,
        field_formula='Bx=-dAy/dz; Bz=dAy/dx; norm=sqrt(Bx^2+Bz^2)',field_re_solved=False,optimizer_iterations=0,
        theta_deg=result['theta_deg'],strengths=result['strengths'],shape_angles_deg=[0]*4,center_magnet_present=False,
        inner_centers_x_mm=config['geometry_mm']['inner_centers_x_mm'],inner_center_z_mm=7.5,inner_size_mm=3.,
        window_mm=dict(x=[-40,40],z=[-10,40]),grid_shape=list(mag.shape),grid_step_mm=.1,ROI_width_mm=10.,ROI_thickness_mm=2.,
        overview_color=dict(quantity='Air |B|',unit='mT',colormap='viridis',limits=[0,500],display_clipped=True,
            above_color_cap_samples=int((air>500).sum()),air_samples=len(air),air_grid_max_mT=float(air.max()),material_interiors='schematic solid fill'),
        ROI_color=dict(quantity='|B|',unit='mT',colormap='viridis',limits=[color_lo,color_hi],display_clipped=False,
            sampled_min_mT=float(rm[roi_mask].min()),sampled_max_mT=float(rm[roi_mask].max()),
            mean_mT=result['mean_B_T']*1000,center_Bx_Bz_mT=(center*1000).tolist(),center_Bmag_mT=float(np.linalg.norm(center)*1000)),
        timing_s=dict(load=loaded-start,overview_evaluation_and_save=overview_done-loaded,ROI_evaluation_and_save=roi_done-overview_done,
            rendering=time.perf_counter()-roi_done,total=time.perf_counter()-start),cache_statistics=cache.stats,
        sharp_corner_point_values_not_certified=True,NGSolve_threads=ng.GetNumThreads(),display_arrays_reused=reusable,
        rendering_passes=previous.get('rendering_passes',1 if previous else 0)+1)
    metadata['timing_history_s']=previous.get('timing_history_s',[previous['timing_s']] if previous else [])+[metadata['timing_s']]
    (R/'results/plot_metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    print(json.dumps(metadata))
if __name__=='__main__':main()
