"""Plan or serially launch the fixed-mesh validation jobs in this managed run.

Default is a read-only dry run. --execute must run inside the configured WSL
Python environment (normally through this run's linux_python.sh wrapper).
Completed identical jobs may be skipped; incomplete output is never reused.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for data in iter(lambda: stream.read(1024*1024), b''):
            h.update(data)
    return h.hexdigest()


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def write(path, payload):
    Path(path).write_text(json.dumps(payload, indent=2)+'\n', encoding='utf-8')


def jobs(args):
    result = []
    for case in ('initial', 'difficult', 'final'):
        prior = f'reuse_{case}_prior_{args.label_suffix}'
        full = f'reuse_{case}_full_{args.label_suffix}'
        result += [dict(label=prior, case=case, implementation='prior', flags=[]),
                   dict(label=full, case=case, implementation='reuse', flags=['--comparison', prior])]
    for feature in ('shared-context', 'residual-reuse', 'resident-csr'):
        result.append(dict(label=f"reuse_initial_no_{feature.replace('-', '_')}_{args.label_suffix}",
            case='initial', implementation='reuse',
            flags=['--comparison', f'reuse_initial_prior_{args.label_suffix}', '--no-'+feature]))
    for job in result:
        job['command'] = [sys.executable, '-u', '-B', str(ROOT/'code/benchmark_reuse.py'),
            '--case', job['case'], '--implementation', job['implementation'],
            '--label', job['label'], '--threads', str(args.threads), *job['flags']]
    return result


def completed(job, threads):
    folder = ROOT/'results'/job['label']
    if not folder.exists():
        return False
    path = folder/'benchmark.json'
    if not path.exists():
        raise RuntimeError(f'Existing incomplete output is preserved: {folder}. Select a new --label-suffix; do not overwrite it.')
    data = read(path)
    assert data['complete'] and data['mode'] == 'field_and_adjoint'
    assert (data['case'], data['implementation'], data['threads'], data['order']) == (job['case'], job['implementation'], threads, 4)
    policy = data['policy']
    for key, flag in (('shared_context', '--no-shared-context'), ('residual_reuse', '--no-residual-reuse'), ('resident_csr', '--no-resident-csr')):
        assert policy[key] == (job['implementation'] == 'reuse' and flag not in job['flags'])
    if '--comparison' in job['flags']:
        label = job['flags'][job['flags'].index('--comparison')+1]
        assert data['comparison_label'] == label
        assert sha(ROOT/'results'/label/'benchmark.json') == data['comparison_benchmark_SHA256']
    assert data['driver_SHA256'] == sha(ROOT/'code/benchmark_reuse.py')
    for relative, expected in data['source_SHA256'].items():
        assert sha(PROJECT/relative) == expected, relative
    implementation = PROJECT/'runs'/data['implementation_run']
    for relative, expected in data['code_SHA256'].items():
        assert sha(implementation/'code'/relative) == expected, relative
    return True


def verify_integrity():
    reference = read(ROOT/'validation/reference_before.json')
    if isinstance(reference, list):
        reference = {row['path']: row['sha256'] for row in reference}
    code = read(ROOT/'validation/code_manifest.json'); code = code.get('files', code)
    for root, values in ((PROJECT, reference), (ROOT, code)):
        for relative, expected in values.items():
            assert sha(root/relative) == expected, relative
    return dict(reference_files=len(reference), code_files=len(code), checked_utc=utc())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--verify-integrity', action='store_true')
    parser.add_argument('--label-suffix', default='v1')
    parser.add_argument('--threads', type=int, default=8)
    args = parser.parse_args()
    assert re.fullmatch(r'[A-Za-z0-9_-]+', args.label_suffix)
    assert args.threads > 0
    planned = jobs(args)
    if not args.execute:
        print(json.dumps(dict(dry_run=True, writes=False, run=str(ROOT), jobs=planned,
            note='No solver launched. Execute through linux_python.sh with --execute after all GPU work is serially scheduled.'), indent=2))
        return
    assert os.name == 'posix', 'Execution requires the configured WSL Python environment'
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    logdir = ROOT/'logs'/f'reuse_validation_{stamp}'
    logdir.mkdir(parents=True, exist_ok=False)
    status_path = ROOT/'validation/reuse_sequence_status.json'
    status = dict(complete=False, started_utc=utc(), jobs=planned, results=[], log_directory=str(logdir))
    write(status_path, status)
    try:
        if args.verify_integrity:
            status['integrity_before'] = verify_integrity()
        for index, job in enumerate(planned):
            status.update(stage='checking', index=index, current_label=job['label'])
            write(status_path, status)
            if completed(job, args.threads):
                status['results'].append(dict(label=job['label'], complete=True, reused_completed=True))
                print(json.dumps(dict(stage='skip_completed', label=job['label'])), flush=True)
                continue
            logfile = logdir/(job['label']+'.log')
            status.update(stage='running', current_log=str(logfile)); write(status_path, status)
            print(json.dumps(dict(stage='starting', label=job['label'], log=str(logfile))), flush=True)
            with logfile.open('w', encoding='utf-8') as stream:
                process = subprocess.run(job['command'], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            if process.returncode:
                raise RuntimeError(f"{job['label']} exited {process.returncode}; see {logfile}")
            assert completed(job, args.threads), job['label']
            status['results'].append(dict(label=job['label'], complete=True, reused_completed=False, log=str(logfile)))
            print(json.dumps(dict(stage='completed', label=job['label'])), flush=True)
        if args.verify_integrity:
            status['integrity_after'] = verify_integrity()
        status.update(complete=True, stage='complete', finished_utc=utc())
        write(status_path, status)
        print(json.dumps(dict(complete=True, jobs=len(planned), status=str(status_path))), flush=True)
    except BaseException:
        status.update(stage='failed', error=traceback.format_exc(), finished_utc=utc())
        write(status_path, status)
        raise


if __name__ == '__main__':
    main()
