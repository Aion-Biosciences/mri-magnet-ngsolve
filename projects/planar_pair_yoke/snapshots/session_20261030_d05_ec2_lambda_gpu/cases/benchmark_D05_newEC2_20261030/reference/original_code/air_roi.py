"""Exact segment-distance test after mapping an area ellipse to a unit circle."""
import numpy as np
def intersects_ellipse(vertices,z,width=15.,height=3.):
 p=(np.asarray(vertices,float)-[0.,z])/[width/2,height/2]
 inside=False
 for a,b in zip(p,np.roll(p,-1,axis=0)):
  if (a[1]>0)!=(b[1]>0):
   if a[0]+(-a[1])*(b[0]-a[0])/(b[1]-a[1])>0:inside=not inside
  d=b-a;u=np.clip(-a@d/(d@d),0,1)
  if np.linalg.norm(a+u*d)<=1+1e-12:return True
 return inside
def interfering_materials(cfg,z):
 return [s['name'] for s in cfg['layout']['solids'] if intersects_ellipse(s['vertices_mm'],z,cfg['ROI']['width_mm'],cfg['ROI']['thickness_mm'])]
if __name__=='__main__':
 assert intersects_ellipse([[-20,-20],[20,-20],[20,20],[-20,20]],0)
 assert intersects_ellipse([[7,-1],[8,-1],[8,1],[7,1]],0)
 assert not intersects_ellipse([[8,-1],[9,-1],[9,1],[8,1]],0)
 assert intersects_ellipse([[-1,-.1],[1,-.1],[1,.1],[-1,.1]],0)
 print('PASS ellipse material-intersection geometry tests; no FEM')
