"""Pure yoke follow tests: no CAD, mesh generation, or field solve."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.outer_magnets import describe_outer_magnets, resize_outer_magnets, bottom_edge_vertices
from magnet_gui.repository import Repository
from magnet_gui.yoke_fit import (YokeFitError, describe_yoke_support, fit_yoke,
                                  remaining_yoke_thickness)

ROOT = Path(__file__).resolve().parents[2]
LATEST = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
SLIT = "opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1"


def yoke(p):
    return next(b for b in p["bodies"] if b["role"] == "yoke")


def legacy_recipe(recipe):
    """Exercise the original bottom-centre sizing contract explicitly."""
    recipe = copy.deepcopy(recipe)
    recipe["anchor_mode"] = "bottom_center"
    for group in recipe["groups"]:
        group.pop("angle", None)
    return recipe


def follow(p, *, width=None, height=None, depth=None, margin=0., depth_margin=0., extra=0.):
    recipe = legacy_recipe(describe_outer_magnets(p)["recipe"])
    recipe["yoke"] = dict(mode="follow", support_margin_mm=margin,
                          depth_margin_mm=depth_margin, extra_thickness_mm=extra)
    for g in recipe["groups"]:
        for key, value in (("width_mm",width),("height_mm",height),("depth_mm",depth)):
            if value is not None:
                g[key] = value
    return resize_outer_magnets(p, recipe)


def geom_project(parts):
    return {"bodies": [{"id":"steel", "role":"yoke", "geometry":{"kind":"union", "parts":parts}}]}


def prism(points, y=(-2,2)):
    return dict(kind="prism",vertices_mm=points,y_interval_mm=list(y))


class YokeFollowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repository = Repository(ROOT)

    def test_all_saved_families_are_recognized_and_follow_without_physics_changes(self):
        families = set()
        # The expected family set below describes the frozen legacy catalog.
        for case in self.repository.list_cases(include_jobs=False):
            with self.subTest(case=case["id"]):
                p = self.repository.load_case(case["id"])
                original = copy.deepcopy(p)
                descriptor = describe_yoke_support(p)
                self.assertTrue(descriptor["available"], descriptor)
                families.add(descriptor["profile"])
                result = follow(p)
                q = result["project"]
                self.assertEqual(p, original)
                for key in ("constraints","roi","materials","objective","numerics","contacts","design_variables","source"):
                    self.assertEqual(q.get(key), p.get(key))
                self.assertEqual([b for b in q["bodies"] if b["role"] == "magnet"],
                                 [b for b in p["bodies"] if b["role"] == "magnet"])
                self.assertGreaterEqual(remaining_yoke_thickness(q)+1e-7, p["constraints"]["minimum_yoke_mm"])
                self.assertEqual(describe_yoke_support(q)["profile"], "fitted_prismatic")
        self.assertEqual(families, {"solid_prism","arc_support_union","slotted_prism_union"})

    def test_latest_expansion_matches_actual_support_faces_and_keeps_central_roof(self):
        p = self.repository.load_case(LATEST)
        result = follow(p, width=32., depth=76.)
        q = result["project"]
        parts = {g["name"]:g for g in yoke(q)["geometry"]["parts"]}
        self.assertEqual(parts["_fit_central"]["vertices_mm"][2:], [[20.,0.],[-20.,0.]])
        self.assertEqual(yoke(q)["geometry"]["y_interval_mm"], [-38.,38.])
        self.assertGreaterEqual(result["summary"]["yoke"]["remaining_yoke_mm"],3.-1e-12)
        self.assertTrue(any("円弧" in s for s in result["summary"]["yoke"]["warnings"]))
        for b in q["bodies"]:
            if b["id"] not in ("outer_L","outer_R"):
                continue
            support = parts[b["id"]+"_fit_support"]
            for point in bottom_edge_vertices(b):
                self.assertTrue(any(math.dist(point,v)<1e-8 for v in support["vertices_mm"]))
            old = next(o for o in p["bodies"] if o["id"]==b["id"])
            self.assertEqual(b["magnetization"],old["magnetization"])

    def test_reopened_follow_summary_is_measured_from_current_geometry(self):
        p = self.repository.load_case(LATEST)
        self.assertNotIn("summary",describe_yoke_support(p))
        result = follow(p,width=32.,depth=76.,extra=2.)
        q = result["project"]
        actual = describe_yoke_support(q)["summary"]
        for key in ("width_mm","depth_mm","height_mm","remaining_yoke_mm","required_remaining_mm"):
            self.assertAlmostEqual(actual[key],result["summary"]["yoke"][key],places=10)
        self.assertFalse(actual["changed"])
        before = copy.deepcopy(q)
        base = next(g for g in yoke(q)["geometry"]["parts"] if g["name"]=="_fit_base")
        base["vertices_mm"][0][1] -= 1.
        base["vertices_mm"][1][1] -= 1.
        q["metadata"]["remaining_yoke_mm"] = 100000.
        measured = describe_yoke_support(q)["summary"]
        self.assertAlmostEqual(measured["height_mm"],actual["height_mm"]+1.)
        self.assertAlmostEqual(measured["remaining_yoke_mm"],actual["remaining_yoke_mm"]+1.)
        q["outer_yoke"]["mode"] = "fixed"
        self.assertEqual(describe_yoke_support(q)["summary"]["required_remaining_mm"],q["constraints"]["minimum_yoke_mm"])
        self.assertEqual(describe_yoke_support(before)["summary"],actual)

    def test_narrow_support_less_than_required_thickness_is_valid_prism(self):
        p = self.repository.load_case(LATEST)
        q = follow(p,width=1.,height=.5,depth=20.,extra=8.)["project"]
        self.assertGreaterEqual(remaining_yoke_thickness(q),11.-1e-9)
        self.assertTrue(all(g["kind"]=="prism" for g in yoke(q)["geometry"]["parts"]))
        self.assertTrue(describe_yoke_support(q)["available"])

    def test_repeat_apply_does_not_accumulate_margins_or_thickness(self):
        for case in (LATEST,SLIT,"d05_reference"):
            with self.subTest(case=case):
                p = self.repository.load_case(case)
                result = follow(p,width=18.,depth=18.,margin=.2,depth_margin=.3,extra=2.)
                q = result["project"]
                again = resize_outer_magnets(q,legacy_recipe(result["recipe"]))
                self.assertEqual(yoke(q),yoke(again["project"]))
                self.assertFalse(again["summary"]["yoke"]["changed"])

    def test_shrink_after_follow_removes_previous_margins_without_moving_anchor(self):
        for case in (LATEST,SLIT,"d05_reference"):
            with self.subTest(case=case):
                p = self.repository.load_case(case)
                first = follow(p,width=22.,depth=18.,margin=.4,depth_margin=.3,extra=2.)["project"]
                shrunk = follow(first,width=16.,depth=12.)
                q = shrunk["project"]
                before = {g["name"]:g for g in yoke(first)["geometry"]["parts"]}
                after = {g["name"]:g for g in yoke(q)["geometry"]["parts"]}
                def extension(parts):
                    return max(x for x,z in parts["_fit_base"]["vertices_mm"])-max(x for n,g in parts.items() if n.endswith("_fit_support") for x,z in g["vertices_mm"])
                self.assertAlmostEqual(extension(before),extension(after),places=10)
                self.assertLess(shrunk["summary"]["yoke"]["depth_mm"],yoke(first)["geometry"]["y_interval_mm"][1]-yoke(first)["geometry"]["y_interval_mm"][0])
                self.assertEqual(yoke(q),yoke(resize_outer_magnets(q,legacy_recipe(shrunk["recipe"]))["project"]))

    def test_slit_width_and_roof_preserved_and_closing_rejected(self):
        p = self.repository.load_case(SLIT)
        q = follow(p,width=18.,depth=18.,margin=.2,depth_margin=.3)["project"]
        parts = {g["name"]:g for g in yoke(q)["geometry"]["parts"]}
        base_top = max(z for _,z in parts["_fit_base"]["vertices_mm"])
        self.assertLessEqual(base_top,-11.)
        right = sorted([g["y_interval_mm"] for n,g in parts.items() if n.startswith("outer_R")])
        self.assertEqual(right, [[-30.3,-11.7],[-9.3,9.3],[11.7,30.3]])
        for kwargs in (dict(depth=22.),dict(depth_margin=.5),dict(depth_margin=.6)):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(YokeFitError,"スリット"):
                follow(p,**kwargs)

    def test_invalid_settings_and_crossing_center_are_rejected(self):
        p = self.repository.load_case(LATEST)
        for value in (-1,True,None,"1",math.nan,math.inf):
            with self.subTest(value=value), self.assertRaises(ValueError):
                follow(p,margin=value)
        with self.assertRaisesRegex(YokeFitError,"中央面"):
            follow(p,width=100.)
        with self.assertRaises(YokeFitError):
            fit_yoke(p,p,{"mode":"follow"})

    def test_unknown_parts_do_not_disappear_and_fixed_mode_remains_usable(self):
        p = self.repository.load_case(LATEST)
        yoke(p)["geometry"]["parts"].append(prism([[0,-20],[1,-20],[1,-19],[0,-19]]))
        descriptor = describe_yoke_support(p)
        self.assertFalse(descriptor["available"])
        self.assertEqual(describe_outer_magnets(p)["status"],"available")
        with self.assertRaises(YokeFitError):
            follow(p)

    def test_asymmetric_support_and_self_crossing_polygon_are_rejected(self):
        p = self.repository.load_case(LATEST)
        yoke(p)["geometry"]["parts"][1]["radius_mm"] -= .1
        self.assertFalse(describe_yoke_support(p)["available"])
        star = [[math.cos(2*math.pi*i/5),math.sin(2*math.pi*i/5)] for i in (0,2,4,1,3)]
        self.assertIsNone(remaining_yoke_thickness(geom_project([prism(star)])))

    def test_follow_refuses_hidden_physics_or_inner_changes(self):
        p = self.repository.load_case(LATEST)
        settings = dict(mode="follow",support_margin_mm=0.,depth_margin_mm=0.,extra_thickness_mm=0.)
        for kind in ("constraints","inner","br"):
            q = copy.deepcopy(p)
            if kind=="constraints":
                q["constraints"]["minimum_yoke_mm"] = 2.
            else:
                body = next(b for b in q["bodies"] if b["role"]=="magnet" and (b["id"]=="outer_R" if kind=="br" else b["id"].startswith("inner")))
                body["magnetization"]["Br_T"][0] += .01
            with self.subTest(kind=kind),self.assertRaises(YokeFitError):
                fit_yoke(p,q,settings)

    def test_remaining_uses_current_geometry_and_ignores_claimed_metadata(self):
        q = follow(self.repository.load_case(SLIT))["project"]
        parts = yoke(q)["geometry"]["parts"]
        base = next(g for g in parts if g["name"]=="_fit_base")
        top = max(z for _,z in base["vertices_mm"])
        base["vertices_mm"][0][1] = top-.25
        base["vertices_mm"][1][1] = top-.25
        q["metadata"] = {"geometry_contract":{"outer_remaining_steel_mm":100000.},"certificate":{"remaining_yoke_mm":100000.}}
        self.assertAlmostEqual(remaining_yoke_thickness(q),.25)

    def test_remaining_checks_each_axial_slab_and_linear_intersection(self):
        p = geom_project([
            prism([[-3,-2],[3,-2],[3,-1],[-3,-1]]),
            prism([[-3,-1],[3,-1],[3,2],[-3,0]],(-2,-.5)),
            prism([[-3,-1],[3,-1],[3,2],[-3,0]],(.5,2)),
        ])
        self.assertAlmostEqual(remaining_yoke_thickness(p),1.)
        # Top union switches between two crossing slopes at X=0.
        p = geom_project([prism([[-1,-3],[1,-3],[1,1],[-1,-1]]),
                          prism([[-1,-3],[1,-3],[1,-1],[-1,1]])])
        self.assertAlmostEqual(remaining_yoke_thickness(p),3.)
        p["bodies"][0]["geometry"]["parts"].append(prism([[-1,4],[1,4],[1,5],[-1,5]]))
        self.assertIsNone(remaining_yoke_thickness(p))

    def test_unknown_or_empty_geometry_never_gets_a_certificate(self):
        for p in ({"bodies":[]}, geom_project([]),geom_project([{"kind":"arc_support"}]),
                  geom_project([prism([[0,0],[2,2],[0,2],[2,0]])])):
            self.assertIsNone(remaining_yoke_thickness(p))


if __name__ == "__main__":
    unittest.main()
