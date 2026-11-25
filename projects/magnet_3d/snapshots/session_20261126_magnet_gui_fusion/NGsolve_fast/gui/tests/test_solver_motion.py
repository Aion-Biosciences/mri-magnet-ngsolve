"""Geometry-only sensitivity checks; never generate or solve a FEM field."""
import copy
import math
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from magnet_gui.outer_magnets import describe_outer_magnets, resize_outer_magnets
from magnet_gui.repository import Repository
from magnet_gui.solver_adapter import active_variables, candidate_project
from magnet_gui.solver_motion import (GeometryMotion, GeometrySensitivity, NonDifferentiableGeometry,
                                     map_primitive, _probe_points, _surface_normals)
from solver_smoke_project import smoke_project, curved_smoke_project

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"


class MotionTests(unittest.TestCase):
    def test_polygon_map_reproduces_affine_transform_inside_and_on_boundary(self):
        base = dict(kind="prism", vertices_mm=[[-2.,-1.],[2.,-1.],[2.,1.],[-2.,1.]], y_interval_mm=[-3.,3.])
        matrix = np.array([[.8,-.3],[.4,1.1]])
        shift = np.array([3.,-2.])
        target = dict(kind="prism", vertices_mm=(np.asarray(base["vertices_mm"])@matrix.T+shift).tolist(), y_interval_mm=[-4.,8.])
        points = np.array([[0.,0.,0.],[-2.,3.,-1.],[1.,-3.,1.],[.7,1.,-.4]])
        mapped = map_primitive(base,target,points)
        np.testing.assert_allclose(mapped[:,[0,2]],points[:,[0,2]]@matrix.T+shift,atol=1e-13)
        np.testing.assert_allclose(mapped[:,1],2*points[:,1]+2,atol=1e-13)

    def test_circular_support_top_rotates_and_outer_arc_remains_circular(self):
        base=dict(kind="arc_support",side=1,pivot_x_mm=10.,z_offset_mm=2.,radius_mm=20.,
                  thickness_mm=12.,alpha_rad=.2,y_interval_mm=[-5.,5.])
        target={**base,"alpha_rad":.21}
        theta=np.linspace(.2,math.asin(.6),11)
        points=np.stack((10+20*np.cos(theta),np.zeros(len(theta)),2-20*np.sin(theta)),axis=1)
        mapped=map_primitive(base,target,points)
        np.testing.assert_allclose(np.hypot(mapped[:,0]-10,mapped[:,2]-2),20.,atol=1e-12)
        np.testing.assert_allclose(mapped[0],[10+20*math.cos(.21),0,2-20*math.sin(.21)],atol=1e-12)
        np.testing.assert_allclose(mapped[-1],points[-1],atol=1e-12)
        base_left={**base,"side":-1,"pivot_x_mm":-10.}
        target_left={**target,"side":-1,"pivot_x_mm":-10.}
        mirrored=points.copy();mirrored[:,0]*=-1
        answer=map_primitive(base_left,target_left,mirrored)
        mapped[:,0]*=-1
        np.testing.assert_allclose(answer,mapped,atol=1e-12)

    def test_inner_velocity_and_br_match_rigid_rotation_and_do_not_mutate(self):
        p=smoke_project();original=copy.deepcopy(p)
        s=GeometrySensitivity(p,[0.])
        for name,sign in (("inner_smoke_L",1),("inner_smoke_R",-1)):
            points=_probe_points(s.bodies[name]["geometry"])
            center=np.array([-4. if sign==1 else 4.,4.])
            delta=points[:,[0,2]]-center
            expected=np.stack((-sign*delta[:,1],np.zeros(len(points)),sign*delta[:,0]),axis=1)
            np.testing.assert_allclose(s.values(0,name,points),expected,atol=3e-8)
            np.testing.assert_allclose(s.dbr(0)[name],[0.,0.,-sign*1.2],atol=1e-9)
        self.assertEqual(p,original)
        self.assertEqual(s.diagnostics[0]["perturbed_FEM_solves"],0)

    def test_fixed_cylinder_shape_has_zero_velocity_but_nonzero_br_derivative(self):
        p=curved_smoke_project();s=GeometrySensitivity(p,[0.])
        name="inner_smoke_R"
        points=_probe_points(s.bodies[name]["geometry"])
        np.testing.assert_allclose(s.values(0,name,points),0.,atol=1e-8)
        self.assertGreater(np.linalg.norm(s.dbr(0)[name]),1.)
        self.assertEqual(s.column(0)["moving_curved_bodies"],[])

    def test_curved_motion_gate_is_column_specific_and_preserves_fixed_curved_models(self):
        from adjoint_test_projects import outer_circular_project
        p=outer_circular_project()
        q=[v["initial_rad"] for v in active_variables(p)]
        motion=GeometryMotion.__new__(GeometryMotion)
        motion.sensitivity=GeometrySensitivity(p,q)
        motion.diagnostics=motion.sensitivity.diagnostics
        motion.fallback_columns=motion.sensitivity.fallback_columns
        motion.allow_curved_motion=False
        self.assertEqual(motion.check_column(0)["moving_curved_bodies"],[])
        with self.assertRaisesRegex(NonDifferentiableGeometry,"この変数だけ有限差分"):
            motion.check_column(1)
        self.assertEqual(motion.fallback_columns,[1])
        self.assertEqual(motion.diagnostics[0]["status"],"available")
        motion.allow_curved_motion=True
        self.assertEqual(motion.check_column(1)["moving_curved_bodies"],["steel"])

    def test_bound_uses_second_order_one_sided_geometry_difference(self):
        p=smoke_project();s=GeometrySensitivity(p,[math.radians(10.)])
        s.column(0)
        self.assertEqual(s.diagnostics[0]["geometry_stencil"],"one_sided_second_order_geometry_difference")
        self.assertLess(s.diagnostics[0]["stencil_max_scaled_difference"],1e-7)

    def test_nonsmooth_generator_is_reported_not_averaged(self):
        p=smoke_project()
        def kink(project,q):
            result=candidate_project(project,q)
            g=result["bodies"][1]["geometry"]
            g["vertices_mm"]=[[x+abs(q[0]),z] for x,z in g["vertices_mm"]]
            return result
        with patch("magnet_gui.solver_motion.candidate_project",side_effect=kink):
            s=GeometrySensitivity(p,[0.])
            with self.assertRaisesRegex(NonDifferentiableGeometry,"左右微分"):
                s.column(0)
        self.assertEqual(s.fallback_columns,[0])
        self.assertEqual(s.diagnostics[0]["status"],"finite_difference_required")

    def test_circular_yoke_follows_outer_pivot_with_contact_normal_agreement(self):
        p=Repository(ROOT).load_case(CASE)
        recipe=describe_outer_magnets(p)["recipe"]
        recipe["anchor_mode"]="inner_bottom_edge"
        recipe["yoke"].update(mode="follow",profile="circular",thickness_mode="specified",thickness_mm=20.,support_margin_mm=0.)
        for group in recipe["groups"]:
            group["angle"]=dict(mode="optimize",initial_deg=16.,min_deg=5.,max_deg=30.)
        p=resize_outer_magnets(p,recipe)["project"]
        variables=active_variables(p)
        j=next(i for i,v in enumerate(variables) if v["motion"]=="outer_support_and_yoke")
        s=GeometrySensitivity(p,[v["initial_rad"] for v in variables])
        s.column(j)
        for name in variables[j]["body_ids"]:
            g=s.bodies[name]["geometry"]
            vertices=np.asarray(g["vertices_mm"])
            # The nearest two vertices to the support pivot form the bottom
            # edge; select the edge whose midpoint is lowest in Z.
            ends=min(zip(vertices,np.roll(vertices,-1,axis=0)),key=lambda pair:(pair[0][1]+pair[1][1])/2)
            points=np.array([[*( (ends[0]+ends[1])/2 )]])
            xyz=np.array([[points[0,0],sum(g["y_interval_mm"])/2,points[0,1]]])
            velocity=s.values(j,name,xyz)
            matrix,rhs,count=s.normal_system(j,"steel",xyz)
            self.assertTrue(np.all(count>0))
            np.testing.assert_allclose(np.einsum("nij,nj->ni",matrix,velocity),rhs,atol=3e-5)


if __name__=="__main__":
    unittest.main()
