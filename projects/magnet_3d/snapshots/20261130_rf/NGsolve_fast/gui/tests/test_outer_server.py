"""Outer-size API integration: immutable sources, coherent drafts and CAD guards."""
import copy
import hashlib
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
from magnet_gui.geometry import _bottom_support_area, _remaining_yoke
from magnet_gui.outer_magnets import bottom_edge_vertices, resize_outer_magnets
from magnet_gui.schema import project_digest, validate_project
from magnet_gui.server import App, make_server

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
SEGMENTED_CASE = "opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1"


def bottom_center(body):
    vertices = body["geometry"]["vertices_mm"]
    a, b = min(zip(vertices, vertices[1:] + vertices[:1]),
               key=lambda edge: (edge[0][1] + edge[1][1]) / 2)
    lo, hi = body["geometry"]["y_interval_mm"]
    return [(a[0] + b[0]) / 2, (lo + hi) / 2, (a[1] + b[1]) / 2]


class OuterServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = make_server(ROOT, port=0, project_dir=Path(cls.temp.name) / "projects")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.app = cls.server.RequestHandlerClass.keywords["app"]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.temp.cleanup()

    def request(self, path, data=None):
        request = Request(self.base + path,
                          data=json.dumps(data).encode() if data is not None else None,
                          headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            response = urlopen(request, timeout=60)
        except HTTPError as error:
            response = error
        with response:
            payload = json.loads(response.read())
            # These regressions intentionally exercise legacy bottom-centre
            # sizing. The new initialization/pivot flow has its own API suite.
            if path == "/api/outer/initialize" and payload.get("recipe"):
                payload["recipe"]["anchor_mode"] = "bottom_center"
                for group in payload["recipe"]["groups"]:
                    group.pop("angle", None)
            return response.status, payload

    def initialized(self, project=None):
        if project is None:
            status, project = self.request("/api/cases/" + CASE)
            self.assertEqual(status, 200, project)
        status, initialized = self.request("/api/outer/initialize", {"project": project})
        self.assertEqual(status, 200, initialized)
        self.assertEqual(initialized["recipe"]["schema_version"], "outer-size/1.0")
        self.assertEqual(len(initialized["recipe"]["groups"]), 1)
        self.assertEqual(set(initialized["descriptors"][0]["body_ids"]), {"outer_L", "outer_R"})
        return project, initialized["recipe"]

    def reduced(self, project=None):
        project, recipe = self.initialized(project)
        for group in recipe["groups"]:
            group["width_mm"] *= 0.9
            group["height_mm"] *= 0.8
            group["depth_mm"] *= 0.9
        return project, recipe

    def test_draft_is_detached_and_never_calls_cad_or_envelope(self):
        project, recipe = self.reduced()
        before = project_digest([project, recipe])
        saved_before = self.request("/api/projects")[1]
        with patch.object(App, "validate", side_effect=AssertionError("CAD forbidden")) as validate, \
             patch.object(App, "envelope", side_effect=AssertionError("envelope forbidden")) as envelope:
            status, result = self.request("/api/outer/draft", {"project": project, "recipe": recipe})
            self.assertEqual(status, 200, result)
            validate.assert_not_called()
            envelope.assert_not_called()
        self.assertTrue(result["geometry_only"])
        self.assertFalse(result["applicable"])
        self.assertNotIn("validation", result)
        self.assertNotIn("envelope", result)
        self.assertEqual(result["base_hash"], project_digest(project))
        self.assertEqual(result["recipe_hash"], project_digest(result["recipe"]))
        self.assertEqual(before, project_digest([project, recipe]))
        self.assertEqual(saved_before, self.request("/api/projects")[1])

    def test_resize_applies_contact_preserving_symmetric_dimensions_without_physics_changes(self):
        project, recipe = self.reduced()
        source = ROOT / project["source"]["case_path"]
        field = ROOT / "runs" / CASE / "output" / "full_field_p5.npz"
        snapshot = lambda path: (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        before_files = {path: snapshot(path) for path in (source, field)}
        original_results = self.request("/api/results/" + CASE)[1]
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertTrue(result["applicable"])
        self.assertEqual(result["validation"]["status"], "passed")
        candidate = result["project"]
        self.assertEqual(validate_project(candidate), [])
        self.assertEqual(candidate["revision"], project["revision"] + 1)
        original_bodies = {body["id"]: body for body in project["bodies"]}
        changed_bodies = {body["id"]: body for body in candidate["bodies"]}
        for bid, body in changed_bodies.items():
            original = original_bodies[bid]
            if bid not in ("outer_L", "outer_R"):
                self.assertEqual(body, original, bid)
                continue
            self.assertLess(math.dist(bottom_center(body), bottom_center(original)), 1e-8)
            for key in ("magnetization", "material_id", "fixed", "angle_rad", "group_id"):
                self.assertEqual(body.get(key), original.get(key), (bid, key))
        left = changed_bodies["outer_L"]["geometry"]
        right = changed_bodies["outer_R"]["geometry"]
        for x, z in right["vertices_mm"]:
            self.assertLess(min(math.dist([-x, z], vertex) for vertex in left["vertices_mm"]), 1e-8)
        self.assertEqual(left["y_interval_mm"], right["y_interval_mm"])
        self.assertAlmostEqual(sum(right["y_interval_mm"]), 0, places=9)
        for key in ("roi", "objective", "materials", "numerics", "contacts", "constraints", "design_variables"):
            self.assertEqual(candidate.get(key), project.get(key), key)
        _, restored = self.initialized(candidate)
        for expected, actual in zip(recipe["groups"], restored["groups"]):
            for key in ("width_mm", "height_mm", "depth_mm"):
                self.assertAlmostEqual(expected[key], actual[key], places=8)
        self.assertEqual(before_files, {path: snapshot(path) for path in before_files})
        self.assertEqual(self.request("/api/cases/" + CASE)[1], project)
        self.assertEqual(self.request("/api/results/" + CASE)[1], original_results)

    def test_oversized_candidate_is_visible_but_cannot_be_applied(self):
        project, recipe = self.initialized()
        recipe["groups"][0]["width_mm"] *= 3
        saved_before = self.request("/api/projects")[1]
        status, preview = self.request("/api/outer/preview", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, preview)
        self.assertFalse(preview["applicable"])
        self.assertNotEqual(preview["validation"]["status"], "passed")
        self.assertIn("project", preview)
        status, rejected = self.request("/api/outer/apply", {"project": project, "recipe": recipe,
            "applicable": True, "validation": {"status": "passed"}})
        self.assertEqual(status, 409, rejected)
        self.assertTrue(rejected["rejected"])
        self.assertEqual(saved_before, self.request("/api/projects")[1])
        self.assertEqual(self.request("/api/cases/" + CASE)[1], project)

    def test_very_short_magnet_keeps_sloping_support_face_instead_of_lower_side_edge(self):
        project, recipe = self.initialized()
        recipe["groups"][0].update(width_mm=27., height_mm=1., depth_mm=70.)
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertEqual(result["validation"]["status"], "passed")
        originals = {body["id"]: body for body in project["bodies"]}
        for body in result["project"]["bodies"]:
            if not body["id"].startswith("outer"):
                continue
            previous = bottom_edge_vertices(originals[body["id"]])
            current = bottom_edge_vertices(body)
            previous_center = [sum(p[i] for p in previous) / 2 for i in (0, 1)]
            current_center = [sum(p[i] for p in current) / 2 for i in (0, 1)]
            self.assertLess(math.dist(previous_center, current_center), 1e-8)
            self.assertAlmostEqual(math.dist(*current), 27., places=8)
            self.assertAlmostEqual(_bottom_support_area(body), 27. * 70., places=7)
            # At this aspect ratio the old lowest-edge-midpoint heuristic picks
            # a 1 mm side edge, demonstrating why the support orientation matters.
            vertices = body["geometry"]["vertices_mm"]
            wrong = min(zip(vertices, vertices[1:] + vertices[:1]),
                        key=lambda edge: (edge[0][1] + edge[1][1]) / 2)
            self.assertAlmostEqual(math.dist(*wrong), 1., places=8)
        contact_rows = [pair for pair in result["validation"]["pairs"] if pair.get("contact")]
        self.assertEqual(len(contact_rows), 2)
        for pair in contact_rows:
            self.assertTrue(pair["full_support_checked"])
            self.assertAlmostEqual(pair["contact_area_mm2"], 27. * 70., places=5)
            self.assertEqual(pair["contact_face"], "magnet_bottom_extruded_face")

    def test_slit_yoke_bound_survives_smaller_support_only_and_rejects_new_footprints(self):
        status, project = self.request("/api/cases/" + SEGMENTED_CASE)
        self.assertEqual(status, 200, project)
        status, initialized = self.request("/api/outer/initialize", {"project": project})
        self.assertEqual(status, 200, initialized)
        self.assertEqual(len(initialized["recipe"]["groups"]), 2)
        original_bound, method = _remaining_yoke(project, trusted_source=project)
        self.assertEqual(method, "unchanged_imported_geometry_contract")
        self.assertGreater(original_bound, 0)
        recipe = copy.deepcopy(initialized["recipe"])
        for group in recipe["groups"]:
            group["width_mm"] *= .9
            group["height_mm"] *= .8
            group["depth_mm"] *= .9
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        reduced = result["project"]
        self.assertEqual(result["validation"]["status"], "passed")
        self.assertEqual(_remaining_yoke(reduced, trusted_source=project),
                         (original_bound, "unchanged_yoke_with_support_subset_bound"))
        self.assertEqual(result["validation"]["remaining_yoke_mm"], original_bound)
        self.assertEqual(result["validation"]["remaining_yoke_method"],
                         "unchanged_yoke_with_support_subset_bound")
        # A project's self-reported historical value is not evidence.
        forged = copy.deepcopy(reduced)
        forged["metadata"]["geometry_contract"]["outer_remaining_steel_mm"] = 1000.
        self.assertEqual(_remaining_yoke(forged, trusted_source=project)[0], original_bound)
        self.assertIsNone(_remaining_yoke(forged)[0])
        for dimension in ("width_mm", "depth_mm"):
            expanded = copy.deepcopy(initialized["recipe"])
            expanded["groups"][0][dimension] *= 1.01
            enlarged = resize_outer_magnets(project, expanded)["project"]
            with self.subTest(expanded_dimension=dimension):
                self.assertEqual(_remaining_yoke(enlarged, trusted_source=project),
                                 (None, "not_available_for_this_geometry"))
        changed_yoke = copy.deepcopy(reduced)
        yoke = next(body for body in changed_yoke["bodies"] if body["role"] == "yoke")
        yoke["geometry"]["parts"][0]["vertices_mm"][0][1] -= .1
        self.assertEqual(_remaining_yoke(changed_yoke, trusted_source=project),
                         (None, "not_available_for_this_geometry"))

    def test_inner_recipe_and_saved_project_roundtrip_keep_outer_resize(self):
        source = self.app.repository.load_case(CASE)
        inner_recipe = initialize_recipe(source)["recipe"]
        project = generate_array(source, inner_recipe)["project"]
        project, recipe = self.reduced(project)
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        resized = result["project"]
        self.assertEqual(resized["array_recipe"], project["array_recipe"])
        self.assertEqual(validate_project(resized), [])
        # A subsequent independent inner-array edit must retain the new outer
        # geometry, rather than reconstructing original source dimensions.
        next_inner = copy.deepcopy(resized["array_recipe"])
        next_inner["angle_groups"][0]["name"] += " resized surroundings"
        status, next_draft = self.request("/api/array/draft", {"project": resized, "recipe": next_inner})
        self.assertEqual(status, 200, next_draft)
        self.assertEqual([b for b in next_draft["project"]["bodies"] if b["id"].startswith("outer")],
                         [b for b in resized["bodies"] if b["id"].startswith("outer")])
        status, saved = self.request("/api/projects", {"project": resized})
        self.assertEqual(status, 201, saved)
        assert_saved_conditions(self, resized, saved, self.request("/api/projects/" + saved["id"])[1])
        self.assertEqual(self.request("/api/import", {"project": resized})[1]["project"], resized)
        self.initialized(resized)

    def test_full_rotation_requirement_cannot_be_bypassed(self):
        source = self.app.repository.load_case(CASE)
        inner_recipe = initialize_recipe(source)["recipe"]
        inner_recipe["clearance"]["check_mode"] = "full_rotation"
        project = generate_array(source, inner_recipe)["project"]
        project, recipe = self.reduced(project)
        with patch.object(App, "validate", return_value={"status": "passed", "issues": []}) as validate, \
             patch.object(App, "envelope", return_value={"status": "unknown", "issues": ["test unresolved envelope"]}) as envelope:
            status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
            self.assertEqual(status, 409, result)
            self.assertFalse(result["applicable"])
            self.assertEqual(result["envelope"]["status"], "unknown")
            validate.assert_called_once()
            envelope.assert_called_once()

    def test_malformed_recipe_cannot_change_group_ownership_or_accept_invalid_sizes(self):
        project, recipe = self.initialized()
        malformed = []
        for value in (0, -1, "10", True, None):
            bad = copy.deepcopy(recipe)
            bad["groups"][0]["width_mm"] = value
            malformed.append(bad)
        bad = copy.deepcopy(recipe); bad["groups"][0]["id"] = "inner_r0_x0_R_s0"; malformed.append(bad)
        bad = copy.deepcopy(recipe); bad["groups"] = []; malformed.append(bad)
        bad = copy.deepcopy(recipe); bad["groups"].append(copy.deepcopy(bad["groups"][0])); malformed.append(bad)
        bad = copy.deepcopy(recipe); del bad["groups"][0]["height_mm"]; malformed.append(bad)
        bad = copy.deepcopy(recipe); bad["schema_version"] = "unsupported"; malformed.append(bad)
        with patch.object(App, "validate", side_effect=AssertionError("invalid recipe must precede CAD")) as validate:
            for bad in malformed:
                with self.subTest(recipe=bad):
                    status, response = self.request("/api/outer/draft", {"project": project, "recipe": bad})
                    self.assertIn(status, (400, 422), response)
                    self.assertIn("error", response)
            validate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
