"""Recreate saved LEFT-initialized final-field maps. No PDE solve or EC2 access.
Run: python render_fields.py [--source FINAL_CASE_DIRECTORY]
Dependencies: numpy, matplotlib. Portable input copies are in inputs/.
"""
from pathlib import Path
import argparse, csv, hashlib, json, shutil, sys
from datetime import datetime, timezone
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.path import Path as MPath
from matplotlib.patches import Polygon, Ellipse, FancyArrowPatch, Patch
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path)
args = parser.parse_args()
INP = HERE/'inputs'; OUT = HERE/'figures'
INP.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
if args.source:
    manifest = json.loads((args.source/'FINAL_FILES_SHA256.json').read_text())
    bad = [k for k,v in manifest.items() if sha(args.source/k) != v['sha256']]
    assert not bad, bad
    names = ['config/case.json'] + ['results/'+f for f in [
        'validation_base.json','validation_refined.json','validation_expanded.json',
        'final_field_map.npz','final_ROI_map.npz','final_ROI_map_refined.npz',
        'final_ROI_map_expanded.npz','final_centerline.npz']]
    copies = {}
    for name in names:
        dst = INP/Path(name).name
        shutil.copy2(args.source/name, dst)
        copies[name] = {'sha256':sha(dst),'bytes':dst.stat().st_size}
    (HERE/'source_preservation.json').write_text(json.dumps({
        'utc':datetime.now(timezone.utc).isoformat(), 'source':str(args.source.resolve()),
        'verified_original_manifest_files':len(manifest),'mismatches':bad,
        'copied_inputs':copies},indent=2))
cfg=json.loads((INP/'case.json').read_text()); val=json.loads((INP/'validation_base.json').read_text())
geo=cfg['geometry_mm']; roi=cfg['ROI']; centers=np.array(geo['inner_centers_xz_mm'])
assert geo['inner_count']==32 and roi['center_mm']==[0.,50.]
assert roi['width_mm']==10 and roi['thickness_mm']==2
assert geo['main_rotation_deg']==[10.,-10.]
assert cfg['strengths']['inner_bounds']==[0.,3.]
assert roi['slope_weight']==0.1 and val['mean_field_lower_bound_T']==0.04
N=len(centers); comp=np.array(val['full_components_xz']); vec=np.column_stack((comp[:N],comp[N:]))
strength=np.linalg.norm(vec,axis=1); zero=strength<1e-12
assert np.sum(zero)==6
polys=[np.array(geo[k]) for k in ['steel_polygon','main_left_polygon','main_right_polygon']]
for c in centers:
    polys.append(c+np.array([[-1.5,-1.5],[1.5,-1.5],[1.5,1.5],[-1.5,1.5]]))

def classify(x,z):
    points=np.column_stack((x.ravel(),z.ravel())); inside=np.zeros(len(points),bool)
    dist=np.full(len(points),np.inf)
    for p in polys:
        inside |= MPath(np.vstack((p,p[0]))).contains_points(points)
        for a,b in zip(p,np.roll(p,-1,axis=0)):
            ab=b-a; t=np.clip((points-a)@ab/(ab@ab),0,1)
            dist=np.minimum(dist,np.linalg.norm(points-(a+t[:,None]*ab),axis=1))
    return inside.reshape(x.shape),dist.reshape(x.shape)

