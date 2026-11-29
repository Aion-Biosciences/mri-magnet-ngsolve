"""RF storage and reserved references: arithmetic only, no FEM allocations."""
import copy
import unittest

from magnet_gui.rf_schema import default_design, normalize_design
from magnet_gui.rf_storage import estimate_storage, BUNDLE_LIMIT_BYTES


def design():
    return default_design(dict(roi=dict(center_mm=[0, 0, 21], full_dimensions_mm=[10, 10, 3])), {})


class RfStorageTests(unittest.TestCase):
    def test_unknown_dofs_are_not_estimated_as_zero_or_certified_fit(self):
        report = estimate_storage(design())
        self.assertEqual(report['status'], 'partial')
        self.assertIsNone(report['estimated_total_bytes'])
        self.assertIsNone(report['components']['native_complex_av_bytes'])
        self.assertIsNone(report['fits_bundle_limit'])
        self.assertFalse(report['solver_measured'])
        self.assertEqual(report['full_field_state_count'], 1)

    def test_native_and_multiple_complex_vector_fields_scale_with_frequencies(self):
        d = design()
        d['storage'].update(complex_dofs_a=100, complex_dofs_v=20,
                            vector_grid_points=10, save_vector_fields=['B1', 'E'],
                            full_field_frequencies_hz=[2.24e6, 2.25e6], mesh_bytes=200,
                            other_bytes=100)
        original = copy.deepcopy(d)
        report = estimate_storage(d, base_bundle_bytes=1000)
        self.assertEqual(report['components']['native_complex_av_bytes'], 16*120*2)
        self.assertEqual(report['components']['sampled_complex_vectors_bytes'], 48*10*2*2)
        self.assertEqual(report['estimated_total_bytes'], 1000+16*120*2+48*10*2*2+200+100)
        self.assertTrue(report['fits_bundle_limit'])
        self.assertEqual(d, original)

    def test_known_lower_bound_already_over_limit_rejects_fit_without_omitting(self):
        d = design()
        d['storage'].update(complex_dofs_a=150_000_000, complex_dofs_v=0)
        report = estimate_storage(d)
        self.assertGreater(report['known_total_bytes'], BUNDLE_LIMIT_BYTES)
        self.assertIsNone(report['estimated_total_bytes'])
        self.assertFalse(report['fits_bundle_limit'])
        self.assertFalse(report['automatically_omitted_data'])

    def test_exact_limit_and_zero_grid_fields(self):
        d = design()
        d['storage'].update(complex_dofs_a=0, complex_dofs_v=0, vector_grid_points=None,
                            save_vector_fields=[], mesh_bytes=0, other_bytes=0)
        report = estimate_storage(d, base_bundle_bytes=BUNDLE_LIMIT_BYTES)
        self.assertEqual(report['status'], 'estimated')
        self.assertEqual(report['components']['sampled_complex_vectors_bytes'], 0)
        self.assertTrue(report['fits_bundle_limit'])
        self.assertFalse(estimate_storage(d, base_bundle_bytes=BUNDLE_LIMIT_BYTES+1)['fits_bundle_limit'])

    def test_invalid_counts_duplicate_fields_and_negative_bytes_are_rejected(self):
        for key, value in (('complex_dofs_a', True), ('complex_dofs_v', 1.5),
                           ('vector_grid_points', -1), ('mesh_bytes', -1),
                           ('save_vector_fields', ['B1', 'B1']), ('include_source_dc', False)):
            d = design(); d['storage'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                estimate_storage(d)
        for value in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                estimate_storage(design(), base_bundle_bytes=value)

    def test_reserved_measurement_and_filter_references_are_metadata_only(self):
        d = design()
        d['measurement_reference'].update(measurement_id='future_measurement_001',
             touchstone_ref='pending/coil.s2p', calibration_ref='calibration_001',
             identified_material_model_version='SS400_future_v1')
        d['receiver']['filter_reference'] = 'receiver-filter-v1'
        normalized = normalize_design(d)
        self.assertEqual(normalized['measurement_reference'], d['measurement_reference'])
        self.assertEqual(normalized['receiver']['filter_reference'], 'receiver-filter-v1')
        self.assertNotIn('verified', normalized['measurement_reference'])
        d['measurement_reference']['verified'] = True
        with self.assertRaises(ValueError):
            normalize_design(d)

    def test_legacy_missing_optional_sections_receive_defaults(self):
        d = design()
        del d['storage']; del d['measurement_reference']; del d['receiver']['filter_reference']
        normalized = normalize_design(d)
        self.assertIsNone(normalized['storage']['complex_dofs_a'])
        self.assertTrue(all(x is None for x in normalized['measurement_reference'].values()))
        self.assertIsNone(normalized['receiver']['filter_reference'])


if __name__ == '__main__':
    unittest.main()
