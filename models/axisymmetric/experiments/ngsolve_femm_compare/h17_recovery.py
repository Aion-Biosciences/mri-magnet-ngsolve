"""Native and independent harmonic evaluation, without changing the saved shape."""
import json,time
import numpy as np
import ngsolve as ng
import axisym as a
from recovery import nodes,recover
B=a.BASE;O=B/'H17_reevaluation';REC=O/'recovery';REC.mkdir(exist_ok=True);case=B/'inputs/D50_H17_eval56';H=.017
d=np.genfromtxt(case/'femm_192.csv',names=True,delimiter=',');r=d['r_mm']*.001;z=d['z_mm']*.001;w=d['weight_mm3'].copy();w/=w.sum()
oldcenter=.06673000191989754;oldmet,oldres=a.fit_metrics(d,d['Br_T'],d['Bz_T'],oldcenter,17)
np.savez_compressed(O/'old_native_field.npz',r_mm=d['r_mm'],z_mm=d['z_mm'],weight_mm3=d['weight_mm3'],Br_T=d['Br_T'],Bz_T=d['Bz_T'],Bmag_T=d['Bmag_T'],residual_ppm=oldres)
audit=json.loads((O/'source_audit.json').read_text());cases=[('old_saved_fine',a.Path(audit['old_fine_ans_readonly']),B/'results/H17_eval56_femm_kelvin_L0.12_h0.25_p4')]
cases += [(p.parent.name,p.parent/'model.ans',B/'results/H17_eval56_finite_L3.84_h0.25_p4') for p in sorted((O/'femm').glob('*/result.json'))]
allrows=[];brief=[]
for tag,path,refpath in cases:
    if not (refpath/'result.json').exists():continue
    nd=nodes(path,H,REC/tag);ref=np.load(refpath/'field_192.npz');refm=json.loads((refpath/'result.json').read_text())['metrics']['192']
    native=oldmet if tag=='old_saved_fine' else json.loads((path.parent/'result.json').read_text())['metrics']
    for radius,height in [(.006,.003),(.008,.004),(.01,.006)]:
        for degree in [6,8,10]:
            for weighting in ['u','psi']:
                br,bz,C,info=recover(nd,H,r,z,degree,radius,height,weighting);met,res=a.fit_metrics(d,br,bz,C,17)
                row={'tag':tag,'degree':degree,'R_mm':radius*1000,'Z_mm':height*1000,'weight':weighting,**met,**info,'center_difference_ppm':(C/refm['center_T']-1)*1e6,'residual_difference_rms_ppm':float(np.sqrt(w@(res-ref['residual_ppm'])**2))}
                allrows.append(row)
                if degree==8 and radius==.006 and weighting=='u':
                    np.savez_compressed(REC/tag/'field.npz',Br_T=br,Bz_T=bz,Bmag_T=np.hypot(br,bz),residual_ppm=res);(REC/tag/'result.json').write_text(json.dumps(row,indent=2));brief.append({'tag':tag,'native':native,'recovered':row,'NG':refm});print(tag,native['rms_ppm'],met['rms_ppm'],row['residual_difference_rms_ppm'],flush=True)
    # Test recovery truncation on independent high-order NG potential at identical node coordinates.
    # This is validation only: FEMM fit above never uses NG values.
    mask=(nd[:,0]>.0001)&(nd[:,0]<=.008)&(abs(nd[:,1]-H)<=.004);test=nd[mask][::max(1,mask.sum()//4000)].copy()
    mesh=ng.Mesh(str(refpath/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(refpath/'solution.sol'));test[:,2]=2*np.pi*test[:,0]**2*np.asarray(g(mesh(test[:,0],test[:,1]))).reshape(-1)
    br,bz,C,info=recover(test,H,r,z,degree=8,R=.006,Z=.003,weight='u');met,res=a.fit_metrics(d,br,bz,C,17)
    brief[-1]['NG_potential_recovery_validation']={'metric_ppm':met['rms_ppm'],'residual_difference_rms_ppm':float(np.sqrt(w@(res-ref['residual_ppm'])**2)),'n_nodes':info['n_nodes']}
(O/'recovery_sweep.json').write_text(json.dumps(allrows,indent=2));(O/'comparison_summary.json').write_text(json.dumps({'old_native':oldmet,'cases':brief},indent=2))
