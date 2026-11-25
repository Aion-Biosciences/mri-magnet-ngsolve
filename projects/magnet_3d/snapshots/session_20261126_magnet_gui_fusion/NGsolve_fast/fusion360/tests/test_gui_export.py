"""Regression coverage for GUI JSON exports and trustworthy result matching.

No Fusion application, native CAD kernel, FEM solve, or input-source writes.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from test_section_data import ROOT, LATEST_NAME, digest, synthetic_archive
from section_data import SectionDataError, build_section, discover_results, load_result


USER_EXPORT = Path('C:/Users/shiro/Downloads/98磁石・27角度___ROI_z_40_mm.json')


def js_number_roundtrip(value):
    """Model the harmless loss of `.0` by JSON.stringify, preserving booleans."""
    if isinstance(value, dict):
        return {key: js_number_roundtrip(item) for key, item in value.items()}
    if isinstance(value, list):
        return [js_number_roundtrip(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


class GUIExportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.archives = self.directory / 'archives'
        self.archives.mkdir()

    def write(self, value, path):
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf8')
        return path

    def archive(self, record=None):
        value = copy.deepcopy(synthetic_archive() if record is None else record)
        value['digest'] = digest(value['project'])
        return self.write(value, self.archives / 'result_fixture.json')

    def test_standalone_export_keeps_geometry_without_inventing_result_metrics(self):
        project = synthetic_archive()['project']
        path = self.write(project, self.directory / 'GUI出力.json')
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        result = load_result(path)
        self.assertEqual(result['input_format'], 'gui_export')
        self.assertEqual(result['result_verification'], 'unverified_geometry')
        self.assertEqual(result['project'], project)
        self.assertEqual(result['metrics'], {})
        self.assertEqual(result['archive'], {})
        self.assertEqual(result['optimization_status'], 'unknown')
        for field in ('started_at', 'started_at_jst', 'started_timestamp'):
            self.assertIsNone(result[field])
        plan = build_section(result, 0)
        self.assertEqual((plan['magnet_count'], plan['yoke_count']), (1, 0))
        self.assertTrue(plan['warnings'], 'Unverified exported geometry needs a visible notice')
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)
        self.assertEqual(result['file_sha256'], hashlib.sha256(before[0]).hexdigest())

    def test_js_numeric_roundtrip_matches_full_project_and_keeps_both_identities(self):
        record = synthetic_archive()
        archive_path = self.archive(record)
        project = js_number_roundtrip(record['project'])
        self.assertNotEqual(digest(project), record['digest'])
        path = self.write(project, self.directory / 'GUI出力.json')
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (path, archive_path)}
        result = load_result(path, archives_directory=self.archives)
        self.assertEqual(result['input_format'], 'gui_export')
        self.assertEqual(result['result_verification'], 'matched_archive')
        self.assertEqual(result['project'], project)
        self.assertEqual(result['project_digest'], digest(project))
        self.assertEqual(result['metrics'], record['result_archive']['metrics'])
        self.assertEqual(result['started_at'], record['result_archive']['started_at'])
        self.assertEqual(result['optimization_status'], 'iteration_limit')
        self.assertEqual(Path(result['path']), path.resolve())
        self.assertEqual(result['file_sha256'], hashlib.sha256(before[path][0]).hexdigest())
        self.assertEqual(Path(result['archive_match']['path']), archive_path.resolve())
        self.assertEqual(result['archive_match']['file_sha256'], hashlib.sha256(before[archive_path][0]).hexdigest())
        self.assertEqual(result['archive_match']['project_digest'], record['digest'])
        for p, expected in before.items():
            self.assertEqual((p.read_bytes(), p.stat().st_mtime_ns), expected)

    def test_same_job_id_with_edited_vertex_does_not_inherit_result_metrics(self):
        record = synthetic_archive()
        self.archive(record)
        project = copy.deepcopy(record['project'])
        project['bodies'][0]['geometry']['vertices_mm'][0][0] += 0.125
        result = load_result(self.write(project, self.directory/'edited.json'), archives_directory=self.archives)
        self.assertEqual(result['result_id'], record['result_archive']['result_id'])
        self.assertEqual(result['result_verification'], 'unverified_geometry')
        self.assertEqual(result['metrics'], {})
        self.assertEqual(result['project']['bodies'], project['bodies'])
        self.assertIsNone(result['started_at'])

    def test_boolean_metadata_is_not_equal_to_numeric_one(self):
        record = synthetic_archive()
        record['project']['metadata'] = {'switch': True}
        self.archive(record)
        project = copy.deepcopy(record['project'])
        project['metadata']['switch'] = 1
        result = load_result(self.write(project, self.directory/'typed.json'), archives_directory=self.archives)
        self.assertEqual(result['result_verification'], 'unverified_geometry')
        self.assertEqual(result['metrics'], {})

    def test_metadata_change_prevents_full_project_match_even_with_same_geometry(self):
        record = synthetic_archive()
        self.archive(record)
        project = copy.deepcopy(record['project'])
        project['name'] += ' edited'
        result = load_result(self.write(project, self.directory/'renamed.json'), archives_directory=self.archives)
        self.assertEqual(result['result_verification'], 'unverified_geometry')
        self.assertEqual(result['metrics'], {})

    def test_corrupt_archive_is_never_reinterpreted_as_plain_project(self):
        record = synthetic_archive()
        record['digest'] = '0' * 64
        # Even a malformed wrapper also advertising schema_version must not
        # reach the permissive exported-geometry branch.
        record['schema_version'] = '1.0'
        path = self.write(record, self.directory/'corrupt.json')
        with self.assertRaises(SectionDataError):
            load_result(path, archives_directory=self.archives)

    def test_corrupt_matching_candidate_cannot_supply_metrics(self):
        record = synthetic_archive()
        record['digest'] = '0' * 64
        self.write(record, self.archives/'result_corrupt.json')
        path = self.write(record['project'], self.directory/'export.json')
        result = load_result(path, archives_directory=self.archives)
        self.assertEqual(result['result_verification'], 'unverified_geometry')
        self.assertEqual(result['metrics'], {})

    def test_discovery_never_lists_raw_export_as_an_optimization_archive(self):
        record = synthetic_archive()
        archive_path = self.archive(record)
        self.write(record['project'], self.archives/'result_newest_export.json')
        records = discover_results(self.archives)
        self.assertEqual([Path(item['path']) for item in records], [archive_path.resolve()])
        self.assertEqual(records[0]['input_format'], 'archive')
        self.assertEqual(records[0]['result_verification'], 'archive_integrity')

    def test_plain_export_still_validates_computed_origin_units_and_all_geometry(self):
        for fault in ('not_computed', 'bad_run', 'units', 'unknown_geometry'):
            project = synthetic_archive()['project']
            if fault == 'not_computed':
                project['source']['computed'] = False
            elif fault == 'bad_run':
                project['source']['run_id'] = 'not-a-gui-run'
            elif fault == 'units':
                project['units']['length'] = 'cm'
            else:
                project['bodies'][0]['geometry']['kind'] = 'unknown'
            with self.subTest(fault=fault), self.assertRaises(SectionDataError):
                load_result(self.write(project, self.directory/'bad_export.json'))

    @unittest.skipUnless(USER_EXPORT.is_file() and (ROOT/'gui/projects'/LATEST_NAME).is_file(),
                         'User-reported export and its saved result are not in this checkout')
    def test_reported_user_export_matches_latest_saved_result_without_modification(self):
        archive_path = ROOT/'gui/projects'/LATEST_NAME
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (USER_EXPORT, archive_path)}
        archived = load_result(archive_path)
        result = load_result(USER_EXPORT, archives_directory=ROOT/'gui/projects')
        self.assertEqual(result['result_verification'], 'matched_archive')
        self.assertEqual(result['metrics'], archived['metrics'])
        self.assertEqual(result['result_id'], 'gui_20261113_004512_c448fcb4')
        for depth in (-30, 0, 30):
            expected = build_section(archived, depth)
            actual = build_section(result, depth)
            self.assertEqual((actual['magnet_count'], actual['yoke_count']), (10, 1))
            self.assertEqual(actual['bodies'], expected['bodies'])
        for p, expected in before.items():
            self.assertEqual((p.read_bytes(), p.stat().st_mtime_ns), expected)


if __name__ == '__main__':
    unittest.main()
