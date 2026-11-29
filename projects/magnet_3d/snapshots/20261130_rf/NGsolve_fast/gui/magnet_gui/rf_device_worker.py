"""Isolated CPU RF pipeline using a hashed DC/design/runtime snapshot."""
from __future__ import annotations

import gc
import math
from pathlib import Path
import sys
import threading
import time
import traceback

if __package__ in (None, ''):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from magnet_gui.jobs import read,write
from magnet_gui.result_bundle import sha_file
from magnet_gui.rf_results import utc,validate_record
from magnet_gui.rf_jobs import process_identity
from magnet_gui.rf_schema import DEFAULT_DEVICE_MAX_WALL_SECONDS, device_wall_time_seconds


def _impedance(report):
    value=report['impedance_ohm']
    return complex(value['real'],value['imag']) if isinstance(value,dict) else complex(*value)


def _check_device_deadline(run, started, max_seconds):
    if (Path(run)/'STOP').exists():
        raise InterruptedError('RF解析を中止しました。')
    if time.monotonic()-started > max_seconds:
        raise TimeoutError(f'RF単発評価の時間上限{max_seconds/60:g}分に達しました。')


def _persist_accepted_frequency(run, frequency_hz, report, *, central_frequency_hz, accepted_count):
    """Append diagnostic proof, never a completed/resumable RF result."""
    from magnet_gui.rf_device_results import _accepted_em
    checked_frequency, _ = _accepted_em(report)
    if checked_frequency != frequency_hz:
        raise ValueError('受理した周波数と診断レポートが一致しません。')
    token = repr(float(frequency_hz)).replace('.', 'p').replace('+', 'plus').replace('-', 'minus')
    path = Path(run)/'validation/rf_frequencies'/('f_'+token+'.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    write(path,dict(format='magnet-rf-frequency-diagnostic/1.0',
                    scope='accepted_frequency_diagnostic_only', completed_result=False, resumable=False,
                    saved_at=utc(), frequency_hz=float(frequency_hz),
                    central_frequency=frequency_hz==central_frequency_hz,
                    accepted_frequency_count=accepted_count, report=report))
    return path


