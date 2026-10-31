"""Serial real-worker protocol validation; dry-run unless --execute is supplied.

Runs one cold full-size field and two exact two-RHS gradients with one NGSolve
thread and BLAS1. Parent must schedule this without any numerical job overlap.
Each candidate is new; the first field is frozen after graceful worker close.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import uuid

for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'

import numpy as np
import psutil
from gpu_search import R,prepare_field,selected_setup
from persistent_worker import PROTOCOL,PersistentWorker,atomic_json


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def graceful_close(worker):
    pid=worker.process.pid;session=worker.session
    worker.close()
    receipt=read(session/'receipts'/f'{worker.sequence:06d}.json')
    assert receipt['mode']=='close' and receipt['complete']
    assert worker.process.returncode==0 and not psutil.pid_exists(pid)
    return dict(pid=pid,returncode=worker.process.returncode,close_receipt=str(session/'receipts'/f'{worker.sequence:06d}.json'),
                child_reaped=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--tag',default=time.strftime('%Y%m%dT%H%M%S')+'_'+uuid.uuid4().hex[:6])
    args=parser.parse_args()
    if not args.tag or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.tag):
        raise ValueError('Tag must be a simple unique filename component')
    spec=copy.deepcopy(read(R/'config/experiment.json'))
    spec.update(worker_threads=1,maximum_concurrent_workers=1,BLAS_threads=1)
    if selected_setup(spec)!='gpu-assembly' or selected_setup(spec,'gradient')!='gpu-assembly':
        raise ValueError('This validation requires explicit gpu-assembly for both solves')
    template=read(R/'config/geometry_template.json');x=spec['initial_x_rad']
    folders={key:R/'results'/f'protocol_{args.tag}_{key}' for key in ('retained','reload','negative')}
    output=R/'validation'/f'persistent_protocol_{args.tag}.json'
    plan=dict(execute=args.execute,folders={k:str(v) for k,v in folders.items()},output=str(output),
              numerical_work='One cold field; one retained exact adjoint; one reloaded exact adjoint',
              threads=1,BLAS_threads=1,serial=True,no_benchmark_overlap=True,
              guards={key:spec[key] for key in ('evaluation_timeout_s','max_worker_RSS_gib','memory_reserve_gib','memory_before_eval_gib')})
    print(json.dumps(plan,indent=2))
    if not args.execute:return
    if any(p.exists() for p in (*folders.values(),output)):
        raise FileExistsError('Protocol validation requires unique output paths')
    if psutil.virtual_memory().available<spec['memory_before_eval_gib']*2**30:
        raise RuntimeError('Original pre-evaluation memory guard')
    report=dict(plan,complete=False,checks={},source_code_manifest=None)
    atomic_json(output,report);active=None
    try:
        prepare_field(folders['retained'],x,spec,template)
        report['source_code_manifest']=read(folders['retained']/'worker_code_manifest.json')
        active=PersistentWorker(folders['retained'],spec)
        field_seconds,field_peak=active.run('field')
        assert not (folders['retained']/'gradient.json').exists()
        assert not (folders['retained']/'results/gradient').exists()
        field=read(folders['retained']/'fit_result.json')
        assert field['nonlinear_residual']<1e-12 and field['retained_for_on_demand_gradient']
        first_receipt=read(active.session/'receipts/000001.json')
        assert first_receipt['retained_field'] and not first_receipt['shared_context_used']
        adjoint_seconds,adjoint_peak=active.run('gradient')
        shared=read(folders['retained']/'gradient.json')
        assert shared['complete'] and shared['shared_context']['reused']
        assert shared['shared_context']['exact_tangent_refreshed'] and shared['shared_context']['preconditioner_numeric_refreshed']
        assert not shared['shared_context']['stale_forward_tangent_used']
        delta=shared['setup_numeric_deltas']
        assert delta['gpu_coarse']['analysis_calls']==0,delta
        assert delta['gpu_coarse']['factor_calls']==1 and delta['gpu_coarse']['refactor_calls']==1,delta
        assert delta['cache']['graph_builds']==0 and delta['cache']['graph_reuses']==1,delta
        assert delta['cache']['cold_builds']==0 and delta['cache']['refactors']==1,delta
        shutdown=graceful_close(active);active=None
        report['checks']['retained']=dict(passed=True,on_demand=True,field_diagnostic_seconds=field_seconds,
            adjoint_diagnostic_seconds=adjoint_seconds,peak_RSS_bytes=max(field_peak,adjoint_peak),
            shared_context=shared['shared_context'],setup_numeric_deltas=delta,shutdown=shutdown)
        atomic_json(output,report)

        # The closed first worker's state is now immutable evidence. Prepare a
        # different candidate with identical code/config, then copy saved state.
        prepare_field(folders['reload'],x,spec,template)
        state=folders['reload']/'results/field';state.mkdir(exist_ok=False)
        frozen=folders['retained']/'results/field'
        copied={}
        for name in ('mesh.vol','potential.sol','ROI.npz','result.json'):
            before=sha(frozen/name);shutil.copy2(frozen/name,state/name)
            assert sha(state/name)==before==sha(frozen/name)
            copied[name]=before
        copied_fit=copy.deepcopy(field);copied_fit['source_folder']=str(folders['reload'])
        copied_fit['retained_for_on_demand_gradient']=False
        copied_fit['protocol_test_source_field']=str(folders['retained'])
        atomic_json(folders['reload']/'fit_result.json',copied_fit)
        active=PersistentWorker(folders['reload'],spec)
        reload_seconds,reload_peak=active.run('gradient')
        reloaded=read(folders['reload']/'gradient.json')
        assert reloaded['complete'] and not reloaded['shared_context']['reused']
        assert reloaded['shared_context']['reason']=='saved_state_reload'
        assert reloaded['shared_context']['exact_tangent_refreshed']
        agreement={}
        for key,first in shared['gradients_per_radian'].items():
            a=np.asarray(first);b=np.asarray(reloaded['gradients_per_radian'][key])
            absolute=float(np.max(np.abs(a-b)));relative=float(np.linalg.norm(a-b)/max(np.linalg.norm(a),1e-300))
            assert absolute<1e-8 and relative<1e-8,(key,absolute,relative)
            agreement[key]=dict(max_absolute_difference=absolute,relative_l2_difference=relative)
        shutdown=graceful_close(active);active=None
        report['checks']['reload']=dict(passed=True,copied_state_sha256=copied,gradient_agreement=agreement,
            shared_context=reloaded['shared_context'],diagnostic_seconds=reload_seconds,peak_RSS_bytes=reload_peak,shutdown=shutdown)
        atomic_json(output,report)

        # Separate disposable prepared candidate: mutate only its request, then
        # bypass the client precheck to exercise the server's identity rejection.
        prepare_field(folders['negative'],x,spec,template)
        active=PersistentWorker(folders['negative'],spec)
        request=read(folders['negative']/'request.json');request['protocol_negative_test_nonce']='changed_after_ready'
        atomic_json(folders['negative']/'request.json',request)
        command=dict(protocol=PROTOCOL,session=active.session_id,identity=active.identity,sequence=1,mode='gradient')
        atomic_json(active.session/'commands/000001.json',command)
        active.process.wait(timeout=30)
        fatal=read(active.session/'fatal.json')
        assert active.process.returncode!=0 and 'identity mismatch' in fatal['error']
        assert not (folders['negative']/'results/gradient').exists()
        assert not (folders['negative']/'gradient.json').exists()
        pid=active.process.pid;active.abort();active=None
        assert not psutil.pid_exists(pid)
        report['checks']['negative_configuration']=dict(passed=True,fail_closed_before_numerics=True,child_reaped=True)
        report['complete']=True;atomic_json(output,report)
        print(json.dumps(dict(complete=True,output=str(output)),indent=2))
    except BaseException as exc:
        import traceback
        report['error']=repr(exc);report['traceback']=traceback.format_exc();atomic_json(output,report)
        raise
    finally:
        if active is not None:active.abort()


if __name__=='__main__':main()