def process(name,whole=False):
    with np.load(INP/name) as d:
        x=d['x_mm']; z=d['z_mm']; b=d['vectors']; ellipse=d['ellipse_mask'] if 'ellipse_mask' in d else None
    assert np.all(np.isfinite(b))
    mag=np.linalg.norm(b,axis=-1); dz,dx=np.gradient(mag,z[:,0]*1e-3,x[0,:]*1e-3,edge_order=2)
    body,distance=classify(x,z)
    # Entire +/- one-cell central-difference stencil is in air. A geometric
    # 0.5 mm exclusion also prevents stencil segments crossing a thin wedge
    # even if all discrete endpoints happen to lie outside its polygon.
    guard=.5 if whole else 0.
    valid=(~body)&(distance>guard)
    stencil=np.zeros_like(body)
    stencil[1:-1,1:-1]=~(body[1:-1,1:-1]|body[:-2,1:-1]|body[2:,1:-1]|body[1:-1,:-2]|body[1:-1,2:])
    valid &= stencil
    dx[~valid]=np.nan; dz[~valid]=np.nan
    grad=np.hypot(dx,dz)
    return dict(x=x,z=z,b=b,mag=mag,gx=dx,gz=dz,grad=grad,valid=valid,body=body,distance=distance,ellipse=ellipse)

whole=process('final_field_map.npz',True); zoom=process('final_ROI_map.npz')
metrics={'case':'final_inner32_z50_leftinit','source_type':'saved base cold validated FE field; no re-solve',
 'mean_B_mT':val['mean_B_T']*1e3,'center_B_mT_saved':val['center_Bmag_T']*1e3,
 'geometry':{'inner_count':N,'zero_strength_original_ids':[geo['inner_original_ids_1based'][i] for i in np.flatnonzero(zero)],
             'ROI_center_mm':roi['center_mm'],'ellipse_full_dimensions_mm':[10,2]},
 'grid':{'whole_shape':list(whole['mag'].shape),'whole_spacing_mm':[.25,80/360],
         'whole_available_extent_mm':[-50,50,-14,66],'display_extent_mm':[-46,46,-14,66],
         'ROI_shape':list(zoom['mag'].shape),'ROI_spacing_mm':[.025,.0125]},
 'gradient_method':'Second-order central differences of unmodified |B|, coordinates converted from mm to m; no detrending or smoothing; air only; full-map 0.5mm geometric guard plus all-central-stencil-air requirement; outermost grid row/column excluded.',
 'streamlines':'Actual saved Bx,Bz, bilinear display integration in air only; solid bodies and a 0.3345mm air-side border masked. Not particle paths or a flux-density count; streamline seed density is a display choice.',
 'display_scales':{'whole_gradient_T_per_m':[.1,1000],'whole_gradient_logarithmic':True,
                   'whole_B_mT':[1,3000],'whole_B_logarithmic':True,
                   'ROI_gradient_T_per_m':[.68,.82],'ROI_B_mT':[42.7,44.5],
                   'ROI_scales_linear':True},
 'gradient_diagnostics':[],'cross_mesh':[]}
for label,d in [('whole',whole),('ROI',zoom)]:
    ix=np.argmin(abs(d['x'][0])); iz=np.argmin(abs(d['z'][:,0]-50))
    assert abs(d['x'][iz,ix])<1e-10 and abs(d['z'][iz,ix]-50)<1e-10
    metrics[label+'_center_B_mT']=float(d['mag'][iz,ix]*1e3)
    metrics[label+'_center_B_abs_error_T']=float(abs(d['mag'][iz,ix]-val['center_Bmag_T']))
    metrics[label+'_center_gradient_T_per_m']=float(d['grad'][iz,ix])
    assert metrics[label+'_center_B_abs_error_T']<1e-11
    mask=d['valid'] if label=='whole' else d['valid']&d['ellipse']
    metrics[label+'_gradient_percentiles_T_per_m']=np.percentile(d['grad'][mask],[0,1,50,99,100]).tolist()
    if label=='whole':
        visible=mask&(abs(d['x'])<=46)
        metrics['whole_gradient_clipped_percent']=float(100*np.mean((d['grad'][visible]<.1)|(d['grad'][visible]>1000)))
        air=(~d['body'])&(abs(d['x'])<=46)
        metrics['whole_B_clipped_percent']=float(100*np.mean((d['mag'][air]*1000<1)|(d['mag'][air]*1000>3000)))

