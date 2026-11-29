"""Read measurement marker timestamps from the Windows host filesystem."""
import argparse,datetime,json,os
from pathlib import Path
import manage

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--name',required=True);args=ap.parse_args()
    assert os.name=='nt','Must run using Windows Python for host timestamps'
    run=manage.checked_run(args.name);records={}
    for begin in (run/'results').glob('*/*.begin'):
        end=begin.with_suffix('.end')
        if not end.exists():continue
        t0=begin.stat().st_mtime_ns;t1=end.stat().st_mtime_ns;assert t1>t0
        utc=lambda n:datetime.datetime.fromtimestamp(n/1e9,datetime.timezone.utc).isoformat()
        records[f'{begin.parent.name}/{begin.stem}']=dict(seconds=(t1-t0)/1e9,
            begin_utc=utc(t0),end_utc=utc(t1),begin_ns=t0,end_ns=t1)
    result=dict(source='Windows host NTFS LastWriteTimeUtc, Python os.stat nanoseconds',
        includes='Tiny begin/end marker-write boundaries and TaskManager entry/exit',
        records=records,collected_utc=manage.now())
    manage.write(run/'validation/host_times.json',result)
    print(json.dumps(dict(records=len(records),latest=list(records.items())[-3:]),indent=2))

if __name__=='__main__':main()
