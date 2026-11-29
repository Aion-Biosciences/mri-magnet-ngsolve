"""Live array display HTTP boundary: pure generation, no CAD certification."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.array_migration import initialize_recipe
from magnet_gui.array_recipe import generate_array
from magnet_gui.schema import project_digest
from magnet_gui.server import App, make_server

ROOT = Path(__file__).resolve().parents[2]
ARRAY = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"


class ArrayDraftTests(unittest.TestCase):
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

    def request(self, path, data):
        request = Request(self.url+path, data=json.dumps(data).encode(),
                          headers={"Content-Type": "application/json"})
        try:
            response = urlopen(request, timeout=30)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.loads(response.read())

    def source(self, identifier="d05_reference"):
        project = self.app.repository.load_case(identifier)
        recipe = initialize_recipe(project)["recipe"]
        return project, recipe

    def test_draft_is_unverified_read_only_even_for_full_rotation(self):
        project, recipe = self.source()
        recipe["clearance"]["check_mode"] = "full_rotation"
        source = ROOT/project["source"]["case_path"]
        before_file = (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest())
        before_input = project_digest([project, recipe])
        with patch("magnet_gui.geometry.check_geometry", side_effect=AssertionError("CAD forbidden")) as cad, \
             patch("magnet_gui.geometry.check_rotation_envelope", side_effect=AssertionError("envelope forbidden")) as envelope, \
             patch.object(App, "validate", side_effect=AssertionError("CAD validation forbidden")) as validate, \
             patch.object(App, "envelope", side_effect=AssertionError("envelope forbidden")) as certify:
            status, draft = self.request("/api/array/draft", dict(project=project, recipe=recipe))
            self.assertEqual(status, 200, draft)
            self.assertEqual(self.app.array_draft(project, recipe), draft)
            for call in (cad, envelope, validate, certify):
                call.assert_not_called()
        self.assertTrue(draft["geometry_only"])
        self.assertIs(draft["applicable"], False)
        self.assertNotIn("validation", draft)
        self.assertNotIn("envelope", draft)
        self.assertEqual(draft["project"]["validation"]["status"], "unverified_array_edit")
        self.assertEqual(draft["base_hash"], project_digest(project))
        self.assertEqual(draft["recipe_hash"], project_digest(draft["recipe"]))
        self.assertEqual(before_input, project_digest([project, recipe]))
        for key in ("roi", "objective", "materials", "numerics", "contacts", "constraints"):
            self.assertEqual(project[key], draft["project"][key], key)
        unchanged = {b["id"]: b for b in project["bodies"] if b["id"] not in recipe["managed_body_ids"]}
        for body in draft["project"]["bodies"]:
            if body["id"] in unchanged:
                self.assertEqual(body, unchanged[body["id"]])
        self.assertEqual(before_file, (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest()))
        self.assertEqual(self.app.projects.list(), [])

    def test_auto_pitch_uses_authoritative_generation_and_never_certifies(self):
        project, recipe = self.source(ARRAY)
        for site in recipe["sites"]:
            if site["position_mode"] == "world":
                site["enabled"] = False
        recipe["grid"].update(pitch_mode="auto", anchor_mode="auto")
        recipe["clearance"]["check_mode"] = "full_rotation"
        expected = generate_array(project, recipe)
        with patch("magnet_gui.geometry.check_geometry", side_effect=AssertionError("CAD forbidden")) as cad:
            status, draft = self.request("/api/array/draft", dict(project=project, recipe=recipe))
            cad.assert_not_called()
        self.assertEqual(status, 200, draft)
        for key in ("project", "recipe", "summary"):
            self.assertEqual(draft[key], expected[key])
        self.assertTrue(draft["geometry_only"])
        self.assertFalse(draft["applicable"])

    def test_invalid_draft_and_ownership_are_422_without_cad(self):
        project, recipe = self.source()
        invalid = []
        bad = copy.deepcopy(recipe); bad["managed_body_ids"].pop(); invalid.append(dict(project=project, recipe=bad))
        bad = copy.deepcopy(recipe); bad["clearance"]["minimum_mm"] = -1; invalid.append(dict(project=project, recipe=bad))
        bad = copy.deepcopy(recipe)
        bad["depth_profiles"][0]["count"] = 200
        bad["depth_profiles"][0].update(mode="length", segment_length_mm=1)
        for site in bad["sites"]:
            site["angle_group_ids"] = [site["angle_group_ids"][0]]*100
        invalid.append(dict(project=project, recipe=bad))
        invalid.extend([dict(project={"schema_version": "unknown"}, recipe=recipe), dict(project=project)])
        with patch("magnet_gui.geometry.check_geometry", side_effect=AssertionError("CAD forbidden")) as cad:
            for payload in invalid:
                with self.subTest(payload_keys=list(payload)):
                    status, result = self.request("/api/array/draft", payload)
                    self.assertEqual(status, 422, result)
                    self.assertFalse(result["applicable"])
                    self.assertTrue(result["geometry_only"])
            cad.assert_not_called()

    def test_draft_or_client_flags_cannot_replace_verified_preview_and_apply(self):
        project, recipe = self.source()
        status, draft = self.request("/api/array/draft", dict(project=project, recipe=recipe))
        self.assertEqual(status, 200, draft)
        self.assertFalse(draft["applicable"])
        # Every preview/apply request must run server verification, regardless
        # of a client's display draft or claimed applicable/validation flags.
        fake = dict(project=project, recipe=recipe, applicable=True, geometry_only=True,
                    validation={"status": "passed"})
        with patch.object(App, "validate", return_value={"status": "failed", "issues": ["test CAD failure"]}) as verify:
            status, preview = self.request("/api/array/preview", fake)
            self.assertEqual(status, 200, preview)
            self.assertFalse(preview["applicable"])
            status, applied = self.request("/api/array/apply", fake)
            self.assertEqual(status, 409, applied)
            self.assertTrue(applied["rejected"])
            self.assertEqual(verify.call_count, 2)
        self.assertEqual(self.app.projects.list(), [])


if __name__ == "__main__":
    unittest.main()
