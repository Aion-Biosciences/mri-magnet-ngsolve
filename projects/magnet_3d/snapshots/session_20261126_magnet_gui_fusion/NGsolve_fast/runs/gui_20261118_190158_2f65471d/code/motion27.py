"""Rigid inner shape velocities. All outer/yoke velocities exactly zero."""
import numpy as np
def prescribed(cfg,name,xyz,j):
    p=np.asarray(xyz,float)[:,[0,2]]*1000;out=np.zeros_like(p);m=cfg['magnets'].get(name,{})
    if m.get('inner_variable')==j:
        d=next(v for v in cfg['layout']['solids'] if v['name']==name)
        r=p-d['center_xz_mm'];out=d['rotation_sign']*np.c_[-r[:,1],r[:,0]]
    return out*.001
