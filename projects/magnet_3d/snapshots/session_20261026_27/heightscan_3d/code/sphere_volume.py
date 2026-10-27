"""Sphere-clipped resonance volume from saved 3D fields; no FEM solve.
All disconnected pockets count. Integrate exact in-band intervals of a piecewise
linear |B|(z) profile on each polar-area quadrature ray. Thin bands need not
contain a sampled z point: crossings are interpolated on every segment.
"""
from common import *
import argparse
RADIUS=15.
def area_rays(nr,na):
    q,w=np.polynomial.legendre.leggauss(nr)
    rr=RADIUS*np.sqrt((q+1)/2);angle=2*np.pi*np.arange(na)/na
    x=(rr[:,None]*np.cos(angle)).ravel();y=(rr[:,None]*np.sin(angle)).ravel()
    aw=np.repeat(w/2,na)*(np.pi*RADIUS**2/na)
    half=np.repeat(np.sqrt(RADIUS**2-rr**2),na)
    return x,y,aw,half
def geometric_volume(h):
    full=4*np.pi*RADIUS**3/3
    cap=max(RADIUS-h,0.)
    return full-np.pi*cap**2*(RADIUS-cap/3)
def integrate_profiles(b,z,weights,half,center_z,center_b,top):
    lo=center_b-HALF_B_T;hi=center_b+HALF_B_T
    zlo=np.maximum(top,center_z-half);zhi=center_z+half
    total=0.;geom=0.;segments=0;active_rays=0;rayvol=np.zeros(len(b))
    # Block by ray to bound temporary memory.
    for start in range(0,len(b),512):
        f0=b[start:start+512,:-1];f1=b[start:start+512,1:];delta=f1-f0
        a=np.maximum(z[:-1][None,:],zlo[start:start+512,None]);d=np.minimum(z[1:][None,:],zhi[start:start+512,None])
        width=z[1:]-z[:-1]
        t0=(a-z[:-1])/width;t1=(d-z[:-1])/width
        safe=np.where(abs(delta)>1e-20,delta,1.)
        u=(lo-f0)/safe;v=(hi-f0)/safe
        low=np.maximum(t0,np.minimum(u,v));high=np.minimum(t1,np.maximum(u,v))
        length=np.maximum(0.,high-low)*width
        flat=abs(delta)<=1e-20
        length=np.where(flat,np.where((f0>=lo)&(f0<=hi),np.maximum(0.,d-a),0.),length)
        length=np.where(d>a,length,0.)
        per=length.sum(axis=1)
        ww=weights[start:start+512];total+=float(ww@per);geom+=float(ww@(zhi[start:start+512]-zlo[start:start+512]))
        segments+=int(np.count_nonzero(length));active_rays+=int(np.count_nonzero(per))
        rayvol[start:start+len(per)]=per
    return total,geom,segments,active_rays,rayvol
