"""Saved magnet sections: actual intersections, provenance, bounded overlays."""
import copy
import hashlib
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.field_sections import saved_magnet_sections, CIRCLE_SAGITTA_MM, MAX_OUTLINE_BYTES
from magnet_gui.repository import Repository

ROOT = Path(__file__).resolve().parents[2]
LATEST = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"


def plane(name, fixed=0.):
    axes = {"xz": ("x", "z", "y"), "xy": ("x", "y", "z"), "yz": ("y", "z", "x")}[name]
    return dict(zip(("u_axis", "v_axis", "fixed_axis"), axes), fixed_mm=fixed)


def prism(name="magnet", points=None, interval=(-2., 2.), role="magnet"):
    return dict(id=name, role=role, geometry=dict(kind="prism",
                vertices_mm=points or [[-1., -1.], [1., -1.], [1., 1.], [-1., 1.]],
                y_interval_mm=list(interval)))


def cylinder(name="circle", center=(0., 0.), radius=5., interval=(-2., 2.)):
    return dict(id=name, role="magnet", geometry=dict(kind="cylinder", center_xz_mm=list(center),
                radius_mm=radius, y_interval_mm=list(interval)))


def section(bodies, name="xz", fixed=0.):
    return saved_magnet_sections(dict(bodies=bodies), plane(name, fixed))


def bounds(item):
    points = item["points_mm"]
    return (min(p[0] for p in points), max(p[0] for p in points),
            min(p[1] for p in points), max(p[1] for p in points))


class AnalyticSectionTests(unittest.TestCase):
    def test_actual_central_gap_is_empty_but_closed_end_faces_are_included(self):
        magnets = [prism("front", interval=(-4., -1.)), prism("back", interval=(1., 4.))]
        self.assertEqual(section(magnets)["items"], [])
        self.assertEqual([x["id"] for x in section(magnets, fixed=1.)["items"]], ["back"])
        self.assertEqual(section(magnets, fixed=1.-1e-10)["items"], [])
        self.assertEqual([x["id"] for x in section(magnets, fixed=-1.)["items"]], ["front"])

    def test_yoke_excluded_and_unknown_nonmagnet_geometry_not_inspected(self):
        body = prism()
        result = section([body, dict(id="steel", role="yoke", geometry=dict(kind="unknown"))])
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["items"], [dict(id="magnet", points_mm=body["geometry"]["vertices_mm"], closed=True)])

    def test_rotated_prism_uses_intersections_instead_of_projected_bounds(self):
        body = prism(points=[[0., 0.], [2., 1.], [1., 3.], [-1., 2.]], interval=(-3., 5.))
        self.assertEqual(bounds(section([body], "xy", 1.)["items"][0]), (-.5, 2., -3., 5.))
        self.assertEqual(bounds(section([body], "yz", 0.)["items"][0]), (-3., 5., 0., 2.5))
        self.assertEqual(section([body], "xy", 3.000000001)["items"], [])

    def test_concave_prism_returns_multiple_intervals_without_filling_air(self):
        points = [[0., 0.], [4., 0.], [4., 4.], [3., 4.], [3., 1.], [1., 1.], [1., 4.], [0., 4.]]
        body = prism(points=points)
        result = section([body], "xy", 2.)
        self.assertEqual(result["status"], "available")
        self.assertEqual([bounds(item) for item in result["items"]], [(0., 1., -2., 2.), (3., 4., -2., 2.)])
        self.assertEqual([bounds(item) for item in section([body], "xy", 1.)["items"]], [(0., 4., -2., 2.)])
        self.assertEqual(bounds(section([body], "yz", 2.)["items"][0]), (-2., 2., 0., 1.))
        reverse = prism(points=list(reversed(points)))
        self.assertEqual(section([reverse], "xy", 2.)["items"], result["items"])

    def test_tangent_prism_and_cylinder_return_contact_line_without_artificial_width(self):
        diamond = prism(points=[[-2., 0.], [0., 2.], [2., 0.], [0., -2.]])
        expected = dict(id="magnet", points_mm=[[0., -2.], [0., 2.]], closed=False)
        self.assertEqual(section([diamond], "xy", 2.)["items"], [expected])
        tangent = section([cylinder()], "xy", 5.)["items"][0]
        self.assertFalse(tangent["closed"])
        self.assertEqual(tangent["points_mm"], [[0., -2.], [0., 2.]])
        self.assertEqual(section([cylinder()], "xy", 5.+1e-10)["items"], [])
        yztangent = section([cylinder()], "yz", -5.)["items"][0]
        self.assertEqual(yztangent["points_mm"], [[-2., 0.], [2., 0.]])

    def test_cylinder_chords_are_analytic_in_xy_and_yz(self):
        body = cylinder(center=(10., 20.))
        self.assertEqual(bounds(section([body], "xy", 23.)["items"][0]), (6., 14., -2., 2.))
        self.assertEqual(bounds(section([body], "yz", 13.)["items"][0]), (-2., 2., 16., 24.))
        self.assertEqual(section([body], "xy", 26.)["items"], [])

    def test_circle_display_error_is_explicit_and_within_bound(self):
        result = section([cylinder(radius=7.5)])
        self.assertEqual(result["circle_max_sagitta_mm"], CIRCLE_SAGITTA_MM)
        points = result["items"][0]["points_mm"]
        for p in points:
            self.assertAlmostEqual(math.hypot(*p), 7.5, places=12)
        self.assertLessEqual(7.5*(1-math.cos(math.pi/len(points))), CIRCLE_SAGITTA_MM)
        self.assertTrue(result["items"][0]["closed"])

    def test_mirrored_magnets_have_signed_coordinates_in_every_plane(self):
        right = prism("right", points=[[2., 1.], [4., 1.], [4., 3.], [2., 3.]])
        left = prism("left", points=[[-x, z] for x, z in right["geometry"]["vertices_mm"]])
        self.assertEqual([bounds(x) for x in section([left, right])["items"]], [(-4., -2., 1., 3.), (2., 4., 1., 3.)])
        self.assertEqual([bounds(x) for x in section([left, right], "xy", 2.)["items"]], [(-4., -2., -2., 2.), (2., 4., -2., 2.)])
        self.assertEqual([x["id"] for x in section([left, right], "yz", -3.)["items"]], ["left"])
        self.assertEqual([x["id"] for x in section([left, right], "yz", 3.)["items"]], ["right"])
        self.assertEqual(section([left, right], "yz", 0.)["items"], [])

    def test_inputs_remain_unchanged_and_unknown_or_invalid_geometry_never_partially_displays(self):
        bodies = [prism(), cylinder()]
        original = copy.deepcopy(bodies)
        section(bodies)
        self.assertEqual(bodies, original)
        for invalid in [dict(kind="box"), dict(kind="union", parts=[]),
                        dict(kind="prism", vertices_mm=[[0, 0], [3, 3], [0, 3], [2, 0]], y_interval_mm=[-1, 1]),
                        dict(kind="cylinder", radius_mm=-1, center_xz_mm=[0, 0], y_interval_mm=[-1, 1])]:
            result = section([prism(), dict(id="bad", role="magnet", geometry=invalid)])
            self.assertEqual(result["status"], "unavailable")
            self.assertEqual(result["items"], [])
            self.assertTrue(result["reason"])

    def test_payload_limit_is_atomic_not_a_truncated_success(self):
        bodies = [prism("日本語"*2000+str(i)) for i in range(10)]
        result = section(bodies)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["items"], [])
        self.assertLess(len(json.dumps(result, ensure_ascii=False).encode()), MAX_OUTLINE_BYTES)


class SavedSourceSectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repository = Repository(ROOT)

    def test_all_registered_saved_geometry_uses_supported_sections(self):
        cases = self.repository.list_cases()
        self.assertGreaterEqual(len(cases), 18)
        for case in cases:
            project = self.repository.load_case(case["id"])
            before = json.dumps(project, sort_keys=True)
            for name, fixed in [("xz", 0.), ("xy", 10.), ("yz", 10.)]:
                with self.subTest(case=case["id"], plane=name):
                    result = saved_magnet_sections(project, plane(name, fixed))
                    self.assertEqual(result["status"], "available", result.get("reason"))
                    self.assertLessEqual(len(json.dumps(result, ensure_ascii=False).encode()), MAX_OUTLINE_BYTES)
            self.assertEqual(json.dumps(project, sort_keys=True), before)

    def test_latest_saved_central_plane_contains_only_intersecting_magnets_and_not_small_gap_magnets(self):
        project = self.repository.load_case(LATEST)
        result = saved_magnet_sections(project, plane("xz"))
        actual = {item["id"] for item in result["items"]}
        expected = {b["id"] for b in project["bodies"] if b["role"] == "magnet" and b["geometry"]["y_interval_mm"][0] <= 0 <= b["geometry"]["y_interval_mm"][1]}
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), 14)
        self.assertFalse(any(name.startswith("inner3") for name in actual))

    def test_repository_field_reads_original_source_and_keeps_field_even_if_outline_loading_fails(self):
        project = self.repository.load_case(LATEST)
        source = ROOT / project["source"]["config_path"] if "config_path" in project["source"] else self.repository._case_path(LATEST)
        before = (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest())
        fake_field = dict(plane("xz"), B_T=[.1, .2, .3], label="saved")
        # An edited copy can exist, but the field endpoint accepts only case_id.
        edited = copy.deepcopy(project)
        edited["bodies"] = []
        with patch("magnet_gui.field_data.load_field", return_value=copy.deepcopy(fake_field)):
            result = self.repository.field(LATEST, "full_xz")
        self.assertEqual(result["B_T"], fake_field["B_T"])
        self.assertEqual(result["outlines"]["items"], saved_magnet_sections(project, plane("xz"))["items"])
        self.assertEqual(result["outlines"]["source"], "saved_case")
        self.assertTrue(result["outlines"]["items"])
        with patch("magnet_gui.field_data.load_field", return_value=copy.deepcopy(fake_field)), patch.object(self.repository, "load_case", side_effect=ValueError("bad source")):
            result = self.repository.field(LATEST, "full_xz")
        self.assertEqual(result["B_T"], fake_field["B_T"])
        self.assertEqual(result["outlines"]["status"], "unavailable")
        self.assertIn("bad source", result["outlines"]["reason"])
        self.assertEqual((source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest()), before)


if __name__ == "__main__":
    unittest.main()
