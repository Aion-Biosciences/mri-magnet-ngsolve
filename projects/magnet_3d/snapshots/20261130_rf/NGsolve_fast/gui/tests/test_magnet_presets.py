"""Catalog-to-array regressions; no meshing or field solve."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from magnet_gui.array_recipe import generate_array, check_recipe_consistency
from magnet_gui.magnet_presets import MAGNET_PRESETS
from test_array_recipe import base_project, recipe


def thin_recipe():
    selected = next(p for p in MAGNET_PRESETS if p["id"] == "n35_square_4p4")
    result = recipe()
    result["types"][0] = dict(copy.deepcopy(selected["type"]), id="square", name=selected["name"])
    result["angle_groups"][0]["value_deg"] = 31.
    return result


class MagnetPresetTests(unittest.TestCase):
    def test_rotated_n35_sections_and_physical_values_reach_bodies_without_mutation(self):
        project, inputs = base_project(), thin_recipe()
        before_project, before_inputs = copy.deepcopy(project), copy.deepcopy(inputs)
        result = generate_array(project, inputs)["project"]
        self.assertEqual(project, before_project)
        self.assertEqual(inputs, before_inputs)
        self.assertEqual(check_recipe_consistency(result), [])
        magnets = [b for b in result["bodies"] if b["role"] == "magnet"]
        self.assertEqual(len(magnets), 24)
        self.assertEqual({b["array_side"] for b in magnets}, {"L", "R"})
        for body in magnets:
            with self.subTest(body=body["id"]):
                vertices = body["geometry"]["vertices_mm"]
                self.assertEqual(len(vertices), 4)
                for i, point in enumerate(vertices):
                    self.assertAlmostEqual(math.dist(point, vertices[(i+1) % 4]), 4.4, places=11)
                self.assertAlmostEqual(abs(body["shape_angle_rad"]), math.radians(31.))
                self.assertEqual(body["material_id"], "N35")
                self.assertEqual(body["magnetization"]["material_id"], "N35")
                self.assertAlmostEqual(math.hypot(*body["magnetization"]["Br_T"]), 1.20, places=13)
                self.assertEqual(body["magnetization"]["mu_r"], 1.05)

    def test_material_registered_only_when_used_and_once_after_regeneration(self):
        unchanged = generate_array(base_project(), recipe())["project"]
        self.assertNotIn("N35", [m["id"] for m in unchanged["materials"]])
        first = generate_array(base_project(), thin_recipe())["project"]
        second = generate_array(first, first["array_recipe"])["project"]
        for project in (first, second):
            records = [m for m in project["materials"] if m["id"] == "N35"]
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["kind"], "magnet")
        self.assertEqual(first["materials"], second["materials"])

    def test_existing_n35_record_retains_its_provenance_and_values(self):
        project = base_project()
        material = dict(id="N35", kind="magnet", name="Measured N35 batch", mu_r=1.07,
                        source={"lot": "user-measured", "Br_T": 1.18})
        project["materials"].append(copy.deepcopy(material))
        result = generate_array(project, thin_recipe())["project"]
        self.assertEqual(result["materials"], project["materials"])
        self.assertEqual(next(m for m in result["materials"] if m["id"] == "N35"), material)

    def test_unknown_material_is_still_rejected(self):
        inputs = thin_recipe()
        inputs["types"][0]["material_id"] = "unregistered-user-material"
        with self.assertRaises(ValueError):
            generate_array(base_project(), inputs)


if __name__ == "__main__":
    unittest.main()
