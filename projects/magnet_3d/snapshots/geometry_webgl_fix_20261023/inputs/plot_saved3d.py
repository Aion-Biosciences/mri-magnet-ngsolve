"""Figures from saved 3D potential only. Never solves or changes a saved run."""
import os,time,json,argparse,sys
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import numpy as np
import ngsolve as ng
import psutil
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.backends.backend_pdf import PdfPages
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from material_inverse import InverseSteel,MU0
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'inputs_2d'))
from case_spec import layout
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',required=True);args=ap.parse_args()
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    run=ROOT/'runs'/args.tag;out=ROOT/'figures'/args.tag;out.mkdir(exist_ok=False)
    config=json.loads((ROOT/'config/case3d.json').read_text());result=json.loads((run/'result.json').read_text());model=json.loads((run/'model.json').read_text())
    metric=result['metrics'];center=np.array(metric['center_Bxyz_T']);bc=np.linalg.norm(center);times={};start=time.perf_counter()
    dense_path=ROOT/'results'/('diagnostics_'+args.tag)/'diagnostics.json'
    dense=json.loads(dense_path.read_text()) if dense_path.exists() else None
    if dense is not None:
        metric['central_section']=dense['central_section']
    ng.SetNumThreads(8)
    with ng.TaskManager():
        t=time.perf_counter();mesh=ng.Mesh(str(run/'mesh.vol'));fes=ng.H1(mesh,order=result['settings']['order'],dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(run/'potential.sol'))
        inv=InverseSteel();h=ng.sqrt(ng.grad(phi)*ng.grad(phi)+1e-16)
        dirs=model['geometry']['directions_xyz']
        mu=mesh.MaterialCF({'steel':inv.cf(h)/h,**{n:MU0*1.05 for n in dirs}},default=MU0)
        br=mesh.MaterialCF({n:ng.CF(tuple(config['Br_T']*np.array(d))) for n,d in dirs.items()},default=ng.CF((0,0,0)))
        field=(-mu*ng.grad(phi)+br).Compile();times['load_and_field_setup_s']=time.perf_counter()-t
        def values(xyz):
            xyz=np.asarray(xyz).reshape(-1,3)*.001;values=[]
            for a in range(0,len(xyz),20000):
                p=xyz[a:a+20000];values.append(np.asarray(field(mesh(p[:,0],p[:,1],p[:,2]))).reshape(-1,3))
            return np.concatenate(values)
        t=time.perf_counter()
        x=np.linspace(-36,36,361);z=np.linspace(-7,31,241);X,Z=np.meshgrid(x,z)
        whole=np.linalg.norm(values(np.c_[X.ravel(),np.zeros(X.size),Z.ravel()]),axis=1).reshape(X.shape)
        rx=np.linspace(-5,5,241);rz=np.linspace(17,19,121);RX,RZ=np.meshgrid(rx,rz)
        rb=values(np.c_[RX.ravel(),np.zeros(RX.size),RZ.ravel()]);mask=(RX/5)**2+(RZ-18)**2<=1
        ppm=np.ma.array((np.linalg.norm(rb,axis=1).reshape(RX.shape)/bc-1)*1e6,mask=~mask)
        yy=np.linspace(-30,30,241);dx=np.linspace(-5,5,121);YX,YY=np.meshgrid(dx,yy)
        db=np.linalg.norm(values(np.c_[YX.ravel(),YY.ravel(),np.full(YX.size,18)]),axis=1).reshape(YX.shape)
        times['field_grid_evaluation_s']=time.perf_counter()-t
        # Interior steel sampling, one centroid per element; volume-weighted tail occupancy.
        t=time.perf_counter();centers=[];vols=[]
        for el in mesh.Elements(ng.VOL):
            if el.mat!='steel':continue
            v=np.array([mesh[q].point for q in el.vertices]);centers.append(v.mean(axis=0)*1000);vols.append(abs(np.linalg.det(np.stack([v[0]-v[3],v[1]-v[3],v[2]-v[3]],axis=-1)))/6)
        sb=np.linalg.norm(values(centers),axis=1);vols=np.asarray(vols)
        steel={'sampling':'One centroid per steel tetrahedron; not a corner supremum. Tail fraction volume-weighted by tetrahedron volumes.','samples':len(sb),'max_sample_B_T':float(sb.max()),'table_max_B_T':1.91,'samples_above_table':int(np.sum(sb>1.91)),'volume_fraction_above_table_estimate':float(vols[sb>1.91].sum()/vols.sum())}
        times['steel_diagnostic_s']=time.perf_counter()-t
    plan=layout(config['source_config'],config['angles_deg'],config['centers_z_mm'],config['centers_x_mm'])
    polygons=plan['solids'];direction=model['geometry']['directions_xyz']
    t=time.perf_counter();figures=[]
    def outlines(ax):
        for p in polygons:
            a=np.array(p['vertices_mm']);ax.add_patch(Polygon(a,closed=True,fill=False,edgecolor='white' if p['name']=='steel' else 'black',lw=1))
            if p['name'] in direction:
                c=a.mean(axis=0);v=np.array(direction[p['name']])[[0,2]]
                ax.arrow(c[0]-1.5*v[0],c[1]-1.5*v[1],3*v[0],3*v[1],head_width=.8,color='white',length_includes_head=True)
        ax.add_patch(Ellipse((0,18),10,2,fill=False,color='cyan',lw=1.3))
    fig,ax=plt.subplots(figsize=(10,5.7));im=ax.pcolormesh(X,Z,whole*1000,shading='auto',vmin=0,vmax=250,cmap='viridis')
    outlines(ax);ax.set_aspect('equal');ax.set(xlabel='x [mm]',ylabel='z [mm]',title='Finite depth 60 mm: |B| at y=0, fixed 2D design')
    fig.colorbar(im,ax=ax,label='|B| [mT], clipped above 250 mT',extend='max');fig.tight_layout();figures.append(('field_y0',fig))
    fig,ax=plt.subplots(figsize=(10,3.4));vmax=max(5000,float(np.ceil(np.max(abs(ppm))/1000)*1000))
    im=ax.pcolormesh(RX,RZ,ppm,shading='auto',cmap='RdBu_r',vmin=-vmax,vmax=vmax)
    ax.add_patch(Ellipse((0,18),10,2,fill=False,color='black'));ax.plot(0,18,'k+',ms=8);ax.set_aspect('equal')
    ax.set(xlabel='x [mm]',ylabel='z [mm]',title=f'Central ellipse: fixed-center ppm; mean-based CV={metric["central_section"]["CV_ppm"]:.1f} ppm')
    fig.colorbar(im,ax=ax,label='1e6 (|B| / |B(0,0,18)| - 1)');fig.tight_layout();figures.append(('ROI_ppm_y0',fig))
    fig,ax=plt.subplots(figsize=(10,3.4))
    roi_mT=np.ma.array(np.linalg.norm(rb,axis=1).reshape(RX.shape)*1000,mask=~mask)
    im=ax.pcolormesh(RX,RZ,roi_mT,shading='auto',cmap='viridis')
    ax.add_patch(Ellipse((0,18),10,2,fill=False,color='black'));ax.plot(0,18,'k+',ms=8);ax.set_aspect('equal')
    ax.set(xlabel='x [mm]',ylabel='z [mm]',title='Central ellipse: absolute magnetic flux density')
    fig.colorbar(im,ax=ax,label='|B| [mT]');fig.tight_layout();figures.append(('ROI_absolute_y0',fig))
    fig,(ax,ax2)=plt.subplots(1,2,figsize=(11.4,5.2),gridspec_kw={'width_ratios':[1,1.5]})
    im=ax.pcolormesh(YX,YY,db*1000,shading='auto',cmap='viridis');fig.colorbar(im,ax=ax,label='|B| [mT]')
    ax.set(xlabel='x [mm]',ylabel='depth y [mm]',title='z=18 mm plane')
    sections=metric['section_profiles'];y=np.array([s['y_mm'] for s in sections]);mean=np.array([s['mean_T'] for s in sections])
    axis=np.load(run/'ROI_data.npz')['axis_B']
    ax2.plot(y,mean*1000,label='Cross-section area mean');ax2.plot(y,np.linalg.norm(axis,axis=1)*1000,'--',label='Centerline |B|')
    ax2.axhline(55.9622936,color='gray',ls=':',label='2D area mean');ax2.axvline(-30,color='gray',lw=.6);ax2.axvline(30,color='gray',lw=.6)
    ax2.set(xlabel='depth y [mm]',ylabel='Magnetic flux density [mT]',title='End effects; no slice renormalization');ax2.grid(alpha=.25);ax2.legend(fontsize=8)
    fig.tight_layout();figures.append(('depth_field',fig))
    fig,axs=plt.subplots(2,2,figsize=(11.5,7.5))
    vols=metric['volume_scan'];L=np.array([v['length_mm'] for v in vols])
    axs[0,0].plot(L,[v['CV_ppm'] for v in vols],'o-',label='Volume CV / volume mean')
    axs[0,0].plot(L,[v['fixed_center_RMS_ppm'] for v in vols],'s--',label='RMS / fixed center')
    axs[0,0].axhline(metric['central_section']['CV_ppm'],color='gray',ls=':',label='y=0 section CV')
    axs[0,0].set(ylabel='ppm',xlabel='Elliptic-cylinder full length [mm]');axs[0,0].legend(fontsize=8)
    axs[0,1].plot(y,[s['mean_drift_from_fixed_center_ppm'] for s in sections]);axs[0,1].set(xlabel='y [mm]',ylabel='Section mean drift [fixed-center ppm]')
    axs[1,0].plot(y,[s['By_max_abs_T_sampled']*1000 for s in sections]);axs[1,0].set(xlabel='y [mm]',ylabel='Maximum sampled |By| in ellipse [mT]')
    axs[1,1].plot(y,[s['angle_from_fixed_center_max_deg_sampled'] for s in sections]);axs[1,1].set(xlabel='y [mm]',ylabel='Maximum direction deviation [deg]')
    for ax in axs.flat:ax.grid(alpha=.25)
    fig.suptitle('Area statistics, volume statistics and direction are separate metrics');fig.tight_layout();figures.append(('uniformity_and_direction',fig))
    fig=plt.figure(figsize=(10,6.8));ax=fig.add_subplot(projection='3d')
    half=model['geometry']['depth_mm']/2
    for p in polygons:
        vv=np.array(p['vertices_mm']);left=np.c_[vv[:,0],np.full(4,-half),vv[:,1]];right=left.copy();right[:,1]=half
        faces=[left,right]+[np.array([left[i],left[(i+1)%4],right[(i+1)%4],right[i]]) for i in range(4)]
        ax.add_collection3d(Poly3DCollection(faces,facecolor='#778899' if p['name']=='steel' else '#e6a34c',edgecolor='black',linewidth=.3,alpha=.6))
    aa=np.linspace(0,2*np.pi,100)
    for y0 in [-30,0,30]:ax.plot(5*np.cos(aa),np.full_like(aa,y0),18+np.sin(aa),color='teal')
    ax.set(xlim=(-35,35),ylim=(-35,35),zlim=(-7,23),xlabel='x [mm]',ylabel='y [mm]',zlabel='z [mm]',title='Actual rotated solids, all extruded through y=-30..30 mm')
    ax.set_box_aspect((70,70,30));ax.view_init(elev=23,azim=-58);fig.tight_layout();figures.append(('geometry_3d',fig))
    times['figure_construction_s']=time.perf_counter()-t
    t=time.perf_counter()
    with PdfPages(out/'3D_evaluation_figures.pdf') as pdf:
        for name,fig in figures:fig.savefig(out/(name+'.png'),dpi=160);pdf.savefig(fig);plt.close(fig)
    np.savez_compressed(out/'field_grids.npz',x_mm=x,z_mm=z,Bmag_y0_T=whole,ROI_x_mm=rx,ROI_z_mm=rz,ROI_Bxyz_T=rb.reshape(*RX.shape,3),depth_y_mm=yy,depth_x_mm=dx,Bmag_z18_T=db)
    (out/'steel_statistics.json').write_text(json.dumps(steel,indent=2)+'\n')
    times['figure_and_data_save_s']=time.perf_counter()-t;times['total_postprocessing_s']=time.perf_counter()-start
    (out/'timing.json').write_text(json.dumps(times,indent=2)+'\n');print(json.dumps({'folder':str(out),'timing':times,'steel':steel},indent=2))
if __name__=='__main__':main()

