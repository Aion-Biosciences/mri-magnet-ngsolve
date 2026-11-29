"""Exercise actual HTTP boundaries and source-preserving save behavior."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from magnet_gui.server import make_server
from magnet_gui.storage import ProjectStore
from magnet_gui.schema import project_digest
from magnet_gui.condition_identity import describe_condition

ROOT = Path(__file__).resolve().parents[2]


class ServerTests(unittest.TestCase):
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

    def request(self, path, data=None, headers=None):
        hdr = {"Content-Type": "application/json"} if data is not None else {}
        hdr.update(headers or {})
        request = Request(self.base + path, data=json.dumps(data).encode() if data is not None else None, headers=hdr)
        try:
            response = urlopen(request, timeout=60)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            return response.status, json.loads(raw) if "application/json" in response.headers.get("Content-Type", "") else raw

    def test_managed_job_scope(self):
        status, health = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["solver_enabled"])
        self.assertEqual(self.request("/api/solve", {})[0], 404)
        self.assertEqual(self.request("/api/optimize", {})[0], 404)

    def test_real_case_save_roundtrip_does_not_write_source(self):
        status, cases = self.request("/api/cases")
        self.assertEqual(status, 200)
        case = next(x for x in cases if "98" in x.get("label", "") or "3mm6seg" in x["id"])
        status, project = self.request("/api/cases/" + case["id"])
        self.assertEqual(status, 200)
        self.assertEqual(len([x for x in project["bodies"] if x["role"] == "magnet"]), 98)
        before = project_digest(project)
        status, saved = self.request("/api/projects", {"project": project, "name": "HTTP roundtrip test"})
        self.assertEqual(status, 201)
        status, loaded = self.request("/api/projects/" + saved["id"])
        self.assertEqual(status, 200)
        expected = copy.deepcopy(project)
        identity = describe_condition(project)
        expected["name"] = identity["title"]
        expected.setdefault("metadata", {}).setdefault("original_label", project["name"])
        expected["metadata"]["user_label"] = "HTTP roundtrip test"
        expected["metadata"]["condition_identity"] = identity
        self.assertEqual(loaded, expected)
        self.assertIn(identity["filename_slug"], Path(saved["path"]).name)
        status, source = self.request("/api/cases/" + case["id"])
        self.assertEqual(project_digest(source), before)
        self.assertTrue(Path(saved["path"]).is_relative_to(Path(self.temp.name)))

    def test_cross_origin_write_and_path_traversal_rejected(self):
        before = self.request("/api/projects")[1]
        # Repeated requests also catch Windows TCP resets from unread bodies.
        for attempt in range(20):
            with self.subTest(attempt=attempt):
                self.assertEqual(self.request("/api/projects", {"padding": "x" * 2048},
                                              {"Origin": "https://untrusted.invalid"})[0], 403)
        self.assertEqual(self.request("/api/projects")[1], before)
        self.assertIn(self.request("/../AGENTS.md")[0], (400, 404))
        self.assertEqual(self.request("/api/projects/..%2F..%2Freference")[0], 404)
        self.assertIn(self.request("/vendor/three/build/../../../../AGENTS.md")[0], (400, 404))

    def test_invalid_project_is_not_saved(self):
        before = self.request("/api/projects")[1]
        status, _ = self.request("/api/projects", {"project": {"schema_version": "999", "name": "invalid"}})
        self.assertIn(status, (400, 422))
        self.assertEqual(self.request("/api/projects")[1], before)

    def test_assets_only_from_result_manifest(self):
        status, cases = self.request("/api/cases")
        first = cases[0]["id"]
        self.assertIn(self.request(f"/api/cases/{first}/assets/unknown-file")[0], (400, 404))

    def test_guard_rejects_overlap_without_mutating_case(self):
        case = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
        status, project = self.request("/api/cases/" + case)
        self.assertEqual(status, 200)
        before = project_digest(project)
        magnet = next(b for b in project["bodies"] if b["role"] == "magnet" and not b["fixed"])
        status, result = self.request("/api/edit", {"project": project, "guard": True,
                                     "command": {"type": "duplicate", "ids": [magnet["id"]], "delta_mm": [0, 0, 0]}})
        self.assertEqual(status, 409, result)
        self.assertTrue(result["rejected"])
        self.assertEqual(result["validation"]["status"], "failed")
        self.assertEqual(project_digest(self.request("/api/cases/" + case)[1]), before)

    def test_roi_edit_preserves_saved_result_and_marks_new_revision(self):
        case = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
        _, project = self.request("/api/cases/" + case)
        status, result = self.request("/api/edit", {"project": project, "guard": True,
                                      "command": {"type": "set_roi", "changes": {"center_mm": [0, 0, 41]}}})
        self.assertEqual(status, 200, result)
        self.assertEqual(result["project"]["roi"]["center_mm"], [0, 0, 41])
        self.assertGreater(result["project"]["revision"], project["revision"])
        self.assertEqual(result["project"]["metadata"]["source_snapshot"], project["metadata"]["source_snapshot"])
        self.assertEqual(self.request("/api/results/" + case)[1]["roi"]["center_mm"], [0, 0, 40])


if __name__ == "__main__":
    unittest.main()
