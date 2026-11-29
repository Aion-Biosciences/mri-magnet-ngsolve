"""Inner-bottom pivots and exact-radius circular supports; no CAD or FEM."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from magnet_gui.repository import Repository
from magnet_gui.outer_magnets import describe_outer_magnets,resize_outer_magnets,bottom_edge_vertices
from magnet_gui.yoke_fit import (YokeFitError,fit_yoke,support_pivots,
    describe_yoke_support,remaining_yoke_thickness,CIRCULAR_PROFILE)

ROOT=Path(__file__).resolve().parents[2]
LATEST="opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
SLIT="opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1"


def steel(p):
    return next(b for b in p["bodies"] if b["role"]=="yoke")


def circular(p,angle=16.,*,width=None,depth=None,extra=0.,maximum=None,profile="circular"):
    recipe=describe_outer_magnets(p)["recipe"]
    recipe["anchor_mode"]="inner_bottom_edge"
    recipe["yoke"].update(mode="follow",profile=profile,support_margin_mm=0.,extra_thickness_mm=extra)
    for group in recipe["groups"]:
        if width is not None:
            group["width_mm"]=width
        if depth is not None:
            group["depth_mm"]=depth
        group["angle"]={"initial_deg":angle,"mode":"optimize" if maximum is not None else "fixed",
                        "min_deg":0. if maximum is not None else angle,"max_deg":maximum if maximum is not None else angle}
    return resize_outer_magnets(p,recipe)


class ArcYokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo=Repository(ROOT)

    def test_pivots_come_from_central_boundary_even_after_legacy_center_resize(self):
        p=self.repo.load_case(LATEST)
        self.assertEqual(support_pivots(p),{"outer_L":[-20.,0.],"outer_R":[20.,0.]})
        recipe=describe_outer_magnets(p)["recipe"]
        recipe["anchor_mode"]="bottom_center"
        for g in recipe["groups"]:
            g.pop("angle",None)
            g["width_mm"]=24.
        recipe["yoke"].update(mode="follow",profile="straight")
        q=resize_outer_magnets(p,recipe)["project"]
        self.assertEqual(support_pivots(q),support_pivots(p))
        right=next(b for b in q["bodies"] if b["id"]=="outer_R")
        self.assertGreater(bottom_edge_vertices(right)[0][0],20.)
        rebuilt=circular(q,45.)["project"]
        right=next(b for b in rebuilt["bodies"] if b["id"]=="outer_R")
        self.assertLess(math.dist(bottom_edge_vertices(right)[0],[20.,0.]),1e-8)

    def test_exact_radius_current_support_and_br_strength_at_zero_45_70_and_89_degrees(self):
        p=self.repo.load_case(LATEST)
        original=copy.deepcopy(p)
        for angle in (0.,16.,45.,70.,89.):
            with self.subTest(angle=angle):
                result=circular(p,angle)
                q=result["project"]
                parts=steel(q)["geometry"]["parts"]
                arcs=[g for g in parts if g["kind"]=="arc_support"]
                base=next(g for g in parts if g["name"]=="_fit_base")
                floor=min(z for x,z in base["vertices_mm"])
                for arc in arcs:
                    self.assertAlmostEqual(arc["radius_mm"],30.)
                    self.assertAlmostEqual(math.degrees(arc["alpha_rad"]),angle)
                    bid=arc["name"].removesuffix("_fit_support")
                    body=next(b for b in q["bodies"] if b["id"]==bid)
                    old=next(b for b in p["bodies"] if b["id"]==bid)
                    self.assertAlmostEqual(math.hypot(*old["magnetization"]["Br_T"]),math.hypot(*body["magnetization"]["Br_T"]),places=12)
                    side=arc["side"]
                    edge=sorted(([side*x,z] for x,z in bottom_edge_vertices(body)),key=lambda v:v[0])
                    self.assertLess(math.dist(edge[0],[20.,0.]),1e-8)
                    self.assertAlmostEqual(math.dist(edge[0],edge[1]),arc["radius_mm"])
                    self.assertGreaterEqual(edge[1][1]-floor,3.-1e-9)
                summary=result["summary"]["yoke"]
                self.assertEqual(summary["method"],"support_endpoint_to_base_plane")
                self.assertEqual(summary["profile"],CIRCULAR_PROFILE)
                self.assertEqual(describe_yoke_support(q)["summary"]["method"],summary["method"])
                self.assertAlmostEqual(describe_yoke_support(q)["summary"]["width_mm"],summary["width_mm"])
                self.assertGreaterEqual(remaining_yoke_thickness(q),3.-1e-9)
        self.assertEqual(p,original)

    def test_narrow_radius_and_deep_base_use_quarter_sector_without_outer_ledge(self):
        q=circular(self.repo.load_case(LATEST),70.,width=1.,extra=5.)["project"]
        parts=steel(q)["geometry"]["parts"]
        base=next(g for g in parts if g["name"]=="_fit_base")
        self.assertEqual(sorted(set(x for x,z in base["vertices_mm"])),[-20.,20.])
        for arc in [g for g in parts if g["kind"]=="arc_support"]:
            self.assertGreater(arc["thickness_mm"],arc["radius_mm"])
            self.assertAlmostEqual(arc["radius_mm"],1.)
        self.assertGreaterEqual(remaining_yoke_thickness(q),8.-1e-9)

    def test_optimized_range_uses_worst_endpoint_not_initial_angle(self):
        p=self.repo.load_case(LATEST)
        result=circular(p,10.,maximum=70.,extra=2.)
        q=result["project"]
        arcs=[g for g in steel(q)["geometry"]["parts"] if g["kind"]=="arc_support"]
        for arc in arcs:
            expected=arc["radius_mm"]*math.sin(math.radians(70.))+5.
            self.assertAlmostEqual(arc["thickness_mm"],expected)
        summary=result["summary"]["yoke"]
        self.assertAlmostEqual(summary["range_remaining_yoke_mm"],5.)
        self.assertGreater(summary["remaining_yoke_mm"],summary["range_remaining_yoke_mm"])
        self.assertEqual(summary["angle_range_status"],"residual_only")
        self.assertTrue(any("別途" in s for s in summary["warnings"]))
        again=resize_outer_magnets(q,result["recipe"])
        for a,b in zip([g for g in steel(again["project"])["geometry"]["parts"] if g["kind"]=="arc_support"],arcs):
            self.assertAlmostEqual(a["thickness_mm"],b["thickness_mm"],places=10)

    def test_slits_not_filled_and_depth_overlap_rejected(self):
        p=self.repo.load_case(SLIT)
        q=circular(p,35.,width=18.,depth=18.)["project"]
        parts=steel(q)["geometry"]["parts"]
        base=next(g for g in parts if g["name"]=="_fit_base")
        self.assertLessEqual(max(z for x,z in base["vertices_mm"]),-11.)
        intervals=sorted(g["y_interval_mm"] for g in parts if g["kind"]=="arc_support" and g["side"]==1)
        self.assertEqual(intervals,[[-30.,-12.],[-9.,9.],[12.,30.]])
        with self.assertRaisesRegex(ValueError,"スリット"):
            circular(p,35.,depth=22.)

    def test_all_saved_families_can_change_to_circular_without_inner_or_material_changes(self):
        # Legacy family compatibility is independent of newly completed GUI jobs.
        for case in self.repo.list_cases(include_jobs=False):
            with self.subTest(case=case["id"]):
                p=self.repo.load_case(case["id"])
                outer=set(support_pivots(p))
                q=circular(p,25.)["project"]
                for old,new in zip(p["bodies"],q["bodies"]):
                    if old["id"] not in outer and old["role"]!="yoke":
                        self.assertEqual(old,new)
                for key in ("materials","constraints","objective","roi","numerics","contacts"):
                    self.assertEqual(p.get(key),q.get(key))
                self.assertEqual(describe_yoke_support(q)["profile"],"fitted_circular")

    def test_arc_claims_do_not_override_actual_base_geometry(self):
        q=circular(self.repo.load_case(LATEST),35.)["project"]
        self.assertIsNotNone(remaining_yoke_thickness(q))
        for g in steel(q)["geometry"]["parts"]:
            if g["kind"]=="arc_support":
                g["thickness_mm"]+=100.
        q["metadata"]["claimed_remaining_yoke_mm"]=10000.
        self.assertIsNone(remaining_yoke_thickness(q))

    def test_invalid_circle_margin_missing_pivot_and_bad_range_rejected(self):
        p=self.repo.load_case(LATEST)
        settings=dict(mode="follow",profile="circular",support_margin_mm=.1,depth_margin_mm=0.,extra_thickness_mm=0.)
        with self.assertRaisesRegex(ValueError,"余裕"):
            fit_yoke(p,p,settings,pivot_mode="inner_bottom")
        settings["support_margin_mm"]=0.
        for bounds in ([0,15],[0,90],[-90,30],[False,30],[0,math.nan]):
            with self.subTest(bounds=bounds),self.assertRaises(ValueError):
                fit_yoke(p,p,settings,pivot_mode="inner_bottom",angle_envelopes={"outer_R":bounds})

    def test_straight_profile_also_supports_high_angle_root_pivot_and_range(self):
        result=circular(self.repo.load_case(LATEST),45.,maximum=75.,profile="straight")
        self.assertGreaterEqual(result["summary"]["yoke"]["range_remaining_yoke_mm"],3.-1e-9)
        self.assertEqual(result["summary"]["yoke"]["method"],"polygon_union_vertical_thickness")
        self.assertTrue(all(g["kind"]=="prism" for g in steel(result["project"])["geometry"]["parts"]))

    def test_modern_straight_margin_extends_only_outer_end_and_keeps_root(self):
        p=self.repo.load_case(LATEST)
        recipe=describe_outer_magnets(p)["recipe"]
        recipe["anchor_mode"]="inner_bottom_edge"
        recipe["yoke"].update(mode="follow",profile="straight",support_margin_mm=1.)
        for group in recipe["groups"]:
            group["angle"]={"mode":"fixed","initial_deg":45.,"min_deg":45.,"max_deg":45.}
        q=resize_outer_magnets(p,recipe)["project"]
        for g in steel(q)["geometry"]["parts"]:
            if not g["name"].endswith("_fit_support"):
                continue
            side=-1 if "_L" in g["name"] else 1
            points=[[side*x,z] for x,z in g["vertices_mm"]]
            self.assertAlmostEqual(min(x for x,z in points),20.)
            self.assertTrue(any(math.dist(v,[20.,0.])<1e-9 for v in points))
            self.assertAlmostEqual(max(x for x,z in points),20.+31.*math.cos(math.pi/4))


if __name__=="__main__":
    unittest.main()
