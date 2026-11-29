"""Small deterministic exporter tests; no mesh generation, assembly, or solve."""
import copy
import csv
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from magnet_gui import solver_output as output
from magnet_gui.field_data import list_fields,load_field


def project():
    return dict(roi=dict(shape="ellipsoid",center_mm=[1.,2.,20.],full_dimensions_mm=[8.,6.,4.]),
        bodies=[dict(id="steel",role="yoke",geometry=dict(kind="prism",vertices_mm=[[-5.,-5.],[5.,-5.],[5.,0.],[-5.,0.]],y_interval_mm=[-4.,4.]))],
        materials=[dict(id="steel",kind="ferromagnetic",law="saved-law")],
        numerics=dict(order=4,extent_mm=100.,curve_order=7,numerical_accuracy={"Newton_relative":1e-12}),
        constraints=dict(minimum_yoke_mm=3.),metadata={"source":"immutable"})


def analytic(points_mm):
    result=np.zeros_like(points_mm)
    result[:,2]=2.+.25*points_mm[:,2]*.001
    return result


class FakeMesh:
    def __init__(self):
        self.ngmesh=self
    def GetCurveOrder(self):
        return 7
    def Save(self,path):
        Path(path).write_bytes(b"fake-native-mesh-with-curvedelements")


class FakePhi:
    def __init__(self):
        self.space=SimpleNamespace(ndof=64)
    def Save(self,path):
        Path(path).write_bytes(bytes(64*8))


class SolverOutputTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix="magnet_export_test_")
        self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)
        self.run=self.root/"runs"/"test_job"
        self.run.mkdir(parents=True)
        (self.run/"prepared.json").write_text('{"test":true}',encoding="utf-8")
        self.p=project()
        self.cfg={"magnets":{},"mur":1.05,"layout":{"solids":[]},
                  "ROI":{"shape":"ellipsoid","center_xyz_mm":[1.,2.,20.],
                         "full_dimensions_xyz_mm":[8.,6.,4.],"volume_quadrature":[3,4,8]}}
        self.result=dict(complete=True,order=4,DOF=64,nonlinear_relative_residual=1e-14,
                         metrics={"J":.001,"mean_mT":2000.},material_inverse={"law":"saved-law"})
        self.mesh,self.phi=FakeMesh(),FakePhi()
        self.workspace=patch.object(output,"WORKSPACE",self.root)
        self.workspace.start()
        self.addCleanup(self.workspace.stop)
        self.verify=patch.object(output,"_verify_native_state",return_value=dict(status="passed",ndof=64,coefficients_exact=True,solved=False))
        self.verifier=self.verify.start()
        self.addCleanup(self.verify.stop)

    def export(self,**kwargs):
        return output.export_result(self.run,self.p,self.mesh,self.phi,self.cfg,self.result,
                                    field_evaluator=kwargs.get("evaluator",analytic))

    def test_grids_units_axis_gradient_and_viewer_formats(self):
        before=copy.deepcopy(self.p)
        manifest=self.export()
        self.assertEqual(self.p,before)
        self.assertEqual(manifest["project_sha256"],output.snapshot_sha256(self.p))
        self.assertEqual(manifest["cfg_sha256"],output.snapshot_sha256(self.cfg))
        self.assertEqual(manifest["ndof"],64)
        self.assertFalse(manifest["sampling"]["dense_3d_exported"])
        self.assertTrue(manifest["sampling"]["native_full_3d_retained"])
        with np.load(self.run/"output/full_field.npz",allow_pickle=False) as grid:
            self.assertEqual(grid["B_T"].shape,(301,301,3))
            self.assertEqual(grid["B_T"].dtype,np.dtype("float64"))
            np.testing.assert_allclose(grid["B_T"][:,:,2],np.broadcast_to(2.+.25*grid["z_mm"][:,None]*.001,(301,301)))
        fields=list_fields(self.root,self.run,"test_job")
        self.assertEqual({field["id"] for field in fields},{"full_xz","roi_xz","roi_yz","roi_xy"})
        for field_id in ("full_xz","roi_xz","roi_yz","roi_xy"):
            loaded=load_field(self.root,self.run,"test_job",field_id)
            self.assertEqual(loaded["units"]["field"],"T")
        with (self.run/"output/center_axis.csv").open(newline="") as stream:
            rows=list(csv.DictReader(stream))
        self.assertEqual(len(rows),601)
        np.testing.assert_allclose([float(r["gradient_T_m"]) for r in rows],.25,rtol=1e-8,atol=1e-8)
        self.assertEqual(json.loads((self.run/"output/final_metrics.json").read_text()),self.result["metrics"])

    def test_roi_planes_and_masks_keep_shifted_center_and_planar_measure(self):
        coords=output.sampling_coordinates(self.p)
        center=np.array(self.p["roi"]["center_mm"])
        for plane,(iu,iv,fix) in output.PLANES.items():
            points,mask=coords["sections"][plane]
            np.testing.assert_allclose(points[:,:,fix],center[fix])
            np.testing.assert_allclose(points[50,50],center)
            self.assertTrue(mask[50,50])
            self.assertFalse(mask[0,0])
        self.p["roi"].update(shape="ellipse",full_dimensions_mm=[8.,0.,4.])
        coords=output.sampling_coordinates(self.p)
        self.assertEqual(np.count_nonzero(coords["sections"]["xy"][1]),101)
        self.assertEqual(np.count_nonzero(coords["sections"]["yz"][1]),101)
        self.assertGreater(np.count_nonzero(coords["sections"]["xz"][1]),7000)
        # Every view is a nondegenerate rectilinear grid, even for planar ROI.
        for name,(iu,iv,fix) in output.PLANES.items():
            points,_=coords["sections"][name]
            self.assertGreater(np.ptp(points[:,:,iu]),0.)
            self.assertGreater(np.ptp(points[:,:,iv]),0.)

    def test_native_manifest_has_exact_snapshot_and_payload_hashes(self):
        manifest=self.export()
        state=self.run/"output/field_state"
        self.assertEqual(json.loads((state/"project.json").read_text()),self.p)
        self.assertEqual(json.loads((state/"case3d.json").read_text()),self.cfg)
        metadata=json.loads((state/"metadata.json").read_text())
        self.assertEqual(metadata["curve_order"],7)
        self.assertTrue(metadata["reload_without_Curve"])
        self.assertEqual(metadata["space"],dict(type="H1",order=4,dirichlet="outer",ndof=64))
        self.assertEqual(metadata["materials"],self.p["materials"])
        self.assertFalse(metadata["verification"]["solved"])
        for entry in manifest["files"]:
            file=self.run/entry["path"]
            self.assertEqual(file.stat().st_size,entry["bytes"])
            self.assertEqual(output._sha_file(file),entry["sha256"])
        self.assertEqual(manifest["total_bytes"],sum(f["bytes"] for f in manifest["files"]))
        self.assertEqual(manifest["native_3d_bytes"],len(b"fake-native-mesh-with-curvedelements")+64*8)
        self.verifier.assert_called_once()

    def test_existing_outputs_are_never_overwritten(self):
        self.export()
        target=self.run/"output/final_metrics.json"
        target.write_text("retained",encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(target.read_text(),"retained")

    def test_unconverged_fields_never_reach_sampling_or_files(self):
        for update in ({"complete":False},{"nonlinear_relative_residual":1e-12},
                       {"nonlinear_relative_residual":float("nan")},{"nonlinear_relative_residual":True}):
            self.result.update(dict(complete=True,nonlinear_relative_residual=1e-14))
            self.result.update(update)
            with self.subTest(update=update),self.assertRaisesRegex(ValueError,"converged"):
                self.export(evaluator=lambda p: self.fail("unconverged field was sampled"))
        self.assertFalse((self.run/"output").exists())

    def test_nonfinite_sampling_and_failed_roundtrip_do_not_publish_partial_field(self):
        with self.assertRaisesRegex(ValueError,"nonfinite"):
            self.export(evaluator=lambda points: np.full_like(points,np.nan))
        self.assertFalse((self.run/"output").exists())
        self.verifier.return_value={"status":"failed","ndof":64}
        with self.assertRaisesRegex(ValueError,"verification"):
            self.export()
        self.assertEqual(list((self.run/"output").iterdir()),[])
        self.assertEqual(list(self.run.glob(".field-export-*")),[])

    def test_prepared_marker_and_snapshot_package_location(self):
        (self.run/"prepared.json").unlink()
        with self.assertRaisesRegex(ValueError,"prepared"):
            self.export()
        (self.run/"prepared.json").write_text("{}",encoding="utf-8")
        # Worker imports from run/gui/magnet_gui instead of the main package.
        with patch.object(output,"WORKSPACE",self.run):
            self.assertTrue(self.export()["complete"])

    def test_domain_guard_and_exact_dense_capacity_estimates(self):
        self.p["roi"]["center_mm"][2]=101.
        with self.assertRaisesRegex(ValueError,"domain"):
            output.sampling_coordinates(self.p)
        self.assertEqual(output.dense_field_bytes(101,4),12_363_612)
        self.assertEqual(output.dense_field_bytes(201,8),194_894_424)
        self.assertEqual(output.dense_field_bytes(301,8),654_501_624)
        self.assertEqual(output.dense_field_bytes(501,8),3_018_036_024)

    def test_d05_extent_alias_is_read_without_changing_the_source_snapshot(self):
        original_coordinates=output.sampling_coordinates(self.p)
        self.p["numerics"]["extent"]=self.p["numerics"].pop("extent_mm")
        original=copy.deepcopy(self.p)
        alias_coordinates=output.sampling_coordinates(self.p)
        np.testing.assert_array_equal(alias_coordinates["full_points_mm"],original_coordinates["full_points_mm"])
        manifest=self.export()
        self.assertEqual(self.p,original)
        saved=json.loads((self.run/"output/field_state/project.json").read_text())
        self.assertEqual(saved,original)
        self.assertNotIn("extent_mm",saved["numerics"])
        self.assertEqual(manifest["project_sha256"],output.snapshot_sha256(original))


if __name__=="__main__":
    unittest.main()
