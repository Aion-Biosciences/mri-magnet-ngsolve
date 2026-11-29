"""NMR persistence contracts with analytic field samples; never load or solve FEM."""
import copy
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import zipfile

import numpy as np

from magnet_gui.nmr_service import FORMAT, NmrService, digest
from magnet_gui.repository import Repository
from magnet_gui.result_bundle import read_record
from test_result_bundle import hashes, make_run, rewrite_zip, write_json


class UniformAirReader:
    """Every sampled point has a 50 mT transverse static field."""
    def __init__(self, run):
        self.run = run
        self.provenance = {'verification': 'analytic-test-only', 'new_FEM_solves': 0}
        self.calls = []
        self.closed = False

    def evaluate_air(self, points_mm):
        if self.closed:
            raise ValueError('Analytic test reader is closed')
        points = np.asarray(points_mm, dtype=np.float64)
        self.calls.append(points.copy())
        result = np.zeros(points.shape, dtype=np.float64)
        result[:, 0] = .05
        return result

    def close(self):
        self.closed = True


class NmrServiceTests(unittest.TestCase):
    def setUp(self):
        validation = Path(__file__).resolve().parents[1]/'validation'
        validation.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix='nmr-service-', dir=validation)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run, self.project, _ = make_run(self.root)
        self.repository = Repository(self.root)
        self.factory = Mock(side_effect=UniformAirReader)
        self.service = NmrService(self.root, self.repository, reader_factory=self.factory)
        self.settings = {'accuracy': 'preview'}

    def evaluate(self):
        return self.service.evaluate(self.run.name, self.settings)

    def test_get_defaults_and_coil_preview_need_no_native_reader(self):
        before = hashes(self.run)
        result = self.service.get(self.run.name)
        self.assertTrue(result['available'])
        self.assertIsNone(result['evaluation'])
        self.assertIsNone(result['saved_evaluation'])
        self.assertEqual(result['settings']['half_bandwidth_hz'], 10000.)
        self.assertEqual(result['settings']['receive_bandwidth_hz'], 20000.)
        self.assertEqual(result['settings']['temperature_K'], 298.15)
        self.assertEqual(result['settings']['q_values'], [10., 15., 20.])
        self.assertEqual(result['settings']['nf_db'], 1.)
        self.assertEqual(result['coil']['minimum_magnet_clearance_mm'], 1.)
        self.assertAlmostEqual(result['coil']['centerline_z_mm'], 4.4+1+.25)
        preview = self.service.preview(self.run.name, {
            'coil': {'center_xy_mm': [3., -2.], 'wire_diameter_mm': .6, 'lift_mm': 2.}})
        self.assertEqual(preview['coil']['center_mm'][:2], [3., -2.])
        self.assertAlmostEqual(preview['coil']['center_mm'][2], 4.4+1+2+.3)
        self.assertEqual(preview['coil']['minimum_magnet_clearance_mm'], 3.)
        self.factory.assert_not_called()
        self.assertEqual(hashes(self.run), before)

    def test_preview_rejects_conductor_clearance_below_one_mm(self):
        for clearance in (0., .999, -1.):
            with self.subTest(clearance=clearance), self.assertRaises(ValueError):
                self.service.preview(self.run.name, {'coil': {'clearance_mm': clearance}})
        self.factory.assert_not_called()
        self.assertFalse(self.service.directory.exists())

    def test_uniform_field_volume_frequency_rms_and_empirical_q_noise(self):
        result = self.evaluate()
        report = result['evaluation']
        excitation = report['excitation']
        expected_volume = 4*math.pi/3*6*4*5
        self.assertAlmostEqual(excitation['roi_volume_mm3'], expected_volume)
        self.assertAlmostEqual(excitation['volume_mm3'], expected_volume)
        self.assertEqual(excitation['percent'], 100.)
        self.assertEqual(report['center_B_T'], [.05, 0., 0.])
        self.assertAlmostEqual(report['center_frequency_hz'], report['constants']['gamma_Hz_T']*.05)
        self.assertEqual(report['new_FEM_solves'], 0)
        self.assertEqual(report['native_field_verification']['verification'], 'analytic-test-only')
        level = excitation['convergence']['levels'][-1]
        peak = complex(*level['signal_phasor_peak_V'])
        self.assertGreater(abs(peak), 0.)
        self.assertAlmostEqual(level['signal_rms_V'], abs(peak)/math.sqrt(2), delta=1e-22)
        settings = report['settings']
        temperature = settings['coil_temperature_K']+290*(10**(settings['nf_db']/10)-1)
        for row in report['q_results']:
            resistance = 2*math.pi*report['center_frequency_hz']*report['coil']['inductance_H']/row['q']
            noise = math.sqrt(4*report['constants']['kB_J_K']*resistance*temperature*settings['receive_bandwidth_hz'])
            self.assertAlmostEqual(row['resistance_ohm'], resistance)
            self.assertAlmostEqual(row['noise_rms_V'], noise, delta=1e-22)
            self.assertEqual(row['signal_rms_V'], level['signal_rms_V'])
            self.assertAlmostEqual(row['snr'], level['signal_rms_V']/noise)
        self.assertAlmostEqual(report['q_results'][2]['snr']/report['q_results'][0]['snr'], math.sqrt(2))
        self.factory.assert_called_once_with(self.run)

    def test_evaluation_is_append_only_idempotent_and_get_restores_saved_report(self):
        before = hashes(self.run)
        first = self.evaluate()
        saved = first['saved_evaluation']
        self.assertRegex(saved['id'], r'^nmr_[0-9a-f]{64}$')
        path = Path(saved['path'])
        original_bytes, original_stamp = path.read_bytes(), path.stat().st_mtime_ns
        reader_calls = len(self.service._reader.calls)
        second = self.evaluate()
        self.assertEqual(second, first)
        self.assertEqual(path.read_bytes(), original_bytes)
        self.assertEqual(path.stat().st_mtime_ns, original_stamp)
        self.assertEqual(len(self.service._reader.calls), reader_calls)
        self.assertEqual(hashes(self.run), before)
        record = json.loads(original_bytes)
        self.assertEqual(record['format'], FORMAT)
        self.assertEqual(record['evaluation'], first['evaluation'])
        restored = NmrService(self.root, self.repository, reader_factory=Mock(side_effect=AssertionError('Read-only get')))
        self.assertEqual(restored.get(self.run.name)['evaluation'], first['evaluation'])
        changed = copy.deepcopy(first['settings'])
        changed['coil']['center_xy_mm'] = [1., 0.]
        other = self.service.evaluate(self.run.name, changed)
        self.assertNotEqual(other['saved_evaluation']['id'], saved['id'])
        self.assertEqual(path.read_bytes(), original_bytes)
        self.assertEqual(len(list(path.parent.glob('nmr_*.json'))), 2)

    def test_export_is_new_portable_result_and_import_alone_restores_nmr(self):
        before = hashes(self.run)
        evaluation = self.evaluate()
        saved_id = evaluation['saved_evaluation']['id']
        exported = self.service.export(self.run.name, self.settings, saved_id)
        package = self.repository.bundles.find(exported['id'])
        original_export = package.read_bytes()
        record = read_record(package)
        self.assertEqual(record['nmr_evaluation_id'], saved_id)
        self.assertIn('_NMR_', package.name)
        self.assertEqual(exported['download_url'], '/api/results/'+exported['id']+'/download')
        self.assertEqual(len(list(self.repository.bundles.directory.glob('*.magnetresult'))), 2)
        with zipfile.ZipFile(package) as archive:
            assessment = json.loads(archive.read('output/nmr_evaluation.json'))
            self.assertEqual(assessment['evaluation']['settings'], evaluation['settings'])
            self.assertEqual(assessment['evaluation'], evaluation['evaluation'])
            self.assertEqual(archive.read('output/field_state/potential.sol'),
                             (self.run/'output/field_state/potential.sol').read_bytes())
        second = self.service.export(self.run.name, self.settings, saved_id)
        self.assertEqual(second, exported)
        self.assertEqual(package.read_bytes(), original_export)
        self.assertEqual(hashes(self.run), before)
        detached_root = self.root/'detached-workspace'
        detached = Repository(detached_root)
        imported = detached.bundles.import_file(package)
        self.assertEqual(imported['id'], exported['id'])
        self.assertFalse((detached_root/'runs').exists())
        self.assertFalse((detached_root/'gui/nmr_evaluations').exists())
        factory = Mock(side_effect=AssertionError('Imported report needs no native field reader'))
        restored = NmrService(detached_root, detached, reader_factory=factory).get(imported['id'])
        self.assertTrue(restored['available'])
        self.assertEqual(restored['evaluation'], evaluation['evaluation'])
        self.assertEqual(restored['settings'], evaluation['settings'])
        self.assertEqual(restored['source']['result_id'], imported['id'])
        self.assertEqual(restored['source']['field_signature'], evaluation['source']['field_signature'])
        factory.assert_not_called()

    def test_cached_selection_is_restored_without_rewriting_either_assessment(self):
        original_run = hashes(self.run)
        first = self.evaluate()
        changed = copy.deepcopy(first['settings'])
        changed['coil']['center_xy_mm'] = [2., 0.]
        second = self.service.evaluate(self.run.name, changed)
        self.assertEqual(self.service.get(self.run.name)['evaluation'], second['evaluation'])
        folder = Path(first['saved_evaluation']['path']).parent
        before = hashes(folder)
        assessment_paths = list(folder.glob('nmr_*.json'))
        stamps = {path.name: path.stat().st_mtime_ns for path in assessment_paths}
        sampled_calls = len(self.service._reader.calls)
        selected = self.evaluate()
        self.assertEqual(selected['evaluation'], first['evaluation'])
        self.assertEqual(len(self.service._reader.calls), sampled_calls)
        self.assertEqual({path.name: path.stat().st_mtime_ns for path in assessment_paths}, stamps)
        after = hashes(folder)
        self.assertEqual({key: value for key, value in before.items() if key != 'latest.json'},
                         {key: value for key, value in after.items() if key != 'latest.json'})
        pointer = json.loads((folder/'latest.json').read_bytes())
        self.assertIn(first['saved_evaluation']['id'], pointer.values())
        self.assertNotIn('evaluation', pointer)
        self.assertNotIn('settings', pointer)
        factory = Mock(side_effect=AssertionError('Selection restore needs no native field reader'))
        restarted = NmrService(self.root, self.repository, reader_factory=factory)
        restored = restarted.get(self.run.name)
        self.assertEqual(restored['evaluation'], first['evaluation'])
        self.assertEqual(restored['settings'], first['settings'])
        factory.assert_not_called()
        self.assertEqual(hashes(self.run), original_run)

    def test_export_rejects_settings_changed_after_evaluation(self):
        evaluation = self.evaluate()
        changed = copy.deepcopy(evaluation['settings'])
        changed['coil']['inner_diameter_mm'] += 1.
        with self.assertRaisesRegex(ValueError, '一致'):
            self.service.export(self.run.name, changed, evaluation['saved_evaluation']['id'])
        self.assertFalse(self.repository.bundles.directory.exists())

    def test_export_rejects_evaluation_from_a_different_field(self):
        evaluation = self.evaluate()
        other_run, _, _ = make_run(self.root, suffix='9876abcd')
        manifest_path = other_run/'output/field_manifest.json'
        manifest = json.loads(manifest_path.read_bytes())
        manifest['fixture_variant'] = 'different-saved-field'
        write_json(manifest_path, manifest)
        with self.assertRaises(ValueError):
            self.service.export(other_run.name, self.settings, evaluation['saved_evaluation']['id'])
        self.assertFalse(self.repository.bundles.directory.exists())

    def test_unconverged_result_is_not_evaluated(self):
        write_json(self.run/'worker_status.json', {'status': 'running'})
        unavailable = self.service.get(self.run.name)
        self.assertFalse(unavailable['available'])
        self.assertIsNone(unavailable['evaluation'])
        with self.assertRaisesRegex(ValueError, '収束'):
            self.evaluate()
        self.factory.assert_not_called()

    def test_all_settings_entry_points_validate_object_types_and_finite_values(self):
        invalid = [[], 'settings', False, {'coil': []}, {'coil': None},
                   {'q_values': [float('nan')]}, {'coil': {'clearance_mm': True}},
                   {'coil': {'center_xy_mm': [0., float('inf')]}}]
        for settings in invalid:
            for operation in ('preview', 'evaluate', 'export'):
                with self.subTest(settings=settings, operation=operation), self.assertRaises(ValueError):
                    args = (self.run.name, settings, 'nmr_'+'a'*64) if operation == 'export' else (self.run.name, settings)
                    getattr(self.service, operation)(*args)
        self.factory.assert_not_called()
        self.assertFalse(self.service.directory.exists())

    def test_malformed_saved_assessment_is_never_exported_or_replaced(self):
        evaluation = self.evaluate()
        identifier = evaluation['saved_evaluation']['id']
        path = Path(evaluation['saved_evaluation']['path'])
        original = json.loads(path.read_bytes())
        malformed = []
        for report in (None, [], {'source': None}):
            record = copy.deepcopy(original)
            record['evaluation'] = report
            record['digest'] = digest(report)
            malformed.append(record)
        wrong_id = copy.deepcopy(original)
        wrong_id['evaluation']['evaluation_id'] = 'nmr_'+'b'*64
        wrong_id['digest'] = digest(wrong_id['evaluation'])
        malformed.append(wrong_id)
        damaged = copy.deepcopy(original)
        damaged['evaluation']['excitation']['percent'] = 0.
        malformed.append(damaged)  # Old digest must not authenticate changed numeric results.
        for key in ('settings', 'coil'):
            record = copy.deepcopy(original)
            record['evaluation'][key] = []
            record['digest'] = digest(record['evaluation'])
            malformed.append(record)
        for record in malformed:
            with self.subTest(record_type=type(record['evaluation']).__name__):
                write_json(path, record)
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    self.service.export(self.run.name, self.settings, identifier)
                with self.assertRaises(ValueError):
                    self.evaluate()
                self.assertEqual(path.read_bytes(), before)
        self.assertFalse(self.repository.bundles.directory.exists())

    def test_imported_base_filename_cannot_escape_result_library(self):
        evaluation = self.evaluate()
        exported = self.service.export(self.run.name, self.settings, evaluation['saved_evaluation']['id'])
        package = self.repository.bundles.find(exported['id'])
        record = read_record(package)
        record['base_result_filename'] = '../escaped.magnetresult'
        tampered = self.root/'unsafe-filename.magnetresult'
        rewrite_zip(package, tampered, replace={'record.json': json.dumps(record).encode()})
        isolated_root = self.root/'isolated-library'
        repository = Repository(isolated_root)
        imported = repository.bundles.import_file(tampered)
        service = NmrService(isolated_root, repository, reader_factory=Mock(side_effect=AssertionError('No field evaluation')))
        before = hashes(isolated_root)
        with self.assertRaises(ValueError):
            service.export(imported['id'], self.settings, evaluation['saved_evaluation']['id'])
        self.assertEqual(hashes(isolated_root), before)

    def test_failed_switch_to_another_field_does_not_poison_previous_reader(self):
        self.evaluate()
        other_run, _, _ = make_run(self.root, suffix='87654321')
        def factory(run):
            if run == other_run:
                raise ValueError('Second result native data rejected')
            return UniformAirReader(run)
        self.factory.side_effect = factory
        _, _, other_source = self.service._context(other_run.name)
        with self.assertRaisesRegex(ValueError, 'native data rejected'):
            self.service._field_evaluator(other_run, other_source)
        _, _, original_source = self.service._context(self.run.name)
        field = self.service._field_evaluator(self.run, original_source)
        np.testing.assert_array_equal(field([[2.345, 0., 30.]]), [[.05, 0., 0.]])


if __name__ == '__main__':
    unittest.main()
