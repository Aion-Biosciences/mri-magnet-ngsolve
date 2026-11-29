"""Device deadlines and accepted checkpoints. No FEM or native deserialization."""
import copy
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from magnet_gui.jobs import read, write
from magnet_gui.rf_results import digest, validate_record
from magnet_gui.rf_schema import device_wall_time_seconds, normalize_design
from magnet_gui.rf_device_results import seal, validate
from magnet_gui.rf_device_results import load as load_device_result
from magnet_gui.rf_device_service import publish_result
from magnet_gui.rf_geometry import build_geometry
from magnet_gui.result_bundle import read_record, sha_file
from magnet_gui.rf_device_worker import (
    _check_device_deadline, _persist_accepted_frequency, evaluate_pipeline, run_device_job)
import test_rf_device_storage as fixtures


def accepted_report(frequency):
    return dict(accepted=True, frequency_hz=frequency, impedance_ohm=dict(real=1., imag=2.),
                true_relative_residual=1e-12, power_balance_relative=1e-10,
                field_normalization='1 A rms terminal current', new_FEM_solves=1,
                dielectric=dict(accepted=True, frequency_hz=frequency, relative_residual=1e-12,
                    power_balance_relative=1e-12, floating_charge_balance_relative=1e-12,
                    quadrature_refinement_relative=1e-8))


