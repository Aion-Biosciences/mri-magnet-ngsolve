"""ROI export uses the objective quadrature and an existing field, without FEM."""
import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from magnet_gui import solver_output as output
from magnet_gui.solver_adapter import roi_points
from test_solver_output import FakeMesh,FakePhi,project


class RoiSampleExportTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix="magnet_roi_export_")
        self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)
        self.run=self.root/"runs"/"roi_export"
        self.run.mkdir(parents=True)
        (self.run/"prepared.json").write_text("{}",encoding="utf-8")
        self.project=project()
        self.cfg={"ROI":{"shape":"ellipsoid","center_xyz_mm":[1.,2.,20.],
                         "full_dimensions_xyz_mm":[8.,6.,4.],"volume_quadrature":[3,4,8]}}
        self.result={"complete":True,"order":4,"DOF":64,"nonlinear_relative_residual":1e-14,
                     "metrics":{"mean_mT":999.}}
        workspace=patch.object(output,"WORKSPACE",self.root)
        workspace.start()
        self.addCleanup(workspace.stop)
        verification=patch.object(output,"_verify_native_state",return_value={"status":"passed","ndof":64,"solved":False})
        verification.start()
        self.addCleanup(verification.stop)

    @staticmethod
    def field(points):
        # Nonconstant in all three dimensions; section samples cannot replace it.
        return np.column_stack((.1+points[:,0]*.001,.2+points[:,1]*.002,.3+points[:,2]*.003))

    def export(self,evaluator=None):
        return output.export_result(self.run,self.project,FakeMesh(),FakePhi(),self.cfg,self.result,
                                    field_evaluator=evaluator or self.field)

    def test_volume_quadrature_preserves_exact_points_weights_and_existing_field(self):
        original_cfg=copy.deepcopy(self.cfg)
        expected_points,expected_weights=roi_points(self.cfg)
        calls=[]
        def evaluator(points):
            calls.append(points.copy())
            return self.field(points)
        with patch.object(output,"_run_runtime",side_effect=AssertionError("must reuse supplied field")):
            manifest=self.export(evaluator)
        self.assertEqual(self.cfg,original_cfg)
        with np.load(self.run/"output/roi_samples.npz",allow_pickle=False) as saved:
            self.assertEqual(set(saved.files),{"points_mm","B_T","weights"})
            np.testing.assert_array_equal(saved["points_mm"],expected_points)
            np.testing.assert_array_equal(saved["weights"],expected_weights)
            np.testing.assert_array_equal(saved["B_T"],self.field(expected_points))
            self.assertEqual(saved["B_T"].dtype,np.dtype("float64"))
            self.assertAlmostEqual(saved["weights"].sum(),4*math.pi/3*4*3*2,places=12)
            np.testing.assert_allclose(saved["weights"]@saved["points_mm"]/saved["weights"].sum(),[1.,2.,20.])
        # Five existing display samplings and exactly one extra quadrature query.
        self.assertEqual(len(calls),6)
        np.testing.assert_array_equal(calls[-1],expected_points)
        sampling=manifest["sampling"]["roi_quadrature"]
        self.assertEqual(sampling["measure"],"volume")
        self.assertEqual(sampling["weights_units"],"mm^3")
        self.assertEqual(sampling["points"],96)
        self.assertEqual(sampling["quadrature"],[3,4,8])
        entry=next(entry for entry in manifest["files"] if entry["path"]==sampling["file"])
        self.assertEqual(entry["sha256"],output._sha_file(self.run/sampling["file"]))
        self.assertIn("roi_samples.npz",output.EXPORT_FILES)
        self.assertEqual(json.loads((self.run/"output/final_metrics.json").read_text()),self.result["metrics"])

    def test_planar_roi_remains_normalized_physical_area_not_invented_volume(self):
        self.project["roi"].update(shape="ellipse",full_dimensions_mm=[8.,0.,4.])
        self.cfg["ROI"]={"shape":"ellipse","center_xyz_mm":[1.,2.,20.],
                         "full_dimensions_xyz_mm":[8.,0.,4.],
                         "quadrature":{"radial_squared_Gauss":3,"azimuth_uniform":8}}
        manifest=self.export()
        expected_points,expected_weights=roi_points(self.cfg)
        with np.load(self.run/"output/roi_samples.npz",allow_pickle=False) as saved:
            np.testing.assert_array_equal(saved["points_mm"],expected_points)
            np.testing.assert_array_equal(saved["weights"],expected_weights)
            np.testing.assert_array_equal(saved["points_mm"][:,1],np.full(24,2.))
            self.assertAlmostEqual(saved["weights"].sum(),1.)
        metadata=manifest["sampling"]["roi_quadrature"]
        self.assertEqual((metadata["measure"],metadata["weights_units"]),("area","1"))

    def test_missing_mismatched_or_invalid_solver_quadrature_is_not_replaced(self):
        good=copy.deepcopy(self.cfg)
        malformed=[{}, {"ROI":{**good["ROI"],"center_xyz_mm":[0.,0.,0.]}},
                   {"ROI":{**good["ROI"],"volume_quadrature":[3,True,8]}},
                   {"ROI":{**good["ROI"],"volume_quadrature":[3,4]}}]
        for cfg in malformed:
            self.cfg=cfg
            with self.subTest(cfg=cfg),self.assertRaisesRegex(ValueError,"ROI"):
                self.export(lambda points:self.fail("invalid quadrature must fail before sampling"))
        self.assertFalse((self.run/"output").exists())

    def test_nonfinite_quadrature_field_prevents_publication(self):
        expected,_=roi_points(self.cfg)
        def evaluator(points):
            return np.full_like(points,np.nan) if np.array_equal(points,expected) else self.field(points)
        with self.assertRaisesRegex(ValueError,"nonfinite"):
            self.export(evaluator)
        self.assertFalse((self.run/"output").exists())

    def test_invalid_quadrature_weights_are_rejected_without_silent_dropping(self):
        points,weights=roi_points(self.cfg)
        for bad_value in (-1.,0.,float("nan")):
            invalid=weights.copy()
            invalid[0]=bad_value
            with self.subTest(weight=bad_value),patch.object(output,"roi_points",return_value=(points,invalid)):
                with self.assertRaisesRegex(ValueError,"weights"):
                    self.export(lambda points:self.fail("invalid weights must fail before sampling"))
        self.assertFalse((self.run/"output").exists())


if __name__=="__main__":
    unittest.main()
