import json,time
import axisym as a
out=a.BASE/'H17_reevaluation';rows=[]
for boundary,L,h,p in [('finite',3.84,.5,4),('finite',3.84,.25,4),('finite',1.92,.5,4),('femm_kelvin',.12,.5,4),('femm_kelvin',.12,.25,4)]:
    tag=f'H17_eval56_{boundary}_L{L}_h{h}_p{p}';path=a.BASE/'results'/tag/'result.json'
    res=json.loads(path.read_text()) if path.exists() else a.solve('D50_H17_eval56',L=L,h=h,order=p,tol=1e-11,tag=tag,boundary=boundary)
    rows.append(res);(out/'ng_convergence.json').write_text(json.dumps(rows,indent=2))
print('H17 NGSolve complete',flush=True)
