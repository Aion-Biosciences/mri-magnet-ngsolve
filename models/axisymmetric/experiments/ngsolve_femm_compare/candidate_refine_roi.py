"""Continue after sequential radius study; separate files and no COM."""
import time,json
import axisym as a
from boundary_diagnosis import run_femm
p=a.BASE/'candidate_femm/study_progress.json';start=time.monotonic()
while not p.exists() or len(json.loads(p.read_text()).get('runs',[]))<5:
    if time.monotonic()-start>900:raise TimeoutError('Radius study did not finish; no new FEMM solve launched')
    time.sleep(2)
run_femm(mode='steel',boundary='iabc',L=192,h=.125,layers=7,H=25,far_h=1.,case_name='D80_H25_adjoint_candidate',roi_mesh=.015625)
