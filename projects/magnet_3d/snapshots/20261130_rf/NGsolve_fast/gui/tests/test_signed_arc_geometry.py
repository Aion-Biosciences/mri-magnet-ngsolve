"""Signed circular supports: exact extents and CAD volume, without FEM."""
import math
import unittest

from magnet_gui.geometry import GeometryError, _occ_solid, _remaining_yoke, geometry_bounds
from magnet_gui.schema import validate_project
from test_array_recipe import base_project


def arc(angle=-30., side=1, thickness=8.):
    return dict(kind="arc_support", radius_mm=20., thickness_mm=thickness,
                alpha_rad=math.radians(angle), side=side, pivot_x_mm=15.*side,
                z_offset_mm=2.5, y_interval_mm=[-4., 6.])


class SignedArcGeometryTests(unittest.TestCase):
    def test_bounds_include_negative_angle_top_and_zero_angle_bulge(self):
        for side in (-1, 1):
            for thickness in (8., 25.):
                with self.subTest(side=side, thickness=thickness):
                    bounds = geometry_bounds(arc(side=side, thickness=thickness))
                    self.assertEqual(bounds[0][0], -35. if side == -1 else 15.)
                    self.assertEqual(bounds[1][0], -15. if side == -1 else 35.)
                    self.assertAlmostEqual(bounds[1][2], 12.5)
                    self.assertEqual(bounds[0][2], 2.5-min(thickness, 20.))
                    self.assertEqual([bounds[0][1], bounds[1][1]], [-4., 6.])

    def test_signed_schema_and_open_minus_ninety_limit(self):
        p = base_project()
        for angle in (-89.999, -30., 0., 20.):
            p["bodies"][0]["geometry"] = arc(angle)
            self.assertEqual(validate_project(p), [])
        for angle in (-90., -100., 90., math.degrees(math.asin(.4))):
            p["bodies"][0]["geometry"] = arc(angle)
            self.assertTrue(validate_project(p))
            with self.assertRaises(GeometryError):
                geometry_bounds(p["bodies"][0]["geometry"])

    def test_inward_legacy_residual_uses_support_root(self):
        p = base_project()
        p["bodies"][0]["geometry"] = arc(-30.)
        self.assertEqual(_remaining_yoke(p), (8., "current_arc_support_geometry"))
        p["bodies"][0]["geometry"] = arc(20.)
        self.assertAlmostEqual(_remaining_yoke(p)[0], 8.-20.*math.sin(math.radians(20.)))

    def test_exact_cad_arc_volume_matches_analytic_sector_on_both_sides(self):
        from netgen import occ
        for side in (-1, 1):
            for angle in (-80., -30., 0., 20.):
                for thickness in (8., 25.):
                    with self.subTest(side=side, angle=angle, thickness=thickness):
                        g = arc(angle, side, thickness)
                        beta = math.asin(min(1., thickness/20.))
                        area = .5*20.**2*(beta-math.radians(angle))
                        if thickness < 20.:
                            area += .5*thickness*math.sqrt(20.**2-thickness**2)
                        self.assertAlmostEqual(abs(_occ_solid(g, occ).mass), area*10., places=7)


if __name__ == "__main__":
    unittest.main()
