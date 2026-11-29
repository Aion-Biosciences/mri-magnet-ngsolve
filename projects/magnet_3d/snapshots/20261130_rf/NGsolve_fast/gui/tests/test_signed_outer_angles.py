"""Signed outer rotations, exact CAD contacts and geometry derivatives; no FEM."""
import copy
import json
import math
import unittest

import numpy as np

from magnet_gui.geometry import check_geometry
from magnet_gui.outer_magnets import (normalize_outer_angle, describe_outer_magnets,
                                      resize_outer_magnets, bottom_edge_vertices)
from magnet_gui.schema import validate_project
from magnet_gui.solver_adapter import active_variables, candidate_project, export_case
from magnet_gui.solver_motion import GeometrySensitivity, map_primitive, _inside
from magnet_gui.yoke_fit import support_pivots
from adjoint_test_projects import outer_circular_project


def signed_project(degrees=-15., profile="circular", low=-30., high=25.):
    project = outer_circular_project()
    recipe = describe_outer_magnets(project)["recipe"]
    recipe["yoke"]["profile"] = profile
    for group in recipe["groups"]:
        group["angle"].update(initial_deg=degrees, min_deg=low, max_deg=high)
    return resize_outer_magnets(project, recipe)["project"]


class SignedOuterAnglesTests(unittest.TestCase):
    def test_open_signed_limits_and_fixed_initial_are_independent_of_search_bounds(self):
        for degrees in (-89.99, -45., -1e-12, 0., 45., 89.99):
            spec = dict(mode="fixed", initial_deg=degrees, min_deg=0., max_deg=30.)
            self.assertEqual(normalize_outer_angle(spec)["initial_deg"], degrees)
        for key in ("initial_deg", "min_deg", "max_deg"):
            for invalid in (-90., 90., float("nan"), True):
                spec = dict(mode="fixed", initial_deg=-20., min_deg=-30., max_deg=30.)
                spec[key] = invalid
                with self.subTest(key=key, value=invalid), self.assertRaises(ValueError):
                    normalize_outer_angle(spec)

    def test_inward_geometries_keep_pivot_symmetry_and_real_full_support(self):
        for profile in ("straight", "circular"):
            for degrees in (-30., -15., 0.):
                with self.subTest(profile=profile, degrees=degrees):
                    project = signed_project(degrees, profile)
                    self.assertEqual(validate_project(project), [])
                    validation = check_geometry(project)
                    self.assertEqual(validation["status"], "passed", validation)
                    pivots = support_pivots(project)
                    bodies = {b["id"]: b for b in project["bodies"]}
                    self.assertEqual(pivots, {"outer_L": [-8., 0.], "outer_R": [8., 0.]})
                    for name in ("outer_L", "outer_R"):
                        bottom = bottom_edge_vertices(bodies[name])
                        self.assertLess(min(math.dist(pivots[name], q) for q in bottom), 1e-9)
                        self.assertGreaterEqual(max(q[1] for q in bottom), 0.)
                    left = sorted(bodies["outer_L"]["geometry"]["vertices_mm"])
                    right_reflected = sorted([[-x, z] for x, z in bodies["outer_R"]["geometry"]["vertices_mm"]])
                    np.testing.assert_allclose(left, right_reflected, atol=1e-10)

    def test_save_export_and_optimizer_candidates_preserve_signed_bounds(self):
        for low, high in ((-35., -5.), (-30., 25.)):
            project = signed_project(low=low, high=high)
            before = copy.deepcopy(project)
            reopened = json.loads(json.dumps(project))
            self.assertEqual(validate_project(reopened), [])
            exported = export_case(reopened)
            j = next(i for i, v in enumerate(exported["variables"]) if v["motion"] == "outer_support_and_yoke")
            np.testing.assert_allclose(exported["bounds_rad"][j], np.radians([low, high]))
            for value in (low, -15., high):
                q = exported["initial_rad"].copy()
                q[j] = math.radians(value)
                candidate = candidate_project(reopened, q)
                self.assertEqual(validate_project(candidate), [])
                self.assertAlmostEqual(describe_outer_magnets(candidate)["recipe"]["groups"][0]["angle"]["initial_deg"], value)
            self.assertEqual(project, before)

    def test_signed_circular_motion_maps_arc_and_top_across_zero_without_folding(self):
        for alpha, target_alpha in ((-.3, -.29), (-.01, .01), (.01, -.01)):
            base = dict(kind="arc_support", side=1, pivot_x_mm=8., z_offset_mm=0.,
                        radius_mm=8., thickness_mm=7., alpha_rad=alpha, y_interval_mm=[-3., 3.])
            target = {**base, "alpha_rad": target_alpha}
            theta = np.linspace(alpha, math.asin(7/8), 21)
            arc = np.stack((8+8*np.cos(theta), np.zeros(len(theta)), -8*np.sin(theta)), axis=1)
            mapped = map_primitive(base, target, arc)
            self.assertTrue(np.all(_inside(target, mapped)))
            np.testing.assert_allclose(np.hypot(mapped[:, 0]-8, mapped[:, 2]), 8., atol=1e-12)
            np.testing.assert_allclose(mapped[0], [8+8*math.cos(target_alpha), 0., -8*math.sin(target_alpha)], atol=1e-12)
            np.testing.assert_allclose(mapped[-1], arc[-1], atol=1e-12)

    def test_geometry_derivatives_at_negative_and_zero_keep_contact_and_rigid_br(self):
        for degrees in (-15., 0.):
            project = signed_project(degrees)
            variables = active_variables(project)
            j = next(i for i, v in enumerate(variables) if v["motion"] == "outer_support_and_yoke")
            sensitivity = GeometrySensitivity(project, [v["initial_rad"] for v in variables])
            sensitivity.column(j)
            pivots = support_pivots(project)
            for name, side in (("outer_L", -1), ("outer_R", 1)):
                body = sensitivity.bodies[name]
                bottom = np.asarray(bottom_edge_vertices(body))
                midpoint = bottom.mean(axis=0)
                xyz = np.array([[midpoint[0], 0., midpoint[1]]])
                dx, dz = midpoint-np.asarray(pivots[name])
                expected = [[side*dz, 0., -side*dx]]
                velocity = sensitivity.values(j, name, xyz)
                np.testing.assert_allclose(velocity, expected, atol=2e-7)
                matrix, rhs, count = sensitivity.normal_system(j, "steel", xyz)
                self.assertTrue(np.all(count > 0))
                np.testing.assert_allclose(np.einsum("nij,nj->ni", matrix, velocity), rhs, atol=3e-5)
                bx, _, bz = body["magnetization"]["Br_T"]
                np.testing.assert_allclose(sensitivity.dbr(j)[name], [side*bz, 0., -side*bx], atol=1e-8)

    def test_excessively_inward_tall_magnets_remain_a_draft_but_fail_collision_check(self):
        project = outer_circular_project()
        recipe = describe_outer_magnets(project)["recipe"]
        for group in recipe["groups"]:
            group["height_mm"] = 40.
            group["angle"].update(initial_deg=-60., min_deg=-70., max_deg=25.)
        candidate = resize_outer_magnets(project, recipe)["project"]
        self.assertEqual(validate_project(candidate), [])
        self.assertEqual(describe_outer_magnets(candidate)["status"], "available")
        self.assertEqual(check_geometry(candidate)["status"], "failed")


if __name__ == "__main__":
    unittest.main()
