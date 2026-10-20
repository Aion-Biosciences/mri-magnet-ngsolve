"""Sequential dedicated native solves; no COM, no original FEMM files touched."""
import json,time,hashlib,os
import numpy as np
import psutil
import axisym as a
from boundary_diagnosis import run_femm
CASE='D80_H25_adjoint_candidate';ROOT=a.BASE/'candidate_femm';ROOT.mkdir(exist_ok=True)
before=[]
for p in psutil.process_iter(['pid','name','cmdline']):
    try:
        if p.info['name'].lower() in ['femm.exe','fkn.exe','triangle.exe']:before.append(p.info)
    except (psutil.AccessDenied,psutil.NoSuchProcess):pass
(ROOT/'isolation_before.json').write_text(json.dumps({'existing_processes':before,'available_memory_bytes':psutil.virtual_memory().available,'policy':'One dedicated FEMM solve at a time, Below Normal, no COM, separate Cdev files; do not stop or alter any existing process.'},indent=2))
runs=[];start=time.perf_counter()
for L,h,air in [(192,.5,1.),(192,.25,1.),(192,.125,1.),(96,.25,1.),(384,.25,1.)]:
    dest=ROOT/f'femm_steel_iabc_L{L:g}_h{h:g}_n7_H25_air{air:g}';collect=(dest/'field.csv').exists() and not (dest/'result.json').exists()
    out=run_femm(mode='steel',boundary='iabc',L=L,h=h,layers=7,H=25,far_h=air,case_name=CASE,collect_only=collect);runs.append(out)
    (ROOT/'study_progress.json').write_text(json.dumps({'runs':runs,'wall_s':time.perf_counter()-start},indent=2))
print('CANDIDATE FEMM STUDY COMPLETE',time.perf_counter()-start,flush=True)
