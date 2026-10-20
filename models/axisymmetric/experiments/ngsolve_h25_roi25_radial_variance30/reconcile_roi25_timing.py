"""Correct wall-clock bookkeeping without altering any numerical result."""
from pathlib import Path
from datetime import datetime,timezone
import json
ROOT=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def main():
    path=ROOT/'study/optimization_summary.json';opt=read(path);evidence=ROOT/'verification/continuation_timing.json'
    if not evidence.exists() and 'optimization_stages' in opt:
        first=read(ROOT/'study/optimization_stage1/result.json')
        start=(ROOT/'study/optimization_stage1/result.json').stat().st_mtime-first['wall_s'];end=path.stat().st_mtime
        write(evidence,{'start_utc_approx':datetime.fromtimestamp(start,timezone.utc).isoformat(),'end_utc_approx':datetime.fromtimestamp(end,timezone.utc).isoformat(),
            'clock_elapsed_s_approx':end-start,'basis':'Start from preserved first result modification timestamp minus measured stage wall time; end from initial completed summary timestamp. Avoid filesystem ctime, which can change on writes.',
            'solver_wall_s_exact_sum':sum(s['wall_s'] for s in opt['optimization_stages'])})
    if evidence.exists():
        timing=read(evidence);correction=timing['clock_elapsed_s_approx'];opt['timing_s']['optimization_clock_elapsed_including_continuation_preparation']=correction
        planpath=ROOT/'study/continuation_plan.json'
        if planpath.exists():
            plan=read(planpath);plan['first_stage_start_utc']=timing['start_utc_approx'];plan['clock_timestamp_basis']=timing['basis'];write(planpath,plan)
        write(path,opt)
        finalpath=ROOT/'study/final_summary.json'
        if finalpath.exists():
            final=read(finalpath);final['optimization']=opt;final['timing_s']['optimization']=opt['timing_s'];write(finalpath,final)
        print(json.dumps({'wall_clock_including_preparation_approx_s':correction,'solver_active_s':opt['timing_s']['optimization_including_setup']}))
if __name__=='__main__':main()
