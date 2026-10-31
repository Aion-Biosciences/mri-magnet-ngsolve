"""Read-only numerical postprocessing: attribute saved Windows host intervals.

Writes new report artifacts only; never imports or executes the solver.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path

import manage


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def stamp(path):
    return path.stat().st_mtime_ns


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--name',required=True)
    args=ap.parse_args()
    assert os.name=='nt','Windows is required for host NTFS timestamps'
    run=manage.checked_run(args.name)
    full=read(run/'end_to_end.json')
    assert full['complete'] and full['termination']['optimizer_success']
    start=stamp(run/'baseline/request.json');end=stamp(run/'benchmark_status.json')
    assert read(run/'benchmark_status.json')['stage']=='complete'
    total=(end-start)*1e-9
    phase=defaultdict(float);counts=defaultdict(int);records=[];workers=[]
    boundaries=defaultdict(float);diagnostic=defaultdict(float)
    folders=[run/'baseline',*sorted((run/'evaluations').glob('*'))]
    for folder in folders:
        if not (folder/'fit_result.json').is_file():continue
        fit=read(folder/'fit_result.json')
        for key,value in fit['timing_s'].items():diagnostic['field/'+key]+=value
        for key,value in fit['mesh_timing_s'].items():diagnostic['mesh/'+key]+=value
        for kind in ('field','gradient'):
            tp=folder/'results'/kind/'timing'
            if not (tp/'phases.json').is_file():continue
            rows=read(tp/'phases.json');local={}
            for row in rows:
                assert row['success']
                a=stamp(tp/(row['label']+'.begin'));b=stamp(tp/(row['label']+'.end'))
                assert start<=a<b<=end
                key=kind+'/'+row['name'];phase[key]+=(b-a)*1e-9;counts[key]+=1
                local.setdefault(row['name'],[]).append((a,b))
                records.append(dict(path=(tp/row['label']).relative_to(run).as_posix(),name=key,begin_ns=a,end_ns=b,seconds=(b-a)*1e-9))
            if kind=='field':
                a=stamp(folder/'request.json');b=stamp(folder/'fit_result.json')
                first=local['setup_preparation'][0][0]
                boundaries['field_worker']+=(b-a)*1e-9
                boundaries['field_startup_mesh_FE']+=(first-a)*1e-9
            else:
                # On Windows Python 3.11 st_ctime is NTFS creation time, not
                # POSIX metadata-change time. The log is created once with 'x'
                # immediately before Popen; its later writes do not alter this.
                stat=(folder/'logs/gradient.log').stat()
                a=getattr(stat,'st_birthtime_ns',stat.st_ctime_ns)
                b=stamp(folder/'gradient.json')
                first=local['adjoint_setup_preparation'][0][0]
                last=max(v[1] for k,vs in local.items() if k.startswith('adjoint_CG_') for v in vs)
                assert a<first<last<b
                boundaries['gradient_worker']+=(b-a)*1e-9
                boundaries['gradient_startup_mesh_ROI']+=(first-a)*1e-9
                boundaries['shape_derivatives_and_output']+=(b-last)*1e-9
            assert start<=a<b<=end
            workers.append(dict(folder=folder.relative_to(run).as_posix(),kind=kind,begin_ns=a,end_ns=b,seconds=(b-a)*1e-9))
    ordered=sorted(workers,key=lambda v:v['begin_ns'])
    assert all(a['end_ns']<=b['begin_ns'] for a,b in zip(ordered,ordered[1:])), 'Overlapping worker intervals'
    assert counts['field/setup_preparation']==33 and counts['gradient/adjoint_setup_preparation']==30
    fsetup=phase['field/setup_preparation']
    ftangent=phase['field/tangent_and_bddc']+phase['field/tangent_only']
    fdevice=phase['field/device_update'];fcg=phase['field/CG_transfers_and_residual_check']
    asetup=phase['gradient/adjoint_setup_preparation'];atangent=phase['gradient/tangent_and_bddc']
    adevice=phase['gradient/adjoint_device_update'];acg=phase['gradient/adjoint_CG_J']+phase['gradient/adjoint_CG_mean_T']
    frest=boundaries['field_worker']-boundaries['field_startup_mesh_FE']-fsetup-ftangent-fdevice-fcg
    categories=[
        ('tangent_BDDC_and_initial_structure','接線・BDDC・初回構造準備',fsetup+ftangent+asetup+atangent),
        ('CG_with_transfers_and_true_residual','CG＋ベクトル転送・真の残差検査',fcg+acg),
        ('worker_start_mesh_FE_ROI','worker起動・メッシュ/有限要素準備・随伴ROI',boundaries['field_startup_mesh_FE']+boundaries['gradient_startup_mesh_ROI']),
        ('field_other','順解析の残差・線探索・ROI・保存など（未分離）',frest),
        ('shape_derivatives_and_output','10方向の形状微分・勾配結果保存',boundaries['shape_derivatives_and_output']),
        ('device_update','行列・前処理のGPU側更新',fdevice+adevice),
    ]
    categories.append(('unassigned','上記以外の起動/終了待ち・制御・記録等',total-sum(c[2] for c in categories)))
    assert all(c[2]>=0 for c in categories)
    details={
        'forward_basis_geometry':phase['field/gpu_basis_geometry_preparation'],
        'forward_sparse_graph':phase['field/sparse_graph_preparation'],
        'forward_initial_other':fsetup-phase['field/gpu_basis_geometry_preparation']-phase['field/sparse_graph_preparation'],
        'forward_element_integration_and_download':phase['field/gpu_element_integration_and_optional_download'],
        'forward_sparse_scatter_and_download':phase['field/gpu_sparse_scatter_and_download'],
        'forward_BDDC_from_element_matrices':phase['field/bddc_from_gpu_element_matrices'],
        'forward_tangent_other':ftangent-sum(phase['field/'+k] for k in ('gpu_element_integration_and_optional_download','gpu_sparse_scatter_and_download','bddc_from_gpu_element_matrices')),
        'adjoint_initial_setup':asetup,
        'adjoint_CPU_tangent_and_BDDC_with_GPU_factor':atangent,
    }
    assert abs(sum(details.values())-categories[0][2])<1e-7
    notes=[
        '全時間はWindows NTFSの実測。入れ子の親区間と子区間は二重加算していない。独立最終検証は除外。',
        '形状微分区間は最後の随伴CG終了マーカーからgradient.json保存まで。幾何変位の準備・10方向微分・内積・保存を含む。',
        '随伴worker開始はログのNTFS作成時刻。全worker区間が非重複で、全体の開始/終了内にあることを確認した。',
        '順解析の未分離区間は差分。残差評価だけの実測値ではなく、線探索、ROI、保存、記録、終了待ちも含む。',
        'BDDC構築はCPU局所処理・CPU並べ替えとGPU分解を含む。GPU要素積分/散布の区間にもCPU転送と同期を含む。',
        'CG区間は前処理適用・疎行列積・内積に加え、ベクトル転送とCPUでの真の残差検査を含む。カーネル別の内訳は未計測。',
        'diagnostic_guest_timersは補足。WSL内部時計の値をhost実測と加算・差引・正規化していない。',
        'この処理は保存結果の集計のみ。新しいFEM求解・最適化・インストールは実行していない。',
    ]
    payload=dict(complete=True,run=run.name,total_host_seconds=total,field_count=33,gradient_count=30,
        categories=[dict(key=k,label=label,seconds=s,percent=100*s/total) for k,label,s in categories],
        preparation_detail_seconds=details,phase_host_seconds=dict(phase),phase_counts=dict(counts),
        diagnostic_guest_timers=dict(diagnostic),derived_boundary_seconds=dict(boundaries),
        intervals=records,worker_intervals=workers,notes=notes,
        completion_SHA256=hashlib.sha256((run/'end_to_end.json').read_bytes()).hexdigest())
    output=run/'output';output.mkdir(exist_ok=True)
    manage.write(output/'remaining_costs.json',payload)
    lines=['今回の最適化に残る処理時間（保存済みホスト時刻からの集計）',
           f'総時間 {total:.3f}秒 = {total/60:.3f}分。順解析33場、随伴30設計点。','']
    for c in payload['categories']:lines.append(f"{c['label']}: {c['seconds']:.3f}秒 ({c['percent']:.2f}%)")
    lines+=['','接線・BDDC・初回構造準備の内訳（上記の内数）:']
    lines.extend(f'{k}: {v:.3f}秒 ({100*v/total:.2f}% of total)' for k,v in details.items())
    lines+=['','集計範囲と限界:',*notes]
    (output/'REMAINING_COSTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:payload[k] for k in ('total_host_seconds','categories','preparation_detail_seconds')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
