"""CAD-only top-coating checks; no mesh or numerical worker is started."""
import unittest
import numpy as np
from magnet_gui.rf_surface_regions import (build_top_coated_body,planar_surface_normal,
                                           classify_planar_upward_faces)


class SurfaceRegionTests(unittest.TestCase):
    def setUp(self):
        from netgen import occ
        self.occ=occ

    def box(self):
        o=self.occ
        return o.Box(o.Pnt(0,0,0),o.Pnt(.004,.004,.002))

    def test_horizontal_top_normal_thickness_and_air_side_names(self):
        o=self.occ;solid=self.box();thickness=35e-6
        finished,patches,metadata=build_top_coated_body(solid,thickness,'metal_0')
        self.assertEqual(len(metadata['selected_faces']),1)
        self.assertLess(abs(metadata['finished_top_z_m']-(.002+thickness)),2e-7)
        self.assertAlmostEqual(metadata['finished_top_z_m']-metadata['base_bounds_m'][1][2],thickness,places=12)
        self.assertAlmostEqual(metadata['coating_volume_m3']/(.004*.004*thickness),1.,places=9)
        air=o.Box(o.Pnt(-.01,-.01,-.01),o.Pnt(.01,.01,.01))-finished
        copper=[face for face in air.faces if face.name=='metal_0_top']
        self.assertEqual(len(copper),5)  # cap plus four actual thin lateral edges
        self.assertTrue(any(abs(face.center[2]-(.002+thickness/2))<1e-9 for face in copper))
        self.assertTrue(any(face.name=='metal_0_base' for face in air.faces))
        self.assertEqual(patches[0]['additional_cu_m'],0.)

    def test_tilted_faces_are_selected_by_outward_normal_not_maximum_z(self):
        o=self.occ
        tilted=self.box().Rotate(o.Axis(o.Pnt(0,0,0),o.Y),30)
        finished,patches,metadata=build_top_coated_body(tilted,35e-6,'metal_1')
        normals=np.asarray([row['outward_normal'] for row in metadata['selected_faces']])
        self.assertEqual(len(normals),2)
        self.assertTrue(np.all(normals[:,2]>0))
        self.assertTrue(np.any(abs(normals[:,0])>.1))
        expected=sum(row['area_m2']*35e-6 for row in metadata['selected_faces'])
        self.assertAlmostEqual(metadata['coating_volume_m3']/expected,1.,places=8)

    def test_touching_assembly_masks_contact_footprint(self):
        o=self.occ
        upper=o.Box(o.Pnt(0,0,.002),o.Pnt(.002,.004,.004))
        finished,patches,metadata=build_top_coated_body(self.box(),35e-6,'metal_2',occlusion=upper)
        self.assertAlmostEqual(metadata['masked_contact_area_m2'],.002*.004,places=14)
        self.assertAlmostEqual(metadata['coating_volume_m3']/(.002*.004*35e-6),1.,places=8)
        self.assertLess(float((finished*upper).mass),1e-20)

    def test_nonplanar_top_is_rejected_and_fully_masked_top_has_no_deposition(self):
        o=self.occ;sphere=o.Sphere(o.Pnt(0,0,0),.002)
        with self.assertRaises(ValueError):
            planar_surface_normal(sphere.faces[0])
        with self.assertRaisesRegex(ValueError,'curved'):
            build_top_coated_body(sphere,35e-6,'metal_3')
        upper=o.Box(o.Pnt(0,0,.002),o.Pnt(.004,.004,.004))
        finished,patches,metadata=build_top_coated_body(self.box(),35e-6,'metal_3',occlusion=upper)
        self.assertFalse(metadata['coating_applied'])
        self.assertEqual(metadata['coating_volume_m3'],0.)
        self.assertEqual(len(patches),1)

    def test_invalid_tag_and_sub_tolerance_thickness_reject_before_boolean(self):
        for thickness,tag in ((0.,'metal_0'),(1e-9,'metal_0'),(35e-6,'bad|tag')):
            with self.subTest(thickness=thickness,tag=tag),self.assertRaises(ValueError):
                build_top_coated_body(self.box(),thickness,tag)
