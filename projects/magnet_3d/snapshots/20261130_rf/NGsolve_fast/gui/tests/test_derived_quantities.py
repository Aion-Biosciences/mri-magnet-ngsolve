"""Saved sample calculations only: analytic gradients, masks and ROI weights."""
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from magnet_gui.derived_quantities import (ARRAYS_NAME, JSON_NAME, WORKSPACE,
    sample_derivative, write_derived_quantities)


PLANES = {"xz": (0, 2, 1), "yz": (1, 2, 0), "xy": (0, 1, 2)}
SLOPES = np.array([.25, .3, .4])


def field(points):
    values = np.zeros_like(points)
    values[..., 2] = 2.+np.einsum("...i,i->...", points*.001, SLOPES)
    return values


def fixture(path, missing=False):
    path.mkdir(exist_ok=True)
    u, v = np.array([-3., -1., 0., 2., 5.]), np.array([-4., -2., 1., 3.])
    xx, zz = np.meshgrid(u, v)
    points = np.stack((xx, np.zeros_like(xx), zz), axis=-1)
    vectors = field(points)
    if missing:
        vectors[1, 2, 0] = np.nan
    np.savez_compressed(path/"full_field.npz", x_mm=u[::-1], z_mm=v[::-1], B_T=vectors[::-1, ::-1])
    sections = {}
    for plane, (iu, iv, fixed) in PLANES.items():
        pts = np.zeros_like(points)
        pts[..., iu], pts[..., iv], pts[..., fixed] = xx, zz, 10.
        mask = np.zeros(xx.shape, bool)
        mask[1:3, 1:4] = True
        sections[plane+"_points_mm"] = pts[::-1, ::-1]
        sections[plane+"_B_T"] = field(pts)[::-1, ::-1]
        sections[plane+"_mask"] = mask[::-1, ::-1]
    np.savez_compressed(path/"roi_sections.npz", **sections)
    axis = np.column_stack((np.zeros(len(u)), np.zeros(len(u)), u))
    values = field(axis)
    with (path/"center_axis.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["z_mm", "Bx_T", "By_T", "Bz_T", "magnitude_T", "gradient_T_m"])
        writer.writerows(np.column_stack((u, values, values[:, 2], np.full(len(u), .4)))[::-1])
    metrics = {"mean_mT": 123.4567890123456, "total_RMS_ppm": 32.1, "fit": {"gradient_T_m": .75}, "J": 4.2e-9}
    (path/"final_metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    return metrics


class DerivedQuantitiesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="derived_fields_")
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name)/"output"

    def test_linear_3d_field_has_correct_in_plane_and_axis_gradients_in_T_per_m(self):
        metrics = fixture(self.output)
        inputs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.output.iterdir()}
        result = write_derived_quantities(self.output)
        self.assertEqual(result["weighted_roi_metrics"], metrics)
        self.assertFalse(result["full_3d_gradient_computed"])
        self.assertEqual(result["new_FEM_solves"], 0)
        self.assertEqual(result["roi_samples"]["status"], "unavailable")
        self.assertEqual(result, json.loads((self.output/JSON_NAME).read_text(encoding="utf-8")))
        with np.load(self.output/ARRAYS_NAME, allow_pickle=False) as arrays:
            for descriptor in result["planes"]:
                key = descriptor["id"]
                iu, iv, fixed = PLANES[descriptor["plane"]]
                expected = float(np.hypot(SLOPES[iu], SLOPES[iv]))
                np.testing.assert_allclose(arrays[key+"_planar_gradient_magnitude_T_m"], expected, atol=3e-12)
                np.testing.assert_allclose(arrays[key+"_d_magnitude_du_T_m"], SLOPES[iu], atol=3e-12)
                np.testing.assert_allclose(arrays[key+"_d_magnitude_dv_T_m"], SLOPES[iv], atol=3e-12)
                self.assertEqual(descriptor["fixed_mm"], 0. if key == "full_xz" else 10.)
                if key.startswith("roi"):
                    stats = descriptor["quantities"]["planar_gradient_magnitude_T_m"]
                    self.assertEqual(stats["roi_samples"]["finite_samples"], 6)
                    self.assertAlmostEqual(stats["roi_samples"]["mean"], expected, places=11)
                    self.assertEqual(stats["all_samples"]["finite_samples"], 20)
            np.testing.assert_allclose(arrays["axis_d_magnitude_dz_T_m"], .4, atol=3e-12)
            np.testing.assert_allclose(arrays["axis_abs_d_magnitude_dz_T_m"], .4, atol=3e-12)
        for name, digest in inputs.items():
            self.assertEqual(hashlib.sha256((self.output/name).read_bytes()).hexdigest(), digest)
        with self.assertRaises(FileExistsError):
            write_derived_quantities(self.output)

    def test_unequal_spacing_quadratic_and_boundary_stencils_are_exact(self):
        points = np.array([-3., -1., 0., 2., 5.])
        metres = points*.001
        values = 2.+.25*metres+12.*metres**2
        np.testing.assert_allclose(sample_derivative(values, points), .25+24.*metres, atol=3e-12)
        np.testing.assert_allclose(sample_derivative(np.stack((values, 2*values)), points),
                                   np.stack((.25+24.*metres, .5+48.*metres)), atol=5e-12)

    def test_missing_samples_never_bridge_gap_and_roi_mask_does_not_change_derivative(self):
        points = np.arange(7.)
        samples = np.array([0., 1., np.nan, 500., np.nan, 8., 9.])
        derivative = sample_derivative(samples, points)
        np.testing.assert_allclose(derivative[[0, 1, 5, 6]], 1000.)
        self.assertTrue(np.isnan(derivative[[2, 3, 4]]).all())
        fixture(self.output, missing=True)
        result = write_derived_quantities(self.output)
        with np.load(self.output/ARRAYS_NAME, allow_pickle=False) as arrays:
            self.assertTrue(np.isnan(arrays["full_xz_magnitude_T"][1, 2]))
            self.assertTrue(np.isnan(arrays["full_xz_planar_gradient_magnitude_T_m"][1, 2]))
            self.assertFalse(arrays["full_xz_valid_mask"][1, 2])
        stats = result["planes"][0]["quantities"]["magnitude_T"]["all_samples"]
        self.assertEqual(stats["finite_samples"], 19)
        self.assertEqual(stats["unavailable_samples"], 1)

    def test_true_roi_quadrature_keeps_weighted_and_sample_statistics_separate(self):
        original = fixture(self.output)
        np.savez_compressed(self.output/"roi_samples.npz", points_mm=np.zeros((3, 3)),
                            B_T=np.array([[0., 0., 1.], [0., 0., 2.], [0., 0., 4.]]), weights=[1., 3., 2.])
        (self.output/"project.json").write_text('{"roi":{"shape":"ellipsoid"}}')
        result = write_derived_quantities(self.output)
        roi = result["roi_samples"]
        self.assertEqual(roi["status"], "available")
        self.assertEqual(roi["measure"], "volume")
        self.assertFalse(roi["continuous_extrema_certified"])
        stats = roi["quantities"]["magnitude_T"]
        self.assertEqual(stats["sampled"]["min"], 1.)
        self.assertEqual(stats["sampled"]["max"], 4.)
        self.assertAlmostEqual(stats["sampled"]["mean"], 7/3)
        self.assertEqual(stats["weighted"]["mean"], 2.5)
        self.assertAlmostEqual(stats["weighted"]["rms_deviation"], np.sqrt(1.25))
        self.assertEqual(result["weighted_roi_metrics"], original)

    def test_incomplete_roi_samples_do_not_silently_renormalize_weights(self):
        fixture(self.output)
        np.savez_compressed(self.output/"roi_samples.npz", points_mm=np.zeros((3, 3)),
                            B_T=np.array([[0., 0., 1.], [np.nan, 0., 2.], [0., 0., 4.]]), weights=[1., 3., 2.])
        result = write_derived_quantities(self.output)
        self.assertEqual(result["roi_samples"]["status"], "incomplete")
        self.assertIsNone(result["roi_samples"]["quantities"]["magnitude_T"]["weighted"])

    def test_original_run_and_reference_are_rejected_before_writing(self):
        for directory in ("runs", "reference"):
            with self.assertRaises(ValueError):
                write_derived_quantities(WORKSPACE/directory/"does_not_exist"/"output")


if __name__ == "__main__":
    unittest.main()
