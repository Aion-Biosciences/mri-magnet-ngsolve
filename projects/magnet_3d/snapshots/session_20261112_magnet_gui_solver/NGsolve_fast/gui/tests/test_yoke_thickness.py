"""Direct common-base depth is authoritative; geometry-only tests, no FEM."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from magnet_gui.repository import Repository
from magnet_gui.outer_magnets import normalize_yoke_settings,describe_outer_magnets,resize_outer_magnets
from magnet_gui.yoke_fit import YokeFitError,describe_yoke_support,remaining_yoke_thickness

ROOT=Path(__file__).resolve().parents[2]
LATEST="opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
SLIT="opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1"
DEFAULT=dict(mode="follow",support_margin_mm=0.,depth_margin_mm=0.,extra_thickness_mm=0.)


def yoke(p):
    return next(b for b in p["bodies"] if b["role"]=="yoke")


def recipe_for(p,thickness,profile="straight",angle=16.,maximum=None,extra=0.):
    recipe=describe_outer_magnets(p)["recipe"]
    recipe["anchor_mode"]="inner_bottom_edge"
    recipe["yoke"].update(mode="follow",profile=profile,thickness_mode="specified",thickness_mm=thickness,
                          extra_thickness_mm=extra,support_margin_mm=0.)
    for g in recipe["groups"]:
        g["angle"]={"mode":"fixed" if maximum is None else "optimize","initial_deg":angle,
                    "min_deg":angle if maximum is None else 0.,"max_deg":angle if maximum is None else maximum}
    return recipe


class DirectThicknessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo=Repository(ROOT)

    def test_normalization_is_strict_and_preserves_old_defaults(self):
        old=copy.deepcopy(DEFAULT)
        self.assertEqual(normalize_yoke_settings(old),old)
        self.assertNotIn("thickness_mode",normalize_yoke_settings(None))
        self.assertEqual(normalize_yoke_settings({**DEFAULT,"thickness_mode":"auto","thickness_mm":.1})["thickness_mm"],.1)
        for override in ({"thickness_mm":12.},{"thickness_mode":"specified"},
                         {"thickness_mode":"other"},{"thickness_mode":None},
                         {"thickness_mode":"specified","thickness_mm":12.,"mode":"fixed"},
                         {"thickness_mode":"specified","thickness_mm":12.,"unknown":1}):
            with self.subTest(override=override),self.assertRaises(ValueError):
                normalize_yoke_settings({**DEFAULT,**override})
        for value in (0.,-1.,True,None,"12",math.nan,math.inf):
            for mode in ("auto","specified"):
                with self.subTest(mode=mode,value=value),self.assertRaises(ValueError):
                    normalize_yoke_settings({**DEFAULT,"thickness_mode":mode,"thickness_mm":value})

    def test_initial_actual_depth_available_before_generation(self):
        for case,expected in ((LATEST,11.5),(SLIT,14.),("d05_reference",12.)):
            with self.subTest(case=case):
                p=self.repo.load_case(case)
                self.assertAlmostEqual(describe_yoke_support(p)["current_thickness_mm"],expected)

    def test_explicit_depth_can_make_single_interval_yoke_thinner_without_clamping(self):
        p=self.repo.load_case(LATEST)
        original=copy.deepcopy(p)
        for profile in ("straight","circular"):
            for thickness,angle in ((3.,0.),(5.,0.),(11.3,16.),(20.,16.)):
                with self.subTest(profile=profile,thickness=thickness,angle=angle):
                    result=resize_outer_magnets(p,recipe_for(p,thickness,profile,angle))
                    q=result["project"]
                    summary=result["summary"]["yoke"]
                    self.assertEqual(summary["thickness_mode"],"specified")
                    self.assertAlmostEqual(summary["thickness_mm"],thickness,places=12)
                    self.assertGreaterEqual(summary["remaining_yoke_mm"],3.-1e-9)
                    parts={g["name"]:g for g in yoke(q)["geometry"]["parts"]}
                    central_top=max(z for x,z in parts["_fit_central"]["vertices_mm"])
                    bottom=min(z for x,z in parts["_fit_base"]["vertices_mm"])
                    self.assertAlmostEqual(central_top-bottom,thickness,places=12)
                    self.assertAlmostEqual(describe_yoke_support(q)["summary"]["thickness_mm"],thickness)
                    self.assertEqual(q["outer_yoke"]["thickness_mm"],thickness)
        self.assertEqual(p,original)

    def test_insufficient_current_or_optimized_depth_rejected_without_mutating_input(self):
        p=self.repo.load_case(LATEST)
        before=copy.deepcopy(p)
        for profile in ("straight","circular"):
            for thickness,angle,maximum,extra in ((10.,16.,None,0.),(20.,10.,70.,0.),(32.,10.,70.,2.)):
                recipe=recipe_for(p,thickness,profile,angle,maximum,extra)
                unchanged=copy.deepcopy(recipe)
                with self.subTest(profile=profile,thickness=thickness),self.assertRaisesRegex(YokeFitError,"指定したヨーク厚み"):
                    resize_outer_magnets(p,recipe)
                self.assertEqual(recipe,unchanged)
        self.assertEqual(p,before)

    def test_optimized_boundary_and_extra_residual_are_honored_exactly(self):
        p=self.repo.load_case(LATEST)
        thickness=30.*math.sin(math.radians(70.))+5.
        for profile in ("straight","circular"):
            with self.subTest(profile=profile):
                result=resize_outer_magnets(p,recipe_for(p,thickness,profile,10.,70.,2.))
                summary=result["summary"]["yoke"]
                self.assertAlmostEqual(summary["thickness_mm"],thickness,places=12)
                self.assertAlmostEqual(summary["range_remaining_yoke_mm"],5.,places=10)
                self.assertEqual(summary["required_remaining_mm"],5.)
                self.assertEqual(summary["angle_range_status"],"residual_only")

    def test_slit_floor_is_not_raised_to_make_an_infeasible_depth_work(self):
        p=self.repo.load_case(SLIT)
        for profile in ("straight","circular"):
            with self.subTest(profile=profile):
                # Endpoints at z=0 easily satisfy the nominal thickness, but
                # the saved slit floor is -11 and needs a 3 mm base beneath it.
                with self.assertRaisesRegex(YokeFitError,"スリット"):
                    resize_outer_magnets(p,recipe_for(p,13.,profile,0.))
                result=resize_outer_magnets(p,recipe_for(p,14.,profile,0.))
                parts={g["name"]:g for g in yoke(result["project"])["geometry"]["parts"]}
                self.assertEqual(max(z for x,z in parts["_fit_base"]["vertices_mm"]),-11.)
                self.assertEqual(min(z for x,z in parts["_fit_base"]["vertices_mm"]),-14.)
                with self.assertRaisesRegex(YokeFitError,"スリット"):
                    resize_outer_magnets(p,recipe_for(p,15.,profile,0.,extra=2.))

    def test_auto_ignores_retained_value_and_keeps_legacy_geometry(self):
        p=self.repo.load_case(LATEST)
        original=recipe_for(p,1.,"straight",16.)
        original["yoke"].pop("thickness_mode")
        original["yoke"].pop("thickness_mm")
        expected=resize_outer_magnets(p,original)
        remembered=copy.deepcopy(original)
        remembered["yoke"].update(thickness_mode="auto",thickness_mm=1.)
        actual=resize_outer_magnets(p,remembered)
        self.assertEqual(yoke(expected["project"]),yoke(actual["project"]))
        self.assertEqual(actual["project"]["outer_yoke"]["thickness_mm"],1.)
        self.assertAlmostEqual(actual["summary"]["yoke"]["thickness_mm"],11.5)
        self.assertEqual(actual["summary"]["yoke"]["thickness_mode"],"auto")

    def test_reapply_thickness_remains_fixed_and_can_be_reduced_after_previous_thickening(self):
        p=self.repo.load_case(LATEST)
        for profile in ("straight","circular"):
            with self.subTest(profile=profile):
                thick=resize_outer_magnets(p,recipe_for(p,40.,profile,16.))
                thin=resize_outer_magnets(thick["project"],recipe_for(thick["project"],12.,profile,16.))
                self.assertAlmostEqual(thin["summary"]["yoke"]["thickness_mm"],12.)
                repeat=resize_outer_magnets(thin["project"],thin["recipe"])
                self.assertAlmostEqual(repeat["summary"]["yoke"]["thickness_mm"],12.)
                self.assertAlmostEqual(remaining_yoke_thickness(repeat["project"]),remaining_yoke_thickness(thin["project"]),places=10)

    def test_all_saved_families_accept_sufficient_direct_depth_and_preserve_inner_physics(self):
        # Exercise the legacy family fixture set, not mutable local job history.
        for case in self.repo.list_cases(include_jobs=False):
            with self.subTest(case=case["id"]):
                p=self.repo.load_case(case["id"])
                outer={bid for g in describe_outer_magnets(p)["descriptors"] for bid in g["body_ids"]}
                q=resize_outer_magnets(p,recipe_for(p,40.,"straight",16.))["project"]
                self.assertAlmostEqual(describe_yoke_support(q)["current_thickness_mm"],40.)
                for old,new in zip(p["bodies"],q["bodies"]):
                    if old["role"]!="yoke" and old["id"] not in outer:
                        self.assertEqual(old,new)
                for key in ("constraints","roi","materials","numerics","objective","source","contacts"):
                    self.assertEqual(p.get(key),q.get(key))


if __name__=="__main__":
    unittest.main()