ix,iz=200,80; mag=zoom['mag']
for old in val['raw_point_gradients_diagnostic_only']:
    h=old['halfwidth_mm']; nx=round(h/.025); nz=round(h/.0125)
    gx=(mag[iz,ix+nx]-mag[iz,ix-nx])/(2*h*1e-3)
    gz=(mag[iz+nz,ix]-mag[iz-nz,ix])/(2*h*1e-3)
    err=np.array([gx,gz])-np.array([old['gx_uT_per_mm'],old['gz_uT_per_mm']])*1e-3
    metrics['gradient_diagnostics'].append({'halfwidth_mm':h,'gx_T_per_m':float(gx),'gz_T_per_m':float(gz),'max_abs_error_T_per_m':float(np.max(abs(err)))})
    assert np.max(abs(err))<2e-9
for stride in [2,4]:
    small=mag[::stride,::stride]
    dz,dx=np.gradient(small,zoom['z'][::stride,0]*1e-3,zoom['x'][0,::stride]*1e-3,edge_order=2)
    g=np.hypot(dx,dz); ref=zoom['grad'][::stride,::stride]
    m=zoom['ellipse'][::stride,::stride]&np.isfinite(ref)
    m[[0,-1],:]=False;m[:,[0,-1]]=False
    metrics['ROI_grid_coarsening_'+str(stride)]={'rms_difference_T_per_m':float(np.sqrt(np.mean((g[m]-ref[m])**2))),
                                               'max_difference_T_per_m':float(np.max(abs(g[m]-ref[m])))}
for suffix in ['refined','expanded']:
    d=process('final_ROI_map_'+suffix+'.npz'); vv=json.loads((INP/('validation_'+suffix+'.json')).read_text())
    m=zoom['ellipse']&zoom['valid']&d['valid']; db=d['b'][m]-zoom['b'][m]; dg=d['grad'][m]-zoom['grad'][m]
    metrics['cross_mesh'].append({'case':suffix,'mean_B_mT':vv['mean_B_T']*1000,
       'vector_RMS_difference_T':float(np.sqrt(np.mean(np.sum(db**2,axis=1)))),
       'vector_max_difference_T':float(np.max(np.linalg.norm(db,axis=1))),
       'gradient_RMS_difference_T_per_m':float(np.sqrt(np.mean(dg**2))),
       'gradient_max_difference_T_per_m':float(np.max(abs(dg)))})

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.titlesize':15,'axes.labelsize':11,
                     'savefig.dpi':240,'axes.linewidth':.7,'figure.facecolor':'white'})
pink='#ff3fba'; bodycolor='#d2dae3'; edge='#172b43'
def overlay(ax,closeup=False):
    if not closeup:
        ax.add_patch(Polygon(polys[0],facecolor='#99a6b7',edgecolor=edge,lw=1,zorder=6))
        for j in [1,2]: ax.add_patch(Polygon(polys[j],facecolor=bodycolor,edgecolor=edge,lw=1,zorder=6))
        for i,p in enumerate(polys[3:]):
            ax.add_patch(Polygon(p,facecolor='white' if zero[i] else bodycolor,edgecolor=edge,lw=.7,zorder=6))
            if zero[i]: continue
            u=vec[i]/strength[i]; start=centers[i]-.95*u; end=centers[i]+.95*u
            ax.add_patch(FancyArrowPatch(start,end,arrowstyle='-|>',mutation_scale=6.5,lw=.7,color='#162337',zorder=7))
        for j,k in [(1,'main_left_direction_xz'),(2,'main_right_direction_xz')]:
            c=polys[j].mean(axis=0); u=np.array(cfg['magnet'][k]);
            ax.add_patch(FancyArrowPatch(c-6*u,c+6*u,arrowstyle='-|>',mutation_scale=14,lw=1.5,color='#162337',zorder=7))
    ax.add_patch(Ellipse((0,50),10,2,fill=False,edgecolor=pink,lw=1.7 if closeup else 1.4,zorder=9,clip_on=False))
    ax.plot(0,50,'+',color=pink,ms=5,zorder=10)
    ax.set(xlabel='x [mm]',ylabel='z [mm]  (yoke top = 0)')
    ax.set_aspect('equal');ax.tick_params(direction='out')
    if closeup: ax.set(xlim=(-5.15,5.15),ylim=(48.94,51.06),xticks=np.arange(-5,6,1),yticks=[49,49.5,50,50.5,51])
    else:
        ax.set(xlim=(-46,46),ylim=(-14,66),xticks=np.arange(-40,41,10),yticks=np.arange(-10,61,10))
        ax.annotate('ROI 10 x 2 mm | z = 50 mm',xy=(5,50),xytext=(16,56),color=pink,
                    arrowprops={'arrowstyle':'-','color':pink,'lw':.8},fontsize=9,zorder=12)