def evaluate_pipeline(run,progress,cancel, *, prepared_mesh=None):
    import numpy as np
    from magnet_gui.rf_bias_reader import RfBiasReader
    from magnet_gui.rf_device_solver import solve_device
    from magnet_gui.rf_circuit import evaluate_circuit
    from magnet_gui.rf_nmr import evaluate_rf_roi_quadrature
    from magnet_gui.nmr_physics import _roi,GAMMA_HZ_T
    from magnet_gui.rf_geometry import build_geometry
    from magnet_gui.rf_schema import normalize_design
    from magnet_gui.rf_device_results import seal

    record=validate_record(read(run/'rf_design.json',{}))
    design=normalize_design(record['design'])
    project=read(run/'rf_project.json',{})
    directory=run/'output/rf_device';directory.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    reader=RfBiasReader(run/'source_dc')
    try:
        center,radii=_roi(project)
        center_B=reader.evaluate_air(center[None,:])[0]
        f0=float(GAMMA_HZ_T*np.linalg.norm(center_B))
        if f0<=0: raise ValueError('ROI中心の共鳴周波数が正ではありません。')
        requested=design['numerics'].get('frequency_hz')
        if requested is not None and not math.isclose(requested,f0,rel_tol=1e-6,abs_tol=.01):
            raise ValueError('RFとNMRの一体評価では中心周波数を自動（空欄）またはROI中心の共鳴周波数にしてください。')
        from magnet_gui.rf_preflight import preflight_device
        readiness=preflight_device(project,design,frequency_hz=f0)
        if not readiness['ready']:
            raise ValueError('RF解析の入力条件: '+' / '.join(row['message'] for row in readiness['issues']))
        saved_full_fields=[]
        requested_full=design['storage']['full_field_frequencies_hz']
        frequencies=design['numerics']['frequencies_hz'] or [f0*.75,f0,f0*1.25]
        frequencies=sorted(set([float(f) for f in frequencies]+requested_full+[f0]))
        if len(frequencies)<3 or not frequencies[0]<f0<frequencies[-1] or len(frequencies)>17:
            raise ValueError('第3章の回路評価には共鳴中心の両側を含む3〜17周波数を指定してください。')
        reports={};target_state=None
        prepared_context={} if design['numerics']['reuse_eqs_order'] else None
        def count_solves():
            return sum(r['new_FEM_solves'] for r in reports.values())

        def solve(frequency):
            nonlocal target_state
            cancel()
            frequency=float(frequency)
            if frequency in reports: return _impedance(reports[frequency])
            def frequency_progress(value):
                # Assembly/MQS/EQS callbacks are stages of an unaccepted field.
                # Do not inherit a previous frequency's accepted residual.
                progress(dict(value,frequency_hz=frequency,accepted_frequency_count=len(reports),
                              new_FEM_solves=count_solves(),linear_residual=None,power_balance=None))
            frequency_progress(dict(stage='rf_solve',message=f'複素RF求解 {frequency/1e6:.6g} MHz'))
            reuse=(target_state.mesh,target_state.config['geometry']) if target_state is not None else prepared_mesh
            report,state=solve_device(project,design,frequency,bias_reader=reader,check_stop=cancel,progress=frequency_progress,
                                      prepared_context=prepared_context,
                                      prepared_mesh=reuse,max_dofs=design['numerics']['max_complex_dofs'],
                                      **{key:design['numerics'][key] for key in
                                         ('maxh_m','conductor_maxh_m','body_maxh_m','observation_maxh_m','domain_padding_m')})
            if report.get('accepted') is not True:
                raise ValueError('複素RF場が残差・電力収支の基準に達していません。')
            if report.get('field_normalization')!='1 A rms terminal current':
                raise ValueError('RF場の電流規格化が確認できません。')
            reports[frequency]=report
            _persist_accepted_frequency(run,frequency,report,central_frequency_hz=f0,accepted_count=len(reports))
            if frequency==f0:
                target_state=state
                # Preserve the accepted central solution before another costly
                # frequency starts. It is not published until the full pipeline
                # completes; native save is intentionally performed only once.
                state.save(directory/'native')
            else:
                if any(math.isclose(frequency,f,rel_tol=1e-12,abs_tol=1e-8) for f in requested_full):
                    name=f'native_f{len(saved_full_fields)+1:04d}'
                    state.save(directory/name)
                    saved_full_fields.append(dict(frequency_hz=frequency,directory='output/rf_device/'+name))
                del state
                gc.collect()
            progress(dict(stage='frequency_accepted',message=f'複素RF場を受理・診断保存 {frequency/1e6:.6g} MHz',
                          frequency_hz=frequency,accepted_frequency_count=len(reports),new_FEM_solves=count_solves(),
                          linear_residual=report['true_relative_residual'],power_balance=report['power_balance_relative']))
            return _impedance(report)

        solve(f0)
        impedances=[solve(f) for f in frequencies]
        em=reports[f0]
        parasitic=em.get('parasitic',{})
        if parasitic.get('capacitance_F') is None:
            raise ValueError('寄生容量の評価がありません。未評価の容量を0として共振器Qを計算できません。')
        def capacitance(frequency):
            solve(frequency)
            return reports[float(frequency)]['parasitic']['capacitance_F']
        circuit=evaluate_circuit(frequencies,impedances,design,target_frequency_hz=f0,
            parasitic_capacitance_F=parasitic['capacitance_F'],
            capacitances_F=[capacitance(f) for f in frequencies],evaluate_capacitance=capacitance,
            dielectric_loss_tangent=parasitic.get('loss_tangent',0.),
            dielectric_temperature_K=parasitic.get('temperature_K',298.15),
            evaluate_impedance=solve,max_refinement_evaluations=8)
        cancel()
        progress(dict(stage='nmr',message='保存B0と複素B1からROIの励起体積・NMR信号を積分しています。',
                      frequency_hz=f0,accepted_frequency_count=len(reports),new_FEM_solves=count_solves(),
                      linear_residual=em['true_relative_residual'],power_balance=em['power_balance_relative']))
        quadrature=evaluate_rf_roi_quadrature(project,design,reader.evaluate_air,
            lambda points_m:target_state.sample(points_m)['B_T'],center_B,circuit,em['losses_per_A2'],
            frequency_hz=f0,cancel=cancel)
        nmr=quadrature.pop('nmr')
        np.savez_compressed(directory/'roi_samples.npz',**quadrature)
        geometry=em.get('geometry') or build_geometry(project,design)
        width=max(geometry['summary']['outer_diameter_m']*1.4,float(max(radii[:2]))*.0025)
        x=np.linspace(center[0]*.001-width/2,center[0]*.001+width/2,33)
        y=np.linspace(center[1]*.001-width/2,center[1]*.001+width/2,33)
        xx,yy=np.meshgrid(x,y);plane=np.column_stack((xx.ravel(),yy.ravel(),np.full(xx.size,center[2]*.001)))
        # The display square may cross excluded IBC interiors outside the ROI.
        # Sample only native mesh points; missing display points are not zeros.
        mapped_plane=target_state.mesh(plane[:,0],plane[:,1],plane[:,2])
        valid_plane=np.asarray(mapped_plane['nr']).reshape(-1)>=0
        if valid_plane.shape!=(len(plane),): raise ValueError('RF表示断面のメッシュ対応が不正です。')
        sampled=target_state.sample(plane[valid_plane])
        valid_B=np.asarray(sampled['B_T'],complex)
        if valid_B.shape!=(int(valid_plane.sum()),3) or not np.isfinite(valid_B).all():
            raise ValueError('RF表示断面の有効点に未評価または非有限の磁場があります。')
        field_arrays={}
        for key,value in sampled.items():
            if not isinstance(value,(np.ndarray,list,tuple)): continue
            array=np.asarray(value)
            if array.ndim<1 or len(array)!=int(valid_plane.sum()):
                raise ValueError('RF表示断面の標本配列が不正です。')
            if np.issubdtype(array.dtype,np.bool_):
                full=np.zeros((len(plane),)+array.shape[1:],dtype=bool)
            else:
                dtype=complex if np.iscomplexobj(array) else float
                full=np.full((len(plane),)+array.shape[1:],complex(np.nan,np.nan) if dtype is complex else np.nan,dtype=dtype)
            full[valid_plane]=array
            field_arrays[key]=full
        np.savez_compressed(directory/'plane_samples.npz',points_m=plane,valid_mask=valid_plane,**field_arrays)
        B=np.zeros((len(plane),3),complex)
        B[valid_plane]=valid_B
        preview=dict(plane='XY',axis_shape=[33,33],frequency_hz=f0,points_m=plane.tolist(),
                     B_T_real=B.real.tolist(),B_T_imag=B.imag.tolist(),normalization='per_1_A_rms_winding_terminal',
                     valid_mask=valid_plane.tolist(),excluded_display_points=int((~valid_plane).sum()),
                     invalid_points='outside_mesh_or_excluded_IBC_body; JSON vector placeholders are not physical zero fields',
                     fields_are_interpolated_display=True)
        centers=[]
        for conductor in geometry.get('conductors',[]):
            path=np.asarray(conductor['path_m'],float)
            centers.extend((path[:-1]+path[1:])*.5)
        centers=np.asarray(centers,float)
        if len(centers)>3000: centers=centers[np.linspace(0,len(centers)-1,3000,dtype=int)]
        if len(centers):
            mapped=target_state.mesh(centers[:,0],centers[:,1],centers[:,2])
            inside=np.asarray(mapped['nr'])>=0
            candidates=centers[inside]
            cloud=target_state.sample(candidates)
            current=np.asarray(cloud['J_A_m2'],complex)
            density=np.asarray(cloud['loss_density_W_m3_per_A2'],float)
            valid=np.asarray(cloud['conductor_mask'],bool)&np.isfinite(current).all(axis=1)&np.isfinite(density)
            preview['conductor_samples']=dict(points_m=candidates[valid].tolist(),
                J_A_m2_real=current[valid].real.tolist(),J_A_m2_imag=current[valid].imag.tolist(),
                loss_W_m3_per_A2=density[valid].tolist(),omitted_display_points=int(len(centers)-np.count_nonzero(valid)),
                note='導体中心線上の補間点。表面電流ではありません。リッツ線は束の平均J・局所縮約損失です。金属本体のIBC面損失は集計内訳に保存。')
        write(directory/'field_preview.json',preview)
        progress(dict(stage='saving',message='複素RF場・条件・評価量を保存しています。',
                      frequency_hz=f0,accepted_frequency_count=len(reports),new_FEM_solves=count_solves(),
                      linear_residual=em['true_relative_residual'],power_balance=em['power_balance_relative']))
        saved_full_fields.insert(0,dict(frequency_hz=f0,directory='output/rf_device/native'))
        files={p.relative_to(run).as_posix():dict(bytes=p.stat().st_size,sha256=sha_file(p))
               for p in sorted(directory.rglob('*')) if p.is_file()}
        result=seal(dict(created_at=utc(),job_id=run.name,source_dc=design['source_dc'],design_id=record['id'],
            design=design,em=em,circuit=circuit,nmr=nmr,files=files,geometry=geometry,
            frequency_reports=[reports[f] for f in sorted(reports)],
            frequency_solutions=len(reports),new_FEM_solves=sum(r['new_FEM_solves'] for r in reports.values()),
            elapsed_s=time.monotonic()-started,
            stored_full_fields=saved_full_fields,
            verification=dict(numerical='linear_residual_and_power_checked',mesh='requires_design_specific_refinement',
                              material='assumed' if design['numerics']['allow_assumed_materials'] else 'documented',
                              measurement='not_verified'),
            execution_provenance=read(run/'validation/rf_worker_runtime.json',{}),
            runtime_manifest=read(run/'validation/rf_runtime_manifest.json',{}),
            input_manifest=read(run/'validation/rf_input_manifest.json',{})))
        write(directory/'result.json',result)
        return result
    finally:
        reader.close()


