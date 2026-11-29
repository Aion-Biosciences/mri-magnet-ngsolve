"""Backend selection cannot alter old signed RF results or smoke resources."""
import copy
import unittest

from magnet_gui.jobs import read, write
from magnet_gui.rf_schema import ACCELERATION_DEFAULT_FIELDS, normalize_design
from magnet_gui.rf_results import digest, validate_record
from magnet_gui.rf_device_results import validate
import test_rf_device_storage as fixtures


class RFAccelerationContractTests(unittest.TestCase):
    setUp = fixtures.RFDeviceStorageTests.setUp
    snapshot = fixtures.RFDeviceStorageTests.snapshot
    accepted_fixture = fixtures.RFDeviceStorageTests.accepted_fixture

    def test_old_signed_design_and_native_report_keep_original_identity(self):
        run = self.snapshot()
        record = read(run/'rf_design.json')
        for key in ACCELERATION_DEFAULT_FIELDS:
            record['design']['numerics'].pop(key)
        record['digest'] = digest(record['design'])
        record['id'] = 'rfdesign_'+record['digest']
        original = copy.deepcopy(record)
        self.assertEqual(validate_record(record), original)
        write(run/'rf_design.json', record)
        result = self.accepted_fixture(run)
        self.assertEqual(validate(result), result)
        self.assertEqual(result['design'], original['design'])
        for key in ACCELERATION_DEFAULT_FIELDS:
            self.assertNotIn(key, result['design']['numerics'])

    def test_local_smoke_stays_one_thread_and_parallel_requires_workstation(self):
        self.design['numerics']['worker_threads'] = 8
        with self.assertRaises(ValueError):
            normalize_design(self.design)
        self.design['numerics'].update(profile='workstation', linear_backend='pardiso')
        n = normalize_design(self.design)['numerics']
        self.assertEqual((n['worker_threads'], n['blas_threads']), (8, 1))
        for bad in (0, 33, True, 2.5):
            self.design['numerics']['worker_threads'] = bad
            with self.subTest(value=bad), self.assertRaises(ValueError):
                normalize_design(self.design)

    def test_gpu_selection_is_explicit_and_no_implicit_fallback(self):
        self.design['numerics'].update(backend='gpu',linear_backend='umfpack')
        preview = self.service.preview(self.dc.name, self.design)
        self.assertFalse(preview['execution_readiness']['ready'])
        self.assertIn('backend_mismatch', {r['code'] for r in preview['execution_readiness']['issues']})
        self.design['numerics']['linear_backend']='cudss'
        ready = self.service.preview(self.dc.name,self.design)
        self.assertNotIn('backend_mismatch', {r['code'] for r in ready['execution_readiness']['issues']})
        self.assertIsNone(ready['design']['numerics']['fallback_backend'])
        self.design['numerics'].update(backend='cpu',linear_backend='pardiso',fallback_backend='pardiso')
        with self.assertRaises(ValueError):
            normalize_design(self.design)

    def test_prepared_job_records_parallel_settings_without_a_solve(self):
        self.design['numerics'].update(profile='workstation',worker_threads=8,linear_backend='pardiso')
        run=self.snapshot()
        job=read(run/'rf_job.json')
        request=read(run/'config/rf_request.json')
        self.assertEqual((job['profile'],job['threads'],job['linear_backend']),('workstation',8,'pardiso'))
        self.assertEqual((request['threads'],request['BLAS_threads']), (8,1))
        self.assertFalse((run/'output/rf_device/result.json').exists())


if __name__=='__main__':
    unittest.main()
