"""Optimization snapshot IO tests; tiny fake exports, no mesh or field solve."""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import urlopen

from magnet_gui.jobs import JobManager
from magnet_gui.job_results import completed
from magnet_gui.repository import Repository
from magnet_gui.result_archive import ResultArchive, archive_filename
from magnet_gui.schema import project_digest
from magnet_gui.server import make_server
from magnet_gui.storage import ProjectStore

ROOT = Path(__file__).resolve().parents[2]


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def file_hashes(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file()}


class ResultArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = Repository(ROOT).load_case('opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = self.root/'gui/projects'
        self.archive = ResultArchive(self.root, self.directory)

    def make_run(self, suffix='abcde123', *, mode='optimize', state='completed', success=True):
        run = self.root/f'runs/gui_20261117_150000_{suffix}'
        job = dict(id=run.name, mode=mode, status='queued', created_at='2026-11-17T15:00:00.123456+00:00',
                   project_name='保存検証', result_id=None)
        metrics = dict(total_RMS_ppm=1234.567891234, residual_RMS_ppm=8.25,
                       objective_score_ppm=99999., J=0.0099998, mean_mT=50.123456789)
        result = dict(complete=True, nonlinear_relative_residual=4e-14,
                      saved_state_nonlinear_relative_residual=5e-14, mean_constraint_passed=True,
                      metrics=metrics, order=4,
                      optimization=dict(success=success, stop_reason='converged' if success else 'iteration_limit'))
        manifest = dict(complete=True, verification=dict(status='passed'))
        write(run/'job.json', job)
        write(run/'worker_status.json', dict(status=state, result_id=run.name if state == 'completed' else None,
                                            finished_at='2026-11-17T15:05:00+00:00'))
        write(run/'output/project.json', copy.deepcopy(self.project))
        write(run/'output/gui_result.json', dict(mode=mode, result=result, manifest=manifest, input_hash='input',
                                                backend='gpu', evaluations=3))
        write(run/'output/field_manifest.json', manifest)
        for name in ('full_field.npz', 'roi_sections.npz', 'field_state/mesh.vol', 'field_state/potential.sol'):
            path = run/'output'/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'tiny export presence marker; never loaded as a numerical field')
        (run/'output/center_axis.csv').write_text('z_mm,Bx_T,By_T,Bz_T,magnitude_T,gradient_T_m\n0,0.05,0,0,0.05,0\n', encoding='utf-8')
        return run, job, result

    def test_name_uses_jst_start_date_and_total_rms_with_units(self):
        run, job, result = self.make_run()
        filename, started = archive_filename(job, result['metrics'])
        self.assertEqual(started, '2026-11-18T00:00:00.123456+09:00')
        self.assertEqual(filename, 'result_20261118_000000_JST_RMS_total_1234.568ppm_Bmean_50.123457mT__'+run.name+'.json')
        self.assertNotIn('8.250ppm', filename)
        self.assertNotIn('99999', filename)

    def test_archive_preserves_exact_values_source_and_all_run_files(self):
        run, _, result = self.make_run()
        before = file_hashes(run)
        archive = self.archive.ensure(run)
        path = self.directory/archive['filename']
        record = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(record['result_archive']['metrics'], result['metrics'])
        self.assertEqual(record['digest'], project_digest(record['project']))
        self.assertEqual(record['project']['source']['run_id'], run.name)
        self.assertEqual(record['project']['source']['case_path'], f'runs/{run.name}/output/project.json')
        self.assertEqual(record['project']['bodies'], self.project['bodies'])
        self.assertEqual(record['result_archive']['field_directory'], f'runs/{run.name}/output')
        self.assertEqual(file_hashes(run), before)
        self.assertEqual(archive['optimization_status'], 'converged')

    def test_repeat_and_concurrent_saves_publish_one_file_without_replacing_it(self):
        run, _, _ = self.make_run()
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(lambda _: ResultArchive(self.root, self.directory).ensure(run), range(8)))
        self.assertTrue(all(item == outcomes[0] for item in outcomes))
        files = list(self.directory.iterdir())
        self.assertEqual(len(files), 1)
        before, timestamp = files[0].read_bytes(), files[0].stat().st_mtime_ns
        self.assertEqual(self.archive.ensure(run), outcomes[0])
        self.assertEqual(files[0].read_bytes(), before)
        self.assertEqual(files[0].stat().st_mtime_ns, timestamp)

    def test_equal_times_and_metrics_have_distinct_job_filenames(self):
        first, _, _ = self.make_run('00000001')
        second, _, _ = self.make_run('00000002')
        a, b = self.archive.ensure(first), self.archive.ensure(second)
        self.assertNotEqual(a['filename'], b['filename'])
        self.assertEqual(len(list(self.directory.glob('result_*.json'))), 2)

    def test_zero_rms_is_valid_but_nonfinite_negative_and_boolean_metrics_are_not(self):
        _, job, result = self.make_run()
        self.assertIn('RMS_total_0.000ppm', archive_filename(job, {**result['metrics'], 'total_RMS_ppm':0.})[0])
        for key in ('total_RMS_ppm', 'mean_mT'):
            for bad in (float('nan'), float('inf'), -1., True, None, '50'):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    archive_filename(job, {**result['metrics'], key:bad})

    def test_missing_timezone_and_path_like_job_ids_are_rejected(self):
        _, job, result = self.make_run()
        with self.assertRaisesRegex(ValueError, 'タイムゾーン'):
            archive_filename({**job, 'created_at':'2026-11-18T00:00:00'}, result['metrics'])
        for invalid in ('../reference', 'gui_20261117_150000_abcde123/../file', ''):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                archive_filename({**job, 'id':invalid}, result['metrics'])

    def test_unfinished_cancelled_failed_or_single_runs_are_not_archived(self):
        for index, state in enumerate(('queued', 'exporting', 'cancelled', 'failed')):
            run, _, _ = self.make_run(f'{index:08x}', state=state)
            self.assertIsNone(self.archive.ensure(run))
        run, _, _ = self.make_run('ffffffff', mode='single')
        self.assertIsNone(self.archive.ensure(run))
        self.assertFalse(self.directory.exists())

    def test_unconverged_exports_and_failed_native_verification_are_not_published(self):
        run, _, result = self.make_run()
        saved_path = run/'output/gui_result.json'
        saved = json.loads(saved_path.read_text())
        for residual in (1e-12, -1., 2e-8):
            saved['result']['nonlinear_relative_residual'] = residual
            write(saved_path, saved)
            self.assertIsNone(self.archive.ensure(run))
        saved['result']['nonlinear_relative_residual'] = 4e-14
        saved['result']['saved_state_nonlinear_relative_residual'] = 1e-12
        write(saved_path, saved)
        self.assertIn('saved_result_error', self.archive.status(run))
        saved['result']['saved_state_nonlinear_relative_residual'] = 5e-14
        write(saved_path, saved)
        write(run/'output/field_manifest.json', dict(complete=True, verification=dict(status='failed')))
        self.assertIn('saved_result_error', self.archive.status(run))
        self.assertFalse(self.directory.exists())

    def test_iteration_limit_result_is_saved_without_claiming_optimizer_convergence(self):
        run, _, _ = self.make_run(success=False)
        archive = self.archive.ensure(run)
        self.assertEqual(archive['optimization_status'], 'iteration_limit')
        self.assertEqual(archive['stop_reason'], 'iteration_limit')

    def test_missing_export_is_reported_without_changing_numerical_completion(self):
        run, _, _ = self.make_run()
        (run/'output/field_state/mesh.vol').unlink()
        before = file_hashes(run)
        manager = JobManager(self.root, lambda project: {}, project_directory=self.directory)
        state = manager.get(run.name)
        self.assertEqual(state['status'], 'completed')
        self.assertEqual(state['result_id'], run.name)
        self.assertIn('mesh.vol', state['saved_result_error'])
        self.assertNotIn('saved_result', state)
        self.assertTrue(completed(run))
        self.assertEqual(file_hashes(run), before)

    def test_modified_same_name_archive_is_preserved_and_reported(self):
        run, _, _ = self.make_run()
        archive = self.archive.ensure(run)
        path = self.directory/archive['filename']
        record = json.loads(path.read_text(encoding='utf-8'))
        record['result_archive']['metrics']['total_RMS_ppm'] = 0.
        write(path, record)
        before = path.read_bytes()
        self.assertIn('同名', self.archive.status(run)['saved_result_error'])
        self.assertEqual(path.read_bytes(), before)

    def test_backfill_and_project_store_reopen_point_to_exact_result(self):
        run, _, result = self.make_run()
        self.make_run('00000002', state='cancelled')
        self.assertEqual(self.archive.backfill(), [])
        store = ProjectStore(self.directory)
        rows = store.list()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['kind'], 'optimization_result')
        self.assertEqual(row['result_archive']['metrics'], result['metrics'])
        reopened = store.load(row['id'])
        canonical = Repository(self.root).load_case(reopened['source']['run_id'])
        self.assertEqual(reopened, canonical)
        self.assertEqual(reopened['source']['run_id'], run.name)
        for invalid in ('../reference', '/absolute', 'a/b', '..', 'a\\b'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                store.load(invalid)

    def test_http_saved_list_backfills_and_reopens_without_changing_source(self):
        run, _, _ = self.make_run()
        before = file_hashes(run)
        server = make_server(self.root, port=0, project_dir=self.directory)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        def get(path):
            with urlopen(base+path, timeout=10) as response:
                self.assertEqual(response.status, 200)
                return json.loads(response.read())
        try:
            rows = get('/api/projects')
            self.assertEqual(len(rows), 1)
            loaded = get('/api/projects/'+rows[0]['id'])
            self.assertEqual(loaded, get('/api/cases/'+loaded['source']['run_id']))
            self.assertEqual(rows[0]['result_archive']['job_id'], run.name)
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=5)
        self.assertEqual(file_hashes(run), before)


if __name__ == '__main__':
    unittest.main()
