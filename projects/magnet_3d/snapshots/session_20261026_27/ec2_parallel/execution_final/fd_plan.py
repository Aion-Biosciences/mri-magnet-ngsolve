"""Boundary-aware finite-difference plan for the ACTUAL 42 Cartesian source variables.

No PDE solves or optimization are launched. Height changes only sample positions.
All candidates preserve full-domain geometry, material law and fixed main magnets.
"""
import argparse, copy, hashlib, json, math
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def feasible(q):return all(math.hypot(q[j],q[j+21])<=3.0 for j in range(21))
def candidate(q,i,delta):
    x=list(q);x[i]+=delta;return x

def stencil(q,i,h):
    """Second-order central or inward one-sided formula; do not project FD points."""
    for _ in range(20):
        if all(feasible(candidate(q,i,s*h)) for s in [-1,1]):
            return h,[-1,1],[-.5/h,.5/h],'central'
        for sign in [1,-1]:
            if all(feasible(candidate(q,i,sign*s*h)) for s in [1,2]):
                return h,[0,sign,2*sign],[-1.5/(sign*h),2/(sign*h),-.5/(sign*h)],'one_sided'
        h*=.5
    raise ValueError('No feasible coordinate stencil; use a boundary parameterization, not projection')

def apply_components(cfg,q):
    if len(q)!=42 or not all(math.isfinite(v) for v in q) or not feasible(q):raise ValueError('Invalid source vector')
    out=copy.deepcopy(cfg);br=cfg['Br_reference_T']
    for j,p in enumerate(cfg['source_case']['symmetry']['pairs']):
        for key,sign in [('left_index_0based',-1),('right_index_0based',1)]:
            x,z=q[j],sign*q[j+21];strength=math.hypot(x,z)
            out['magnets'][f'mag_inner_{p[key]}']={
                'angle_deg':math.degrees(math.atan2(z,x)), 'strength':strength,
                'direction_xyz':[x/strength,0,z/strength] if strength else [1,0,0],
                'Br_xyz_T':[br*x,0,br*z]}
    return out

def make_plan(cfg,best,steps):
    q=best['components_xz'];assert len(q)==42 and feasible(q)
    plan={'status':'generated_not_solved','base_components':q,'base_height_mm':best['z_mm'],
          'variables':['qx_'+str(j+1) for j in range(21)]+['qz_'+str(j+1) for j in range(21)],
          'height_variable':'y42=z_mm/10; derivative by re-evaluating same field, no extra PDE',
          'objective':'maximize stationary-branch height; CV is diagnostic only',
          'constraint_3d':'pending selection; record raw gx,gy,gz and point-step sensitivity',
          'point_half_steps_mm':[.025,.05,.1,.2],
          'cold_warm_protocol':'First cold batch; warm validation must load the SAME converged base state for every candidate and retain zero-source normalization',
          'boundary_policy':'second-order feasible stencils without projection; match exact task list across P x T',
          'mesh_sha256':hashlib.sha256((ROOT/'case/runs/reference_mesh/mesh.vol').read_bytes()).hexdigest(),
          'batches':[]}
    for requested_h in steps:
        jobs=[];derivatives=[]
        for i in range(42):
            h,offsets,weights,method=stencil(q,i,requested_h);ids=[]
            for k in offsets:
                if k==0:ids.append('base');continue
                name=f'v{i:02d}_{k:+d}';qq=candidate(q,i,k*h)
                jobs.append({'id':name,'variable':i,'delta':k*h,'components':qq});ids.append(name)
            derivatives.append({'variable':i,'h':h,'method':method,'job_ids':ids,'weights':weights})
        plan['batches'].append({'requested_h':requested_h,'jobs':jobs,'derivatives':derivatives,'PDE_jobs':len(jobs),'baseline_shared':True})
    return plan

def main():
    p=argparse.ArgumentParser();p.add_argument('--emit-candidate',nargs=3,metavar=('STEP_INDEX','JOB_ID','OUTPUT'))
    a=p.parse_args();cfg=load(ROOT/'case/config/case3d.json');best=load(ROOT/'case/inputs_2d/best.json')
    plan=make_plan(cfg,best,[1e-3,3e-4,1e-4])
    if a.emit_candidate:
        step,jobid,out=a.emit_candidate;job=next(j for j in plan['batches'][int(step)]['jobs'] if j['id']==jobid)
        dst=Path(out)
        if dst.exists():raise FileExistsError(dst)
        dst.write_text(json.dumps(apply_components(cfg,job['components']),indent=2)+'\n',encoding='utf8')
    else:
        (ROOT/'fd_plan.json').write_text(json.dumps(plan,indent=2)+'\n',encoding='utf8')
        print(json.dumps({'steps':[b['requested_h'] for b in plan['batches']],'PDE_jobs_each':[b['PDE_jobs'] for b in plan['batches']],'executed':False}))

if __name__=='__main__':main()
