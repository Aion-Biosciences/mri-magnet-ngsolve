"""GPU ownership/failure gates, plus explicitly enabled tiny device tests.

RF_RUN_GPU_TESTS=1 enables actual cuDSS/WSL checks; ordinary test runs do not
start GPU processes. Representative FEM comparisons are recorded separately.
"""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from magnet_gui import rf_cudss_worker as worker
from magnet_gui import rf_gpu_backend as bridge


NONCE = 'a'*32
IDENTITY = dict(pid=97531, start_ticks=1234, linux_boot_id='kernel-one', process_state='S')


def ownership():
    directory=Path('/owned/run/rf_gpu')/NONCE
    request=dict(nonce=NONCE,worker_sha256='sha',worker_linux_path='/owned/code/rf_cudss_worker.py')
    status=dict(nonce=NONCE,worker_sha256='sha',**IDENTITY)
    return directory,request,status


def test_live_identity_requires_matching_command_and_nonce(monkeypatch):
    directory,request,status=ownership()
    monkeypatch.setattr(worker,'linux_identity',lambda pid:dict(IDENTITY))
    command=['python','-B',request['worker_linux_path'],'--serve',str(directory),'--nonce',NONCE]
    monkeypatch.setattr(Path,'read_bytes',lambda p:'\0'.join(command).encode())
    assert worker.owns_process(directory,request,status)
    status['nonce']='b'*32
    with pytest.raises(ValueError,match='ownership mismatch'):
        worker.owns_process(directory,request,status)


@pytest.mark.parametrize('identity',[
    None,dict(IDENTITY,process_state='Z'),dict(IDENTITY,start_ticks=9999),
    dict(IDENTITY,linux_boot_id='new-kernel'),
])
def test_absent_or_reused_pid_is_never_owned(monkeypatch,identity):
    directory,request,status=ownership()
    monkeypatch.setattr(worker,'linux_identity',lambda pid:identity)
    assert not worker.owns_process(directory,request,status)


def test_empty_cmdline_during_exit_is_rechecked_before_signalling(monkeypatch):
    directory,request,status=ownership()
    states=iter([dict(IDENTITY),dict(IDENTITY),None])
    monkeypatch.setattr(worker,'linux_identity',lambda pid:next(states))
    monkeypatch.setattr(Path,'read_bytes',lambda p:b'')
    monkeypatch.setattr(worker.time,'sleep',lambda seconds:None)
    assert not worker.owns_process(directory,request,status)


def test_different_live_process_is_rejected_without_signal(monkeypatch):
    directory,request,status=ownership()
    monkeypatch.setattr(worker,'linux_identity',lambda pid:dict(IDENTITY))
    monkeypatch.setattr(Path,'read_bytes',lambda p:b'python\0unrelated.py\0')
    monkeypatch.setattr(worker.time,'sleep',lambda seconds:None)
    with pytest.raises(ValueError,match='command line does not match'):
        worker.owns_process(directory,request,status)


def test_reused_pid_cleanup_confirms_old_process_absent_without_kill(tmp_path,monkeypatch):
    directory,request,status=ownership()
    monkeypatch.setattr(worker,'validate_directory',lambda d,n:(tmp_path,request))
    monkeypatch.setattr(worker,'read_json',lambda path:status)
    monkeypatch.setattr(worker,'linux_identity',lambda pid:dict(IDENTITY,start_ticks=9999))
    monkeypatch.setattr(worker.os,'kill',lambda *args:pytest.fail('Replacement PID must never receive a signal'))
    assert worker.terminate_owned(tmp_path,NONCE)['stopped'] is True


def test_missing_worker_identity_does_not_falsely_prove_exit(tmp_path,monkeypatch):
    _,request,_=ownership()
    monkeypatch.setattr(worker,'validate_directory',lambda d,n:(tmp_path,request))
    result=worker.terminate_owned(tmp_path,NONCE)
    assert result==dict(stopped=False,reason='service_identity_not_written')


def test_modified_worker_snapshot_cannot_be_used_for_cleanup(tmp_path):
    directory=tmp_path/'rf_gpu'/NONCE;directory.mkdir(parents=True)
    program=tmp_path/'worker.py';program.write_text('changed')
    request=dict(nonce=NONCE,worker_windows_path=str(program),worker_sha256='obsolete')
    (directory/'request.json').write_text(json.dumps(request))
    with pytest.raises(ValueError,match='snapshot hash mismatch'):
        bridge._terminate_one(directory)


def test_matching_exit_proof_is_idempotent_and_preparing_is_ignored(tmp_path,monkeypatch):
    directory=tmp_path/'rf_gpu'/NONCE;directory.mkdir(parents=True)
    (directory.parent/('.preparing_'+'b'*32)).mkdir()
    request=dict(nonce=NONCE,worker_sha256='same')
    (directory/'request.json').write_text(json.dumps(request))
    (directory/'exit_verified.json').write_text(json.dumps(dict(request,stopped=True)))
    monkeypatch.setattr(bridge,'_terminate_one',lambda *a,**k:pytest.fail('Already reaped service need not launch WSL'))
    assert bridge.terminate_gpu_bridges(tmp_path)


@pytest.mark.parametrize('array',[np.zeros((0,0)),np.zeros((2,3)),np.array([[np.nan]])])
def test_bad_matrix_refused_before_any_subprocess(array,monkeypatch):
    monkeypatch.setattr(bridge.subprocess,'Popen',lambda *a,**k:pytest.fail('Invalid matrix may not launch WSL'))
    with pytest.raises(ValueError,match='finite nonempty square'):
        bridge.WSLFactorization(csr_matrix(array))


