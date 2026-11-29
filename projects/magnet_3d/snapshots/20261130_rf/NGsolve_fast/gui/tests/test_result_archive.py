"""Automatic portable result publication with tiny samples, never an FEM solve."""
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
from magnet_gui.server import make_server
from magnet_gui.storage import ProjectStore
from test_result_bundle import make_run, hashes, write_json


class ResultArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='result_archive_')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = self.root/'gui/projects'
        self.archive = ResultArchive(self.root, self.directory)

    def test_name_uses_jst_start_date_actual_conditions_total_rms_and_units(self):
        run, project, result = make_run(self.root)
        job = json.loads((run/'job.json').read_text(encoding='utf-8'))
        job['created_at'] = '2026-11-29T15:00:00.123456+00:00'
        filename, started = archive_filename(job, result['metrics'], project)
        self.assertEqual(started, '2026-11-30T00:00:00.123456+09:00')
        self.assertTrue(filename.startswith('result_20261130_000000_JST_M2I2O0_A0_4p4x4p4_D70_Z30_'))
        self.assertTrue(filename.endswith('_RMS1234.568ppm_Bmean50.123457mT_abcde123.magnetresult'))
        self.assertNotIn('8.250ppm', filename)
        self.assertNotIn('99999', filename)

    def test_equal_times_and_metrics_keep_distinct_calculations(self):
        first, _, _ = make_run(self.root, '00000001')
        second, _, _ = make_run(self.root, '00000002')
        a, b = self.archive.ensure(first), self.archive.ensure(second)
        self.assertNotEqual(a['filename'], b['filename'])
        self.assertNotEqual(a['id'], b['id'])
        self.assertEqual(len(list(self.directory.glob('*.magnetresult'))), 2)

    def test_zero_rms_valid_nonfinite_negative_and_boolean_metrics_invalid(self):
        run, project, result = make_run(self.root)
        job = json.loads((run/'job.json').read_text(encoding='utf-8'))
        self.assertIn('_RMS0.000ppm', archive_filename(job, {**result['metrics'], 'total_RMS_ppm': 0.}, project)[0])
        for key in ('total_RMS_ppm', 'mean_mT'):
            for bad in (float('nan'), float('inf'), -1., True, None, '50'):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    archive_filename(job, {**result['metrics'], key: bad}, project)

    def test_timezone_and_path_like_job_ids_are_validated(self):
        run, project, result = make_run(self.root)
        job = json.loads((run/'job.json').read_text(encoding='utf-8'))
        with self.assertRaisesRegex(ValueError, 'タイムゾーン'):
            archive_filename({**job, 'created_at': '2026-11-30T00:00:00'}, result['metrics'], project)
        for invalid in ('../reference', 'gui_20261129_120000_abcde123/../file', ''):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                archive_filename({**job, 'id': invalid}, result['metrics'], project)

    def test_unfinished_cancelled_failed_and_single_runs_are_not_archived(self):
        for index, state in enumerate(('queued', 'exporting', 'cancelled', 'failed')):
            run, _, _ = make_run(self.root, f'{index:08x}', state=state)
            self.assertIsNone(self.archive.ensure(run))
        run, _, _ = make_run(self.root, 'ffffffff')
        path = run/'output/gui_result.json'
        saved = json.loads(path.read_text(encoding='utf-8'))
        saved['mode'] = 'single'
        write_json(path, saved)
        self.assertIsNone(self.archive.ensure(run))
        self.assertEqual(list(self.directory.glob('*.magnetresult')), [])

    def test_historical_runs_wait_for_explicit_export(self):
        run, _, _ = make_run(self.root)
        path = run/'job.json'
        job = json.loads(path.read_text(encoding='utf-8'))
        job.pop('result_storage')
        write_json(path, job)
        before = hashes(run)
        self.assertIsNone(self.archive.ensure(run))
        self.assertEqual(self.archive.backfill(), [])
        self.assertEqual(list(self.directory.glob('*.magnetresult')), [])
        self.assertIsNotNone(self.archive.ensure(run, force=True))
        self.assertEqual(hashes(run), before)

    def test_saved_state_residual_must_pass_even_when_original_field_converged(self):
        run, _, _ = make_run(self.root)
        path = run/'output/gui_result.json'
        saved = json.loads(path.read_text(encoding='utf-8'))
        saved['result']['saved_state_nonlinear_relative_residual'] = 1e-12
        write_json(path, saved)
        self.assertTrue(completed(run))
        self.assertIn('saved_result_error', self.archive.status(run))
        self.assertEqual(list(self.directory.glob('*.magnetresult')), [])

    def test_iteration_limit_result_keeps_optimizer_status_distinct_from_field_convergence(self):
        run, _, _ = make_run(self.root)
        path = run/'output/gui_result.json'
        saved = json.loads(path.read_text(encoding='utf-8'))
        saved['result']['optimization'] = dict(success=False, stop_reason='iteration_limit')
        write_json(path, saved)
        metadata = self.archive.ensure(run)
        self.assertEqual(metadata['optimization_status'], 'iteration_limit')
        self.assertEqual(metadata['stop_reason'], 'iteration_limit')

    def test_missing_export_error_keeps_numerical_completion_and_source_unchanged(self):
        run, _, _ = make_run(self.root)
        (run/'output/field_state/mesh.vol').unlink()
        before = hashes(run)
        state = JobManager(self.root, lambda project: {}, project_directory=self.directory).get(run.name)
        self.assertEqual(state['status'], 'completed')
        self.assertEqual(state['result_id'], run.name)
        self.assertIn('mesh.vol', state['saved_result_error'])
        self.assertNotIn('saved_result', state)
        self.assertTrue(completed(run))
        self.assertEqual(hashes(run), before)

    def test_project_store_loads_portable_id_and_rejects_invalid_identifiers(self):
        run, _, result = make_run(self.root)
        metadata = self.archive.ensure(run)
        store = ProjectStore(self.directory, root=self.root)
        rows = store.list()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['kind'], 'optimization_result')
        self.assertEqual(row['result_archive']['metrics'], result['metrics'])
        reopened = store.load(row['id'])
        self.assertEqual(reopened, Repository(self.root).load_case(metadata['id']))
        self.assertEqual(reopened['source']['run_id'], metadata['id'])
        for invalid in ('../reference', '/absolute', 'a/b', '..', 'a\\b'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                store.load(invalid)

    def test_http_saved_results_reopen_without_modifying_source(self):
        run, _, _ = make_run(self.root)
        self.archive.ensure(run)
        before = hashes(run)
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
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        self.assertEqual(hashes(run), before)


if __name__ == '__main__':
    unittest.main()
