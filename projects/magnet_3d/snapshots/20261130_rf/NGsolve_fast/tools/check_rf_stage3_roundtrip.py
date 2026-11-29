"""Verify saved RF sampling and portable native reload; performs no FEM solve."""
from pathlib import Path
import argparse
import os
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'gui'))
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job')
    args=parser.parse_args()
    import numpy as np
    import ngsolve as ng
    ng.SetNumThreads(1)
    from magnet_gui.jobs import read,write
    from magnet_gui.repository import Repository
    from magnet_gui.rf_device_results import load
    from magnet_gui.rf_device_solver import load_device_state
    run=(ROOT/'runs'/args.job).resolve()
    if run.parent!=(ROOT/'runs').resolve():
        raise ValueError('Expected a workspace run ID')
    report=load(run)
    archive=read(run/'rf_archive.json')
    mounted=Repository(ROOT).bundles.mount(archive['id'])
    if load(mounted)!=report:
        raise AssertionError('Portable report differs')
    state=load_device_state(run/'output/rf_device/native')
    restored=load_device_state(mounted/'output/rf_device/native')
    with np.load(run/'output/rf_device/roi_samples.npz',allow_pickle=False) as samples:
        indices=np.linspace(0,len(samples['points_m'])-1,min(1024,len(samples['points_m'])),dtype=int)
        points=samples['points_m'][indices]
        expected=samples['B1_per_A_T'][indices]
    original=state.sample(points)
    copied=restored.sample(points)
    if not np.allclose(original['B_T'],expected,rtol=1e-13,atol=1e-20):
        raise AssertionError('Stored ROI field differs from native mesh sampling')
    errors={}
    for key in ('B_T','E_V_m','J_A_m2','loss_density_W_m3_per_A2'):
        if not np.array_equal(original[key],copied[key],equal_nan=True):
            raise AssertionError('Portable native field differs: '+key)
        errors[key]=0.
    conductor=read(run/'output/rf_device/field_preview.json').get('conductor_samples',{})
    conductor_points=np.asarray(conductor.get('points_m',[]),float)
    if len(conductor_points):
        in_conductor=state.sample(conductor_points)
        portable_conductor=restored.sample(conductor_points)
        expected_current=np.asarray(conductor['J_A_m2_real'])+1j*np.asarray(conductor['J_A_m2_imag'])
        expected_loss=np.asarray(conductor['loss_W_m3_per_A2'])
        if not np.allclose(in_conductor['J_A_m2'],expected_current,rtol=1e-13,atol=1e-20):
            raise AssertionError('Stored conductor current differs from native sampling')
        if not np.allclose(in_conductor['loss_density_W_m3_per_A2'],expected_loss,rtol=1e-13,atol=1e-20):
            raise AssertionError('Stored conductor loss differs from native sampling')
        for key in ('B_T','E_V_m','J_A_m2','loss_density_W_m3_per_A2'):
            if not np.array_equal(in_conductor[key],portable_conductor[key],equal_nan=True):
                raise AssertionError('Portable conductor field differs: '+key)
    evidence=dict(job=args.job,source_dc=report['source_dc'],sampled_points=len(points),
        stored_ROI_B1_max_absolute_error_T_A=float(np.max(np.abs(original['B_T']-expected))),
        portable_native_max_absolute_errors=errors,conductor_points=len(conductor_points),new_FEM_solves=0,
        sampling_normalization='1 A rms winding terminal current')
    write(run/'validation/native_roundtrip.json',evidence)
    import json
    print(json.dumps(evidence,ensure_ascii=False))


if __name__=='__main__':
    main()
