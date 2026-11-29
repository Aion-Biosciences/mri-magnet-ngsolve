"""GUI solver snapshots/candidate physics; no field solve or mesh generation."""
import builtins
import copy
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from magnet_gui.array_migration import initialize_recipe
from magnet_gui.array_recipe import generate_array
from magnet_gui.outer_magnets import describe_outer_magnets, resize_outer_magnets
from magnet_gui.repository import Repository
from magnet_gui.schema import validate_project
from magnet_gui.solver_adapter import (AdapterError, active_variables, analyze_roi,
                                      build_mesh, candidate_project, export_case, geometry_key, roi_points)

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"


class SolverAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repository = Repository(ROOT)

    def project(self):
        return self.repository.load_case(CASE)

    def optimized_outer(self, p):
        recipe = describe_outer_magnets(p)["recipe"]
        recipe["yoke"] = dict(mode="follow", profile="circular", support_margin_mm=0., depth_margin_mm=0., extra_thickness_mm=0.)
        for group in recipe["groups"]:
            group["angle"] = dict(mode="optimize", initial_deg=16., min_deg=5., max_deg=30.)
        return resize_outer_magnets(p, recipe)["project"]

    def test_export_uses_current_geometry_and_physics_not_saved_generator(self):
        p = self.project()
        before = copy.deepcopy(p)
        p["metadata"]["source_snapshot"]["magnets"] = {}
        p["metadata"]["source_snapshot"]["layout"] = {"solids": []}
        e = export_case(p)
        self.assertEqual(len(e["cfg"]["magnets"]), 98)
        self.assertEqual(len(e["variables"]), 27)
        self.assertTrue(e["diagnostics"]["optimization_supported"])
        self.assertEqual(e["numerics"]["order"], 4)
        self.assertEqual(e["numerics"]["curve_order"], 7)
        self.assertEqual(e["cfg"]["objective"], p["objective"])
        self.assertEqual(e["cfg"]["constraints"], p["constraints"])
        self.assertEqual(e["cfg"]["gui_materials"], p["materials"])
        for body, solid in zip(p["bodies"], e["cfg"]["layout"]["solids"]):
            expected = copy.deepcopy(body["geometry"])
            expected["name"] = body["id"] if body["role"] == "magnet" else "steel"
            self.assertEqual(solid, expected)
            if body["role"] == "magnet":
                self.assertEqual(e["cfg"]["magnets"][body["id"]]["Br_xyz_T"], body["magnetization"]["Br_T"])
        self.assertEqual(p["bodies"], before["bodies"])
        e["cfg"]["layout"]["solids"][0]["parts"] = []
        self.assertEqual(p["bodies"], before["bodies"])

    def test_zero_candidate_is_exact_identity_without_any_recipe_normalization(self):
        for p in (self.project(), self.optimized_outer(self.project())):
            with self.subTest(outer="outer_layout" in p):
                candidate = candidate_project(p, export_case(p)["initial_rad"])
                self.assertEqual(candidate, p)
                self.assertIsNot(candidate, p)

    def test_inner_candidates_preserve_material_geometry_constraints_and_fixed_outer(self):
        p = self.project()
        before = copy.deepcopy(p)
        e = export_case(p)
        q = e["initial_rad"].copy()
        q[0] += .001
        candidate = candidate_project(p, q)
        self.assertEqual(p, before)
        self.assertFalse(validate_project(candidate))
        for key in ("materials", "constraints", "roi", "objective", "numerics", "source"):
            self.assertEqual(candidate[key], p[key])
        members = set(e["variables"][0]["body_ids"])
        for old, new in zip(p["bodies"], candidate["bodies"]):
            if old["id"] not in members:
                self.assertEqual(old, new)
            else:
                self.assertNotEqual(old["geometry"]["vertices_mm"], new["geometry"]["vertices_mm"])
                self.assertAlmostEqual(np.linalg.norm(old["magnetization"]["Br_T"]), np.linalg.norm(new["magnetization"]["Br_T"]), places=14)

    def test_array_and_outer_regenerate_together_with_modes_and_bounds_intact(self):
        p = self.project()
        p = generate_array(p, initialize_recipe(p)["recipe"])["project"]
        p = self.optimized_outer(p)
        before = copy.deepcopy(p)
        e = export_case(p)
        q = e["initial_rad"].copy()
        q[0] += .001
        outer_index = next(i for i, v in enumerate(e["variables"]) if v["motion"] == "outer_support_and_yoke")
        q[outer_index] = math.radians(17.)
        candidate = candidate_project(p, q)
        self.assertEqual(p, before)
        self.assertFalse(validate_project(candidate))
        self.assertEqual(candidate["outer_layout"]["groups"][0]["angle"], dict(mode="optimize", initial_deg=17., min_deg=5., max_deg=30.))
        self.assertEqual(candidate["array_recipe"]["angle_groups"][0]["value_deg"], math.degrees(q[0]))
        self.assertEqual([v["id"] for v in active_variables(candidate)], [v["id"] for v in e["variables"]])
        np.testing.assert_allclose(export_case(candidate)["initial_rad"], q, rtol=0, atol=1e-14)
        for key in ("constraints", "materials", "roi", "objective", "numerics"):
            self.assertEqual(candidate[key], p[key])
        self.assertNotEqual(next(b for b in candidate["bodies"] if b["role"] == "yoke")["geometry"], next(b for b in p["bodies"] if b["role"] == "yoke")["geometry"])
        for old, new in zip(p["bodies"], candidate["bodies"]):
            if old["role"] == "magnet":
                self.assertAlmostEqual(np.linalg.norm(old["magnetization"]["Br_T"]), np.linalg.norm(new["magnetization"]["Br_T"]), places=13)

    def test_fixed_variables_excluded_and_bad_vector_rejected(self):
        p = self.project()
        p["design_variables"][0]["fixed"] = True
        self.assertEqual(len(active_variables(p)), 26)
        initial = export_case(p)["initial_rad"]
        for q in (initial[:-1], initial+[0.], [float("nan")]+initial[1:], [True]+initial[1:], [4*math.pi]+initial[1:]):
            with self.subTest(q=q[:1]):
                with self.assertRaises(AdapterError):
                    candidate_project(p, q)

    def test_unsupported_material_permeability_objective_and_precision_are_not_substituted(self):
        p = self.project()
        variants = []
        q = copy.deepcopy(p); next(b for b in q["bodies"] if b["role"] == "magnet")["magnetization"]["mu_r"] = 1.1; variants.append(q)
        q = copy.deepcopy(p); q["materials"][0]["source"]["steel"] = "some other law"; variants.append(q)
        q = copy.deepcopy(p); q["objective"]["type"] = "maximize_B"; variants.append(q)
        q = copy.deepcopy(p); q["numerics"]["numerical_accuracy"]["Newton_relative"] = 1e-6; variants.append(q)
        q = copy.deepcopy(p); q["design_variables"][1]["body_ids"] += q["design_variables"][0]["body_ids"]; variants.append(q)
        for q in variants:
            with self.subTest(index=variants.index(q)):
                with self.assertRaises(AdapterError):
                    export_case(q)

    def test_snapshot_and_candidates_do_not_import_solver_or_generate_mesh(self):
        p = self.project()
        original = builtins.__import__
        def guarded(name, *args, **kwargs):
            if name.startswith(("ngsolve", "netgen", "accelerated_solver", "model27")):
                raise AssertionError("unexpected numerical import: "+name)
            return original(name, *args, **kwargs)
        with patch("builtins.__import__", side_effect=guarded):
            e = export_case(p)
            q = e["initial_rad"].copy(); q[0] += .001
            candidate_project(p, q)

    def test_roi_quadrature_respects_edited_center_dimensions_and_original_point_count(self):
        for case, count in ((CASE, 12800), ("d05_reference", 40000)):
            with self.subTest(case=case):
                p = self.repository.load_case(case)
                p["roi"]["center_mm"] = [2., 3., 42.]
                cfg = export_case(p)["cfg"]
                xyz, w = roi_points(cfg)
                self.assertEqual(len(xyz), count)
                np.testing.assert_allclose(w@xyz/w.sum(), [2., 3., 42.], rtol=0, atol=1e-12)
                c = xyz-[2., 3., 42.]
                dimension = np.asarray(p["roi"]["full_dimensions_mm"])
                variance = np.sum(w[:, None]*c*c, axis=0)/w.sum()
                np.testing.assert_allclose(variance, (dimension/2)**2/(4 if case == "d05_reference" else 5), rtol=0, atol=1e-12)

    def test_saved_ellipsoid_objective_matches_original_values_without_field_solve(self):
        folder = ROOT/"runs"/CASE/"results/final_p5"
        samples = np.load(folder/"ROI.npz")
        result = json.loads((folder/"result.json").read_text())
        cfg = export_case(self.project())["cfg"]
        metrics = analyze_roi(samples["B_T"], samples["weights"], samples["points_mm"], cfg["objective"])
        for key in ("J", "mean_mT", "gx_T_m", "gy_T_m", "gz_T_m", "residual_RMS_ppm", "total_RMS_ppm"):
            self.assertAlmostEqual(metrics[key], result["metrics"][key], delta=1e-10)

    def test_saved_D05_objective_matches_original_without_reinterpreting_volume(self):
        folder = ROOT/"reference/fields/p5"
        samples = np.load(folder/"runs/state/ROI.npz")
        expected = json.loads((folder/"fit_result.json").read_text())
        cfg = export_case(self.repository.load_case("d05_reference"))["cfg"]
        metrics = analyze_roi(samples["B_T"], samples["weights"], samples["points_mm"], cfg["objective"])
        for key in ("J", "mean_mT", "weighted_RMS_ppm", "gx_T_m", "gz_T_m"):
            self.assertAlmostEqual(metrics[key], expected[key], delta=1e-10)

    def test_legacy_contact_motion_is_explicitly_unsupported_for_optimization(self):
        p = self.repository.load_case("d05_reference")
        e = export_case(p)
        self.assertFalse(e["diagnostics"]["optimization_supported"])
        j = next(i for i,v in enumerate(e["variables"]) if v["motion"] == "legacy_supported_rotation")
        q = e["initial_rad"].copy(); q[j] += .001
        with self.assertRaises(AdapterError):
            candidate_project(p, q)

    def test_mesh_key_excludes_br_but_includes_geometry_and_roi(self):
        p = self.project(); q = copy.deepcopy(p)
        next(b for b in q["bodies"] if b["role"] == "magnet")["magnetization"]["Br_T"][0] += .001
        self.assertEqual(geometry_key(p), geometry_key(q))
        q["roi"]["center_mm"][2] += 1.
        self.assertNotEqual(geometry_key(p), geometry_key(q))

    def test_exact_cad_air_partition_is_in_metres_without_generating_mesh(self):
        import ngsolve as ng
        import netgen.occ as occ
        ng.SetNumThreads(1)
        class BeforeMeshing(Exception):
            pass
        captured = []
        def stop(shape):
            captured.append(shape)
            raise BeforeMeshing()
        p = self.optimized_outer(self.project())
        # Execute only bounded CAD construction; neither GenerateMesh nor a
        # field solver can be called, because OCCGeometry is intercepted.
        with patch.object(occ, "OCCGeometry", side_effect=stop):
            with self.assertRaises(BeforeMeshing):
                build_mesh(p)
        self.assertEqual(len(captured), 1)
        extent = p["numerics"]["extent_mm"]*.001
        self.assertAlmostEqual(captured[0].mass, (2*extent)**3, delta=1e-10)


if __name__ == "__main__":
    unittest.main()
