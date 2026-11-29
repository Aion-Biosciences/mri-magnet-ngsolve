"""Array recipe HTTP integration, including failed previews and immutable sources."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from condition_assertions import assert_saved_conditions
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from magnet_gui.schema import project_digest
from magnet_gui.server import make_server

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"


class ArrayServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = make_server(ROOT, port=0, project_dir=Path(cls.temp.name) / "projects")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.temp.cleanup()

    def request(self, path, data=None):
        headers = {"Content-Type": "application/json"} if data is not None else {}
        request = Request(self.base + path, data=json.dumps(data).encode() if data is not None else None,
                          headers=headers)
        try:
            response = urlopen(request, timeout=60)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read())

    def initialized(self):
        status, project = self.request("/api/cases/" + CASE)
        self.assertEqual(status, 200)
        status, initialized = self.request("/api/array/initialize", {"project": project})
        self.assertEqual(status, 200, initialized)
        return project, initialized["recipe"]

    def applied(self):
        project, recipe = self.initialized()
        status, result = self.request("/api/array/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        self.assertTrue(result["applicable"])
        return project, result["project"]

    def test_initialize_exposes_n35_preset_without_changing_source_materials(self):
        project, _ = self.initialized()
        original = copy.deepcopy(project)
        status, result = self.request("/api/array/initialize", {"project": project})
        self.assertEqual(status, 200)
        preset = next(p for p in result["magnet_presets"] if p["id"] == "n35_square_4p4")
        self.assertEqual(preset["type"]["width_mm"], 4.4)
        self.assertEqual(preset["type"]["height_mm"], 4.4)
        self.assertEqual(preset["type"]["material_id"], "N35")
        self.assertEqual(self.request("/api/cases/" + CASE)[1]["materials"], original["materials"])

    def test_initialize_and_apply_preserve_source_and_fixed_physics(self):
        project, recipe = self.initialized()
        source = ROOT / project["source"]["case_path"]
        before = (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest())
        status, result = self.request("/api/array/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result.get("error", result.get("validation")))
        candidate = result["project"]
        self.assertEqual(len(candidate["bodies"]), 99)
        self.assertEqual(len(candidate["design_variables"]), 27)
        for key in ("roi", "objective", "materials", "numerics", "contacts"):
            self.assertEqual(candidate.get(key), project.get(key), key)
        unchanged = {b["id"]: b for b in project["bodies"] if b["id"] not in recipe["managed_body_ids"]}
        for body in candidate["bodies"]:
            if body["id"] in unchanged:
                self.assertEqual(body, unchanged[body["id"]])
        self.assertEqual(before, (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest()))
        self.assertEqual(project_digest(self.request("/api/cases/" + CASE)[1]), project_digest(project))

    def test_extra_clearance_is_enforced_and_failed_preview_cannot_apply(self):
        project, recipe = self.initialized()
        recipe["clearance"]["check_mode"] = "current"
        recipe["clearance"]["extra_xz_mm"] = 1.0
        status, result = self.request("/api/array/preview", {"project": project, "recipe": recipe})
        self.assertEqual(status, 200, result)
        self.assertFalse(result["applicable"])
        self.assertEqual(result["validation"]["status"], "failed")
        self.assertTrue(any(p["status"] == "failed" and p["required_mm"] == 1.5
                            for p in result["validation"]["pairs"]))
        status, rejected = self.request("/api/array/apply", {"project": project, "recipe": recipe})
        self.assertEqual(status, 409)
        self.assertTrue(rejected["rejected"])
        self.assertEqual(self.request("/api/projects")[1], [])

    def test_recipe_save_import_roundtrip_and_independent_body_edit_rejected(self):
        _, project = self.applied()
        status, saved = self.request("/api/projects", {"project": project})
        self.assertEqual(status, 201, saved)
        assert_saved_conditions(self, project, saved, self.request("/api/projects/" + saved["id"])[1])
        self.assertEqual(self.request("/api/import", {"project": project})[1]["project"], project)
        body_id = project["array_recipe"]["managed_body_ids"][0]
        status, result = self.request("/api/edit", {"project": project,
            "command": {"type": "translate", "ids": [body_id], "delta_mm": [0, 0, 1]}})
        self.assertEqual(status, 400)
        self.assertIn("配列条件", result["error"])

    def test_recipe_geometry_mismatch_rejected_at_import_save_and_validate(self):
        _, project = self.applied()
        forged = copy.deepcopy(project)
        body = next(b for b in forged["bodies"] if b["id"] in forged["array_recipe"]["managed_body_ids"])
        body["magnetization"]["Br_T"][0] += 0.01
        self.assertEqual(self.request("/api/import", {"project": forged})[0], 422)
        self.assertEqual(self.request("/api/projects", {"project": forged})[0], 400)
        status, result = self.request("/api/validate", {"project": forged})
        self.assertEqual(status, 200)
        self.assertEqual(result["method"], "schema")
        self.assertEqual(result["status"], "failed")

    def test_generated_project_cannot_lose_recipe_or_replacement_membership(self):
        _, project = self.applied()
        for present in (False, True):
            malformed = copy.deepcopy(project)
            if present:
                malformed["array_recipe"] = None
            else:
                del malformed["array_recipe"]
            with self.subTest(null_recipe=present):
                self.assertEqual(self.request("/api/import", {"project": malformed})[0], 422)
                self.assertEqual(self.request("/api/projects", {"project": malformed})[0], 400)
        altered = copy.deepcopy(project["array_recipe"])
        altered["managed_body_ids"].pop()
        status, result = self.request("/api/array/apply", {"project": project, "recipe": altered})
        self.assertEqual(status, 400)
        self.assertIn("置換対象", result["error"])

    def test_roi_edit_keeps_recipe_consistent_and_original_results(self):
        _, project = self.applied()
        status, result = self.request("/api/edit", {"project": project,
            "command": {"type": "set_roi", "changes": {"center_mm": [0, 0, 41]}}})
        self.assertEqual(status, 200, result)
        self.assertEqual(result["project"]["array_recipe"], project["array_recipe"])
        self.assertEqual(self.request("/api/results/" + CASE)[1]["roi"]["center_mm"], [0, 0, 40])


if __name__ == "__main__":
    unittest.main()
