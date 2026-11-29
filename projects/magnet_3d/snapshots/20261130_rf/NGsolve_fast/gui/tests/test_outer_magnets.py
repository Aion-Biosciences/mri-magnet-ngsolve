"""Pure outer sizing: fixed supports, verified symmetry and unchanged physics."""
import copy
import hashlib
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.outer_magnets import (OuterMagnetError, bottom_edge_vertices,
    describe_outer_magnets as describe_current_outer_magnets, resize_outer_magnets, support_is_subset)
from magnet_gui.repository import Repository, CURATED
from magnet_gui.schema import validate_project
from magnet_gui.array_migration import initialize_recipe
from magnet_gui.array_recipe import generate_array, check_recipe_consistency

ROOT = Path(__file__).resolve().parents[2]


def describe_outer_magnets(project):
    """Exercise the saved legacy sizing contract; new pivot tests live separately."""
    result = describe_current_outer_magnets(project)
    if result.get("recipe"):
        result["recipe"]["anchor_mode"] = "bottom_center"
        for group in result["recipe"]["groups"]:
            group.pop("angle", None)
    return result


def fixture(height=20., width=30., angle=16., depths=((-35., 35.),)):
    theta = math.radians(-angle)
    u, v = [math.cos(theta), math.sin(theta)], [-math.sin(theta), math.cos(theta)]
    anchor = [34., -4.]
    vertices = [[anchor[k]+sx*width*u[k]/2+top*height*v[k] for k in (0, 1)]
                for sx, top in [(-1, 0), (1, 0), (1, 1), (-1, 1)]]
    bodies = [dict(id="steel", role="yoke", geometry={"kind": "test_yoke"})]
    contacts = []
    for side, sign in (("L", -1), ("R", 1)):
        for n, interval in enumerate(depths):
            bid = f"outer_{side}"+(f"_{n}" if len(depths) > 1 else "")
            p = [[sign*x, z] for x, z in vertices]
            body = dict(id=bid, name=bid, role="magnet", fixed=True, group_id=None,
                        rotation_sign=sign, angle_rad=sign*theta,
                        geometry=dict(kind="prism", name=bid, vertices_mm=p, y_interval_mm=list(interval),
                                      center_xz_mm=[sum(q[k] for q in p)/4 for k in (0, 1)], actual_angle_rad=sign*theta),
                        magnetization=dict(Br_T=[.35, .01*sign, -1.2*sign], mu_r=1.05, material_id="N35H", mode="fixed"),
                        material_id="N35H", source_magnet=dict(fixed=True, Br_xyz_T=[.35, .01*sign, -1.2*sign]))
            bodies.append(body)
            contacts.append(dict(a="steel", b=bid, kind="contact", full_support=True))
    return dict(revision=3, bodies=bodies, contacts=contacts, design_variables=[],
                metadata=dict(all_angle_certificate={"status": "old"}, source_snapshot={"evidence": True}),
                validation=dict(status="passed"), source={"immutable": True}, roi={"center_mm": [0, 0, 40]},
                constraints={"minimum_gap_mm": .5}, numerics={"order": 4}, materials=[{"id": "N35H"}], objective={"kind": "saved"})


def resized(project, **dimensions):
    recipe = copy.deepcopy(describe_outer_magnets(project)["recipe"])
    for group in recipe["groups"]:
        group.update(dimensions)
    return resize_outer_magnets(project, recipe)


def midpoint(edge):
    return [(edge[0][k]+edge[1][k])/2 for k in (0, 1)]


