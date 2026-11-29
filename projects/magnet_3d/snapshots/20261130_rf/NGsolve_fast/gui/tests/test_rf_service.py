"""RF provenance and portable condition records; no FEM deserialization or solve."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from magnet_gui.repository import Repository
from magnet_gui.rf_service import RfService
from magnet_gui.rf_results import digest, validate_record
from magnet_gui.result_bundle import read_record
from test_result_bundle import make_run, hashes, write_json, rewrite_zip


class RfServiceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='rf-service-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run, self.project, _ = make_run(self.root)
        self.repository = Repository(self.root)
        self.service = RfService(self.root, self.repository)

    def context(self):
        result = self.service.context(self.run.name)
        self.assertTrue(result['available'], result.get('reason'))
        return result

    def test_defaults_preview_are_read_only_and_no_rf_results_claimed(self):
        before = hashes(self.run)
        context = self.context()
        self.assertTrue(context['capabilities']['solver_available'])
        self.assertEqual(context['capabilities']['stage'], 4)
        self.assertTrue(context['capabilities']['rf_optimize'])
        self.assertIsNone(context['design_id'])
        self.assertEqual(context['geometry']['validation']['status'], 'passed')
        self.assertFalse(self.service.directory.exists())
        self.service.preview(self.run.name, context['design'])
        self.assertEqual(hashes(self.run), before)
        self.assertEqual(context['project']['bodies'], self.project['bodies'])
        self.assertTrue(all(len(context['source_dc'][key]) == 64 for key in
            ('field_signature', 'project_sha256', 'field_manifest_sha256', 'geometry_sha256', 'material_sha256', 'roi_sha256')))

    def test_save_is_append_only_idempotent_and_restores_selection(self):
        before = hashes(self.run)
        first = self.service.save(self.run.name, self.context()['design'])
        path = self.service._path(first['source_dc'], first['id'])
        data, stamp = path.read_bytes(), path.stat().st_mtime_ns
        same = self.service.save(self.run.name, first['design'])
        self.assertEqual(same['id'], first['id'])
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (data, stamp))
        other = copy.deepcopy(first['design'])
        other['coil']['lift_m'] += .001
        second = self.service.save(self.run.name, other)
        self.assertNotEqual(second['id'], first['id'])
        self.assertEqual(self.context()['design_id'], second['id'])
        restored = self.service.load(self.run.name, first['id'])
        self.assertEqual(restored['design'], first['design'])
        self.assertEqual(hashes(self.run), before)
        self.assertEqual(first['record']['verification']['numerical'], 'not_run')
        self.assertTrue(all(value is None for value in first['record']['results'].values()))

    def test_source_cannot_be_switched_or_display_geometry_tampered(self):
        design = self.context()['design']
        bad = copy.deepcopy(design)
        bad['source_dc']['geometry_sha256'] = 'a'*64
        with self.assertRaisesRegex(ValueError, '別の静磁場'):
            self.service.preview(self.run.name, bad)
        altered = copy.deepcopy(self.project)
        altered['bodies'][0]['geometry']['vertices_mm'][0][0] += 1
        write_json(self.run/'output/project.json', altered)
        unavailable = self.service.context(self.run.name)
        self.assertFalse(unavailable['available'])
        self.assertIn('保存3D場', unavailable['reason'])

    def test_changed_native_file_invalidates_verified_cache(self):
        self.context()
        (self.run/'output/field_state/potential.sol').write_bytes(b'changed native evidence')
        result = self.service.context(self.run.name)
        self.assertFalse(result['available'])
        self.assertIn('変更', result['reason'])

    def test_import_checks_fingerprint_and_accepts_data_only_draft(self):
        saved = self.service.save(self.run.name, self.context()['design'])
        restored = self.service.import_design(self.run.name, saved['record'])
        self.assertEqual(restored['id'], saved['id'])
        draft = {'format':'magnet-rf-design-export/1.0', 'design':saved['design']}
        self.assertEqual(self.service.import_design(self.run.name, draft)['id'], saved['id'])
        self.assertEqual(self.service.import_design(self.run.name, saved['design'])['id'], saved['id'])
        bad = copy.deepcopy(saved['record'])
        bad['results']['Qinternal'] = 100
        with self.assertRaisesRegex(ValueError, '未計算'):
            self.service.import_design(self.run.name, bad)
        with self.assertRaises(ValueError):
            self.service.load(self.run.name, '../../reference')

    def test_additive_metadata_defaults_preserve_old_record_digest(self):
        saved = self.service.save(self.run.name, self.context()['design'])
        older = copy.deepcopy(saved['record'])
        older['design'].pop('measurement_reference')
        older['design'].pop('storage')
        older['design']['receiver'].pop('filter_reference')
        older['digest'] = digest(older['design'])
        older['id'] = 'rfdesign_'+older['digest']
        self.assertEqual(validate_record(older), older)
        path = self.service._path(saved['source_dc'], older['id'])
        write_json(path, older)
        before = path.read_bytes()
        loaded = self.service.load(self.run.name, older['id'])
        self.assertEqual(loaded['record'], older)
        self.assertIsNone(loaded['design']['measurement_reference']['measurement_id'])
        self.assertIsNone(loaded['design']['receiver']['filter_reference'])
        self.assertEqual(path.read_bytes(), before)
        self.assertNotEqual(self.service.save(self.run.name, loaded['design'])['id'], older['id'])
        malformed = copy.deepcopy(older)
        malformed['design']['coil'].pop('turns')
        malformed['digest'] = digest(malformed['design'])
        malformed['id'] = 'rfdesign_'+malformed['digest']
        with self.assertRaisesRegex(ValueError, '正規化'):
            validate_record(malformed)

    def test_storage_unknown_counts_are_not_zero_or_guaranteed_to_fit(self):
        initial = self.context()['storage_estimate']
        self.assertIsNone(initial['components']['source_dc_bytes'])
        self.assertGreater(initial['source_dc_known_bytes'], 0)
        self.assertIsNone(initial['estimated_total_bytes'])
        self.assertIsNone(initial['fits_bundle_limit'])
        saved = self.service.save(self.run.name, self.context()['design'])
        exported = self.service.export(self.run.name, saved['id'])
        meta = read_record(self.repository.bundles.find(exported['id']))
        context = self.service.context(exported['id'])
        estimate = context['storage_estimate']
        expected = sum(entry['bytes'] for name, entry in meta['files'].items() if name != 'output/rf_design.json')
        self.assertEqual(estimate['components']['source_dc_bytes'], expected)
        self.assertEqual(estimate['source_dc_basis'], 'retained_uncompressed_entries')
        self.assertIsNone(estimate['components']['native_complex_av_bytes'])
        self.assertFalse(estimate['solver_measured'])

    def test_portable_export_reloads_without_original_run_and_does_not_rewrite_dc(self):
        before = hashes(self.run)
        saved = self.service.save(self.run.name, self.context()['design'])
        exported = self.service.export(self.run.name, saved['id'])
        package = self.repository.bundles.find(exported['id'])
        package_bytes = package.read_bytes()
        meta = read_record(package)
        self.assertEqual(meta['version'], 2)
        self.assertEqual(meta['rf']['status'], 'conditions_only')
        self.assertEqual(meta['rf_design_id'], saved['id'])
        self.assertIn('_RF_PCB_T3_ID12mm_L1_', package.name)
        self.assertEqual(self.service.export(self.run.name, saved['id']), exported)
        self.assertEqual(package.read_bytes(), package_bytes)
        self.assertEqual(hashes(self.run), before)
        with zipfile.ZipFile(package) as archive:
            self.assertFalse(any(name.endswith('.py') for name in archive.namelist()))
            self.assertEqual(archive.read('output/field_state/potential.sol'),
                             (self.run/'output/field_state/potential.sol').read_bytes())
        detached_root = self.root/'detached'
        detached = Repository(detached_root)
        imported = detached.bundles.import_file(package)
        service = RfService(detached_root, detached)
        payload = service.context(imported['id'])
        self.assertTrue(payload['available'], payload.get('reason'))
        self.assertEqual(payload['design_id'], saved['id'])
        self.assertEqual(payload['source_dc']['field_signature'], saved['source_dc']['field_signature'])
        self.assertEqual(payload['source_dc']['result_id'], imported['id'])
        self.assertEqual(payload['design']['source_dc'], payload['source_dc'])
        self.assertFalse((detached_root/'runs').exists())
        rebound = service.save(imported['id'], payload['design'])
        self.assertEqual(rebound['design']['source_dc']['result_id'], imported['id'])
        self.assertEqual(service.load(imported['id'], saved['id'])['record'], saved['record'])

    def test_rf_section_source_substitution_rejected_even_if_zip_hashes_are_updated(self):
        saved = self.service.save(self.run.name, self.context()['design'])
        exported = self.service.export(self.run.name, saved['id'])
        package = self.repository.bundles.find(exported['id'])
        with zipfile.ZipFile(package) as archive:
            meta = json.loads(archive.read('record.json'))
            rf = json.loads(archive.read('output/rf_design.json'))
        rf['design']['source_dc']['field_signature'] = 'b'*64
        rf['source_dc']['field_signature'] = 'b'*64
        rf['digest'] = digest(rf['design'])
        rf['id'] = 'rfdesign_'+rf['digest']
        validate_record(rf)
        data = json.dumps(rf).encode()
        meta['rf']['design_id'] = meta['rf_design_id'] = rf['id']
        meta['files']['output/rf_design.json'] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        bad = self.root/'substituted.magnetresult'
        rewrite_zip(package, bad, replace={'output/rf_design.json':data, 'record.json':json.dumps(meta).encode()})
        with self.assertRaisesRegex(ValueError, '静磁場'):
            read_record(bad)

    def test_legacy_case_and_unconverged_source_have_no_rf_context(self):
        self.assertFalse(self.service.context('d05_reference')['available'])
        write_json(self.run/'worker_status.json', dict(status='failed'))
        self.assertFalse(self.service.context(self.run.name)['available'])


if __name__ == '__main__':
    unittest.main()
