"""Lightweight read-only import, schema and evidence regressions (no FEM)."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.repository import Repository, CURATED
from magnet_gui.schema import validate_project, project_digest

ROOT = Path(__file__).resolve().parents[2]


class RepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Repository(ROOT)

    def test_representative_imports_are_lossless_and_valid(self):
        for cid, _ in CURATED:
            with self.subTest(cid=cid):
                p = self.repo.load_case(cid)
                self.assertEqual(validate_project(p), [])
                source = ROOT / p["source"]["case_path"]
                raw = json.loads(source.read_text(encoding="utf8"))
                self.assertEqual(p["metadata"]["source_snapshot"], raw)
                self.assertEqual(len(raw["magnets"]), sum(b["role"] == "magnet" for b in p["bodies"]))
                for b in p["bodies"]:
                    if b["role"] == "magnet":
                        self.assertEqual(b["magnetization"]["Br_T"], raw["magnets"][b["id"]]["Br_xyz_T"])
                self.assertEqual(project_digest(p), project_digest(json.loads(json.dumps(p))))
                self.assertEqual(p["source"]["hash"], hashlib.sha256(source.read_bytes()).hexdigest())

    def test_selected_not_initial_geometry(self):
        p = self.repo.load_case(CURATED[0][0])
        self.assertIn("eval_0031", p["source"]["case_path"])
        self.assertEqual(p["roi"]["center_mm"], [0.,0.,40.])
        self.assertEqual(len(p["design_variables"]), 27)
        self.assertEqual(sum(b["role"] == "magnet" for b in p["bodies"]), 98)
        self.assertEqual(len(p["contacts"]), 2)

    def test_result_status_preserves_iteration_limit_and_source(self):
        r = self.repo.results(CURATED[0][0])
        self.assertEqual(r["status"]["optimization"], "iteration_limit")
        self.assertEqual(r["status"]["fem"], "converged")
        self.assertEqual(r["status"]["verification"], "passed")
        self.assertEqual(r["new_FEM_solves"], 0)
        self.assertEqual(len(r["states"]), 3)
        self.assertAlmostEqual(r["metrics"]["mean_mT"], 61.30678229606022)
        self.assertEqual(r["axis"]["series"]["magnitude_T"], r["axis"]["series"]["p5_magnitude_T"])
        self.assertEqual(r["axis"]["canonical_state"], "independent_p5")
        self.assertIn("eval_0031/result.json", r["source"]["field_result_path"])
        self.assertTrue(r["source"]["selected_metrics_match"])
        self.assertTrue(all(r["source"]["matched_export_hashes"].values()))
        json.dumps(r, allow_nan=False)

    def test_d05_area_and_axis_units_are_not_volume_or_tesla_misread(self):
        p = self.repo.load_case("d05_reference")
        self.assertEqual(p["roi"]["shape"], "ellipse")
        self.assertEqual(p["roi"]["full_dimensions_mm"], [15.,0.,3.])
        original = json.loads((ROOT/"template/config/experiment.json").read_text(encoding="utf8"))
        import math
        for i in range(9):
            self.assertAlmostEqual(p["design_variables"][i]["min_deg"], math.degrees(original["initial_x_rad"][i])-180)
            self.assertAlmostEqual(p["design_variables"][i]["max_deg"], math.degrees(original["initial_x_rad"][i])+180)
        r = self.repo.results("d05_reference")
        self.assertAlmostEqual(r["axis"]["series"]["magnitude_T"][0]*1000, r["axis"]["series"]["Bnorm_mT"][0])

    def test_reject_bad_schema_and_values(self):
        p = self.repo.load_case(CURATED[0][0])
        for mutate in [lambda q:q.update(schema_version="2"), lambda q:q["bodies"][1]["magnetization"].update(Br_T=[float("nan"),0,0]),
                       lambda q:q["roi"].update(full_dimensions_mm=[15,-2,3]), lambda q:q["bodies"].append(copy.deepcopy(q["bodies"][1])),
                       lambda q:q.update(contacts=None), lambda q:q["design_variables"][0].update(body_ids=[{}])]:
            bad = copy.deepcopy(p)
            mutate(bad)
            self.assertTrue(validate_project(bad))

    def test_paths_are_allowlisted(self):
        for cid in ("../reference", "C:/Windows", "..", "a/b"):
            with self.assertRaises(ValueError):
                self.repo.load_case(cid)
        for aid in ("../../config/case3d.json", "case3d.json", "potential.sol"):
            with self.assertRaises(ValueError):
                self.repo.asset_path(CURATED[0][0], aid)

    def test_import_and_results_do_not_mutate_evidence(self):
        targets = [ROOT/"reference/final/final_config.json", ROOT/"reference/final/final_metrics.json",
                   ROOT/"runs"/CURATED[0][0]/"results/eval_0031/case3d.json"]
        before = [(p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest()) for p in targets]
        for cid in ("d05_reference", CURATED[0][0]):
            self.repo.load_case(cid)
            self.repo.results(cid)
        after = [(p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest()) for p in targets]
        self.assertEqual(before, after)

    def test_rf_preparation_cannot_appear_as_a_static_field_case(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('rf_20261129_150000_1234abcd', 'other_preparation'):
                run = root/'runs'/name
                (run/'config').mkdir(parents=True)
                (run/'config/case3d.json').write_text('{}', encoding='utf8')
                (run/'rf_job.json').write_text('{}', encoding='utf8')
            repository = Repository(root)
            with patch('magnet_gui.repository.CURATED', []):
                self.assertEqual(repository.list_cases(), [])
            for name in ('rf_20261129_150000_1234abcd', 'other_preparation'):
                with self.assertRaisesRegex(ValueError, '静磁場'):
                    repository.load_case(name)


if __name__ == "__main__":
    unittest.main()
