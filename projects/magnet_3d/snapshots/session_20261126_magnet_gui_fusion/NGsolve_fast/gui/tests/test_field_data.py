"""Saved numerical field APIs: orientation, exact evidence and HTTP boundary."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.field_data import PLANES, list_fields, load_field
from magnet_gui.repository import Repository, CURATED
from magnet_gui.server import make_server

ROOT = Path(__file__).resolve().parents[2]


def stamp(path):
    return (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())


class FieldGridTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.run = self.root / "runs" / "example"
        self.output = self.run / "output"
        self.output.mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def test_full_grid_sorts_both_axes_with_xyz_components(self):
        u, v = np.array([3., -1., 2.]), np.array([9., 5.])
        b = np.arange(18.).reshape(2, 3, 3) / 1000
        path = self.output / "full_field.npz"
        np.savez(path, x_mm=u, z_mm=v, B_T=b)
        before = stamp(path)
        result = load_field(self.root, self.run, "example", "full_xz")
        self.assertEqual(result["shape"], [2, 3])
        self.assertEqual(result["u_mm"], [-1., 2., 3.])
        self.assertEqual(result["v_mm"], [5., 9.])
        np.testing.assert_array_equal(np.array(result["B_T"]).reshape(2, 3, 3), b[[1, 0]][:, [1, 2, 0]])
        self.assertIsNone(result["mask"])
        self.assertFalse(result["has_mask"])
        self.assertEqual((result["u_axis"], result["v_axis"], result["fixed_axis"]), ("x", "z", "y"))
        self.assertEqual(result["fixed_mm"], 0.)
        self.assertEqual(stamp(path), before)

    def test_every_roi_plane_preserves_mask_and_null_field_values_when_sorting(self):
        values = {}
        u, v = np.array([3., -1., 2.]), np.array([9., 5.])
        mask = np.array([[True, False, True], [False, True, True]])
        for plane, (iu, iv, fixed) in PLANES.items():
            points = np.zeros((2, 3, 3))
            points[:, :, iu] = u[None, :]
            points[:, :, iv] = v[:, None]
            points[:, :, fixed] = 17.25
            b = np.arange(18.).reshape(2, 3, 3) / 1000
            b[0, 0, 0], b[0, 2, 1] = np.nan, np.inf
            values.update({plane+"_points_mm": points, plane+"_B_T": b, plane+"_mask": mask})
        path = self.output / "p5_roi_sections.npz"
        np.savez(path, **values)
        before = stamp(path)
        self.assertEqual(len(list_fields(self.root, self.run, "example")), 3)
        for plane, (iu, iv, fixed) in PLANES.items():
            with self.subTest(plane=plane):
                result = load_field(self.root, self.run, "example", "roi_"+plane)
                self.assertEqual(result["u_axis"], "xyz"[iu])
                self.assertEqual(result["v_axis"], "xyz"[iv])
                self.assertEqual(result["fixed_axis"], "xyz"[fixed])
                self.assertEqual(result["fixed_mm"], 17.25)
                self.assertEqual(result["mask"], mask[[1, 0]][:, [1, 2, 0]].ravel().tolist())
                expected = values[plane+"_B_T"][[1, 0]][:, [1, 2, 0]].copy()
                expected[~np.isfinite(expected)] = np.nan
                np.testing.assert_equal(np.array(result["B_T"], dtype=float).reshape(2, 3, 3), expected)
                self.assertEqual(result["B_T"].count(None), 2)
                # Both invalid vectors were inside the original ROI. The mask
                # remains a geometric ROI mask, not a finite-value mask.
                self.assertTrue(result["mask"][5])
                self.assertTrue(result["mask"][4])
                json.dumps(result, allow_nan=False)
        self.assertEqual(stamp(path), before)

    def test_rejects_malformed_coordinates_vectors_masks_and_pickle(self):
        base = dict(x_mm=np.array([-1., 1.]), z_mm=np.array([0., 2.]), B_T=np.zeros((2, 2, 3)))
        cases = {
            "nonfinite_axis": dict(x_mm=np.array([np.nan, 1.])),
            "duplicate_axis": dict(x_mm=np.array([1., 1.])),
            "wrong_axis_rank": dict(x_mm=np.zeros((2, 2))),
            "wrong_vector_shape": dict(B_T=np.zeros((2, 3, 2))),
            "complex_vector": dict(B_T=np.zeros((2, 2, 3), dtype=complex)),
            "pickle_vector": dict(B_T=np.zeros((2, 2, 3), dtype=object)),
        }
        for label, change in cases.items():
            with self.subTest(label=label):
                np.savez(self.output / "full_field.npz", **(base | change))
                with self.assertRaises(ValueError):
                    load_field(self.root, self.run, "example", "full_xz")
        points = np.array([[[-1., 0., 0.], [1., 0., 0.]], [[-1., 0., 2.], [1., 0., 2.]]])
        roi = dict(xz_points_mm=points, xz_B_T=np.zeros((2, 2, 3)), xz_mask=np.ones((2, 2), dtype=bool))
        malformed = []
        for index, value in [((1, 1, 0), 1.5), ((1, 1, 1), 0.5), ((0, 0, 2), np.nan)]:
            changed = points.copy()
            changed[index] = value
            malformed.append(dict(xz_points_mm=changed))
        malformed += [dict(xz_mask=np.ones((2, 2), dtype=int)), dict(xz_mask=np.ones((1, 2), dtype=bool))]
        for index, change in enumerate(malformed):
            with self.subTest(roi=index):
                np.savez(self.output / "p5_roi_sections.npz", **(roi | change))
                with self.assertRaises(ValueError):
                    load_field(self.root, self.run, "example", "roi_xz")

    def test_only_known_file_names_and_fields_are_exposed(self):
        np.savez(self.output / "secret.npz", x_mm=[0, 1], z_mm=[0, 1], B_T=np.zeros((2, 2, 3)))
        self.assertEqual(list_fields(self.root, self.run, "example"), [])
        for field in ("secret", "../secret.npz", "full_xz"):
            with self.assertRaises(FileNotFoundError):
                load_field(self.root, self.run, "example", field)
        with self.assertRaises(ValueError):
            list_fields(self.root, self.root.parent, "example")


class SavedFieldEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Repository(ROOT)

    def test_all_registered_saved_arrays_are_numerically_identical(self):
        # Historical NPZ layouts; GUI-generated result formats have separate tests.
        for case in self.repo.list_cases(include_jobs=False):
            case_id = case["id"]
            for meta in self.repo.fields(case_id):
                with self.subTest(case=case_id, field=meta["id"]):
                    path = ROOT / meta["source_file"]
                    before = stamp(path)
                    actual = self.repo.field(case_id, meta["id"])
                    with np.load(path, allow_pickle=False) as saved:
                        if meta["id"] == "full_xz":
                            u, v, expected = saved["x_mm"], saved["z_mm"], saved["B_T"]
                            expected_mask = None
                        else:
                            plane = meta["plane"]
                            iu, iv, _ = PLANES[plane]
                            points = saved[plane+"_points_mm"]
                            u, v, expected = points[0, :, iu], points[:, 0, iv], saved[plane+"_B_T"]
                            expected_mask = saved[plane+"_mask"]
                        ou, ov = np.argsort(u), np.argsort(v)
                        np.testing.assert_array_equal(actual["u_mm"], u[ou])
                        np.testing.assert_array_equal(actual["v_mm"], v[ov])
                        expected = expected[np.ix_(ov, ou)].copy()
                        expected[~np.isfinite(expected)] = np.nan
                        np.testing.assert_equal(np.array(actual["B_T"], dtype=float).reshape(expected.shape), expected)
                        if expected_mask is not None:
                            self.assertEqual(actual["mask"], expected_mask[np.ix_(ov, ou)].ravel().tolist())
                        else:
                            self.assertIsNone(actual["mask"])
                    self.assertEqual(stamp(path), before)

    def test_catalog_metadata_tracks_saved_files_and_missing_data(self):
        cases = self.repo.list_cases(include_jobs=False)
        self.assertEqual(len(cases), 18)
        fields = {case["id"]: self.repo.fields(case["id"]) for case in cases}
        self.assertEqual(sum(bool(value) for value in fields.values()), 14)
        self.assertEqual(sum(len(value) for value in fields.values()), 53)
        self.assertEqual(fields["prep_cylinder16_outer6_slit_roi40_20261105_v1"], [])
        for case_id in ("d05_reference", CURATED[0][0]):
            self.assertEqual(self.repo.results(case_id)["fields"], fields[case_id])
        for case_id, values in fields.items():
            for meta in values:
                self.assertTrue((ROOT / meta["source_file"]).is_file())
                self.assertEqual(meta["url"], f"/api/fields/{case_id}/{meta['id']}")
                self.assertEqual(meta["units"], dict(coordinates="mm", field="T"))


class SavedFieldHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = make_server(ROOT, port=0, project_dir=Path(cls.temp.name) / "projects")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.temp.cleanup()

    def get(self, path):
        try:
            response = urlopen(self.url+path, timeout=20)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.loads(response.read())

    def test_saved_result_links_to_read_only_numerical_field(self):
        case_id = CURATED[0][0]
        code, results = self.get("/api/results/"+case_id)
        self.assertEqual(code, 200)
        meta = next(field for field in results["fields"] if field["id"] == "roi_yz")
        source = ROOT / meta["source_file"]
        before = stamp(source)
        code, actual = self.get(meta["url"])
        self.assertEqual(code, 200)
        self.assertEqual(actual["shape"], [121, 181])
        self.assertEqual(len(actual["B_T"]), 121*181*3)
        self.assertEqual(len(actual["mask"]), 121*181)
        self.assertEqual(actual["fixed_axis"], "x")
        self.assertEqual(actual["fixed_mm"], 0.)
        self.assertEqual(actual, Repository(ROOT).field(case_id, "roi_yz"))
        self.assertEqual(stamp(source), before)

    def test_unknown_case_field_and_traversal_return_404(self):
        for path in (
            "/api/fields/not_registered/full_xz",
            "/api/fields/d05_reference/roi_xy",
            "/api/fields/d05_reference/secret.npz",
            "/api/fields/prep_cylinder16_outer6_slit_roi40_20261105_v1/full_xz",
            "/api/fields/%2E%2E/full_xz",
            "/api/fields/d05_reference/%2E%2E%2Ffinal_config.json",
            "/api/fields/%2E%2E%2Freference/full_xz",
        ):
            with self.subTest(path=path):
                code, result = self.get(path)
                self.assertEqual(code, 404, result)

    def test_corrupt_optional_grid_does_not_hide_saved_results(self):
        code, baseline = self.get("/api/results/d05_reference")
        self.assertEqual(code, 200)
        # Substitute an isolated corrupt file; never corrupt the evidence.
        broken = Path(self.temp.name) / "broken.npz"
        broken.write_bytes(b"not a numpy archive")
        with patch("magnet_gui.field_data._sources", return_value=[(broken, ("xz",), "full")]):
            code, result = self.get("/api/results/d05_reference")
            self.assertEqual(code, 200)
            self.assertEqual(result["fields"], [])
            self.assertTrue(result["fields_error"])
            for key in ("metrics", "axis", "maps", "source", "status"):
                self.assertEqual(result[key], baseline[key], key)
            code, error = self.get("/api/fields/d05_reference/full_xz")
            self.assertEqual(code, 400)
            self.assertIn("broken.npz", error["error"])


if __name__ == "__main__":
    unittest.main()
