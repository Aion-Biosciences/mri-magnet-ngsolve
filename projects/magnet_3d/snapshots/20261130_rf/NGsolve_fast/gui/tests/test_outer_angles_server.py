"""Outer-angle configuration: pivot geometry, coupled Br and honest range scope."""
import copy
import json
import math
from pathlib import Path
import tempfile
import threading
import unittest
from condition_assertions import assert_saved_conditions
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from magnet_gui.array_migration import initialize_recipe
from magnet_gui.array_recipe import generate_array
from magnet_gui.geometry import _occ_solid
from magnet_gui.schema import validate_project
from magnet_gui.server import App, make_server

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"


def angle(mode="fixed", initial=16., low=0., high=30.):
    return dict(mode=mode, initial_deg=initial, min_deg=low, max_deg=high)


def follow(profile="straight"):
    return dict(mode="follow", support_margin_mm=0., depth_margin_mm=0., extra_thickness_mm=0., profile=profile)


def leaves(geometry):
    if geometry["kind"] == "union":
        return [child for part in geometry["parts"] for child in leaves(part)]
    return [geometry]


def outer_optimized(project):
    return [var for var in project.get("design_variables", [])
            if var.get("optimization_enabled") and any(bid.startswith("outer") for bid in var.get("body_ids", []))]


class OuterAnglesServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = make_server(ROOT, port=0, project_dir=Path(cls.temp.name) / "projects")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.app = cls.server.RequestHandlerClass.keywords["app"]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.temp.cleanup()

    def request(self, path, data=None):
        request = Request(self.url+path, data=json.dumps(data).encode() if data is not None else None,
                          headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            response = urlopen(request, timeout=60)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read())

    def initialized(self, project=None):
        if project is None:
            status, project = self.request("/api/cases/"+CASE)
            self.assertEqual(status, 200, project)
        status, initialized = self.request("/api/outer/initialize", {"project": project})
        self.assertEqual(status, 200, initialized)
        return project, initialized["recipe"]

    def optimized(self, project=None, high=30.):
        project, recipe = self.initialized(project)
        recipe["anchor_mode"] = "inner_bottom_edge"
        recipe["groups"][0]["angle"] = angle("optimize", low=5., high=high)
        recipe["yoke"] = follow("circular")
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertTrue(result["applicable"])
        return project, recipe, result

    def test_high_angle_drafts_rotate_about_inner_bottom_y_edge_and_rotate_br(self):
        project, recipe = self.initialized()
        self.assertEqual(recipe["anchor_mode"], "inner_bottom_edge")
        self.assertEqual(recipe["groups"][0]["angle"]["mode"], "fixed")
        original = {body["id"]: body for body in project["bodies"]}
        recipe["yoke"] = follow()
        width, height = recipe["groups"][0]["width_mm"], recipe["groups"][0]["height_mm"]
        for degrees in (-70., -45., -16., 0., 45., 70.):
            recipe["groups"][0]["angle"] = angle(initial=degrees, low=0., high=30.)
            with self.subTest(degrees=degrees), \
                 patch.object(App, "validate", side_effect=AssertionError("draft must not certify CAD")) as validate:
                status, result = self.request("/api/outer/draft", {"project": project, "recipe": recipe})
                self.assertEqual(status, 200, result)
                self.assertFalse(result["applicable"])
                validate.assert_not_called()
            candidate = result["project"]
            self.assertEqual(validate_project(candidate), [])
            theta = math.radians(degrees)
            c, s = math.cos(theta), math.sin(theta)
            right = [[20., 0.], [20.+width*c, -width*s],
                     [20.+width*c+height*s, -width*s+height*c], [20.+height*s, height*c]]
            for body in candidate["bodies"]:
                if body["id"] not in ("outer_L", "outer_R"):
                    continue
                side = 1 if body["id"] == "outer_R" else -1
                points = body["geometry"]["vertices_mm"]
                for x, z in right:
                    self.assertLess(min(math.dist([side*x, z], q) for q in points), 1e-7)
                self.assertEqual(body["geometry"]["y_interval_mm"], original[body["id"]]["geometry"]["y_interval_mm"])
                before = original[body["id"]]["magnetization"]["Br_T"]
                after = body["magnetization"]["Br_T"]
                delta = math.radians(-side*(degrees-16.))
                expected = [before[0]*math.cos(delta)-before[2]*math.sin(delta), before[1],
                            before[0]*math.sin(delta)+before[2]*math.cos(delta)]
                for actual, wanted in zip(after, expected):
                    self.assertAlmostEqual(actual, wanted, places=10)
                self.assertAlmostEqual(math.dist(after, [0., 0., 0.]), math.dist(before, [0., 0., 0.]), places=11)

    def test_new_inner_anchor_aligns_previous_center_sized_magnets_to_central_yoke(self):
        project, recipe = self.initialized()
        legacy = copy.deepcopy(recipe)
        legacy["anchor_mode"] = "bottom_center"
        legacy["groups"][0]["width_mm"] = 27.
        legacy["groups"][0].pop("angle", None)
        legacy["yoke"]["mode"] = "fixed"
        status, resized = self.request("/api/outer/draft", {"project": project, "recipe": legacy})
        self.assertEqual(status, 200, resized)
        _, adopted = self.initialized(resized["project"])
        adopted["anchor_mode"] = "inner_bottom_edge"
        adopted["yoke"] = follow()
        status, draft = self.request("/api/outer/draft", {"project": resized["project"], "recipe": adopted})
        self.assertEqual(status, 200, draft)
        for body in draft["project"]["bodies"]:
            if body["id"] in ("outer_L", "outer_R"):
                side = 1 if body["id"] == "outer_R" else -1
                self.assertLess(min(math.dist([side*20., 0.], p) for p in body["geometry"]["vertices_mm"]), 1e-7)

    def test_optimized_angle_has_bounds_and_circular_radius_with_range_residual(self):
        from netgen import occ
        original, recipe, result = self.optimized()
        candidate = result["project"]
        variables = outer_optimized(candidate)
        self.assertEqual(len(variables), 1)
        var = variables[0]
        self.assertEqual(set(var["body_ids"]), {"outer_L", "outer_R"})
        self.assertEqual((var["value_deg"], var["min_deg"], var["max_deg"]), (16., 5., 30.))
        self.assertFalse(var.get("fixed", False))
        self.assertEqual(var["kind"], "supported_rotation")
        self.assertEqual(result["outer_rotation"]["status"], "range_not_verified")
        self.assertTrue(result["summary"]["warnings"])
        self.assertEqual(candidate["outer_layout"]["anchor_mode"], "inner_bottom_edge")
        self.assertEqual(candidate["outer_layout"]["groups"][0]["angle"], recipe["groups"][0]["angle"])
        yoke = next(body for body in candidate["bodies"] if body["role"] == "yoke")
        arcs = [part for part in leaves(yoke["geometry"]) if part["kind"] == "arc_support"]
        self.assertEqual(len(arcs), 2)
        for arc in arcs:
            self.assertAlmostEqual(arc["radius_mm"], recipe["groups"][0]["width_mm"], places=8)
            self.assertGreaterEqual(arc["thickness_mm"]-arc["radius_mm"]*math.sin(math.radians(30.)),
                                    original["constraints"]["minimum_yoke_mm"]-1e-7)
            self.assertGreater(sum(s.mass for s in _occ_solid(arc, occ).solids), 0.)
        self.assertEqual(len(_occ_solid(yoke["geometry"], occ).solids), 1)
        self.assertEqual(candidate["constraints"], original["constraints"])
        self.assertEqual(candidate["materials"], original["materials"])

    def test_optimized_settings_survive_storage_and_inner_regeneration_then_disable(self):
        original = self.app.repository.load_case(CASE)
        inner = generate_array(original, initialize_recipe(original)["recipe"])["project"]
        _, recipe, result = self.optimized(inner)
        candidate = result["project"]
        outer_variable = outer_optimized(candidate)[0]
        status, saved = self.request("/api/projects", {"project": candidate})
        self.assertEqual(status, 201, saved)
        restored = self.request("/api/projects/"+saved["id"])[1]
        assert_saved_conditions(self, candidate, saved, restored)
        _, initialized = self.initialized(restored)
        self.assertEqual(initialized["groups"][0]["angle"], recipe["groups"][0]["angle"])
        self.assertEqual(initialized["yoke"]["profile"], "circular")
        next_inner = copy.deepcopy(candidate["array_recipe"])
        next_inner["angle_groups"][0]["name"] += " outer angles retained"
        status, next_draft = self.request("/api/array/draft", {"project": restored, "recipe": next_inner})
        self.assertEqual(status, 200, next_draft)
        self.assertEqual(outer_optimized(next_draft["project"]), [outer_variable])
        self.assertEqual(next_draft["project"]["outer_layout"], candidate["outer_layout"])
        fixed = copy.deepcopy(initialized)
        # Dormant optimizer bounds may differ from the fixed initial angle.
        fixed["groups"][0]["angle"] = angle("fixed", initial=16., low=0., high=10.)
        status, disabled = self.request("/api/outer/apply", {"project": restored, "recipe": fixed})
        self.assertEqual(status, 200, disabled.get("error", disabled.get("validation")))
        self.assertEqual(outer_optimized(disabled["project"]), [])
        self.assertEqual(disabled["project"]["outer_layout"]["groups"][0]["angle"], fixed["groups"][0]["angle"])

    def test_circular_thickness_exceeding_radius_has_closed_cad_without_degenerate_tail(self):
        from netgen import occ
        _, recipe, result = self.optimized(high=85.)
        yoke = next(body for body in result["project"]["bodies"] if body["role"] == "yoke")
        arcs = [part for part in leaves(yoke["geometry"]) if part["kind"] == "arc_support"]
        self.assertTrue(all(part["thickness_mm"] > part["radius_mm"] for part in arcs))
        for part in arcs:
            shape = _occ_solid(part, occ)
            self.assertGreater(sum(s.mass for s in shape.solids), 0.)
        self.assertEqual(len(_occ_solid(yoke["geometry"], occ).solids), 1)

    def test_invalid_angle_and_incompatible_circular_margin_rejected_before_cad(self):
        project, recipe = self.initialized()
        invalid_angles = [angle(initial=-90.), angle(initial=-91.), angle(initial=90.), angle(initial=True), angle(initial="16"),
                          angle("unknown"), angle("optimize", low=16., high=16.),
                          angle("optimize", initial=16., low=17., high=30.), angle(high=90.)]
        bad_recipes = []
        for specification in invalid_angles:
            bad = copy.deepcopy(recipe)
            bad["groups"][0]["angle"] = specification
            bad_recipes.append(bad)
        bad = copy.deepcopy(recipe)
        bad["yoke"] = follow("circular")
        bad["yoke"]["support_margin_mm"] = .1
        bad_recipes.append(bad)
        with patch.object(App, "validate", side_effect=AssertionError("invalid settings before CAD")) as validate:
            for bad in bad_recipes:
                with self.subTest(recipe=bad):
                    status, rejected = self.request("/api/outer/draft", {"project": project, "recipe": bad})
                    self.assertIn(status, (400, 422), rejected)
                    self.assertIn("error", rejected)
            validate.assert_not_called()

    def test_inner_rotation_certificate_explicitly_excludes_optimized_outer_angles(self):
        original = self.app.repository.load_case(CASE)
        inner = generate_array(original, initialize_recipe(original)["recipe"])["project"]
        _, _, result = self.optimized(inner)
        project = result["project"]
        status, envelope = self.request("/api/envelope", {"project": project})
        self.assertEqual(status, 200, envelope)
        self.assertTrue(envelope["excluded_outer_variables"])
        self.assertEqual(set(envelope["excluded_outer_variables"]), {var["id"] for var in outer_optimized(project)})
        self.assertIn("内側", envelope["scope"])
        self.assertTrue(envelope.get("message"))

    def test_persisted_motion_cannot_forge_variable_axis_pivot_or_drop_layout(self):
        _, _, result = self.optimized()
        project = result["project"]
        variable_id = outer_optimized(project)[0]["id"]
        malformed = []
        for key, value in (("value_deg", 20.), ("min_deg", 0.), ("max_deg", 40.),
                           ("optimization_enabled", False), ("axis", "X"),
                           ("pivot", "bottom_center"), ("kind", "angle")):
            bad = copy.deepcopy(project)
            variable = next(v for v in bad["design_variables"] if v["id"] == variable_id)
            variable[key] = value
            malformed.append((key, bad))
        bad = copy.deepcopy(project)
        next(v for v in bad["design_variables"] if v["id"] == variable_id)["body_ids"].pop()
        malformed.append(("missing_group_member", bad))
        bad = copy.deepcopy(project)
        bad["design_variables"] = [v for v in bad["design_variables"] if v["id"] != variable_id]
        malformed.append(("missing_variable", bad))
        bad = copy.deepcopy(project)
        del bad["outer_layout"]
        malformed.append(("missing_layout", bad))
        bad = copy.deepcopy(project)
        bad["outer_yoke"]["mode"] = "fixed"
        malformed.append(("optimized_angle_with_fixed_yoke", bad))
        bad = copy.deepcopy(project)
        variable = next(v for v in bad["design_variables"] if v["id"] == variable_id)
        variable["body_ids"].append(variable["body_ids"][0])
        malformed.append(("duplicate_member", bad))
        bad = copy.deepcopy(project)
        extra = copy.deepcopy(next(v for v in bad["design_variables"] if v["id"] == variable_id))
        extra["id"] = "another_control_for_same_outer_magnets"
        bad["design_variables"].append(extra)
        malformed.append(("duplicate_motion_ownership", bad))
        for key, value in (("angle_rad", 0.), ("shape_angle_rad", 0.), ("rotation_sign", 1)):
            bad = copy.deepcopy(project)
            body = next(b for b in bad["bodies"] if b["id"] == "outer_R")
            body[key] = value
            malformed.append(("body_" + key, bad))
        bad = copy.deepcopy(project)
        next(b for b in bad["bodies"] if b["id"] == "outer_R")["geometry"]["actual_angle_rad"] = 0.
        malformed.append(("geometry_actual_angle_rad", bad))
        saved_before = self.request("/api/projects")[1]
        for label, bad in malformed:
            with self.subTest(modified=label):
                self.assertTrue(validate_project(bad))
                status, rejected = self.request("/api/import", {"project": bad})
                self.assertEqual(status, 422, rejected)
                status, rejected = self.request("/api/projects", {"project": bad})
                self.assertEqual(status, 400, rejected)
        self.assertEqual(self.request("/api/projects")[1], saved_before)

    def test_declared_inner_edge_pivot_matches_actual_magnets_and_support(self):
        _, _, result = self.optimized()
        project = result["project"]
        moved = copy.deepcopy(project)
        for body in moved["bodies"]:
            if body["id"] not in ("outer_L", "outer_R"):
                continue
            shift = .5 if body["id"] == "outer_R" else -.5
            for point in body["geometry"]["vertices_mm"]:
                point[0] += shift
            if "center_xz_mm" in body["geometry"]:
                body["geometry"]["center_xz_mm"][0] += shift
        # Angles, dimensions and X symmetry still match. The declared physical
        # pivot must nevertheless coincide with the yoke's central boundary.
        self.assertTrue(validate_project(moved))
        status, rejected = self.request("/api/import", {"project": moved})
        self.assertEqual(status, 422, rejected)
        status, rejected = self.request("/api/outer/draft", {"project": moved, "recipe": result["recipe"]})
        self.assertIn(status, (400, 422), rejected)

    def test_legacy_support_root_cannot_silently_move_with_fixed_yoke(self):
        project, recipe = self.initialized()
        legacy = copy.deepcopy(recipe)
        legacy["anchor_mode"] = "bottom_center"
        legacy["groups"][0]["width_mm"] = 32.
        legacy["groups"][0].pop("angle")
        legacy["yoke"] = follow()
        status, previous = self.request("/api/outer/draft", {"project": project, "recipe": legacy})
        self.assertEqual(status, 200, previous)
        _, modern = self.initialized(previous["project"])
        modern["anchor_mode"] = "inner_bottom_edge"
        modern["groups"][0]["width_mm"] = 28.
        modern["yoke"]["mode"] = "fixed"
        # A smaller magnet can still contact the old slope, but that slope's
        # inner root differs from the newly declared central-edge rotation axis.
        status, rejected = self.request("/api/outer/draft", {"project": previous["project"], "recipe": modern})
        self.assertIn(status, (400, 422), rejected)
        modern["yoke"]["mode"] = "follow"
        status, aligned = self.request("/api/outer/apply", {"project": previous["project"], "recipe": modern})
        self.assertEqual(status, 200, aligned.get("error", aligned.get("validation")))
        self.assertTrue(aligned["applicable"])
        for body in aligned["project"]["bodies"]:
            if body["id"] in ("outer_L", "outer_R"):
                side = 1 if body["id"] == "outer_R" else -1
                self.assertLess(min(math.dist([side*20., 0.], p) for p in body["geometry"]["vertices_mm"]), 1e-7)


if __name__ == "__main__":
    unittest.main()