class OuterSizingTests(unittest.TestCase):
    def test_local_dimensions_and_bottom_anchor_survive_vertex_order_and_small_height(self):
        project = fixture(height=.5, width=30., angle=28.)
        descriptor = describe_outer_magnets(project)
        self.assertEqual(descriptor["status"], "available", descriptor.get("reason"))
        group = descriptor["recipe"]["groups"][0]
        self.assertAlmostEqual(group["width_mm"], 30.)
        self.assertAlmostEqual(group["height_mm"], .5)
        for body in project["bodies"][1:]:
            edge = bottom_edge_vertices(body)
            self.assertAlmostEqual(math.dist(*edge), 30.)
            self.assertAlmostEqual(midpoint(edge)[1], -4.)
            # The old minimum-edge-average-Z heuristic chooses a side here.
            p = body["geometry"]["vertices_mm"]
            heuristic = min(zip(p, p[1:]+p[:1]), key=lambda e: sum(q[1] for q in e)/2)
            self.assertAlmostEqual(math.dist(*heuristic), .5)
            body["geometry"]["vertices_mm"] = list(reversed(p[2:]+p[:2]))
            self.assertEqual(set(map(tuple, bottom_edge_vertices(body))), set(map(tuple, edge)))

    def test_size_edit_preserves_support_centres_shape_tilt_br_and_fixed_flags(self):
        project = fixture()
        before = copy.deepcopy(project)
        result = resized(project, width_mm=26., height_mm=2., depth_mm=60.)
        candidate = result["project"]
        self.assertEqual(project, before)
        self.assertEqual(candidate["revision"], 4)
        self.assertFalse(candidate["metadata"]["results_match_current_design"])
        self.assertNotIn("all_angle_certificate", candidate["metadata"])
        self.assertEqual(candidate["metadata"]["source_snapshot"], before["metadata"]["source_snapshot"])
        for key in ("source", "roi", "constraints", "numerics", "materials", "objective", "contacts", "design_variables"):
            self.assertEqual(candidate[key], project[key])
        self.assertEqual(candidate["bodies"][0], project["bodies"][0])
        for old, new in zip(project["bodies"][1:], candidate["bodies"][1:]):
            for key in ("magnetization", "material_id", "source_magnet", "fixed", "group_id", "rotation_sign", "angle_rad"):
                self.assertEqual(new[key], old[key])
            self.assertEqual(new["geometry"]["actual_angle_rad"], old["geometry"]["actual_angle_rad"])
            for a, b in zip(midpoint(bottom_edge_vertices(old)), midpoint(bottom_edge_vertices(new))):
                self.assertAlmostEqual(a, b, places=12)
            self.assertEqual(new["geometry"]["y_interval_mm"], [-30., 30.])
            self.assertTrue(support_is_subset(new, old))
            self.assertEqual(new["geometry"]["center_xz_mm"], [sum(v[k] for v in new["geometry"]["vertices_mm"])/4 for k in (0, 1)])
        groups = result["recipe"]["groups"]
        for key, value in (("width_mm", 26.), ("height_mm", 2.), ("depth_mm", 60.)):
            self.assertAlmostEqual(groups[0][key], value)

    def test_segment_groups_keep_front_back_centres_and_accept_independent_pair_sizes_atomically(self):
        project = fixture(width=20., depths=((-31., -11.), (-10., 10.), (11., 31.)))
        descriptor = describe_outer_magnets(project)
        self.assertEqual(sorted(len(g["body_ids"]) for g in descriptor["descriptors"]), [2, 4])
        recipe = copy.deepcopy(descriptor["recipe"])
        recipe["groups"][0].update(width_mm=18., height_mm=12., depth_mm=16.)
        recipe["groups"][1].update(width_mm=16., height_mm=14., depth_mm=18.)
        result = resize_outer_magnets(project, recipe)
        by_id = {b["id"]: b for b in result["project"]["bodies"]}
        for old in project["bodies"][1:]:
            interval = by_id[old["id"]]["geometry"]["y_interval_mm"]
            self.assertEqual(sum(interval), sum(old["geometry"]["y_interval_mm"]))
        self.assertEqual(by_id["outer_R_0"]["geometry"]["y_interval_mm"], [-30., -12.])
        self.assertEqual(by_id["outer_R_2"]["geometry"]["y_interval_mm"], [12., 30.])
        self.assertEqual(by_id["outer_R_1"]["geometry"]["y_interval_mm"], [-8., 8.])
        self.assertEqual(result["project"]["revision"], project["revision"]+1)
        self.assertEqual([g["id"] for g in result["recipe"]["groups"]], [g["id"] for g in recipe["groups"]])

    def test_support_subset_rejects_overhang_normal_motion_and_extra_y_depth(self):
        original = fixture()
        old = original["bodies"][1]
        for changes, expected in [({"height_mm": 40.}, True), ({"height_mm": .5}, True),
                                  ({"width_mm": 28., "depth_mm": 50.}, True),
                                  ({"width_mm": 31.}, False), ({"depth_mm": 71.}, False)]:
            with self.subTest(changes=changes):
                new = resized(original, **changes)["project"]["bodies"][1]
                self.assertEqual(support_is_subset(new, old), expected)
        shifted = copy.deepcopy(old)
        shifted["geometry"]["vertices_mm"] = [[x, z+.01] for x, z in shifted["geometry"]["vertices_mm"]]
        self.assertFalse(support_is_subset(shifted, old))
        self.assertFalse(support_is_subset(old, old, tolerance=-1))

    def test_collision_candidates_are_not_silently_clamped_or_yokes_resized(self):
        project = fixture()
        result = resized(project, width_mm=100., height_mm=50., depth_mm=200.)
        candidate = result["project"]
        self.assertEqual(candidate["bodies"][0], project["bodies"][0])
        self.assertAlmostEqual(result["recipe"]["groups"][0]["width_mm"], 100.)
        self.assertEqual(candidate["validation"]["status"], "unverified_outer_edit")
        self.assertFalse(support_is_subset(candidate["bodies"][1], project["bodies"][1]))

    def test_noop_preserves_exact_body_values_and_is_a_detached_candidate(self):
        project = fixture()
        recipe = describe_outer_magnets(project)["recipe"]
        result = resize_outer_magnets(project, recipe)
        self.assertEqual(result["project"]["bodies"], project["bodies"])
        self.assertEqual(result["summary"]["changed_body_ids"], [])
        self.assertIsNot(result["project"], project)
        result["project"]["bodies"][1]["magnetization"]["Br_T"][0] = 9
        self.assertNotEqual(result["project"]["bodies"][1], project["bodies"][1])

    def test_invalid_recipes_are_rejected_atomically(self):
        project = fixture()
        baseline = describe_outer_magnets(project)["recipe"]
        before = copy.deepcopy(project)
        variants = []
        for value in (True, False, "20", None, 0., -1., float("nan"), float("inf")):
            r = copy.deepcopy(baseline); r["groups"][0]["width_mm"] = value; variants.append(r)
        r = copy.deepcopy(baseline); del r["groups"][0]["height_mm"]; variants.append(r)
        r = copy.deepcopy(baseline); r["groups"][0]["id"] = "other"; variants.append(r)
        r = copy.deepcopy(baseline); r["groups"] = []; variants.append(r)
        r = copy.deepcopy(baseline); r["groups"] *= 2; variants.append(r)
        r = copy.deepcopy(baseline); r["groups"][0]["anchor"] = "centre"; variants.append(r)
        for r in variants:
            with self.assertRaises(OuterMagnetError):
                resize_outer_magnets(project, r)
            self.assertEqual(project, before)

    def test_ambiguous_unsupported_asymmetric_or_unmanaged_groups_are_explicitly_unavailable(self):
        variants = [fixture(angle=45.)]
        p = fixture(); p["bodies"][1]["geometry"]["kind"] = "cylinder"; variants.append(p)
        p = fixture(); p["bodies"][1]["geometry"]["vertices_mm"][0][0] += .1; variants.append(p)
        p = fixture(); p["bodies"][1]["geometry"]["y_interval_mm"] = [-36., 34.]; variants.append(p)
        p = fixture(); p["contacts"].pop(); variants.append(p)
        p = fixture(); p["array_recipe"] = dict(managed_body_ids=["outer_L"]); variants.append(p)
        p = fixture(); p["bodies"][1]["source_magnet"]["inner_variable"] = 0; variants.append(p)
        for p in variants:
            result = describe_outer_magnets(p)
            self.assertEqual(result["status"], "unavailable")
            self.assertTrue(result["reason"])
            self.assertIsNone(result["recipe"])


class SavedOuterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Repository(ROOT)

    def test_all_saved_cases_have_verified_groups_and_keep_source_physics(self):
        # This fixture set covers the historical two/six outer-magnet families.
        for case in self.repo.list_cases(include_jobs=False):
            with self.subTest(case=case["id"]):
                p = self.repo.load_case(case["id"])
                original = copy.deepcopy(p)
                source = ROOT/p["source"]["case_path"]
                stamp = (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest())
                description = describe_outer_magnets(p)
                self.assertEqual(description["status"], "available", description.get("reason"))
                self.assertIn(description["summary"]["outer_magnets"], (2, 6))
                recipe = copy.deepcopy(description["recipe"])
                for g in recipe["groups"]:
                    for k in ("width_mm", "height_mm", "depth_mm"):
                        g[k] *= .9
                result = resize_outer_magnets(p, recipe)
                self.assertEqual(validate_project(result["project"]), [])
                changed = set(result["summary"]["changed_body_ids"])
                by_id = {b["id"]: b for b in result["project"]["bodies"]}
                for old in p["bodies"]:
                    if old["id"] not in changed:
                        self.assertEqual(by_id[old["id"]], old)
                    else:
                        self.assertTrue(support_is_subset(by_id[old["id"]], old))
                        self.assertEqual(by_id[old["id"]]["magnetization"], old["magnetization"])
                self.assertEqual(p, original)
                self.assertEqual(stamp, (source.stat().st_mtime_ns, hashlib.sha256(source.read_bytes()).hexdigest()))

    def test_existing_inner_recipe_and_members_remain_identical_and_consistent(self):
        p = self.repo.load_case(CURATED[0][0])
        p = generate_array(p, initialize_recipe(p)["recipe"])["project"]
        before = copy.deepcopy(p)
        result = resized(p, width_mm=28., height_mm=18., depth_mm=66.)["project"]
        self.assertEqual(result["array_recipe"], p["array_recipe"])
        self.assertEqual(result["design_variables"], p["design_variables"])
        self.assertEqual(check_recipe_consistency(result), [])
        self.assertEqual(validate_project(result), [])
        old = {b["id"]: b for b in p["bodies"]}
        for body in result["bodies"]:
            if body["id"] in p["array_recipe"]["managed_body_ids"]:
                self.assertEqual(body, old[body["id"]])
        self.assertEqual(p, before)


if __name__ == "__main__":
    unittest.main()
