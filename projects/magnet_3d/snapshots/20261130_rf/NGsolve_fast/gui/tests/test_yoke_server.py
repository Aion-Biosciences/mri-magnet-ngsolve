"""Yoke-follow API: actual supports, residual steel and persistent design intent."""
import copy
import hashlib
import json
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
from magnet_gui.geometry import _occ_solid, _remaining_yoke
from magnet_gui.schema import validate_project
from magnet_gui.server import App, make_server

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
SLIT_CASE = "opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1"


def settings(mode="follow", **overrides):
    result = dict(mode=mode, support_margin_mm=0., depth_margin_mm=0., extra_thickness_mm=0.)
    result.update(overrides)
    return result


class YokeServerTests(unittest.TestCase):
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
            return response.status, json.loads(response.read())

    def initialized(self, case=CASE, project=None):
        if project is None:
            status, project = self.request("/api/cases/" + case)
            self.assertEqual(status, 200, project)
        status, result = self.request("/api/outer/initialize", {"project": project})
        self.assertEqual(status, 200, result)
        # These tests exercise the original center-anchored size/follow API.
        # Modern edge-pivot and angle ownership are covered independently in
        # test_outer_angles_server.py; initialization now offers those by default.
        result["recipe"]["anchor_mode"] = "bottom_center"
        for group in result["recipe"]["groups"]:
            group.pop("angle", None)
        return project, result

    def expanded(self, project=None):
        project, initialized = self.initialized(project=project)
        recipe = initialized["recipe"]
        recipe["groups"][0].update(width_mm=32., depth_mm=76.)
        recipe["yoke"] = settings()
        return project, recipe

    def applied(self, project=None):
        project, recipe = self.expanded(project)
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertTrue(result["applicable"])
        self.assertEqual(result["validation"]["status"], "passed")
        return project, recipe, result

    def test_fixed_yoke_keeps_geometry_and_rejects_insufficient_support(self):
        project, initialized = self.initialized()
        self.assertEqual(initialized["recipe"]["yoke"]["mode"], "fixed")
        self.assertTrue(initialized["yoke_support"]["available"])
        recipe = initialized["recipe"]
        recipe["groups"][0].update(width_mm=32., depth_mm=76.)
        status, draft = self.request("/api/outer/draft", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, draft)
        self.assertEqual([b for b in project["bodies"] if b["role"] == "yoke"],
                         [b for b in draft["project"]["bodies"] if b["role"] == "yoke"])
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 409, result)
        self.assertFalse(result["applicable"])

    def test_follow_expands_full_contact_and_preserves_physics_source_and_results(self):
        from netgen import occ
        project, recipe = self.expanded()
        source = ROOT / project["source"]["case_path"]
        before = (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest())
        original_results = self.request("/api/results/" + CASE)[1]
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertTrue(result["applicable"])
        candidate = result["project"]
        self.assertEqual(validate_project(candidate), [])
        old_yoke = next(b for b in project["bodies"] if b["role"] == "yoke")
        new_yoke = next(b for b in candidate["bodies"] if b["role"] == "yoke")
        self.assertNotEqual(old_yoke["geometry"], new_yoke["geometry"])
        self.assertEqual(len(_occ_solid(new_yoke["geometry"], occ).solids), 1)
        for key in ("material_id", "material", "role"):
            self.assertEqual(old_yoke.get(key), new_yoke.get(key), key)
        original_bodies = {b["id"]: b for b in project["bodies"]}
        for body in candidate["bodies"]:
            old = original_bodies[body["id"]]
            if body["role"] == "magnet" and not body["id"].startswith("outer"):
                self.assertEqual(old, body)
            if body["role"] == "magnet":
                self.assertEqual(body["magnetization"], old["magnetization"])
        for key in ("roi", "objective", "materials", "numerics", "contacts", "constraints", "design_variables"):
            self.assertEqual(candidate.get(key), project.get(key), key)
        contacts = [pair for pair in result["validation"]["pairs"] if pair.get("contact")]
        self.assertEqual(len(contacts), 2)
        self.assertTrue(all(pair["status"] == "passed" and pair["full_support_checked"] for pair in contacts))
        for pair in contacts:
            self.assertAlmostEqual(pair["contact_area_mm2"], 32. * 76., places=5)
        self.assertGreaterEqual(result["validation"]["remaining_yoke_mm"], project["constraints"]["minimum_yoke_mm"] - 1e-7)
        self.assertEqual((source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest()), before)
        self.assertEqual(self.request("/api/results/" + CASE)[1], original_results)
        self.assertEqual(self.request("/api/cases/" + CASE)[1], project)

    def test_follow_draft_remains_unverified_without_cad_or_solver(self):
        project, recipe = self.expanded()
        with patch.object(App, "validate", side_effect=AssertionError("draft CAD forbidden")) as validate, \
             patch.object(App, "envelope", side_effect=AssertionError("draft envelope forbidden")) as envelope:
            status, result = self.request("/api/outer/draft", {"project": project, "recipe": recipe})
            self.assertEqual(status, 200, result)
            validate.assert_not_called()
            envelope.assert_not_called()
        self.assertTrue(result["geometry_only"])
        self.assertFalse(result["applicable"])
        self.assertNotIn("validation", result)
        self.assertEqual(result["summary"]["new_field_solves"], 0)

    def test_follow_shrink_and_extra_thickness_use_unchanged_minimum_constraint(self):
        project, initialized = self.initialized()
        recipe = initialized["recipe"]
        recipe["groups"][0].update(width_mm=24., height_mm=15., depth_mm=60.)
        recipe["yoke"] = settings()
        recipe["yoke"].update(support_margin_mm=.2, depth_margin_mm=.3, extra_thickness_mm=2.)
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertEqual(result["project"]["constraints"], project["constraints"])
        self.assertGreaterEqual(result["validation"]["remaining_yoke_mm"],
                                project["constraints"]["minimum_yoke_mm"] + 2. - 1e-7)
        self.assertEqual(result["project"]["outer_yoke"], recipe["yoke"])

    def test_follow_save_reinitialize_and_inner_array_edits_keep_yoke_and_settings(self):
        original = self.app.repository.load_case(CASE)
        inner = generate_array(original, initialize_recipe(original)["recipe"])["project"]
        project, recipe, result = self.applied(inner)
        candidate = result["project"]
        self.assertEqual(candidate["array_recipe"], project["array_recipe"])
        self.assertEqual(candidate["outer_yoke"], recipe["yoke"])
        status, saved = self.request("/api/projects", {"project": candidate})
        self.assertEqual(status, 201, saved)
        status, restored = self.request("/api/projects/" + saved["id"])
        self.assertEqual(status, 200, restored)
        assert_saved_conditions(self, candidate, saved, restored)
        _, initialized = self.initialized(project=restored)
        self.assertTrue(initialized["yoke_support"]["available"])
        self.assertEqual(initialized["recipe"]["yoke"], recipe["yoke"])
        next_inner = copy.deepcopy(candidate["array_recipe"])
        next_inner["angle_groups"][0]["name"] += " with followed yoke"
        status, inner_draft = self.request("/api/array/draft", {"project": restored, "recipe": next_inner})
        self.assertEqual(status, 200, inner_draft)
        self.assertEqual([b for b in inner_draft["project"]["bodies"] if b["role"] == "yoke"],
                         [b for b in candidate["bodies"] if b["role"] == "yoke"])
        self.assertEqual(inner_draft["project"]["outer_yoke"], recipe["yoke"])
        self.assertEqual(self.request("/api/import", {"project": candidate})[1]["project"], candidate)

    def test_reapplying_follow_settings_does_not_accumulate_margins_or_thickness(self):
        project, recipe = self.expanded()
        recipe["yoke"] = settings(support_margin_mm=.2, depth_margin_mm=.3, extra_thickness_mm=1.)
        status, first = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, first.get("error", first.get("validation")))
        candidate = first["project"]
        first_geometry = next(b["geometry"] for b in candidate["bodies"] if b["role"] == "yoke")
        for iteration in range(2):
            _, initialized = self.initialized(project=candidate)
            self.assertEqual(initialized["recipe"]["yoke"], recipe["yoke"])
            status, repeated = self.request("/api/outer/apply", {"project": candidate, "recipe": initialized["recipe"]})
            self.assertEqual(status, 200, repeated.get("error", repeated.get("validation")))
            candidate = repeated["project"]
            actual = next(b["geometry"] for b in candidate["bodies"] if b["role"] == "yoke")
            with self.subTest(iteration=iteration):
                self.assertEqual([p["name"] for p in actual["parts"]], [p["name"] for p in first_geometry["parts"]])
                for old, new in zip(first_geometry["parts"], actual["parts"]):
                    for a, b in zip(old["y_interval_mm"], new["y_interval_mm"]):
                        self.assertAlmostEqual(a, b, places=8)
                    self.assertEqual(len(old["vertices_mm"]), len(new["vertices_mm"]))
                    for a, b in zip(old["vertices_mm"], new["vertices_mm"]):
                        for x, y in zip(a, b):
                            self.assertAlmostEqual(x, y, places=8)
                self.assertAlmostEqual(repeated["validation"]["remaining_yoke_mm"],
                                       first["validation"]["remaining_yoke_mm"], places=8)

    def test_actual_thin_or_malformed_base_cannot_inherit_forged_remaining_steel(self):
        original, _, result = self.applied()
        candidate = result["project"]
        thinned = copy.deepcopy(candidate)
        yoke = next(body for body in thinned["bodies"] if body["role"] == "yoke")
        base = next(part for part in yoke["geometry"]["parts"] if part["name"] == "_fit_base")
        top = max(z for _, z in base["vertices_mm"])
        bottom = min(z for _, z in base["vertices_mm"])
        for point in base["vertices_mm"]:
            if point[1] == bottom:
                point[1] = top - .1
        thinned["metadata"].setdefault("geometry_contract", {})["outer_remaining_steel_mm"] = 1000.
        thinned["validation"] = {"status": "passed", "remaining_yoke_mm": 1000.}
        remaining, _ = _remaining_yoke(thinned, trusted_source=original)
        self.assertIsNotNone(remaining)
        self.assertAlmostEqual(remaining, .1, places=8)
        fixed_thinned = copy.deepcopy(thinned)
        fixed_thinned["outer_yoke"]["mode"] = "fixed"
        self.assertAlmostEqual(_remaining_yoke(fixed_thinned, trusted_source=original)[0], .1, places=8)
        status, validation = self.request("/api/validate", {"project": thinned})
        self.assertEqual(status, 200, validation)
        self.assertEqual(validation["status"], "failed")
        self.assertTrue(any(issue["code"] == "remaining_yoke" for issue in validation["issues"]))
        self.assertLess(validation["remaining_yoke_mm"], original["constraints"]["minimum_yoke_mm"])
        malformed = copy.deepcopy(candidate)
        yoke = next(body for body in malformed["bodies"] if body["role"] == "yoke")
        base = next(part for part in yoke["geometry"]["parts"] if part["name"] == "_fit_base")
        # Keep a simple nonzero polygon but introduce an unrecognized recess.
        base["vertices_mm"][0][0] = 0.
        base["vertices_mm"][0][1] = max(z for _, z in base["vertices_mm"]) + .1
        malformed["metadata"].setdefault("geometry_contract", {})["outer_remaining_steel_mm"] = 1000.
        self.assertIsNone(_remaining_yoke(malformed, trusted_source=original)[0])
        malformed["outer_yoke"]["mode"] = "fixed"
        self.assertIsNone(_remaining_yoke(malformed, trusted_source=original)[0])

    def test_unknown_yoke_family_and_invalid_follow_settings_are_rejected_before_cad(self):
        project, initialized = self.initialized()
        unknown = copy.deepcopy(project)
        yoke = next(body for body in unknown["bodies"] if body["role"] == "yoke")
        yoke["geometry"] = dict(kind="cylinder", center_xz_mm=[0., -20.], radius_mm=5., y_interval_mm=[-35., 35.])
        _, unsupported = self.initialized(project=unknown)
        self.assertFalse(unsupported["yoke_support"]["available"])
        recipe = unsupported["recipe"]
        recipe["yoke"] = settings()
        status, rejected = self.request("/api/outer/draft", {"project": unknown, "recipe": recipe})
        self.assertIn(status, (400, 422), rejected)
        for key, value in (("mode", "unknown"), ("support_margin_mm", -1), ("depth_margin_mm", True),
                           ("extra_thickness_mm", "5"), ("extra_thickness_mm", None)):
            bad = copy.deepcopy(initialized["recipe"])
            bad["yoke"] = settings()
            bad["yoke"][key] = value
            with self.subTest(key=key, value=value), \
                 patch.object(App, "validate", side_effect=AssertionError("invalid settings before CAD")) as validate:
                status, rejected = self.request("/api/outer/draft", {"project": project, "recipe": bad})
                self.assertIn(status, (400, 422), rejected)
                validate.assert_not_called()

    def test_slit_follow_keeps_connected_support_and_rejects_closed_depth_slots(self):
        from netgen import occ
        project, initialized = self.initialized(case=SLIT_CASE)
        self.assertTrue(initialized["yoke_support"]["available"])
        recipe = copy.deepcopy(initialized["recipe"])
        recipe["yoke"] = settings(extra_thickness_mm=1.)
        for group in recipe["groups"]:
            group.update(width_mm=18., height_mm=16., depth_mm=18.)
        status, result = self.request("/api/outer/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertTrue(result["applicable"])
        yoke = next(body for body in result["project"]["bodies"] if body["role"] == "yoke")
        self.assertEqual(len(_occ_solid(yoke["geometry"], occ).solids), 1)
        self.assertGreaterEqual(result["validation"]["remaining_yoke_mm"], 4. - 1e-7)
        self.assertNotIn(result["validation"]["remaining_yoke_method"],
                         ("unchanged_imported_geometry_contract", "unchanged_yoke_with_support_subset_bound"))
        contacts = [pair for pair in result["validation"]["pairs"] if pair.get("contact")]
        self.assertEqual(len(contacts), 6)
        self.assertTrue(all(pair["status"] == "passed" and pair["full_support_checked"] for pair in contacts))
        closed = copy.deepcopy(initialized["recipe"])
        # The original intervals have 1 mm slots; a 0.51 mm margin from both
        # sides must not silently merge the neighboring supports.
        closed["yoke"] = settings(depth_margin_mm=.51)
        status, rejected = self.request("/api/outer/draft", {"project": project, "recipe": closed})
        self.assertIn(status, (400, 422), rejected)
        self.assertIn("error", rejected)


if __name__ == "__main__":
    unittest.main()