def run_device_job(run):
    run=Path(run).resolve();started=time.monotonic();stopped=threading.Event()
    max_seconds=DEFAULT_DEVICE_MAX_WALL_SECONDS
    write(run/'rf_worker_identity.json',process_identity())
    def beat():
        while not stopped.is_set():
            write(run/'heartbeat.json',dict(utc=utc(),kind='liveness_only'));stopped.wait(1.)
    thread=threading.Thread(target=beat,daemon=True);thread.start()
    def cancel():
        _check_device_deadline(run,started,max_seconds)
    def progress(value):
        cancel()
        write(run/'rf_status.json',dict(status='running',stage=value.get('stage','rf_solve'),
            message=value.get('message','複素RF解析を実行しています。'),updated_at=utc(),result_id=None,
            numerical_progress={k:value.get(k) for k in ('linear_residual','power_balance','new_FEM_solves','frequency_hz','accepted_frequency_count')},
            report_available=False))
    try:
        manifests=[read(run/'validation'/name,{}) for name in ('rf_runtime_manifest.json','rf_input_manifest.json')]
        if not all(manifests): raise ValueError('RFジョブの入力・実装目録がありません。')
        for manifest in manifests:
            for relative,expected in manifest.items():
                path=run/relative
                if not path.resolve().is_relative_to(run) or path.is_symlink() or not path.is_file() or sha_file(path)!=expected:
                    raise ValueError('RFスナップショットが変更されています: '+relative)
        request=read(run/'config/rf_request.json',{})
        if request.get('action')!='solve_device' or request.get('source_directory')!='source_dc':
            raise ValueError('RF解析要求が不正です。')
        snapshot=validate_record(read(run/'rf_design.json',{}))
        max_seconds=device_wall_time_seconds(snapshot['design'])
        result=evaluate_pipeline(run,progress,cancel);cancel()
        write(run/'rf_status.json',dict(status='completed',stage='rf_solved',message='RF場・回路・NMR評価を保存しました。',
            updated_at=utc(),finished_at=utc(),result_id=result['id'],report_available=True,
            report_sha256=sha_file(run/'output/rf_device/result.json'),new_FEM_solves=result['new_FEM_solves'],
            numerical_progress=dict(linear_residual=result['em']['true_relative_residual'],
                power_balance=result['em']['power_balance_relative'],frequency_hz=result['em']['frequency_hz'],
                accepted_frequency_count=result['frequency_solutions'],new_FEM_solves=result['new_FEM_solves'])))
        return 0
    except Exception as exc:
        traceback.print_exc()
        cancelled=isinstance(exc,InterruptedError)
        write(run/'rf_status.json',dict(status='cancelled' if cancelled else 'failed',stage='rf_stopped',
            message='RF解析を中止しました。' if cancelled else 'RF解析を完了できませんでした。',error=str(exc),
            updated_at=utc(),finished_at=utc(),report_available=False,result_id=None))
        return 0 if cancelled else 1
    finally:
        stopped.set();thread.join(timeout=2)


if __name__=='__main__':
    if len(sys.argv)!=2: raise SystemExit('usage: rf_device_worker.py <prepared-run>')
    raise SystemExit(run_device_job(sys.argv[1]))