def plot(kind,closeup):
    d=zoom if closeup else whole
    fig,ax=plt.subplots(figsize=(11.6,4.6) if closeup else (10,9.7))
    fig.subplots_adjust(left=.085,right=.88,bottom=.24 if closeup else .15,top=.78 if closeup else .88)
    ax.set_facecolor('#eceff2')
    if kind=='gradient':
        arr=np.ma.masked_invalid(d['grad']); norm=None if closeup else LogNorm(.1,1000)
        kw={'vmin':.68,'vmax':.82} if closeup else {'norm':norm}
        im=ax.pcolormesh(d['x'],d['z'],arr,cmap='magma',shading='nearest',rasterized=True,**kw)
        title=r'Magnitude of the total-field gradient  $|\nabla |B||$'
        label=r'$|\nabla |B||$ [T/m]'+('' if closeup else '  (log scale)')
        footer='No affine trend removed. Central differences in air; gray rim excludes material boundaries by 0.5 mm.' if not closeup else 'No detrending or smoothing. Center gradient = '+f"{metrics['ROI_center_gradient_T_per_m']:.6f} T/m. Linear color scale."
        bounds='Display range 0.1-1000 T/m; saturated values beyond limits. Corner maxima are not resolved.' if not closeup else 'Saved grid: dx = 0.025 mm, dz = 0.0125 mm. Pink ellipse is the actual ROI; axes have equal spatial scale.'
        stem='gradient_magnitude'
    else:
        mask=d['body']
        arr=np.ma.array(d['mag']*1000,mask=mask)
        kw={'vmin':42.7,'vmax':44.5} if closeup else {'norm':LogNorm(1,3000)}
        im=ax.pcolormesh(d['x'],d['z'],arr,cmap='viridis',shading='nearest',rasterized=True,**kw)
        smask=d['body']|(d['distance']<(.3345 if not closeup else 0.))
        u=np.ma.array(d['b'][:,:,0],mask=smask); v=np.ma.array(d['b'][:,:,1],mask=smask)
        ax.streamplot(d['x'][0],d['z'][:,0],u,v,density=(4.6,3.8) if not closeup else (4.2,1.35),
                      color='#ffffff' if not closeup else '#23303c',linewidth=.32 if not closeup else .42,
                      arrowsize=.55,minlength=.08,maxlength=5,zorder=4)
        title=r'Magnetic flux density  $|B|$  and field streamlines'
        label=r'$|B|$ [mT]'+('' if closeup else '  (log scale)')
        footer='Fine lines follow the saved (Bx, Bz) field in air; arrows indicate field direction. Solids shown in gray.' if not closeup else f"Center |B| = {val['center_Bmag_T']*1000:.6f} mT. Actual ROI mean = {val['mean_B_T']*1000:.6f} mT."
        bounds='Display range 1-3000 mT; saturated values beyond limits. Streamline spacing is illustrative, not a flux measure.' if not closeup else 'Fine lines follow actual (Bx, Bz); no fitted or detrended field is used. Linear color scale; equal spatial axes.'
        stem='flux_density_streamlines'
    overlay(ax,closeup)
    cb=fig.colorbar(im,ax=ax,fraction=.047,pad=.025,extend='both' if not closeup else 'neither')
    cb.set_label(label)
    if not closeup:
        ticks=[.1,1,10,100,1000] if kind=='gradient' else [1,10,100,1000,3000]
        cb.set_ticks(ticks);cb.set_ticklabels([str(v) for v in ticks]);cb.ax.minorticks_off()
        handles=[Patch(facecolor=bodycolor,edgecolor=edge,label='Magnet (arrows = magnetization)'),
                 Patch(facecolor='white',edgecolor=edge,label='Zero-strength magnet: no arrow'),
                 Patch(facecolor='#99a6b7',edgecolor=edge,label='Steel yoke / wedges')]
        fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.48,.081),ncol=3,fontsize=8,frameon=False)
    fig.suptitle(title,fontsize=17,y=.98)
    fig.text(.5,.925 if not closeup else .86,'Validated LEFT-initialized final solution | 32 inner magnets | outer tilt 10 deg | ROI z = 50 mm',ha='center',fontsize=10,color='#475569')
    fig.text(.5,.049 if not closeup else .105,footer,ha='center',fontsize=9,color='#334155')
    fig.text(.5,.025 if not closeup else .06,bounds,ha='center',fontsize=8.5,color='#475569')
    name=stem+('_ROI' if closeup else '_whole')+'.png'
    fig.savefig(OUT/name,dpi=240);plt.close(fig)
    return name
