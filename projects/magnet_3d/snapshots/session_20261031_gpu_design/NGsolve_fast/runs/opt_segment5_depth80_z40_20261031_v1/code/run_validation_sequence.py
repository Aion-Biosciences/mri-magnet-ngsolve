"""Explicit serial validation jobs; never accepts failed or incomplete fields."""
import argparse
import json
import subprocess
import sys
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CASES=('initial','difficult','final')
BACKENDS=('stock','cudss','gpu-assembly')


def completed(mode,case,backend):
    found=[]
    for path in (ROOT/'results').glob('*/benchmark.json'):
        data=json.loads(path.read_text())
        if (data.get('complete') and data.get('mode')==mode and data.get('case')==case
            and data.get('setup_backend')==backend and data.get('threads')==8
            and data.get('order')==4 and data.get('linear_backend')=='gpu'):
            found.append(path.parent.name)
    return sorted(found)[-1] if found else None


def run(mode,case,backend):
    ready=completed(mode,case,backend)
    if ready:
        print('Already complete: '+ready,flush=True)
        return ready
    base=f'{mode}_{case}_{backend.replace("-","_")}'
    version=1
    while (ROOT/'results'/f'{base}_v{version}').exists():version+=1
    label=f'{base}_v{version}'
    command=[sys.executable,'-u','-B',str(ROOT/'code/benchmark_acceleration.py'),
             '--case',case,'--mode',mode,'--setup-backend',backend,'--label',label]
    if backend!='stock':
        reference=completed(mode,case,'stock')
        if not reference:raise RuntimeError(f'Missing stock baseline for {mode}/{case}')
        command+=['--comparison',reference]
    status=dict(complete=False,stage='validation',mode=mode,case=case,backend=backend,
                label=label,utc=datetime.now(timezone.utc).isoformat(),command=command)
    (ROOT/'status.json').write_text(json.dumps(status,indent=2)+'\n')
    print('Running: '+label,flush=True)
    with (ROOT/'logs'/f'{label}.log').open('x') as stream:
        child=subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT)
    if child.returncode:
        status.update(stage='validation_failed',exit_code=child.returncode)
        (ROOT/'status.json').write_text(json.dumps(status,indent=2)+'\n')
        raise RuntimeError(f'{label} exited {child.returncode}; inspect its preserved failure record')
    if completed(mode,case,backend)!=label:raise RuntimeError(f'Missing verified completion: {label}')
    print('Complete: '+label,flush=True)
    return label


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--phase',choices=('tangent','cold','adjoint','all'),required=True)
    args=parser.parse_args()
    phases=('tangent','cold','adjoint') if args.phase=='all' else (args.phase,)
    for mode in phases:
        for case in CASES:
            variants=list(BACKENDS)
            if mode=='tangent' or (mode=='cold' and case=='initial'):
                variants.insert(1,'cached')
            for backend in variants:run(mode,case,backend)
    (ROOT/'validation'/f'{args.phase}_sequence.json').write_text(json.dumps(dict(
        complete=True,phase=args.phase,finished_utc=datetime.now(timezone.utc).isoformat()),indent=2)+'\n')
    print('Selected validation sequence complete',flush=True)


if __name__=='__main__':main()
