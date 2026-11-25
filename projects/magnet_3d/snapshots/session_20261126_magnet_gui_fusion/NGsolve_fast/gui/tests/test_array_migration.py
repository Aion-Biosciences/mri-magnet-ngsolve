"""Saved-case migration round trips; no source writers, CAD mesh, or FEM."""
import copy
import hashlib
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from magnet_gui.repository import Repository,CURATED
from magnet_gui.array_migration import initialize_recipe,_shape_equal
from magnet_gui.array_recipe import generate_array

ROOT = Path(__file__).resolve().parents[2]


class ArrayMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Repository(ROOT)

    def assert_roundtrip(self,cid):
        p = self.repo.load_case(cid)
        before = copy.deepcopy(p)
        source = ROOT/p["source"]["case_path"]
        file_before = (source.stat().st_mtime_ns,hashlib.sha256(source.read_bytes()).hexdigest())
        result = initialize_recipe(p)
        recipe = result["recipe"]
        generated = generate_array(p,recipe)["project"]
        actual = {b["id"]:b for b in generated["bodies"]}
        managed = set(recipe["managed_body_ids"])
        for body in p["bodies"]:
            other = actual[body["id"]]
            if body["id"] not in managed:
                self.assertEqual(body,other)
            else:
                self.assertTrue(_shape_equal(body,other),body["id"])
                for a,b in zip(body["magnetization"]["Br_T"],other["magnetization"]["Br_T"]):
                    self.assertAlmostEqual(a,b,places=11)
                self.assertEqual(body["group_id"],other["group_id"])
        self.assertEqual(p,before)
        self.assertEqual(file_before,(source.stat().st_mtime_ns,hashlib.sha256(source.read_bytes()).hexdigest()))
        return p,recipe,generated,result

    def test_98_sites_profiles_ids_and_groups(self):
        for cid,_ in CURATED[:2]:
            with self.subTest(cid=cid):
                p,r,g,_ = self.assert_roundtrip(cid)
                self.assertEqual(r["migration"]["kind"],"98_magnet_lattice")
                self.assertEqual(len(r["managed_body_ids"]),96)
                self.assertEqual(len(r["sites"]),9)
                self.assertEqual(sum(s["position_mode"]=="grid" for s in r["sites"]),6)
                self.assertEqual(sum(s["position_mode"]=="world" for s in r["sites"]),3)
                self.assertEqual(len(r["angle_groups"]),27)
                self.assertEqual(r["grid"]["shear_deg"],13)
                depths = {d["count"]:d for d in r["depth_profiles"]}
                self.assertAlmostEqual(depths[5]["segment_length_mm"],12)
                self.assertAlmostEqual(depths[5]["extra_gap_mm"],2)
                self.assertAlmostEqual(depths[6]["segment_length_mm"],10)
                self.assertAlmostEqual(depths[6]["extra_gap_mm"],1.5)
                original = {v["id"]:v for v in p["design_variables"]}
                for group in r["angle_groups"]:
                    for key in ("value_deg","min_deg","max_deg"):
                        self.assertEqual(group[key],original[group["id"]][key])
                    self.assertEqual(group["right_shape_sign"],-1)
                    self.assertEqual(group["right_magnetization_sign"],-1)
                    self.assertAlmostEqual(abs(group["right_magnetization_offset_deg"]),180,places=8)

    def test_d05_and_cylinder_world_migration(self):
        for cid,_ in CURATED[2:]:
            with self.subTest(cid=cid):
                p,r,g,_ = self.assert_roundtrip(cid)
                self.assertEqual(r["migration"]["kind"],"symmetric_world_sites")
                self.assertTrue(all(s["position_mode"]=="world" for s in r["sites"]))
                expected = 18 if cid == "d05_reference" else 16
                self.assertEqual(len(r["managed_body_ids"]),expected)
                self.assertTrue(all(not n.startswith("outer") and n not in ("mag_left","mag_right","steel") for n in r["managed_body_ids"]))

    def test_all_registered_cases_roundtrip(self):
        for case in self.repo.list_cases():
            with self.subTest(cid=case["id"]):
                self.assert_roundtrip(case["id"])

    def test_zero_Br_depth_variants_preserve_passive_material_and_direction(self):
        p,r,g,result = self.assert_roundtrip("opt_cylinder16_depth62_roi40_20261105_v1")
        self.assertEqual(len(r["sites"]),2)
        self.assertEqual(len(r["angle_groups"]),5)
        self.assertTrue(all("type_id_by_depth_group" in site for site in r["sites"]))
        zero_ids = r["migration"]["zero_Br_body_ids"]
        self.assertEqual(len(zero_ids),6)
        self.assertTrue(any("Br=0" in warning for warning in result["warnings"]))
        zero_groups = {b["group_id"] for b in p["bodies"] if b["id"] in zero_ids}
        for group in r["angle_groups"]:
            if group["id"] in zero_groups:
                self.assertAlmostEqual(group["right_magnetization_offset_deg"],0,places=9)
                group["value_deg"] += .125
        generated = {b["id"]:b for b in generate_array(p,r)["project"]["bodies"]}
        for body in p["bodies"]:
            if body["id"] in zero_ids:
                new = generated[body["id"]]
                self.assertEqual(new["magnetization"]["Br_T"],[0,0,0])
                self.assertEqual(new["magnetization"]["mu_r"],1.05)
                self.assertEqual(new["magnetization"]["material_id"],body["magnetization"]["material_id"])
                self.assertEqual(new["magnetization"]["mode"],body["magnetization"]["mode"])
                self.assertTrue(_shape_equal(body,new))

    def test_existing_recipe_returned_unchanged(self):
        p,r,g,_ = self.assert_roundtrip(CURATED[0][0])
        before = copy.deepcopy(g)
        result = initialize_recipe(g)
        self.assertEqual(result["recipe"],g["array_recipe"])
        self.assertEqual(g,before)

    def test_changed_shared_angle_preserves_original_rotation_law(self):
        # Matching only the current pose is insufficient: a reversed left-side
        # derivative would silently change subsequent optimization physics.
        for cid,_ in CURATED:
            with self.subTest(cid=cid):
                p,r,_,_ = self.assert_roundtrip(cid)
                group = r["angle_groups"][0]
                group["value_deg"] += .125
                generated = {b["id"]:b for b in generate_array(p,r)["project"]["bodies"]}
                for body in p["bodies"]:
                    if body.get("group_id") != group["id"]:
                        continue
                    delta = math.radians(.125)*body["rotation_sign"]
                    c,s = math.cos(delta),math.sin(delta)
                    br = body["magnetization"]["Br_T"]
                    expected = [c*br[0]-s*br[2],br[1],s*br[0]+c*br[2]]
                    for a,b in zip(expected,generated[body["id"]]["magnetization"]["Br_T"]):
                        self.assertAlmostEqual(a,b,places=11)
                    if body["geometry"]["kind"] == "prism":
                        target = copy.deepcopy(body)
                        vertices = body["geometry"]["vertices_mm"]
                        cx,cz = [sum(v[i] for v in vertices)/len(vertices) for i in (0,1)]
                        target["geometry"]["vertices_mm"] = [[cx+c*(x-cx)-s*(z-cz),cz+s*(x-cx)+c*(z-cz)] for x,z in vertices]
                        self.assertTrue(_shape_equal(target,generated[body["id"]]),body["id"])
                    else:
                        self.assertTrue(_shape_equal(body,generated[body["id"]]))

    def test_refuses_magnetic_asymmetry_without_repair(self):
        p = self.repo.load_case(CURATED[0][0])
        b = next(b for b in p["bodies"] if b["id"].startswith("inner_") and "_L_" in b["id"])
        b["magnetization"]["Br_T"][0] *= .9
        before = copy.deepcopy(p)
        with self.assertRaisesRegex(ValueError,"磁化"):
            initialize_recipe(p)
        self.assertEqual(p,before)

    def test_refuses_by_and_offcenter_depth(self):
        for mutate in [lambda b:b["magnetization"]["Br_T"].__setitem__(1,.01),
                       lambda b:b["geometry"].__setitem__("y_interval_mm",[v+.2 for v in b["geometry"]["y_interval_mm"]])]:
            p = self.repo.load_case(CURATED[0][0])
            b = next(b for b in p["bodies"] if b["id"].startswith("inner_") and "_R_" in b["id"])
            mutate(b)
            with self.assertRaises(ValueError):
                initialize_recipe(p)

    def test_refuses_different_future_left_rotation_rule(self):
        p = self.repo.load_case(CURATED[0][0])
        b = next(b for b in p["bodies"] if b["id"].startswith("inner_") and "_L_" in b["id"])
        b["rotation_sign"] *= -1
        with self.assertRaisesRegex(ValueError,"回転符号"):
            initialize_recipe(p)

    def test_refuses_center_cell_and_nonrectangle(self):
        p = self.repo.load_case("d05_reference")
        b = next(b for b in p["bodies"] if b["id"]=="mag_inner_3")
        cx = sum(v[0] for v in b["geometry"]["vertices_mm"])/4
        b["geometry"]["vertices_mm"] = [[x-cx,z] for x,z in b["geometry"]["vertices_mm"]]
        with self.assertRaisesRegex(ValueError,"中央X=0"):
            initialize_recipe(p)
        p = self.repo.load_case("d05_reference")
        b = next(b for b in p["bodies"] if b["id"]=="mag_inner_3")
        b["geometry"]["vertices_mm"][0][0] += .1
        with self.assertRaises(ValueError):
            initialize_recipe(p)


if __name__ == "__main__":
    unittest.main()
