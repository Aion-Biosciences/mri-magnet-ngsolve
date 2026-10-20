"""Diagnose native FEMM interpolation independently of NGSolve fields."""
import json
import numpy as np
import ngsolve as ng
import axisym as a
from recovery import nodes,recover
B=a.BASE;O=B/'candidate_femm';REC=O/'recovery';REC.mkdir(exist_ok=True)
d=np.genfromtxt(B/'inputs/D80_H25_adjoint_candidate/femm_192.csv',names=True,delimiter=',')
r=d['r_mm']*.001;z=d['z_mm']*.001;w=d['weight_mm3'].copy();w/=w.sum();H=.025
refpath=B/'results/D80_H25_candidate_remesh_L3.84_h0.25_p4'
ref=np.load(refpath/'field_192.npz');refm=json.loads((refpath/'result.json').read_text())['metrics']['192']
allrows=[];brief=[]
for resultpath in sorted(O.glob('femm_*/result.json')):
    folder=resultpath.parent;tag=folder.name;native=json.loads(resultpath.read_text());nd=nodes(folder/'model.ans',H,REC/tag)
    f=np.load(folder/'field.npz');assert all(np.array_equal(f[k],d[k]) for k in ['r_mm','z_mm','weight_mm3'])
    dif={key:float(np.sqrt(w@(f[key]-ref[key])**2)) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']}
    for radius,height in [(.006,.003),(.008,.004),(.01,.006)]:
        for degree in [6,8,10]:
            for weighting in ['u','psi']:
                br,bz,C,info=recover(nd,H,r,z,degree,radius,height,weighting);met,res=a.fit_metrics(d,br,bz,C,25)
                row={'tag':tag,'degree':degree,'R_mm':radius*1000,'Z_mm':height*1000,'weight':weighting,**met,**info,'center_difference_ppm':(C/refm['center_T']-1)*1e6,'residual_difference_rms_ppm':float(np.sqrt(w@(res-ref['residual_ppm'])**2))}
                allrows.append(row)
                if degree==6 and radius==.008 and weighting=='u':
                    np.savez_compressed(REC/tag/'field.npz',Br_T=br,Bz_T=bz,Bmag_T=np.hypot(br,bz),residual_ppm=res)
                    (REC/tag/'result.json').write_text(json.dumps(row,indent=2));brief.append({'tag':tag,'native':native,'recovered':row,'NG':refm,'native_minus_NG_weighted_rms':dif})
                    print(tag,native['metrics']['rms_ppm'],met['rms_ppm'],row['residual_difference_rms_ppm'],flush=True)
    # Independent validation only: never use these NG values in the FEMM recovery above.
    mask=(nd[:,0]>.0001)&(nd[:,0]<=.01)&(abs(nd[:,1]-H)<=.006)
    test=nd[mask][::max(1,mask.sum()//5000)].copy()
    mesh=ng.Mesh(str(refpath/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(refpath/'solution.sol'))
    test[:,2]=2*np.pi*test[:,0]**2*np.asarray(g(mesh(test[:,0],test[:,1]))).reshape(-1)
    br,bz,C,info=recover(test,H,r,z,degree=6,R=.008,Z=.004,weight='u');met,res=a.fit_metrics(d,br,bz,C,25)
    brief[-1]['NG_potential_recovery_validation']={'metric_ppm':met['rms_ppm'],'residual_difference_rms_ppm':float(np.sqrt(w@(res-ref['residual_ppm'])**2)),'n_nodes':info['n_nodes']}
(O/'recovery_sweep.json').write_text(json.dumps(allrows,indent=2));(O/'comparison_summary.json').write_text(json.dumps({'cases':brief,'NG_reference':str(refpath),'representative':'degree6 R8mm Z4mm u-weight, fixed before candidate results; all sweep results retained'},indent=2))
