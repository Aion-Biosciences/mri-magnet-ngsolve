"""Saved-mesh FE space counts only: no assembly, integration, solve or remesh."""
import copy
import gc
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'gui'))
import ngsolve as ng
from magnet_gui.rf_device_solver import _spaces
from magnet_gui.rf_solver import _load_mesh_archive

OUT=Path(__file__).resolve().parent/'validation/p2_space_counts.json'
SOURCES=[('initial_2mm','rf_20261129_221046_8bb6ef25','eval_00001'),
         ('first_refined_2mm','rf_20261129_221046_8bb6ef25','eval_00005'),
         ('initial_2p5mm','rf_20261129_221046_8bb6ef25','eval_00002'),
         ('first_refined_2p5mm','rf_20261129_221046_8bb6ef25','eval_00006')]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
started=time.perf_counter();rows=[]
ng.SetNumThreads(1)
with ng.TaskManager():
    assert ng.GetNumThreads()==1
    for label,run,evaluation in SOURCES:
        directory=ROOT/'runs'/run/'optimization_work'/evaluation/'output/rf_device/native'
        path=directory/'mesh.native.json'
        metadata=directory/'metadata.json'
        before={p.name:sha(p) for p in (path,metadata)}
        record=json.loads(metadata.read_text(encoding='utf8'))
        mesh=_load_mesh_archive(path)
        cases=[]
        for order in (1,2):
            config=copy.deepcopy(record['config']);config['order']=order
            space,ids,_=_spaces(mesh,config)
            if order==1:assert space.ndof==record['report']['complex_dofs']
            eqs=config['eqs']
            electric=ng.H1(mesh,order=order+1,complex=True,
                definedon=mesh.Materials(eqs['regions']),dirichlet='|'.join(eqs['boundaries']))
            cases.append(dict(order=order,magnetic_complex_dofs=space.ndof,
                magnetic_component_dofs={name:space.components[index].ndof for name,index in ids.items()},
                eqs_order=order+1,eqs_complex_dofs=electric.ndof,
                below_500k_magnetic_limit=space.ndof<=500000))
            del space,electric
            gc.collect()
        rows.append(dict(label=label,source=str(directory.relative_to(ROOT)),elements=mesh.ne,
            mesh_controls=record['report']['mesh_controls'],before_sha256=before,
            unchanged=before=={p.name:sha(p) for p in (path,metadata)},spaces=cases))
        del mesh
        gc.collect()
result=dict(format='rf-stage4-p2-dof-only/1.0',new_FEM_solves=0,assemblies=0,integrations=0,
    remeshes=0,native_field_deserializations=0,saved_mesh_deserializations=len(rows),
    ngsolve_version=ng.__version__,ngsolve_threads=1,
    blas_environment={k:os.environ.get(k) for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS')},
    elapsed_s=time.perf_counter()-started,rows=rows,
    limitation='DOF feasibility only. Sparse fill/memory and P2 accuracy are not established without a separately authorized solve.')
OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(result,ensure_ascii=False,indent=2))
