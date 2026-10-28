"""Area-quadrature material coverage on the central y0 plane, using exact convex polygons."""
import numpy as np
def material_coverage(points_mm,weights,layout):
 p=np.asarray(points_mm)[:,[0,2]];w=np.asarray(weights);w=w/w.sum();occupied=np.zeros(len(p),dtype=bool);fractions={}
 for solid in layout['solids']:
  vertices=np.asarray(solid['vertices_mm']);inside=np.ones(len(p),dtype=bool)
  for a,b in zip(vertices,np.roll(vertices,-1,axis=0)):
   cross=(b[0]-a[0])*(p[:,1]-a[1])-(b[1]-a[1])*(p[:,0]-a[0]);inside &= cross>=-1e-10
  fractions[solid['name']]=float(w@inside);occupied |= inside
 fraction=float(w@occupied)
 return {'nonair_area_weight_fraction':fraction,'ROI_entirely_air_at_quadrature':fraction==0.,'material_area_weight_fractions':fractions}
