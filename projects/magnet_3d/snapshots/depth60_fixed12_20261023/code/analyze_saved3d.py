"""Denser weighted ROI/depth diagnostics and comparison to original 2D cold solution."""
import time,json,argparse,sys,csv
import numpy as np
from scipy.integrate import simpson
import ngsolve as ng
import psutil
from load_saved import SavedField,ROOT
from postprocess3d import quadrature,stats
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',required=True);args=ap.parse_args();out=ROOT/'results'/('diagnostics_'+args.tag);out.mkdir(exist_ok=False)
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS);ng.SetNumThreads(8);start=time.perf_counter();timing={}
    with ng.TaskManager():
        t=time.perf_counter();f=SavedField(args.tag);timing['load_s']=time.perf_counter()-t
        center=f.values([[0,0,18]])[0];bc=np.linalg.norm(center)
        x,z,w=quadrature(30,144);nq=len(w);a=np.linspace(0,2*np.pi,144,endpoint=False)
        xx=np.r_[x,5*np.cos(a)];zz=np.r_[z,18+np.sin(a)];ww=np.r_[w,np.zeros(144)]
        ys=np.linspace(-30,30,121);sections=[];moments=[];centralB=None
        t=time.perf_counter()
        for y in ys:
            B=f.values(np.c_[xx,np.full_like(xx,y),zz]);b=np.linalg.norm(B,axis=1);s=stats(B,ww,center);s['y_mm']=float(y);sections.append(s)
            moments.append([float(ww@b),float(ww@(b*b)),float(ww@((b/bc-1)**2)),s['proton_5kHz_volume_fraction']])
            if y==0:centralB=B[:nq]
        axis=f.values(np.c_[np.zeros_like(ys),ys,np.full_like(ys,18.)]);moments=np.asarray(moments)
        timing['ROI_depth_evaluation_s']=time.perf_counter()-t
        volume=[]
        for L in [2,5,10,15,20,30,40,50,60]:
            sel=abs(ys)<=L/2
            integrals=simpson(moments[sel],x=ys[sel],axis=0)/L
            coarse=simpson(moments[sel][::2],x=ys[sel][::2],axis=0)/(ys[sel][::2][-1]-ys[sel][::2][0])
            mean=integrals[0];var=integrals[1]-mean*mean;assert var>0
            rms=np.sqrt(var)/mean*1e6
            crms=np.sqrt(max(0,coarse[1]-coarse[0]**2))/coarse[0]*1e6
            ss=[sections[k] for k in np.where(sel)[0]]
            volume.append({'length_mm':L,'mean_mT':mean*1000,'CV_ppm':float(rms),'fixed_center_RMS_ppm':float(np.sqrt(integrals[2])*1e6),
            'fixed_center_max_abs_ppm_sampled':max(s['fixed_center_max_abs_ppm_sampled'] for s in ss),
            'p2p_fixed_center_ppm_sampled':max(s['fixed_center_max_ppm_sampled'] for s in ss)-min(s['fixed_center_min_ppm_sampled'] for s in ss),
            'band_fraction':float(integrals[3]),'band_volume_mm3':float(integrals[3]*L*5*np.pi),
            'half_depth_density_CV_change_ppm':float(crms-rms),'half_depth_density_band_volume_change_mm3':float((coarse[3]-integrals[3])*L*5*np.pi),
            'By_max_mT_sampled':max(s['By_max_abs_T_sampled'] for s in ss)*1000,
            'angle_max_deg_sampled':max(s['angle_from_fixed_center_max_deg_sampled'] for s in ss)})
        thresholds=[1000,2500,5000,10000,20000,50000,5000/42.57747892e6/bc*1e6]
        limits=[];axis_delta=abs(np.linalg.norm(axis,axis=1)/bc-1)*1e6
        for threshold in thresholds:
            whole=None;line=None
            for half in np.arange(0,30.01,.5):
                ids=np.where(abs(ys)<=half)[0]
                if max(sections[i]['fixed_center_max_abs_ppm_sampled'] for i in ids)<=threshold:whole=2*half
                else:break
            for half in np.arange(0,30.01,.5):
                if axis_delta[abs(ys)<=half].max()<=threshold:line=2*half
                else:break
            limits.append({'tolerance_fixed_center_ppm':float(threshold),'full_ellipse_supported_length_mm':whole,'centerline_supported_length_mm':line,'scope':'Sampled centered interval, 0.5 mm half-length increments. None means central cross-section already violates; no user pass threshold is assumed.'})
        # Exact same x-z quadrature in original independent cold planar solution.
        t=time.perf_counter();src=ROOT/'inputs_2d/final_cold'
        m2=ng.Mesh(str(src/'mesh.vol'));fes2=ng.H1(m2,order=3,dirichlet='outer');u2=ng.GridFunction(fes2);u2.Load(str(src/'solution.sol'))
        b2=ng.CF((-ng.grad(u2)[1],ng.grad(u2)[0]));old=np.asarray(b2(m2(x*.001,z*.001))).reshape(-1,2)
        c2=np.array(b2(m2(0,.018)));old3=np.c_[old[:,0],np.zeros(len(old)),old[:,1]];c23=np.array([c2[0],0,c2[1]])
        oldstat=stats(old3,w,c23);newstat=stats(centralB,w,center)
        ob=np.linalg.norm(old3,axis=1);nb=np.linalg.norm(centralB,axis=1)
        oldppm=(ob/(w@ob)-1)*1e6;newppm=(nb/(w@nb)-1)*1e6
        comparison={'2D_center_mT':float(np.linalg.norm(c2)*1000),'3D_center_mT':float(bc*1000),'2D':oldstat,'3D':newstat,
        'center_change_percent':float((bc/np.linalg.norm(c2)-1)*100),'mean_change_percent':float(((w@nb)/(w@ob)-1)*100),
        'area_weighted_mean_normalized_spatial_difference_RMS_ppm':float(np.sqrt(w@((newppm-oldppm)**2))),
        'explanation':'Different physical models: planar infinite depth vs finite depth; not a numerical equivalence test.',
        'original_2D_path':str(src)}
        timing['2D_reference_evaluation_s']=time.perf_counter()-t
        # Closed air box flux diagnostic (sample quadrature, not exact H(div) conservation).
        t=time.perf_counter();g,gw=np.polynomial.legendre.leggauss(28);U,V=np.meshgrid(g*80,g*80,indexing='ij');weights=(np.outer(gw,gw)*.08**2).ravel();flux=0.;absolute=0.
        for ax in range(3):
            other=[i for i in range(3) if i!=ax]
            for sign in [-1,1]:
                pts=np.empty((U.size,3));pts[:,ax]=sign*80;pts[:,other[0]]=U.ravel();pts[:,other[1]]=V.ravel()
                bb=f.values(pts)[:,ax]*sign;flux+=weights@bb;absolute+=weights@abs(bb)
        timing['flux_diagnostic_s']=time.perf_counter()-t
    payload={'tag':args.tag,'center_Bxyz_T':center.tolist(),'central_section':sections[len(ys)//2],'volume_scan':volume,'conditional_lengths':limits,'cross_model_comparison':comparison,
    'flux_box':{'half_side_mm':80,'net_flux_Wb':float(flux),'absolute_flux_Wb':float(absolute),'relative_net_flux':float(abs(flux)/absolute),'note':'Sample quadrature on air box. H1 flux is not locally H(div)-conforming; this is a diagnostic, not a proof.'},
    'quadrature':'30 Gauss r^2 x 144 uniform angles; 121 depth slices at 0.5 mm spacing; composite Simpson. 144 zero-weight ellipse boundary samples added for extrema only.',
    'band_note':'±5 kHz uses proton 42.57747892 MHz/T and fixed 3D center |B|. In-band volume may be disconnected; connected volume not asserted.',
    'timing_s':timing,'total_before_save_s':time.perf_counter()-start}
    (out/'diagnostics.json').write_text(json.dumps(payload,indent=2)+'\n')
    for name,rows in [('depth_profile_refined.csv',sections),('volume_refined.csv',volume),('conditional_lengths.csv',limits)]:
        with (out/name).open('w',newline='') as file:
            wr=csv.DictWriter(file,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
    np.savez_compressed(out/'comparison_arrays.npz',x_mm=x,z_mm=z,weights=w,B2D=old3,B3D=centralB,center2D=c23,center3D=center,y_mm=ys,axis_B=axis)
    print(json.dumps({'tag':args.tag,'central':newstat,'limits':limits,'comparison':{k:v for k,v in comparison.items() if k not in ('2D','3D')},'timing':timing},indent=2))
if __name__=='__main__':main()