def calculate(source,tag,nr,na,dz,name,reuse=None,custom_rays=None,quad_scheme='polar_area'):
    setup();start=time.perf_counter();out=ROOT/'results'/name;out.mkdir(exist_ok=False)
    inp=read(ROOT/'config/inspection.json');top=inp['top_mm'];heights=np.array(inp['height_samples_mm']);centers=top+heights
    x,y,w,half=area_rays(nr,na) if custom_rays is None else custom_rays;z=np.linspace(top,centers[-1]+RADIUS,round((centers[-1]+RADIUS-top)/dz)+1)
    with ng.TaskManager():
        t=time.perf_counter();f=AirField(source,tag);load_s=time.perf_counter()-t
        bc=f.norm(np.c_[centers*0,centers*0,centers])
        if reuse:
            base=np.load(reuse,mmap_mode='c');assert base.shape==(len(x),len(z))
            b=base
        else:
            b=np.lib.format.open_memmap(out/'Bnorm_T.npy',mode='w+',dtype=np.float64,shape=(len(x),len(z)))
            for start_ray in range(0,len(x),256):
                end=min(len(x),start_ray+256);z_eval=z.copy();z_eval[0]=top+.002
                pts=np.column_stack([np.repeat(x[start_ray:end],len(z)),np.repeat(y[start_ray:end],len(z)),np.tile(z_eval,end-start_ray)])
                b[start_ray:end]=f.norm(pts).reshape(end-start_ray,len(z))
                if start_ray%2048==0:emit('sample_profiles',case=name,rays_done=end,rays_total=len(x),field_points=f.points,field_s=f.eval_s)
        trace,trace_check=f.air_plane_trace(x,y,top)
        original_trace=np.asarray(b[:,0]).copy();b[:,0]=trace
        np.savez_compressed(out/'air_plane_trace.npz',trace_T=trace,prior_trace_T=original_trace)
        if not reuse:b.flush()
    t=time.perf_counter();rows=[];lengths=[]
    variants=[('fine',b,z,w,half,nr,na,dz)]
    if len(z)%2==1:variants.append(('axial_coarser',b[:,::2],z[::2],w,half,nr,na,2*dz))
    if custom_rays is None and na%2==0:variants.append(('angular_coarser',b.reshape(nr,na,-1)[:,::2,:].reshape(-1,len(z)),z,2*w.reshape(nr,na)[:,::2].ravel(),half.reshape(nr,na)[:,::2].ravel(),nr,na//2,dz))
    for label,bv,zv,wv,hv,nrv,nav,dzv in variants:
        for k,(h,cz,cb) in enumerate(zip(heights,centers,bc)):
            vol,geom,seg,ray,L=integrate_profiles(bv,zv,wv,hv,cz,cb,top)
            row={'height_above_top_mm':float(h),'absolute_z_mm':float(cz),'center_B_mT':float(cb*1000),'center_frequency_kHz':float(cb*GAMMA_HZ_PER_T/1000),'band_half_width_mT':HALF_B_T*1000,'lower_B_mT':float(max(0.,cb-HALF_B_T)*1000),'upper_B_mT':float((cb+HALF_B_T)*1000),'band_includes_zero':bool(cb<=HALF_B_T),'band_volume_cm3':vol/1000,'available_geometric_volume_cm3':geometric_volume(h)/1000,'quadrature_geometric_volume_cm3':geom/1000,'band_fraction_of_available':vol/geometric_volume(h),'active_intervals':seg,'active_rays':ray,'nr':nrv,'na':nav,'dz_mm':dzv,'solution_tag':tag,'variant':label}
            rows.append(row)
            if label=='fine':lengths.append(L)
        csvwrite(out/(label+'.csv'),[r for r in rows if r['variant']==label])
        emit('integration_variant_complete',case=name,variant=label,points=22)
    np.savez_compressed(out/'quadrature_and_lengths.npz',x_mm=x,y_mm=y,area_weights_mm2=w,half_chord_mm=half,z_mm=z,heights_mm=heights,in_band_lengths_mm=np.array(lengths))
    memory=psutil.Process().memory_info()
    result={'source':str(source),'tag':tag,'nr':nr,'na':na,'dz_mm':dz,'points_sampled':f.points,'load_s':load_s,'field_evaluation_s':f.eval_s,'integration_s':time.perf_counter()-t,'total_s':time.perf_counter()-start,'peak_private_bytes':memory.peak_pagefile,'threads':1,'BLAS_threads':1,'priority':'BELOW_NORMAL','no_forward_resolve':True,'domain':'sphere R15mm about(0,0,27+h), intersect z>=27mm','volume_definition':'all in-band air including disconnected pockets','lower_plane_air_trace_offset_mm':1e-4,'integration_method':'area Gauss-Legendre in squared radius, uniform azimuth, exact clipped piecewise-linear vertical intervals','rows':rows}
    result['quadrature_scheme']=quad_scheme
    result['air_trace_validation']=trace_check
    result['lower_plane_air_trace_offset_mm']=None
    result['lower_plane_air_trace_method']='linear air-side extrapolation from +0.002 and +0.004 mm; material checked for all rays'
    result['reused_profile_path']=str(reuse) if reuse else None
    if custom_rays is not None:result['integration_method']='piecewise Gauss in x, Gauss in y disk chord, exact clipped piecewise-linear vertical band intervals'
    dump(out/'summary.json',result);emit('case_complete',case=name,total_s=result['total_s'],volume_range_cm3=[min(r['band_volume_cm3'] for r in rows if r['variant']=='fine'),max(r['band_volume_cm3'] for r in rows if r['variant']=='fine')])
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument('--tag',default='same_mesh_p4_L480');p.add_argument('--nr',type=int,default=32);p.add_argument('--na',type=int,default=96);p.add_argument('--dz',type=float,default=.5);p.add_argument('--name',required=True);a=p.parse_args()
    inp=read(ROOT/'config/inspection.json');calculate(inp['source'],a.tag,a.nr,a.na,a.dz,a.name)
if __name__=='__main__':main()