class RFDeviceLifecycleTests(unittest.TestCase):
    def setUp(self):
        fixtures.RFDeviceStorageTests.setUp(self)

    snapshot = fixtures.RFDeviceStorageTests.snapshot
    accepted_fixture = fixtures.RFDeviceStorageTests.accepted_fixture

    def test_device_budget_default_limits_and_si_roundtrip(self):
        self.assertEqual(device_wall_time_seconds(self.design), 7200.)
        old = copy.deepcopy(self.design)
        old['numerics'].pop('max_wall_seconds')
        self.assertEqual(normalize_design(old)['numerics']['max_wall_seconds'], 7200.)
        for seconds in (60., 7200., 86400.):
            old['numerics']['max_wall_seconds'] = seconds
            self.assertEqual(normalize_design(old)['numerics']['max_wall_seconds'], seconds)
        for seconds in (None, True, 59., 86401., float('nan'), float('inf')):
            old['numerics']['max_wall_seconds'] = seconds
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                normalize_design(old)

    def test_old_signed_condition_and_result_keep_their_original_ids(self):
        run = self.snapshot()
        record = read(run/'rf_design.json')
        record['design']['numerics'].pop('max_wall_seconds')
        record['digest'] = digest(record['design'])
        record['id'] = 'rfdesign_'+record['digest']
        self.assertEqual(validate_record(record), record)
        write(run/'rf_design.json', record)
        result = self.accepted_fixture(run)
        self.assertNotIn('max_wall_seconds', result['design']['numerics'])
        self.assertEqual(validate(result), result)
        changed = copy.deepcopy(result)
        changed['design']['numerics']['max_wall_seconds'] = 14400.
        with self.assertRaises(ValueError):
            validate(changed)

    def test_host_passes_custom_device_budget_to_native_watchdog(self):
        self.design['numerics']['max_wall_seconds'] = 14400.
        run = self.snapshot()
        process = SimpleNamespace(pid=os.getpid(), poll=lambda: 0)
        write(run/'rf_status.json', dict(status='failed'))
        with patch('magnet_gui.rf_jobs.subprocess.Popen', return_value=process), \
             patch.object(self.service.jobs, '_wait_validation', return_value=1) as wait:
            self.service.jobs._launch(run)
        wait.assert_called_once_with(process, run, max_seconds=14400.)
        self.assertEqual(read(run/'rf_host.json')['max_wall_seconds'], 14400.)

    def test_host_reference_budget_stays_1800_without_device_snapshot(self):
        with patch.object(self.service.jobs, '_launch'):
            job = self.service.jobs.start_validation(self.dc.name, 'smoke')
        run = self.root/'runs'/job['id']
        self.assertFalse((run/'rf_design.json').exists())
        process = SimpleNamespace(pid=os.getpid(), poll=lambda: 0)
        write(run/'rf_status.json', dict(status='failed'))
        with patch('magnet_gui.rf_jobs.subprocess.Popen', return_value=process), \
             patch.object(self.service.jobs, '_wait_validation', return_value=1) as wait:
            self.service.jobs._launch(run)
        wait.assert_called_once_with(process, run, max_seconds=1800.)

    def test_worker_uses_hashed_device_budget_and_retains_failure_semantics(self):
        self.design['numerics']['max_wall_seconds'] = 14400.
        run = self.snapshot()
        def pipeline(run, progress, cancel):
            cancel()
            progress(dict(stage='fixture'))
            raise ValueError('bounded test; no FEM')
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline', side_effect=pipeline), \
             patch('magnet_gui.rf_device_worker._check_device_deadline') as deadline:
            self.assertEqual(run_device_job(run), 1)
        self.assertGreaterEqual(deadline.call_count, 2)
        self.assertTrue(all(call.args[2] == 14400. for call in deadline.call_args_list))
        self.assertFalse(read(run/'rf_status.json')['report_available'])

    def test_completed_worker_records_actual_center_residual_and_frequency_counts(self):
        run = self.snapshot()
        result = self.accepted_fixture(run)
        result['new_FEM_solves'] = 3
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline', return_value=result):
            self.assertEqual(run_device_job(run), 0)
        state = read(run/'rf_status.json')
        self.assertEqual(state['status'], 'completed')
        self.assertEqual(state['numerical_progress'], dict(linear_residual=1e-12,
            power_balance=1e-10, frequency_hz=1e6, accepted_frequency_count=3, new_FEM_solves=3))

    def test_cooperative_device_deadline_and_stop_are_independent(self):
        run = self.snapshot()
        with patch('magnet_gui.rf_device_worker.time.monotonic', return_value=4000.):
            _check_device_deadline(run, 0., 7200.)
            with self.assertRaises(TimeoutError):
                _check_device_deadline(run, 0., 3600.)
            (run/'STOP').write_text('cancel', encoding='utf-8')
            with self.assertRaises(InterruptedError):
                _check_device_deadline(run, 0., 7200.)

    def test_checkpoint_is_accepted_evidence_not_completed_or_resumable(self):
        run = self.snapshot()
        frequency = 1.234567890123e6
        report = accepted_report(frequency)
        path = _persist_accepted_frequency(run, frequency, report,
            central_frequency_hz=frequency, accepted_count=1)
        saved = read(path)
        self.assertTrue(path.parent == run/'validation/rf_frequencies')
        self.assertFalse(saved['completed_result'])
        self.assertFalse(saved['resumable'])
        self.assertTrue(saved['central_frequency'])
        self.assertEqual(saved['report'], report)
        other = frequency+1e-8
        second = _persist_accepted_frequency(run, other, accepted_report(other),
            central_frequency_hz=frequency, accepted_count=2)
        self.assertNotEqual(path, second)
        bad = accepted_report(frequency)
        bad['dielectric']['accepted'] = False
        with self.assertRaises(ValueError):
            _persist_accepted_frequency(run, frequency, bad,
                central_frequency_hz=frequency, accepted_count=3)
        self.assertEqual(read(path), saved)
        self.assertFalse((run/'output/rf_device/result.json').exists())

    def test_first_center_native_saved_before_next_frequency_can_fail(self):
        run = self.snapshot()
        events = []
        closed = []
        class State:
            mesh = object()
            config = {'geometry': {}}
            def save(self, destination):
                events.append('native_saved')
                destination.mkdir(parents=True)
                (destination/'proof.txt').write_text('accepted fixture, not a native field')
        def solve(project, design, frequency, **kwargs):
            if events:
                self.assertTrue((run/'output/rf_device/native/proof.txt').is_file())
                self.assertEqual(len(list((run/'validation/rf_frequencies').glob('*.json'))), 1)
                raise ValueError('next frequency intentionally fails')
            return accepted_report(frequency), State()
        reader = SimpleNamespace(evaluate_air=lambda p: np.tile([.05, 0., 0.], (len(p), 1)),
                                 close=lambda: closed.append(True))
        updates = []
        with patch.dict(sys.modules, {
            'magnet_gui.rf_bias_reader': SimpleNamespace(RfBiasReader=lambda _: reader),
            'magnet_gui.rf_device_solver': SimpleNamespace(solve_device=solve)}), \
             patch('magnet_gui.rf_preflight.preflight_device', return_value={'ready': True}):
            with self.assertRaisesRegex(ValueError, 'next frequency'):
                evaluate_pipeline(run, updates.append, lambda: None)
        self.assertEqual(events, ['native_saved'])
        self.assertEqual(closed, [True])
        accepted = [item for item in updates if item['stage'] == 'frequency_accepted']
        self.assertEqual(accepted[0]['accepted_frequency_count'], 1)
        self.assertEqual(accepted[0]['linear_residual'], 1e-12)
        self.assertFalse((run/'output/rf_device/result.json').exists())

    def test_complete_pipeline_real_circuit_nmr_and_archive_contract(self):
        self._exercise_complete_pipeline_contract()

    def test_valid_plane_nonfinite_field_still_rejects_completed_result(self):
        self._exercise_complete_pipeline_contract(reject_valid_point=True)

    def _exercise_complete_pipeline_contract(self, *, reject_valid_point=False):
        """Only DC/native EM are opaque stubs; all downstream physics is real."""
        self.design['circuit'].update(capacitor_esr_ohm=.025, capacitor_esl_H=1e-9,
                                      external_coupling='critical')
        run = self.snapshot()
        project = read(run/'rf_project.json')
        geometry = build_geometry(project, self.design)
        calls, saved, closed, updates = [], [], [], []

        class Mesh:
            excluded_corner = None
            def __call__(self, x, y, z):
                coordinates = np.column_stack((x, y, z))
                if len(x) == 33*33:
                    self.excluded_corner = coordinates[0].copy()
                numbers = np.zeros(len(x), dtype=int)
                if self.excluded_corner is not None:
                    numbers[np.all(coordinates == self.excluded_corner, axis=1)] = -1
                return {'nr': numbers}

        class State:
            mesh = Mesh()
            config = {'geometry': geometry}

            def __init__(self, frequency):
                self.frequency = frequency

            def save(self, destination):
                # Like the actual native state, refuse duplicate saves.
                destination.mkdir(parents=True, exist_ok=False)
                saved.append((self.frequency, destination))
                for name in ('metadata.json', 'mesh.native.json', 'solution.sol', 'eqs_potential.sol'):
                    (destination/name).write_bytes(b'opaque contract fixture: never deserialize')

            def sample(self, points):
                if np.any(self.mesh(points[:, 0], points[:, 1], points[:, 2])['nr'] < 0):
                    raise ValueError('Contract stub rejects excluded IBC interior sample')
                count = len(points)
                magnetic = np.tile([0j, 0j, 1e-5+0j], (count, 1))
                if reject_valid_point and count == 1088:
                    magnetic[0, 0] = complex(np.nan, 0.)
                return dict(B_T=magnetic,
                            E_V_m=np.tile([1+0j, 0j, 0j], (count, 1)),
                            J_A_m2=np.tile([1e5+2e4j, 0j, 0j], (count, 1)),
                            conductor_mask=np.ones(count, dtype=bool),
                            loss_density_W_m3_per_A2=np.full(count, 200.))

        def solve(project, design, frequency, **kwargs):
            calls.append(frequency)
            if len(calls) == 1:
                self.assertIsNone(kwargs['prepared_mesh'])
            else:
                self.assertIs(kwargs['prepared_mesh'][0], State.mesh)
            kwargs['check_stop']()
            for stage in ('assemble', 'solve', 'dielectric'):
                # Intermediate MQS diagnostics do not certify the complete
                # coupled field. The worker must clear these until acceptance.
                kwargs['progress'](dict(stage=stage, linear_residual=1e-14,
                                        power_balance=1e-14, new_FEM_solves=999))
            report = accepted_report(frequency)
            report.update(impedance_ohm=dict(real=.1, imag=2*math.pi*frequency*100e-9),
                          geometry=geometry,
                          terminal_current_A=dict(real=1., imag=0.),
                          parasitic=dict(capacitance_F=1e-12, loss_tangent=0.,
                                         temperature_K=298.15, loss_in_impedance=True),
                          losses_per_A2=[dict(id='winding', material_id='Cu',
                                             resistance_ohm=.1, temperature_K=298.15)])
            return report, State(frequency)

        reader = SimpleNamespace(evaluate_air=lambda p: np.tile([.05, 0., 0.], (len(p), 1)),
                                 close=lambda: closed.append(True))
        with patch.dict(sys.modules, {
            'magnet_gui.rf_bias_reader': SimpleNamespace(RfBiasReader=lambda _: reader),
            'magnet_gui.rf_device_solver': SimpleNamespace(solve_device=solve)}):
            if reject_valid_point:
                with self.assertRaisesRegex(ValueError, '有効点に未評価または非有限'):
                    evaluate_pipeline(run, updates.append, lambda: None)
                self.assertFalse((run/'output/rf_device/result.json').exists())
                self.assertEqual(closed, [True])
                return
            result = evaluate_pipeline(run, updates.append, lambda: None)

        self.assertEqual(closed, [True])
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0][0], result['em']['frequency_hz'])
        self.assertEqual(saved[0][1], run/'output/rf_device/native')
        self.assertEqual(result['new_FEM_solves'], len(calls))
        self.assertEqual(result['frequency_solutions'], len(calls))
        self.assertEqual(len(set(calls)), len(calls))
        for stage in ('rf_solve', 'assemble', 'solve', 'dielectric'):
            rows = [row for row in updates if row['stage'] == stage]
            self.assertEqual([row['frequency_hz'] for row in rows], calls)
            self.assertEqual([row['accepted_frequency_count'] for row in rows], list(range(len(calls))))
            self.assertEqual([row['new_FEM_solves'] for row in rows], list(range(len(calls))))
            self.assertTrue(all(row['linear_residual'] is None and row['power_balance'] is None for row in rows))
        self.assertGreater(len(calls), 3)  # Real circuit requests verification frequencies.
        self.assertTrue(result['circuit']['interpolation']['verified'])
        self.assertTrue(result['circuit']['interpolation']['capacitance_verified'])
        self.assertTrue(math.isfinite(result['circuit']['Qinternal']))
        self.assertGreater(result['circuit']['Qloaded'], 0.)
        self.assertAlmostEqual(result['circuit']['Qinternal']/result['circuit']['Qloaded'], 2., places=4)
        reports = {report['frequency_hz']: report for report in result['frequency_reports']}
        samples = result['circuit']['samples']
        self.assertEqual(set(samples['frequencies_hz']), set(calls))
        for frequency, pair, capacitance in zip(samples['frequencies_hz'],
                samples['winding_impedance_ohm'], samples['parasitic_capacitances_F']):
            self.assertEqual(pair, [.1, 2*math.pi*frequency*100e-9])
            self.assertEqual(capacitance, 1e-12)
            self.assertEqual(reports[frequency]['impedance_ohm'], dict(real=pair[0], imag=pair[1]))

        nmr = result['nmr']
        self.assertAlmostEqual(nmr['excitation']['roi_percent'], 100.)
        dimensions = project['roi']['full_dimensions_mm']
        expected_volume_mm3 = 4*math.pi/3*np.prod(np.asarray(dimensions)/2)
        self.assertAlmostEqual(nmr['excitation']['volume_mm3'], expected_volume_mm3)
        self.assertTrue(nmr['excitation']['quadrature_convergence']['converged'])
        self.assertTrue(math.isfinite(nmr['snr_terminal_ideal_t0']))
        self.assertGreater(nmr['snr_terminal_ideal_t0'], 0.)
        self.assertIsNone(nmr['receiver_output']['snr'])
        self.assertLess(nmr['noise']['loss_resistance_balance_relative'], 1e-12)
        self.assertAlmostEqual(nmr['noise']['effective_loss_temperature_K'], 298.15)
        self.assertGreater(nmr['noise']['amplifier_variance_V2'], 0.)

        preview = read(run/'output/rf_device/field_preview.json')
        self.assertEqual(preview['normalization'], 'per_1_A_rms_winding_terminal')
        self.assertEqual(preview['axis_shape'], [33, 33])
        self.assertEqual(len(preview['B_T_real']), 1089)
        self.assertEqual(preview['valid_mask'], [False]+[True]*1088)
        self.assertEqual(preview['excluded_display_points'], 1)
        self.assertEqual(preview['B_T_real'][0], [0., 0., 0.])
        self.assertEqual(preview['B_T_real'][1], [0., 0., 1e-5])
        self.assertEqual(preview['B_T_imag'][0], [0., 0., 0.])
        with np.load(run/'output/rf_device/plane_samples.npz', allow_pickle=False) as plane:
            self.assertEqual(plane['valid_mask'].tolist(), preview['valid_mask'])
            self.assertTrue(np.isnan(plane['B_T'][0]).all())
            self.assertTrue(np.isnan(plane['E_V_m'][0]).all())
            self.assertTrue(np.isnan(plane['J_A_m2'][0]).all())
            self.assertFalse(plane['conductor_mask'][0])
            self.assertTrue(np.isfinite(plane['B_T'][1:]).all())
        self.assertGreater(len(preview['conductor_samples']['points_m']), 0)
        self.assertEqual(preview['conductor_samples']['omitted_display_points'], 0)
        self.assertEqual(load_device_result(run), result)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertNotIn('output/rf_device/result.json', result['files'])
        for name, item in result['files'].items():
            self.assertEqual((run/name).stat().st_size, item['bytes'])
            self.assertEqual(sha_file(run/name), item['sha256'])
        diagnostics = list((run/'validation/rf_frequencies').glob('*.json'))
        self.assertEqual(len(diagnostics), len(calls))
        self.assertEqual([item['accepted_frequency_count'] for item in updates
                          if item['stage'] == 'frequency_accepted'], list(range(1, len(calls)+1)))

        archive = publish_result(self.service, run)
        bundle_path = self.service.repository.bundles.find(archive['id'])
        bundled = read_record(bundle_path)
        self.assertEqual(bundled['rf_simulation']['id'], result['id'])
        for name, item in result['files'].items():
            self.assertEqual(bundled['files'][name], item)
        mounted = self.service.repository.bundles.mount(archive['id'])
        self.assertEqual(load_device_result(mounted), result)


if __name__ == '__main__':
    unittest.main()
