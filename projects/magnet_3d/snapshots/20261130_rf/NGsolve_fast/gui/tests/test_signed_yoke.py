"""Signed outer supports and residual envelopes; geometry only, no field solve."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.repository import Repository
from magnet_gui.outer_magnets import describe_outer_magnets, resize_outer_magnets, bottom_edge_vertices
from magnet_gui.yoke_fit import describe_yoke_support, remaining_yoke_thickness, support_pivots, YokeFitError

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"
SLIT = "opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1"


def steel(project):
    return next(b for b in project["bodies"] if b["role"] == "yoke")


def inputs(project, angle, profile, bounds=None, thickness=None):
    recipe = describe_outer_magnets(project)["recipe"]
    recipe["yoke"].update(mode="follow", profile=profile, support_margin_mm=0.)
    if thickness is not None:
        recipe["yoke"].update(thickness_mode="specified", thickness_mm=thickness)
    for group in recipe["groups"]:
        group["angle"] = dict(mode="fixed" if bounds is None else "optimize", initial_deg=angle,
                              min_deg=angle if bounds is None else bounds[0],
                              max_deg=angle if bounds is None else bounds[1])
    return recipe


class SignedYokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Repository(ROOT)

    def test_inward_supports_preserve_pivots_and_materials_and_reopen(self):
        source = self.repo.load_case(CASE)
        original = copy.deepcopy(source)
        pivots = support_pivots(source)
        for profile in ("straight", "circular"):
            for angle in (-1., -30., -70.):
                with self.subTest(profile=profile, angle=angle):
                    result = resize_outer_magnets(source, inputs(source, angle, profile))
                    candidate = result["project"]
                    self.assertEqual(support_pivots(candidate), pivots)
                    description = describe_yoke_support(candidate)
                    self.assertTrue(description["available"], description)
                    self.assertAlmostEqual(description["summary"]["width_mm"], result["summary"]["yoke"]["width_mm"])
                    self.assertAlmostEqual(description["summary"]["height_mm"], result["summary"]["yoke"]["height_mm"])
                    self.assertGreaterEqual(remaining_yoke_thickness(candidate), 3.-1e-8)
                    for bid, pivot in pivots.items():
                        body = next(b for b in candidate["bodies"] if b["id"] == bid)
                        ends = sorted(bottom_edge_vertices(body), key=lambda p: abs(p[0]))
                        self.assertLess(math.dist(ends[0], pivot), 1e-8)
                        self.assertGreater(ends[1][1], ends[0][1])
                    for key in ("constraints", "materials", "roi", "objective", "numerics"):
                        self.assertEqual(candidate[key], source[key])
                    again = resize_outer_magnets(candidate, result["recipe"])
                    self.assertAlmostEqual(remaining_yoke_thickness(again["project"]), remaining_yoke_thickness(candidate))
        self.assertEqual(source, original)

    def test_circular_extent_includes_equator_and_root_controls_negative_residual(self):
        source = self.repo.load_case(CASE)
        result = resize_outer_magnets(source, inputs(source, -30., "circular", thickness=3.))
        candidate, summary = result["project"], result["summary"]["yoke"]
        self.assertAlmostEqual(summary["width_mm"], 100.)  # 2*(pivot20 + radius30)
        self.assertAlmostEqual(summary["height_mm"], 18.)  # raised end15 + central3
        self.assertAlmostEqual(summary["remaining_yoke_mm"], 3.)
        self.assertAlmostEqual(summary["range_remaining_yoke_mm"], 3.)
        self.assertAlmostEqual(describe_yoke_support(candidate)["summary"]["height_mm"], 18.)

    def test_negative_and_cross_zero_ranges_use_true_lowest_support_endpoint(self):
        source = self.repo.load_case(CASE)
        for profile in ("straight", "circular"):
            for bounds in ((-70., -5.), (-70., 30.)):
                with self.subTest(profile=profile, bounds=bounds):
                    thickness = 3.+30.*max(0., math.sin(math.radians(bounds[1])))
                    recipe = inputs(source, -20., profile, bounds=bounds, thickness=thickness)
                    result = resize_outer_magnets(source, recipe)
                    self.assertAlmostEqual(result["summary"]["yoke"]["range_remaining_yoke_mm"], 3.)
                    recipe["yoke"]["thickness_mm"] -= .1
                    with self.assertRaisesRegex(YokeFitError, "指定したヨーク厚み"):
                        resize_outer_magnets(source, recipe)

    def test_negative_support_does_not_fill_axial_slots(self):
        source = self.repo.load_case(SLIT)
        for profile in ("straight", "circular"):
            with self.subTest(profile=profile):
                result = resize_outer_magnets(source, inputs(source, -20., profile, thickness=14.))
                parts = steel(result["project"])["geometry"]["parts"]
                base = next(p for p in parts if p["name"] == "_fit_base")
                self.assertAlmostEqual(max(z for x, z in base["vertices_mm"]), -11.)
                self.assertAlmostEqual(min(z for x, z in base["vertices_mm"]), -14.)
                with self.assertRaisesRegex(YokeFitError, "スリット"):
                    resize_outer_magnets(source, inputs(source, -20., profile, thickness=13.))


if __name__ == "__main__":
    unittest.main()