@pytest.mark.skipif(os.name!='nt',reason='Windows process-launch failure branch')
def test_failed_launcher_is_recorded_as_never_started(tmp_path,monkeypatch):
    root=Path(__file__).resolve().parents[2]
    monkeypatch.setenv('RF_WORKSPACE_ROOT',str(root))
    def refuse(*args,**kwargs):raise OSError('No WSL executable')
    monkeypatch.setattr(bridge.subprocess,'Popen',refuse)
    with pytest.raises(OSError,match='No WSL executable'):
        bridge.WSLFactorization(csr_matrix(np.eye(2)),work_directory=tmp_path)
    directories=[p for p in (tmp_path/'rf_gpu').iterdir() if len(p.name)==32]
    assert len(directories)==1
    proof=json.loads((directories[0]/'exit_verified.json').read_text())
    assert proof['stopped'] and proof['reason']=='launcher_not_started'
    assert bridge.terminate_gpu_bridges(tmp_path)


def test_native_library_fingerprint_detects_same_size_replacement(tmp_path):
    library=tmp_path/'libcudss.so';library.write_bytes(b'original')
    original=worker.file_fingerprint(library)
    library.write_bytes(b'replaced')
    replacement=worker.file_fingerprint(library)
    assert original['bytes']==replacement['bytes']
    assert original['sha256']!=replacement['sha256']


def test_gpu_runtime_probe_is_stable_without_loading_cuda_or_ngsolve(tmp_path,monkeypatch):
    cudss=tmp_path/'libcudss.so';cudss.write_bytes(b'cuDSS')
    cuda=tmp_path/'nvidia/cuda_runtime/lib';cuda.mkdir(parents=True)
    (cuda/'libcudart.so.12').write_bytes(b'CUDA')
    monkeypatch.setenv('RF_CUDSS_LIBRARY',str(cudss))
    monkeypatch.setattr(worker.site,'getsitepackages',lambda:[str(tmp_path)])
    monkeypatch.setattr(worker.importlib.metadata,'version',lambda name:'package-version')
    monkeypatch.setattr(worker.subprocess,'run',lambda *a,**k:SimpleNamespace(stdout='driver, GPU\ndriver, GPU\n'))
    monkeypatch.setattr(worker.ct,'CDLL',lambda *a,**k:pytest.fail('Provenance may not initialize native CUDA libraries'))
    first=worker.runtime_fingerprint();second=worker.runtime_fingerprint()
    assert first==second
    assert not first['cuda_context_created'] and not first['ngsolve_imported']
    assert len(first['driver_devices'])==2
    assert first['cudss']['sha256']==hashlib.sha256(b'cuDSS').hexdigest()
    assert any(row['sha256']==hashlib.sha256(b'CUDA').hexdigest() for row in first['native_libraries'])


@pytest.mark.skipif(os.name!='nt',reason='Windows bridge metadata wrapper')
def test_windows_runtime_probe_records_environment_and_launcher_without_service(tmp_path,monkeypatch):
    root=Path(__file__).resolve().parents[2]
    monkeypatch.setenv('RF_WORKSPACE_ROOT',str(root))
    command=[]
    response=dict(format='rf-gpu-runtime/1.0',native_libraries=[dict(path='/lib/test',sha256='a'*64)])
    def probe(args,**kwargs):
        command.extend(args)
        return SimpleNamespace(returncode=0,stdout=bridge.PREFIX+json.dumps(response),stderr='')
    monkeypatch.setattr(bridge.subprocess,'run',probe)
    record=bridge.runtime_fingerprint(tmp_path)
    assert '--runtime-fingerprint' in command and '--serve' not in command
    assert record['bridge']['environment_path']==bridge.DEFAULT_WSL_ENV
    assert record['bridge']['launcher_sha256']==hashlib.sha256((root/'acceleration/linux_python.sh').read_bytes()).hexdigest()
    assert not (tmp_path/'rf_gpu').exists()


@pytest.mark.skipif(os.environ.get('RF_RUN_GPU_TESTS')!='1',reason='Explicit tiny real GPU test')
@pytest.mark.parametrize('dense',[
    [[2+1j,3-2j],[.2j,4-1j]],
    [[0,1+1j],[1+1j,0]],
    [[3.,-1.],[-1.,2.]],
])
def test_real_cudss_general_complex_and_indefinite_same_csr(tmp_path,monkeypatch,dense):
    root=Path(__file__).resolve().parents[2]
    monkeypatch.setenv('RF_WORKSPACE_ROOT',str(root))
    matrix=csr_matrix(np.asarray(dense,dtype=np.complex128))
    rhs=np.array([2+3j,5-1j],dtype=np.complex128)
    with bridge.factorize(matrix,work_directory=tmp_path,threads=1) as factor:
        first=factor.solve(rhs);second=factor.solve(2*rhs)
        assert np.linalg.norm(matrix@first-rhs)/np.linalg.norm(rhs)<1e-12
        assert np.allclose(first,np.linalg.solve(matrix.toarray(),rhs),rtol=1e-12,atol=1e-14)
        assert np.allclose(second,2*first,rtol=1e-12,atol=1e-14)
        assert factor.report['rhs_solves']==2
        assert not factor.report['cpu_numeric_fallback']
        assert not factor.report['fp64_emulation']
        assert not factor.report['downcast_factors']
    assert bridge.terminate_gpu_bridges(tmp_path)
