"""Three bounded, sequential end-to-end confirmations; no optimizer loop."""
import sys,json,time,subprocess
from pathlib import Path
R=Path(__file__).resolve().parents[1];records=[]
assert (R/'results/scalar_contraction_check_v2/result.json').exists()
for tag,script,options in [('hybrid_nearby_8','hybrid_end_to_end.py',[]),('fast_CPU8','fast_end_to_end.py',[]),('fast_GPU8','fast_end_to_end.py',['--gpu'])]:
    t=time.perf_counter()
    with (R/'logs'/f'{tag}.log').open('x',encoding='utf-8') as f:
        p=subprocess.run([sys.executable,'-B','-u','-X','utf8',str(R/'code'/script),'--tag',tag,*options],stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    row={'tag':tag,'exit_code':p.returncode,'external_wall_s':time.perf_counter()-t};records.append(row)
    (R/'results/final_runs.json').write_text(json.dumps(records,indent=2));print(json.dumps(row),flush=True)
    if p.returncode:raise RuntimeError(f'{tag} failed; no dependent trial started')
