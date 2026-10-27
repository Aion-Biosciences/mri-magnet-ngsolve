from cartesian_volume import *
setup()
inp=read(ROOT/'config/inspection.json')
with ng.TaskManager():
    f=AirField(inp['source'])
    names=f.mesh.GetMaterials()
    print('materials',names,flush=True)
    x,y,w,half=cartesian_rays(8,64)
    inds=np.arange(256)
    codes=f.mesh.MaterialCF({n:i for i,n in enumerate(names)},default=-999)
    rows=[]
    for dz in (.0001,.001,.01,.1,.5,1.,5.):
        p=np.c_[x[inds],y[inds],np.full(len(inds),27+dz)]*.001
        vals=np.asarray(codes(f.mesh(p[:,0],p[:,1],p[:,2]))).reshape(-1)
        hist={names[int(i)]:int(np.count_nonzero(vals==i)) for i in np.unique(vals)}
        row={'offset_mm':dz,'histogram':hist,'nonair_points':[]}
        for j in np.flatnonzero(np.array([not names[int(v)].startswith('air') for v in vals]))[:12]:
            row['nonair_points'].append({'xyz_mm':(p[j]*1000).tolist(),'material':names[int(vals[j])]})
        rows.append(row)
        print(json.dumps(row),flush=True)
    dump(ROOT/'validation/air_classification_debug.json',{'rows':rows,'materials':names})
