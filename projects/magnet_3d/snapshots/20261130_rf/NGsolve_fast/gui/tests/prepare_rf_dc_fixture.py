"""Prepare a new CPU DC verification fixture, without launching any field solve.

This fixture is separate from every user's design and saved result. The guarded
launcher written into its unique run requires an explicit --execute argument.
"""
from __future__ import annotations
import copy
import datetime as dt
import json
from pathlib import Path
import sys
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'gui'))
from solver_smoke_project import smoke_project
from magnet_gui.geometry import check_geometry
from magnet_gui.jobs import JobManager,read,write
from magnet_gui.schema import validate_project
from magnet_gui.solver_adapter import export_case


LAUNCHER='''"""Explicitly launch this separately prepared synthetic CPU DC fixture."""
import argparse,os,sys
from pathlib import Path
run=Path(__file__).resolve().parents[1]
root=run.parents[1]
sys.path.insert(0,str(root/'gui'))
from magnet_gui.jobs import JobManager,control_lock,read,write
from magnet_gui.geometry import check_geometry
from magnet_gui.solver_adapter import export_case
import psutil
parser=argparse.ArgumentParser()
parser.add_argument('--execute',action='store_true')
args=parser.parse_args()
if not args.execute:raise SystemExit('Prepared only. An explicit numerical-slot grant and --execute are required.')
project=read(run/'project_input.json');job=read(run/'job.json')
if not project.get('metadata',{}).get('rf_dc_verification_fixture'):raise ValueError('Not the dedicated verification fixture')
if export_case(project)['project_hash']!=job['project_hash']:raise ValueError('Prepared project changed')
if job['backend']!='cpu' or job['threads']!=1 or job['BLAS_threads']!=1:raise ValueError('Expected local CPU single-thread profile')
if any((run/name).exists() for name in ('host_execution.json','worker_identity.json','STOP','output/field_manifest.json')):
 raise ValueError('This prepared fixture was launched or cancelled; preserve its evidence')
if read(run/'worker_status.json',{}).get('status') not in (None,'queued','interrupted'):
 raise ValueError('This prepared fixture has a non-preparation status')
manager=JobManager(root,check_geometry)
with control_lock(root):
 lease=root/'gui/solver.active'
 descriptor=os.open(lease,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
 with os.fdopen(descriptor,'w',encoding='utf-8') as stream:stream.write(run.name)
 job.update(owner_pid=os.getpid(),owner_created_time=psutil.Process().create_time())
 write(run/'job.json',job)
manager._launch(run)
result=manager.get(run.name)
print(__import__('json').dumps(result,ensure_ascii=False),flush=True)
if result.get('status')!='completed':raise SystemExit(1)
'''


def prepare():
    project=smoke_project(ROOT)
    project.update(id='rf_dc_verification_one_cube_6mm',name='RF検証専用・単磁石6mm・実機設計ではありません',design_variables=[])
    project['metadata'].update(rf_dc_verification_fixture=True,
        description='New synthetic verification only: one fixed 6mm cube and14x14x3mm yoke. Never substitutes the latest user result.',
        numerical_solves=0,static_accuracy_scope='p2 verification mesh; algebraic convergence does not certify spatial convergence')
    project['bodies']=[
        dict(id='steel',name='検証用ヨーク14x14x3mm',role='yoke',fixed=True,visible=True,
            material_id='steel_ma2015',group_id=None,
            geometry=dict(kind='prism',name='steel',vertices_mm=[[-7.,-3.],[7.,-3.],[7.,0.],[-7.,0.]],y_interval_mm=[-7.,7.])),
        dict(id='rf_fixture_magnet',name='検証用磁石6x6x6mm',role='magnet',fixed=True,visible=True,
            material_id='N40',group_id=None,rotation_sign=1,angle_rad=0.,shape_angle_rad=0.,
            geometry=dict(kind='prism',name='rf_fixture_magnet',vertices_mm=[[-3.,0.],[3.,0.],[3.,6.],[-3.,6.]],
                center_xz_mm=[0.,3.],y_interval_mm=[-3.,3.],actual_angle_rad=0.,support_edge_indices=[0,1]),
            magnetization=dict(Br_T=[1.2,0.,0.],mu_r=1.05,material_id='N40',mode='fixed'))]
    project['contacts']=[dict(a='steel',b='rf_fixture_magnet',type='contact')]
    project['roi']=dict(shape='ellipsoid',center_mm=[0.,0.,10.],full_dimensions_mm=[1.,1.,1.],
        weighting='uniform volume',field_quantity='|B|',purpose='synthetic_RF_pipeline_verification',source=dict(volume_quadrature=[6,8,16]))
    project['numerics'].update(order=2,curve_order=1,scale=1.,extent_mm=120.,worker_threads=1,BLAS_threads=1,
        linear_backend='cpu',setup_backend='stock')
    errors=validate_project(project)
    if errors:raise ValueError(errors)
    geometry=check_geometry(project)
    if geometry['status']!='passed':raise ValueError(geometry)
    exported=export_case(project)
    name='gui_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    manager=JobManager(ROOT,check_geometry)
    run=manager._prepare(name,project,exported,'single','cpu',1,gradient_method=None,threads=1)
    # This modifies only the NEW verification run's wall-clock resource cap,
    # never a numerical tolerance, existing run or shared local profile.
    settings=read(run/'config/gui_solver.json')
    settings['resource_limits']['evaluation_timeout_s']=600
    write(run/'config/gui_solver.json',settings)
    experiment=read(run/'config/experiment.json');experiment['evaluation_timeout_s']=600
    write(run/'config/experiment.json',experiment)
    write(run/'validation/input_geometry_prelaunch.json',geometry)
    write(run/'validation/rf_dc_fixture_prepared.json',dict(new_FEM_solves=0,launched=False,backend='cpu',threads=1,
        original_static_material_law='ma2015 monotone inverse with vacuum_c1 tail, copied unchanged by the standard adapter',
        scope='Synthetic verification fixture only; not a replacement for any saved user design',
        accuracy=exported['numerics'],expected_B0='Must be obtained from the new accepted native DC field; no assumed B0 is substituted'))
    (run/'validation/launch_prepared_cpu.py').write_text(LAUNCHER,encoding='utf-8')
    print(json.dumps(dict(run=str(run),launched=False,new_FEM_solves=0,geometry_status=geometry['status'],
        launch_script=str(run/'validation/launch_prepared_cpu.py'),numerics=exported['numerics']),ensure_ascii=False),flush=True)


if __name__=='__main__':prepare()
