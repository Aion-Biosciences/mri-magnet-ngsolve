"""Bounded benchmark input guards; numerical solves run only in prepared runs."""
import unittest
from magnet_gui.rf_boundary_benchmark import solve_coil_sphere


class BoundaryBenchmarkContract(unittest.TestCase):
    def test_invalid_geometries_and_materials_fail_before_meshing(self):
        for kwargs in ({'mode':'unknown'},{'conductivity_S_m':-1},{'mu_r_loss':-1},
                       {'domain_extent_m':.001},{'coil_radius_m':.0001},
                       {'coil_radius_m':.001,'coil_z_m':0},{'order':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                solve_coil_sphere(**kwargs)
