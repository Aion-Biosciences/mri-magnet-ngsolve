"""NGSolve-native evaluation with reusable point locations, not cached field values.

Coordinates, density, element choice and native CoefficientFunction evaluation
are unchanged. A prepared plan owns its mesh to keep mapped points valid.
The caller must change geometry_revision after any mesh/geometry/deformation
change; a new mesh object always has a distinct cache key.
No raw mesh pointers are persisted to disk.
"""
from dataclasses import dataclass
from collections import OrderedDict
from contextlib import contextmanager
import hashlib,time
import numpy as np
import ngsolve as ng

@contextmanager
def evaluation_threads(count, task_manager=True):
    previous=ng.GetNumThreads()
    ng.SetNumThreads(count)
    try:
        if task_manager:
            with ng.TaskManager():yield
        else:yield
    finally:ng.SetNumThreads(previous)

@dataclass
class PreparedPoints:
    mesh: object
    geometry_revision: str
    shape: tuple
    chunks: list
    bytes: int
    points: int

class PointLocationCache:
    def __init__(self, max_bytes=512*1024**2, batch_size=250000):
        if batch_size<=0 or max_bytes<=0:raise ValueError('Positive limits required')
        self.max_bytes=max_bytes;self.batch_size=batch_size
        self.entries=OrderedDict();self.bytes=0
        self.reset_statistics()
    def reset_statistics(self):
        self.stats=dict(hits=0,misses=0,points_located=0,points_evaluated=0,
                        coordinate_key_s=0.,point_location_s=0.,field_evaluation_s=0.)
    def clear(self):
        self.entries.clear();self.bytes=0
    def invalidate_mesh(self,mesh):
        for key in [k for k,p in self.entries.items() if p.mesh is mesh]:
            self.bytes-=self.entries.pop(key).bytes
    def prepare(self,mesh,coordinates,geometry_revision,unit_scale=1.):
        if len(coordinates)!=mesh.dim:raise ValueError('Coordinate dimension must match mesh')
        if not geometry_revision:raise ValueError('Explicit geometry revision required')
        t=time.perf_counter()
        arrays=np.broadcast_arrays(*[np.asarray(a,dtype=np.float64) for a in coordinates])
        shape=arrays[0].shape;flat=[np.ascontiguousarray(a).ravel() for a in arrays]
        digest=hashlib.sha256()
        for a in flat:digest.update(memoryview(a))
        key=(id(mesh),str(geometry_revision),shape,float(unit_scale),digest.digest())
        self.stats['coordinate_key_s']+=time.perf_counter()-t
        if key in self.entries:
            self.stats['hits']+=1;self.entries.move_to_end(key);return self.entries[key]
        self.stats['misses']+=1;t=time.perf_counter()
        chunks=[]
        for k in range(0,len(flat[0]),self.batch_size):
            # This is exactly the original native mesh(...array...) lookup.
            chunks.append(mesh(*[a[k:k+self.batch_size]*unit_scale for a in flat]))
        plan=PreparedPoints(mesh,str(geometry_revision),shape,chunks,
            sum(q.nbytes for q in chunks),len(flat[0]))
        self.stats['point_location_s']+=time.perf_counter()-t
        self.stats['points_located']+=plan.points
        if plan.bytes<=self.max_bytes:
            while self.entries and self.bytes+plan.bytes>self.max_bytes:
                _,old=self.entries.popitem(last=False);self.bytes-=old.bytes
            self.entries[key]=plan;self.bytes+=plan.bytes
        return plan
    def evaluate_prepared(self,cf,plan,mesh,geometry_revision):
        if plan.mesh is not mesh or plan.geometry_revision!=str(geometry_revision):
            raise ValueError('Prepared points belong to a different mesh/revision')
        t=time.perf_counter();dim=cf.dim
        values=np.empty((plan.points,dim));k=0
        for mp in plan.chunks:
            v=np.asarray(cf(mp)).reshape(-1,dim)
            values[k:k+len(v)]=v;k+=len(v)
        self.stats['field_evaluation_s']+=time.perf_counter()-t
        self.stats['points_evaluated']+=plan.points
        return values.reshape(plan.shape+(dim,))
    def evaluate(self,cf,mesh,coordinates,geometry_revision,unit_scale=1.):
        plan=self.prepare(mesh,coordinates,geometry_revision,unit_scale)
        return self.evaluate_prepared(cf,plan,mesh,geometry_revision)

class CachedField:
    """Adapter for the existing planar diagnostic functions.

The cache itself takes mesh.dim coordinates. This adapter intentionally stays
planar; no 3D model or 3D optimization is implemented here.
    """
    def __init__(self,base,cache,geometry_revision):
        self.base=base;self.cache=cache;self.geometry_revision=geometry_revision
        for name in ['mesh','b','g','meta','model','case']:setattr(self,name,getattr(base,name))
    def field(self,x,z):
        return self.cache.evaluate(self.b,self.mesh,(x,z),self.geometry_revision,.001)
    def mag(self,x,z):
        return np.linalg.norm(self.field(x,z),axis=-1)
