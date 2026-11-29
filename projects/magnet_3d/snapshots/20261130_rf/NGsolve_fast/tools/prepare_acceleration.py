"""Prepare a unique managed run plus the tested CUDA/adjoint overlay.

Default is a dry-run description. This never installs packages or runs a solver.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
import manage

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',metavar='UNIQUE_RUN_NAME')
    args=parser.parse_args()
    source=ROOT/'acceleration'
    if args.prepare is None:
        print(json.dumps(dict(action='dry-run',new_solves=0,installations=0,
            usage='python -B tools/prepare_acceleration.py --prepare UNIQUE_RUN_NAME',
            overlay=str(source),profile='local'),indent=2));return
    prepared=manage.prepare(args.prepare,'local')
    run=Path(prepared['run']);manifest={}
    reference_manifest=[dict(path=p.relative_to(ROOT).as_posix(),length=p.stat().st_size,
        sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (ROOT/'reference').rglob('*') if p.is_file()]
    manage.write(run/'validation/reference_before.json',reference_manifest)
    for path in source.rglob('*'):
        if not path.is_file():continue
        relative=path.relative_to(source)
        destination=run/relative;destination.parent.mkdir(parents=True,exist_ok=True)
        # Only the explicitly named acceleration overlay may be replaced.
        assert relative.parts[0] in ('code',) or len(relative.parts)==1
        shutil.copy2(path,destination)
        manifest[relative.as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    manage.write(run/'acceleration_source.json',dict(utc=manage.now(),files=manifest,
        reference_untouched=True,profile='local',new_solves=0,installations=0))
    print(json.dumps(prepared,indent=2))

if __name__=='__main__':main()
