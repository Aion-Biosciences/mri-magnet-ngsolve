"""Portable result integration tests using tiny analytic samples, never FEM."""
from concurrent.futures import ThreadPoolExecutor
import copy
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from magnet_gui.condition_identity import describe_condition
from magnet_gui.repository import Repository
from magnet_gui.result_archive import ResultArchive
from magnet_gui.result_bundle import BundleStore, REQUIRED, read_record
from magnet_gui.schema import SCHEMA_VERSION, UNITS, project_digest, validate_project
from magnet_gui.storage import ProjectStore


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def hashes(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file()}


def tiny_project():
    bodies = []
    for side in (-1, 1):
        cx = 10.*side
        bodies.append(dict(id=f'magnet_{side}', name='棒磁石', role='magnet',
                           geometry=dict(kind='prism', vertices_mm=[[cx-2.2, 0.], [cx+2.2, 0.],
                                                                   [cx+2.2, 4.4], [cx-2.2, 4.4]],
                                         y_interval_mm=[-35., 35.]),
                           magnetization=dict(Br_T=[0., 0., 1.2*side], mu_r=1.05,
                                              mode='fixed', material_id='N35')))
    project = dict(schema_version=SCHEMA_VERSION, units=copy.deepcopy(UNITS), revision=3,
                   name='98磁石・27角度 / 古いROI z=40 mm', bodies=bodies,
                   roi=dict(shape='ellipsoid', center_mm=[0., 0., 30.], full_dimensions_mm=[12., 8., 10.]),
                   objective=dict(kind='uniformity'),
                   constraints=dict(minimum_gap_mm=.1, minimum_yoke_mm=1., mean_floor_T=.02),
                   design_variables=[], contacts=[], source=dict(run_id='stale_source', label='98磁石'))
    assert not validate_project(project), validate_project(project)
    return project


def analytic_field(points):
    vectors = np.zeros_like(points, dtype=float)
    vectors[..., 2] = .05 + .001*(.2*points[..., 0]+.3*points[..., 1]+.4*points[..., 2])
    return vectors


