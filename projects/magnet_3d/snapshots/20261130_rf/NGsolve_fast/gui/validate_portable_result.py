"""Package one completed result and verify detached readback without solving."""
from pathlib import Path
import json
import tempfile
import time
import zipfile

from magnet_gui.result_archive import ResultArchive
from magnet_gui.result_bundle import BundleStore, read_record, sha_file
from magnet_gui.repository import Repository
from magnet_gui.storage import ProjectStore


def main():
    root = Path(__file__).resolve().parents[1]
    run = root/'runs/gui_20261128_223802_259c5d34'
    # Numerical evidence selected for publication; never write to the run.
    paths = [p for p in run.rglob('*') if p.is_file() and
             (p.relative_to(run).parts[0] == 'output' or
              (p.relative_to(run).parts[0] in ('logs', 'results') and p.suffix in ('.json', '.jsonl', '.csv', '.txt')))]
    before = {p:sha_file(p) for p in paths}
    started = time.perf_counter()
    saved = ResultArchive(root).ensure(run, force=True)
    packaging_seconds = time.perf_counter()-started
    path = Path(saved['path'])
    record = read_record(path)
    with tempfile.TemporaryDirectory(prefix='magnet-detached-') as temporary:
        detached = Path(temporary)
        bundle_store = BundleStore(detached)
        imported = bundle_store.import_file(path)
        assert not (detached/'runs').exists()
        project = ProjectStore(bundle_store.directory, root=detached).load(imported['id'])
        repository = Repository(detached)
        results = repository.results(imported['id'])
        original = json.loads((run/'output/gui_result.json').read_text(encoding='utf-8'))
        assert results['metrics'] == original['result']['metrics']
        assert project['bodies'] == record['project']['bodies']
        assert project['source']['run_id'] == imported['id']
        assert results['axis']['count'] == 601
        grids = {}
        for item in results['fields']:
            field = repository.field(imported['id'], item['id'])
            grids[item['id']] = {'vectors':len(field['B_T'])//3, 'units':field['units']}
        cache = bundle_store.mount(imported['id'])
        for name, entry in record['files'].items():
            assert sha_file(cache/name) == entry['sha256']
        assert sha_file(bundle_store.find(imported['id'])) == sha_file(path)
    assert before == {p:sha_file(p) for p in paths}
    report = dict(status='passed', source_run=run.name, bundle_id=record['id'], file=str(path),
        bytes=path.stat().st_size, MiB=path.stat().st_size/1024**2, contents=len(record['files']),
        uncompressed_bytes=sum(entry['bytes'] for entry in record['files'].values()),
        packaging_seconds=packaging_seconds, name=project['name'], metrics=results['metrics'],
        axis_points=results['axis']['count'], fields=grids,
        derived_roi_samples=results['derived_quantities']['roi_samples'],
        unchanged_source_files=len(before), source_bytes_unchanged=True,
        standalone_copy_reopened=True, every_payload_sha256_verified=True,
        new_FEM_solves=0, optimization_runs=0)
    destination = root/'gui/validation/portable_result_20261129.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
