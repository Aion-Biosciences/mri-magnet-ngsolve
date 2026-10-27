"""Read-only air-field evaluator for the saved depth80 solution. Coordinates in mm."""
import os,time,json,hashlib,csv,datetime
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import numpy as np
import ngsolve as ng
import psutil
ROOT=Path(__file__).resolve().parents[1]
GAMMA_HZ_PER_T=42.577478461e6
HALF_B_T=10000/GAMMA_HZ_PER_T
MU0=4*np.pi*1e-7
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def dump(p,v):
    p=Path(p);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8');os.replace(t,p)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def setup():
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS);ng.SetNumThreads(1)
def emit(stage,**kw):
    r={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'stage':stage,**kw}
    with (ROOT/'logs/progress.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(r)+'\n');f.flush()
    dump(ROOT/'status.json',r);print(json.dumps(r),flush=True)
def csvwrite(p,rows):
    with Path(p).open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
class AirField:
    def __init__(self,source,tag='same_mesh_p4_L480'):
        self.source=Path(source);self.path=self.source/'runs'/tag;self.result=read(self.path/'result.json')
        assert self.result['complete'] and self.result['depth_mm']==80
        self.mesh=ng.Mesh(str(self.path/'mesh.vol'))
        self.fes=ng.H1(self.mesh,order=self.result['order'],dirichlet='outer')
        self.phi=ng.GridFunction(self.fes);self.phi.Load(str(self.path/'potential.sol'))
        self.B=(-MU0*ng.grad(self.phi)).Compile()
        self.points=0;self.eval_s=0.
    def vector(self,pts,chunk=100000):
        pts=np.asarray(pts,float);out=[];t=time.perf_counter()
        for i in range(0,len(pts),chunk):
            p=pts[i:i+chunk]*.001
            out.append(np.asarray(self.B(self.mesh(p[:,0],p[:,1],p[:,2]))).reshape(-1,3))
        self.points+=len(pts);self.eval_s+=time.perf_counter()-t
        return np.concatenate(out)
    def norm(self,p):return np.linalg.norm(self.vector(p),axis=1)
    def air_plane_trace(self,x,y,top):
        # Netgen point-location tolerance can select the magnet side at 0.1 um.
        # Evaluate safely 2 and 4 um above the plane and extrapolate the air trace.
        air=self.mesh.MaterialCF({n:1 if n.startswith('air') else 0 for n in self.mesh.GetMaterials()},default=0)
        values=[]
        for offset in (.002,.004):
            pts=np.c_[x,y,np.full(len(x),top+offset)];p=pts*.001
            hit=np.asarray(air(self.mesh(p[:,0],p[:,1],p[:,2]))).reshape(-1)
            if not np.all(hit==1):raise ValueError(f'Air trace material check failed at {offset} mm: {np.count_nonzero(hit!=1)} points')
            values.append(self.norm(pts))
        trace=2*values[0]-values[1]
        if np.any(trace<0):raise ValueError('Invalid extrapolated magnitude')
        return trace,{'offsets_mm':[.002,.004],'all_points_air':True,'points_per_plane':len(x),'max_extrapolation_correction_T':float(np.max(abs(trace-values[0])))}