def make_run(root, suffix='abcde123', state='completed'):
    """All required files are data; native files are opaque presence markers."""
    run = root/f'runs/gui_20261129_120000_{suffix}'
    project = tiny_project()
    output = run/'output'
    output.mkdir(parents=True)
    metrics = dict(mean_mT=50.123456789, total_RMS_ppm=1234.567891234,
                   residual_RMS_ppm=8.25, objective_score_ppm=99999., J=.0099998)
    result = dict(complete=True, nonlinear_relative_residual=4e-14,
                  saved_state_nonlinear_relative_residual=5e-14, mean_constraint_passed=True,
                  metrics=metrics, order=4, optimization=dict(success=True, stop_reason='converged'))
    job = dict(id=run.name, mode='optimize', created_at='2026-11-29T12:00:00.123456+00:00',
               status='queued', project_name=project['name'], result_storage='bundle/2')
    write_json(run/'job.json', job)
    initial = copy.deepcopy(project)
    initial['revision'] = 2
    initial['bodies'][0]['magnetization']['Br_T'] = [0., .1, -1.1958260743101398]
    write_json(run/'project_input.json', initial)
    write_json(run/'worker_status.json', dict(status=state, result_id=run.name,
                                             finished_at='2026-11-29T12:05:00+00:00'))
    write_json(output/'project.json', project)
    write_json(output/'final_metrics.json', metrics)
    for name, content in [('project.json', project), ('case3d.json', {'fixture': 'opaque native case'}),
                          ('result.json', result), ('metadata.json', {'format': 'native-test-marker'})]:
        write_json(output/'field_state'/name, content)
    for name in ('mesh.vol', 'potential.sol'):
        (output/'field_state'/name).write_bytes(b'opaque native file marker; tests never deserialize FEM data')
    coordinates = np.array([-2., 0., 2.])
    uu, vv = np.meshgrid(coordinates, coordinates)
    points = np.stack((uu, np.zeros_like(uu), vv), axis=-1)
    np.savez_compressed(output/'full_field.npz', x_mm=coordinates, z_mm=coordinates, B_T=analytic_field(points))
    sections = {}
    for plane, axes in {'xz': (0, 2, 1), 'yz': (1, 2, 0), 'xy': (0, 1, 2)}.items():
        grid = np.zeros_like(points)
        grid[..., axes[0]], grid[..., axes[1]] = uu, vv
        sections[plane+'_points_mm'] = grid
        sections[plane+'_B_T'] = analytic_field(grid)
        sections[plane+'_mask'] = np.ones(uu.shape, dtype=bool)
    np.savez_compressed(output/'roi_sections.npz', **sections)
    roi_points = np.array([[0., 0., 0.], [0., 0., 1.], [0., 0., 2.]])
    np.savez_compressed(output/'roi_samples.npz', points_mm=roi_points, B_T=analytic_field(roi_points), weights=[1., 2., 1.])
    with (output/'center_axis.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['z_mm', 'Bx_T', 'By_T', 'Bz_T', 'magnitude_T', 'gradient_T_m'])
        for z in coordinates:
            magnitude = .05+.4*z*.001
            writer.writerow([z, 0., 0., magnitude, magnitude, .4])
    tracked = ['output/full_field.npz', 'output/roi_sections.npz', 'output/roi_samples.npz',
               'output/center_axis.csv', 'output/field_state/mesh.vol', 'output/field_state/potential.sol',
               'output/field_state/project.json', 'output/field_state/case3d.json',
               'output/field_state/result.json', 'output/field_state/metadata.json']
    manifest = dict(complete=True, verification=dict(status='passed'),
                    files=[dict(path=name, sha256=hashlib.sha256((run/name).read_bytes()).hexdigest()) for name in tracked],
                    sampling=dict(roi_quadrature=dict(file='output/roi_samples.npz', shape='ellipsoid',
                                  measure='volume', weights_units='mm^3', weights_sum=4., points=3)))
    write_json(output/'field_manifest.json', manifest)
    write_json(output/'gui_result.json', dict(mode='optimize', result=result, manifest=manifest,
                                            input_hash='test-input', backend='gpu', evaluations=3))
    assert all((run/name).is_file() for name in REQUIRED)
    return run, project, result


def rewrite_zip(source, destination, *, replace=None, extra=None):
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as new:
        for entry in old.infolist():
            new.writestr(entry.filename, (replace or {}).get(entry.filename, old.read(entry.filename)))
        for name, value in (extra or {}).items():
            new.writestr(name, value)


class ResultBundleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='result_bundle_')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root/'gui/projects'
        self.archive = ResultArchive(self.root, self.directory)

    def publish(self):
        run, project, result = make_run(self.root)
        metadata = self.archive.ensure(run, force=True)
        return run, project, result, metadata, self.directory/metadata['filename']

    def test_bundle_has_exact_raw_evidence_conditions_and_derived_arrays(self):
        run, project, result = make_run(self.root)
        before = hashes(run)
        metadata = self.archive.ensure(run, force=True)
        path = self.directory/metadata['filename']
        self.assertEqual(path.suffix, '.magnetresult')
        record = read_record(path)
        self.assertRegex(record['id'], r'^bundle_[0-9a-f]{64}$')
        self.assertEqual(record['result_archive']['id'], record['id'])
        self.assertEqual(record['result_archive']['metrics'], result['metrics'])
        self.assertEqual(record['digest'], project_digest(record['project']))
        self.assertEqual(record['project']['bodies'], project['bodies'])
        self.assertEqual(record['project']['name'], describe_condition(project)['title'])
        with zipfile.ZipFile(path) as bundle:
            self.assertTrue(set(REQUIRED) <= set(bundle.namelist()))
            for name in REQUIRED:
                self.assertEqual(bundle.read(name), (run/name).read_bytes(), name)
            self.assertNotEqual(json.loads(bundle.read('project_input.json')),
                                json.loads(bundle.read('output/project.json')))
            self.assertIn('output/derived_quantities.json', bundle.namelist())
            self.assertIn('output/derived_fields.npz', bundle.namelist())
            derived = json.loads(bundle.read('output/derived_quantities.json'))
            self.assertEqual(derived['weighted_roi_metrics'], result['metrics'])
            self.assertEqual(derived['new_FEM_solves'], 0)
            self.assertEqual(derived['roi_samples']['status'], 'available')
            self.assertFalse(derived['full_3d_gradient_computed'])
        self.assertEqual(hashes(run), before)
        self.assertNotIn('98磁石', record['project']['name'])
        self.assertNotIn('27角度', record['project']['name'])
        self.assertIn('M2I2O0', path.name)
        self.assertIn('1234.568', path.name)
        self.assertIn('50.123457', path.name)

    def test_duplicate_and_concurrent_publications_are_atomic_and_idempotent(self):
        run, _, _ = make_run(self.root)
        with ThreadPoolExecutor(max_workers=3) as executor:
            outcomes = list(executor.map(lambda _: ResultArchive(self.root, self.directory).ensure(run, force=True), range(6)))
        self.assertTrue(all(result == outcomes[0] for result in outcomes))
        files = list(self.directory.iterdir())
        self.assertEqual(len(files), 1)
        contents, timestamp = files[0].read_bytes(), files[0].stat().st_mtime_ns
        self.assertEqual(self.archive.ensure(run, force=True), outcomes[0])
        self.assertEqual(files[0].read_bytes(), contents)
        self.assertEqual(files[0].stat().st_mtime_ns, timestamp)

    def test_saved_result_remains_viewable_after_original_run_is_removed(self):
        run, project, result, metadata, path = self.publish()
        record = read_record(path)
        run.rename(self.root/'detached_original_evidence')
        store = ProjectStore(self.directory, root=self.root)
        listing = store.list()
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0]['id'], record['id'])
        loaded = store.load(record['id'])
        self.assertEqual(loaded['bodies'], project['bodies'])
        self.assertEqual(loaded['source']['run_id'], record['id'])
        bundle = BundleStore(self.root, self.directory)
        mounted = bundle.mount(record['id'])
        self.assertEqual(bundle.project(record['id'])['bodies'], project['bodies'])
        with np.load(mounted/'output/derived_fields.npz', allow_pickle=False) as arrays:
            np.testing.assert_allclose(arrays['full_xz_planar_gradient_magnitude_T_m'], np.hypot(.2, .4), atol=1e-12)
        repository = Repository(self.root)
        self.assertEqual(repository.load_case(record['id'])['bodies'], project['bodies'])
        field = repository.field(record['id'], 'full_xz')
        self.assertEqual(len(field['B_T']), 27)
        self.assertEqual(field['units']['field'], 'T')
        saved = repository.results(record['id'])
        self.assertEqual(saved['metrics'], result['metrics'])
        self.assertEqual(saved['axis']['count'], 3)
        np.testing.assert_allclose(saved['axis']['series']['magnitude_T'], [.0492, .05, .0508])

    def test_import_to_clean_workspace_is_independent_and_preserves_bundle_bytes(self):
        run, project, _, _, path = self.publish()
        destination_root = self.root/'separate_workspace'
        (destination_root/'gui').mkdir(parents=True)
        destination = BundleStore(destination_root)
        imported = destination.import_file(path)
        library_file = destination.directory/imported['result_archive']['filename']
        self.assertEqual(library_file.read_bytes(), path.read_bytes())
        self.assertFalse((destination_root/'runs').exists())
        self.assertEqual(destination.project(imported['id'])['bodies'], project['bodies'])
        self.assertEqual(destination.import_file(path)['id'], imported['id'])
        self.assertEqual(len(list(destination.directory.glob('*.magnetresult'))), 1)
        saved = Repository(destination_root).results(imported['id'])
        self.assertEqual(saved['axis']['count'], 3)

    def test_path_traversal_and_hash_tampering_are_rejected_without_publication(self):
        _, _, _, _, path = self.publish()
        other_root = self.root/'malformed_destination'
        (other_root/'gui').mkdir(parents=True)
        store = BundleStore(other_root)
        traversal = self.root/'traversal.magnetresult'
        rewrite_zip(path, traversal, extra={'../outside.txt': b'invalid path'})
        with self.assertRaises(ValueError):
            store.import_file(traversal)
        self.assertFalse((self.root/'outside.txt').exists())
        self.assertFalse((other_root/'outside.txt').exists())
        tampered = self.root/'tampered.magnetresult'
        with zipfile.ZipFile(path) as archive:
            raw = archive.read('output/field_state/potential.sol')
        rewrite_zip(path, tampered, replace={'output/field_state/potential.sol': b'X'+raw[1:]})
        with self.assertRaisesRegex(ValueError, 'ハッシュ'):
            store.import_file(tampered)
        self.assertEqual(list(store.directory.glob('*.magnetresult')), [])
        self.assertEqual(list(store.cache.glob('bundle_*')), [])

    def test_nonobject_records_and_sections_are_rejected_without_breaking_library(self):
        _, _, _, _, path = self.publish()
        record = read_record(path)
        variants = [[], None, {**record, 'result_archive': None},
                    {**record, 'project': None}, {**record, 'project': []}]
        held = self.root/'valid_held.magnetresult'
        path.rename(held)
        for index, malformed in enumerate(variants):
            invalid = self.directory/f'000_malformed_{index}.magnetresult'
            rewrite_zip(held, invalid, replace={'record.json': json.dumps(malformed).encode('utf-8')})
            with self.subTest(index=index), self.assertRaises(ValueError):
                read_record(invalid)
        store = BundleStore(self.root, self.directory)
        self.assertEqual(ProjectStore(self.directory, root=self.root).list(), [])
        with self.assertRaises(FileNotFoundError):
            store.find(record['id'])
        held.rename(path)
        listing = ProjectStore(self.directory, root=self.root).list()
        self.assertEqual([item['id'] for item in listing], [record['id']])
        self.assertEqual(store.find(record['id']), path)
        self.assertEqual(store.project(record['id'])['bodies'], record['project']['bodies'])

    def test_rehashed_archive_conditions_cannot_disagree_with_raw_numerical_conditions(self):
        _, _, _, _, path = self.publish()
        record = read_record(path)
        changed = copy.deepcopy(record)
        changed['project']['bodies'][0]['magnetization']['Br_T'][2] -= .1
        changed['digest'] = project_digest(changed['project'])
        self.assertEqual(validate_project(changed['project']), [])
        other_root = self.root/'mismatched_conditions'
        library = other_root/'gui/projects'
        library.mkdir(parents=True)
        tampered = library/record['result_archive']['filename']
        rewrite_zip(path, tampered, replace={'record.json': json.dumps(changed).encode('utf-8')})
        self.assertEqual(read_record(tampered)['digest'], changed['digest'])
        store = BundleStore(other_root, library)
        with self.assertRaisesRegex(ValueError, '物理条件'):
            store.project(record['id'])
        self.assertEqual(list(store.cache.glob('bundle_*')), [])
        importer = BundleStore(self.root/'rejected_import')
        with self.assertRaisesRegex(ValueError, '物理条件'):
            importer.import_file(tampered)
        self.assertEqual(list(importer.directory.glob('*.magnetresult')), [])
        self.assertEqual(list(importer.cache.glob('bundle_*')), [])

    def test_unconverged_or_failed_exports_never_create_results(self):
        run, _, _ = make_run(self.root)
        saved_path = run/'output/gui_result.json'
        saved = json.loads(saved_path.read_text(encoding='utf-8'))
        for residual in (1e-12, 1e-6, -1.):
            saved['result']['nonlinear_relative_residual'] = residual
            write_json(saved_path, saved)
            self.assertIsNone(self.archive.ensure(run, force=True))
        saved['result']['nonlinear_relative_residual'] = 4e-14
        write_json(saved_path, saved)
        manifest_path = run/'output/field_manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        manifest['verification']['status'] = 'failed'
        write_json(manifest_path, manifest)
        with self.assertRaises(ValueError):
            self.archive.ensure(run, force=True)
        self.assertEqual(list(self.directory.glob('*.magnetresult')), [])

    def test_missing_native_file_and_changed_verified_evidence_are_rejected(self):
        run, _, _ = make_run(self.root)
        native = run/'output/field_state/mesh.vol'
        original = native.read_bytes()
        native.unlink()
        with self.assertRaises(ValueError):
            self.archive.ensure(run, force=True)
        native.write_bytes(b'X'+original[1:])
        before = hashes(run)
        with self.assertRaises(ValueError):
            self.archive.ensure(run, force=True)
        self.assertEqual(hashes(run), before)
        self.assertEqual(list(self.directory.glob('*.magnetresult')), [])


if __name__ == '__main__':
    unittest.main()