images=[plot('gradient',False),plot('field',False),plot('gradient',True),plot('field',True)]

# Portable numerical payload: actual saved field vectors and explicit masks,
# gradients, and authoritative geometry. No solver environment or credentials.
np.savez_compressed(HERE/'visualization_arrays.npz',
    whole_x_mm=whole['x'],whole_z_mm=whole['z'],whole_Bx_Bz_T=whole['b'],
    whole_grad_T_per_m=whole['grad'],whole_gradient_valid=whole['valid'],whole_solid_mask=whole['body'],
    roi_x_mm=zoom['x'],roi_z_mm=zoom['z'],roi_Bx_Bz_T=zoom['b'],
    roi_grad_T_per_m=zoom['grad'],roi_gradient_valid=zoom['valid'],roi_ellipse_mask=zoom['ellipse'])
with (HERE/'final_magnetization_vectors.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['original_id','x_mm','z_mm','Mx_base_multiplier','Mz_base_multiplier','strength','arrow_drawn'])
    for i,c in enumerate(centers): w.writerow([geo['inner_original_ids_1based'][i],*c,*vec[i],strength[i],not zero[i]])
metrics['created_utc']=datetime.now(timezone.utc).isoformat()
(HERE/'verification.json').write_text(json.dumps(metrics,indent=2))
if args.source:
    bad=[k for k,v in manifest.items() if sha(args.source/k)!=v['sha256']]
    assert not bad,bad
    p=HERE/'source_preservation.json'; doc=json.loads(p.read_text());doc['after_render_mismatches']=bad
    doc['after_render_verified_utc']=datetime.now(timezone.utc).isoformat();p.write_text(json.dumps(doc,indent=2))
print(json.dumps({'images':images,'center_B_mT':metrics['ROI_center_B_mT'],'center_gradient_T_per_m':metrics['ROI_center_gradient_T_per_m'],
                  'gradient_checks':metrics['gradient_diagnostics'],'cross_mesh':metrics['cross_mesh'],
                  'gradient_percentiles':metrics['whole_gradient_percentiles_T_per_m'],
                  'ROI_gradient_percentiles':metrics['ROI_gradient_percentiles_T_per_m']},indent=2))
