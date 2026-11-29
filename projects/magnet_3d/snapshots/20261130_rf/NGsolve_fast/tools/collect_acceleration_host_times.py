"""Collect recursive phase boundaries using Windows host NTFS timestamps."""
import argparse
import os
from pathlib import Path
import manage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--name', required=True)
    args = parser.parse_args()
    assert os.name == 'nt', 'Run this collector using Windows Python'
    run = manage.checked_run(args.name)
    rows = {}
    for begin in sorted((run/'results').rglob('*.begin')):
        end = begin.with_suffix('.end')
        if not end.exists():
            continue
        t0, t1 = begin.stat().st_mtime_ns, end.stat().st_mtime_ns
        assert t1 > t0, str(begin)
        key = begin.relative_to(run/'results').with_suffix('').as_posix()
        rows[key] = dict(seconds=(t1-t0)*1e-9, begin_ns=t0, end_ns=t1)
    result = dict(collected_utc=manage.now(), clock='Windows NTFS LastWriteTimeUtc',
                  note='Nested phase intervals must not be added to enclosing totals', records=rows)
    manage.write(run/'validation/host_times.json', result)
    print(f'Collected {len(rows)} host phase intervals')


if __name__ == '__main__':
    main()
