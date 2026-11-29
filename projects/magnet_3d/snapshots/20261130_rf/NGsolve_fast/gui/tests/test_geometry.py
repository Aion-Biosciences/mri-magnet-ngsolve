"""Geometry-only regressions: exact CAD, edits and source immutability. No FEM."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.geometry import (GeometryError, body_bounds, body_center,
                                  check_geometry, check_rotation_envelope, edit_project, geometry_digest)


def prism(name, x=0., y=0., z=0., width=2., depth=2., height=2.):
    return dict(id=name, name=name, role="magnet", fixed=False, group_id=None,
                angle_rad=0., rotation_sign=1,
                geometry=dict(kind="prism", name=name,
                              vertices_mm=[[x-width/2, z-height/2], [x+width/2, z-height/2],
                                           [x+width/2, z+height/2], [x-width/2, z+height/2]],
                              y_interval_mm=[y-depth/2, y+depth/2]),
                magnetization=dict(Br_T=[1.2, 0., 0.], mode="coupled", material_id="N40", mu_r=1.05))


def project(*bodies):
    return dict(schema_version="1.0", id="test", name="test", revision=0,
                bodies=list(bodies), contacts=[], constraints=dict(minimum_gap_mm=.5),
                roi=dict(shape="ellipsoid", center_mm=[0, 0, 20], full_dimensions_mm=[2, 2, 2]),
                numerics=dict(extent_mm=480), design_variables=[], materials=[dict(id="N40", kind="magnet")],
                metadata={}, validation={})


class GeometryTests(unittest.TestCase):
    def test_separation_touch_overlap(self):
        for x, expected, gap in [(3., "passed", 1.), (2., "failed", 0.), (1.5, "failed", 0.)]:
            with self.subTest(x=x):
                c = check_geometry(project(prism("a"), prism("b", x=x)))
                self.assertEqual(c["status"], expected, c)
                self.assertAlmostEqual(c["minimum_gap_mm"], gap, places=8)
                self.assertEqual(c["new_field_solves"], 0)
                if x == 1.5:
                    self.assertAlmostEqual(c["pairs"][0]["overlap_mm3"], 2., places=7)

    def test_y_separation_uses_3d_not_projected_overlap(self):
        c = check_geometry(project(prism("a"), prism("b", y=3.)))
        self.assertEqual(c["status"], "passed", c)
        self.assertAlmostEqual(c["minimum_gap_mm"], 1.)

    def test_diagonal_separation(self):
        c = check_geometry(project(prism("a"), prism("b", x=2.4, y=2.4)))
        self.assertEqual(c["status"], "passed", c)
        self.assertAlmostEqual(c["minimum_gap_mm"], math.sqrt(.32), places=7)

    def test_contact_requires_area_and_not_overlap(self):
        a = prism("steel", z=-2.)
        a["role"] = "yoke"
        p = project(a, prism("outer"))
        p["contacts"] = [dict(a="steel", b="outer", type="contact")]
        c = check_geometry(p)
        self.assertEqual(c["status"], "passed", c)
        self.assertAlmostEqual(c["pairs"][0]["contact_area_mm2"], 4.)
        p["bodies"][1] = prism("outer", x=2.)
        c = check_geometry(p)
        self.assertEqual(c["status"], "failed")
        self.assertTrue(any(i["code"] == "contact_area" for i in c["issues"]))
        p["bodies"][1] = prism("outer", z=-.1)
        c = check_geometry(p)
        self.assertTrue(any(i["code"] == "overlap" for i in c["issues"]))

    def test_equal_area_side_contact_is_not_bottom_support(self):
        a = prism("steel", x=-2.)
        a["role"] = "yoke"
        p = project(a, prism("outer"))
        p["contacts"] = [dict(a="steel", b="outer", type="contact")]
        result = check_geometry(p)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["pairs"][0]["contact_face"], "magnet_bottom_extruded_face")
        self.assertAlmostEqual(result["pairs"][0]["contact_area_mm2"], 0.)

    def test_cylinder_exact_distance(self):
        b = prism("b")
        b["geometry"] = dict(kind="cylinder", center_xz_mm=[3., 0.], radius_mm=1., y_interval_mm=[-1, 1])
        c = check_geometry(project(prism("a"), b))
        self.assertEqual(c["status"], "passed", c)
        self.assertAlmostEqual(c["minimum_gap_mm"], 1.)

    def test_self_crossing_nonzero_area_rejected(self):
        b = prism("a")
        b["geometry"]["vertices_mm"] = [[0, 0], [3, 2], [0, 3], [2, 0]]
        c = check_geometry(project(b))
        self.assertEqual(c["status"], "failed")
        self.assertIn("自己交差", c["issues"][0]["message"])

    def test_full_roi_not_only_samples(self):
        p = project(prism("a", z=20.))
        c = check_geometry(p)
        self.assertEqual(c["roi"]["status"], "failed")
        self.assertIn("a", c["roi"]["intersections"])
        p["roi"] = dict(shape="ellipse", center_mm=[0, 0, 20], full_dimensions_mm=[2, 0, 2])
        self.assertEqual(check_geometry(p)["roi"]["status"], "failed")

    def test_body_outside_finite_domain_is_rejected(self):
        c = check_geometry(project(prism("a", x=500.)))
        self.assertEqual(c["status"], "failed")
        self.assertTrue(any(i["code"] == "body_domain" for i in c["issues"]))

    def test_broad_phase_preserves_true_minimum(self):
        p = project(prism("a"), prism("b", x=3.), prism("far", x=100.))
        c = check_geometry(p)
        self.assertEqual(c["status"], "passed")
        self.assertEqual(c["broad_phase_pairs"], 2)
        self.assertEqual(c["minimum_gap_pair"], ["a", "b"])
        self.assertAlmostEqual(c["minimum_gap_mm"], 1.)
        self.assertTrue(all(x["distance_mm"] is None for x in c["pairs"] if x["method"] == "conservative_bound"))

    def test_guard_rejects_without_mutation(self):
        p = project(prism("a"), prism("b", x=3.))
        original = copy.deepcopy(p)
        with self.assertRaises(GeometryError):
            edit_project(p, dict(type="translate", ids=["b"], delta_mm=[-1, 0, 0], guard=True))
        self.assertEqual(p, original)

    def test_rotation_couples_br_but_magnetization_mode_does_not_move(self):
        p = project(prism("a", width=4.))
        q = edit_project(p, dict(type="rotate", ids=["a"], angle_deg=90))
        self.assertAlmostEqual(q["bodies"][0]["magnetization"]["Br_T"][2], 1.2)
        bounds = body_bounds(q["bodies"][0])
        self.assertAlmostEqual(bounds[1][0]-bounds[0][0], 2.)
        self.assertAlmostEqual(bounds[1][2]-bounds[0][2], 4.)
        p["bodies"][0]["magnetization"]["mode"] = "magnetization"
        q = edit_project(p, dict(type="rotate", ids=["a"], angle_deg=90))
        self.assertEqual(q["bodies"][0]["geometry"]["vertices_mm"], p["bodies"][0]["geometry"]["vertices_mm"])
        q = edit_project(q, dict(type="set_body", id="a", changes=dict(width_mm=6.)))
        bounds = body_bounds(q["bodies"][0])
        self.assertAlmostEqual(bounds[1][0]-bounds[0][0], 6.)
        self.assertAlmostEqual(bounds[1][2]-bounds[0][2], 2.)

    def test_shared_group_sign_and_independent_detach(self):
        a, b = prism("left", x=-3), prism("right", x=3)
        for v in (a, b):
            v["group_id"] = "angle_0"
        a["rotation_sign"] = -1
        p = project(a, b)
        p["design_variables"] = [dict(id="angle_0", name="g", value_deg=0, min_deg=-180, max_deg=180, body_ids=["left", "right"])]
        q = edit_project(p, dict(type="set_group_angle", group_id="angle_0", angle_deg=30))
        self.assertAlmostEqual(q["bodies"][0]["angle_rad"], -math.pi/6)
        self.assertAlmostEqual(q["bodies"][1]["angle_rad"], math.pi/6)
        q = edit_project(q, dict(type="set_body", id="left", changes=dict(angle_deg=0)))
        self.assertIsNone(q["bodies"][0]["group_id"])
        self.assertEqual(q["design_variables"][0]["body_ids"], ["right"])

    def test_split_preserves_total_and_shared_angle(self):
        p = project(prism("a", depth=10))
        q = edit_project(p, dict(type="split", ids=["a"], count=3, gap_mm=.5, keep_total=True))
        self.assertEqual(len(q["bodies"]), 3)
        self.assertEqual(q["bodies"][0]["geometry"]["y_interval_mm"], [-5., -2.])
        self.assertEqual(q["bodies"][-1]["geometry"]["y_interval_mm"], [2., 5.])
        self.assertEqual(len(q["design_variables"][0]["body_ids"]), 3)
        self.assertEqual(check_geometry(q)["status"], "passed")

    def test_array_align_and_fixed(self):
        p = project(prism("a"))
        q = edit_project(p, dict(type="array", ids=["a"], axis="y", count=3, pitch_mm=3.))
        self.assertEqual([body_center(b)[1] for b in q["bodies"]], [0., 3., 6.])
        self.assertEqual(check_geometry(q)["status"], "passed")
        q["bodies"][0]["fixed"] = True
        with self.assertRaises(GeometryError):
            edit_project(q, dict(type="align", ids=[b["id"] for b in q["bodies"]], axis="y"))

    def test_fractional_array_count_is_rejected(self):
        p = project(prism("a"))
        for operation in (dict(type="array", ids=["a"], count=2.7, axis="y", pitch_mm=3.),
                          dict(type="split", ids=["a"], count=2.7, gap_mm=.1)):
            with self.assertRaises(GeometryError):
                edit_project(p, operation)

    def test_add_uses_magnet_material_not_first_steel(self):
        p = project(prism("a"))
        p["materials"].insert(0, dict(id="steel", kind="yoke"))
        q = edit_project(p, dict(type="add", kind="prism", center_mm=[10, 0, 0]))
        self.assertEqual(q["bodies"][-1]["magnetization"]["material_id"], "N40")
        with self.assertRaises(GeometryError):
            edit_project(p, dict(type="add", material_id="steel"))

    def test_revision_proofs_and_source_retained(self):
        p = project(prism("a"))
        p["source"] = dict(run_id="immutable_source")
        p["metadata"]["all_angle_certificate"] = {"passed": True}
        p["validation"] = dict(status="passed")
        q = edit_project(p, dict(type="set_roi", changes=dict(center_mm=[0, 0, 30])))
        self.assertEqual(q["source"], p["source"])
        self.assertEqual(q["revision"], 1)
        self.assertEqual(q["validation"]["status"], "unverified_edit")
        self.assertNotIn("all_angle_certificate", q["metadata"])
        self.assertFalse(q["metadata"]["results_match_current_design"])
        self.assertNotEqual(geometry_digest(q), geometry_digest(p))

    def test_objective_whitelist_and_constraint_aliases(self):
        p = project(prism("a"))
        p["objective"] = dict(type="normalized_residual_plus_gradient_penalty", gradient_weight=.1, gradient_reference_T_m=1., mean_floor_T=.028)
        p["constraints"]["noncontact_gap_min_mm"] = .5
        q = edit_project(p, dict(type="set_objective", changes=dict(gradient_weight=.2)))
        self.assertEqual(q["objective"]["gradient_weight"], .2)
        self.assertEqual(q["objective"]["type"], p["objective"]["type"])
        with self.assertRaises(GeometryError):
            edit_project(p, dict(type="set_objective", changes=dict(gradient_reference_T_m=0.)))
        with self.assertRaises(GeometryError):
            edit_project(p, dict(type="set_objective", changes=dict(slope_weight=.4)))
        q = edit_project(p, dict(type="set_constraints", changes=dict(minimum_gap_mm=.6, mean_floor_T=.03)))
        self.assertEqual(q["constraints"]["noncontact_gap_min_mm"], .6)
        self.assertEqual(q["objective"]["mean_floor_T"], .03)

    def test_rotation_envelope_certified_and_inconclusive_are_distinct(self):
        p = project(prism("a"), prism("b", x=4.))
        c = check_rotation_envelope(p)
        self.assertEqual(c["status"], "certified", c)
        self.assertAlmostEqual(c["minimum_lower_bound_mm"], 4.-2*math.sqrt(2), places=7)
        p = project(prism("a"), prism("b", x=2.5))
        self.assertEqual(check_geometry(p)["status"], "passed")
        self.assertEqual(check_rotation_envelope(p)["status"], "not_certified")


class ExistingGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from magnet_gui.repository import Repository
        cls.repository = Repository(Path(__file__).resolve().parents[2])

    def test_three_representative_saved_geometries(self):
        for name in ("d05_reference", "opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1",
                     "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"):
            with self.subTest(name=name):
                p = self.repository.load_case(name)
                original = json.dumps(p, sort_keys=True)
                result = check_geometry(p, trusted_source=p)
                self.assertEqual(result["status"], "passed", result)
                self.assertEqual(result["roi"]["status"], "passed")
                self.assertGreaterEqual(result["minimum_gap_mm"], .5-1e-7)
                self.assertEqual(json.dumps(p, sort_keys=True), original)

    def test_imported_metadata_cannot_attest_yoke(self):
        p = self.repository.load_case("opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1")
        p["metadata"]["geometry_contract"]["outer_remaining_steel_mm"] = 1000.
        result = check_geometry(p)
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["remaining_yoke_mm"])

    def test_arc_support_angle_and_yoke_thickness(self):
        from magnet_gui.schema import validate_project
        p = self.repository.load_case("opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1")
        # Reduce support angle, increasing remaining steel; associated support follows.
        q = edit_project(p, dict(type="set_body", id="outer_R", changes=dict(fixed=False, mode="coupled", angle_deg=15.), guard=True))
        self.assertEqual(validate_project(q), [])
        self.assertAlmostEqual(check_geometry(q)["remaining_yoke_mm"], 11.5-30*math.sin(math.radians(16)), places=8)
        q = edit_project(q, dict(type="set_body", id="steel", changes=dict(fixed=False, thickness_mm=12.), guard=True))
        self.assertAlmostEqual(check_geometry(q)["remaining_yoke_mm"], 12.-30*math.sin(math.radians(16)), places=8)
        self.assertEqual(validate_project(q), [])

    def test_98_magnet_full_turn_certificate(self):
        p = self.repository.load_case("opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1")
        c = check_rotation_envelope(p, trusted_source=p)
        self.assertEqual(c["status"], "certified", c)
        self.assertEqual(c["rotating_body_count"], 96)
        self.assertAlmostEqual(c["minimum_lower_bound_mm"], .5073593128807152, places=7)


if __name__ == "__main__":
    unittest.main()
