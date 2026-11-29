"""Analytic native-file round trips and rejection checks; no PDE solve."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np

from magnet_gui.native_field_reader import NativeFieldReader, MU0
from magnet_gui.result_bundle import sha_file
from magnet_gui.schema import SCHEMA_VERSION, UNITS, project_digest, validate_project


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, allow_nan=False), encoding='utf-8')


def make_native_fixture(run):
    import ngsolve as ng
    from netgen.occ import Box, Pnt, Glue, OCCGeometry
    # Two tiny linear CAD boxes. Interpolate a known polynomial directly into
    # H1; there is no weak-form assembly, linear solve or nonlinear iteration.
    air = Box(Pnt(0,0,0), Pnt(1,1,1)).mat('air_roi')
    steel = Box(Pnt(1,0,0), Pnt(2,1,1)).mat('steel')
    mesh = ng.Mesh(OCCGeometry(Glue([air,steel])).GenerateMesh(maxh=1))
    space = ng.H1(mesh,order=2,dirichlet='outer')
    phi = ng.GridFunction(space)
    phi.Set(2*ng.x-3*ng.y+ng.z**2)
    project = dict(schema_version=SCHEMA_VERSION, units=copy.deepcopy(UNITS), name='Analytic fixture', revision=0,
        bodies=[dict(id='steel',name='Test steel',role='yoke',
                     geometry=dict(kind='prism',vertices_mm=[[1000,0],[2000,0],[2000,1000],[1000,1000]], y_interval_mm=[0,1000]))],
        design_variables=[], contacts=[], objective={}, constraints=dict(minimum_gap_mm=0.,minimum_yoke_mm=0.,mean_floor_T=0.),
        roi=dict(shape='ellipsoid',center_mm=[500,500,500],full_dimensions_mm=[500,500,500]),
        numerics=dict(order=2,curve_order=1,numerical_accuracy={'Newton_relative':1e-12}))
    assert not validate_project(project), validate_project(project)
    cfg = dict(magnets={},ROI=dict(center_xyz_mm=[500,500,500]))
    result = dict(complete=True,nonlinear_relative_residual=0.,order=2)
    output=run/'output'; state=output/'field_state'; state.mkdir(parents=True)
    mesh.ngmesh.Save(str(state/'mesh.vol')); phi.Save(str(state/'potential.sol'))
    verification=dict(status='passed',coefficients_exact=True,ndof=space.ndof)
    metadata=dict(format='magnet-native-field/1.0',representation='full_3d_scalar_potential_H1',
        native_field_complete=True,mesh_coordinates='m',B_units='T',verification=verification,
        project_sha256=project_digest(project),cfg_sha256=project_digest(cfg),nonlinear_relative_residual=0.,
        space=dict(type='H1',order=2,dirichlet='outer',ndof=space.ndof),curve_order=mesh.GetCurveOrder())
    for path,data in ((state/'project.json',project),(output/'project.json',project),(state/'case3d.json',cfg),
                      (state/'result.json',result),(state/'metadata.json',metadata),
                      (output/'gui_result.json',dict(result=result)),(run/'worker_status.json',dict(status='completed'))):
        write_json(path,data)
    manifest=dict(format='magnet-field-export/1.0',complete=True,verification=verification,
        project_sha256=project_digest(project),cfg_sha256=project_digest(cfg),ndof=space.ndof,order=2,
        curve_order=mesh.GetCurveOrder(),files=[dict(path=p.relative_to(run).as_posix(),sha256=sha_file(p),bytes=p.stat().st_size)
                                                for p in sorted(state.iterdir())])
    write_json(output/'field_manifest.json',manifest)


class NativeFieldReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source_tmp = tempfile.TemporaryDirectory(prefix='native-reader-source-')
        cls.source = Path(cls.source_tmp.name)
        make_native_fixture(cls.source)

    @classmethod
    def tearDownClass(cls):
        cls.source_tmp.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='native-reader-test-')
        self.addCleanup(self.temporary.cleanup)
        self.run = Path(self.temporary.name)/'analytic'
        shutil.copytree(self.source,self.run)

    def hashes(self):
        return {p.relative_to(self.run).as_posix():sha_file(p) for p in self.run.rglob('*') if p.is_file()}

    def test_exact_polynomial_gradient_mm_to_m_and_source_preservation(self):
        before=self.hashes()
        points=np.array([[250.,400.,500.],[600.,200.,700.],[100.,300.,150.]])
        expected=-MU0*np.column_stack([np.full(3,2.),np.full(3,-3.),2*points[:,2]*.001])
        with NativeFieldReader(self.run) as reader:
            np.testing.assert_allclose(reader.evaluate_air(points),expected,rtol=1e-12,atol=1e-18)
            self.assertEqual(reader.evaluate_air(np.empty((0,3))).shape,(0,3))
            self.assertEqual(reader.provenance['new_FEM_solves'],0)
            self.assertFalse(reader.provenance['remeshed'])
        self.assertEqual(self.hashes(),before)
        with self.assertRaisesRegex(ValueError,'閉じ'):
            reader.evaluate_air(points)

    def test_rejects_nonfinite_outside_domain_and_solid_points(self):
        with NativeFieldReader(self.run) as reader:
            for points in ([1,2,3],[[0,0,float('nan')]],[[4000,500,500]],[[1500,500,500]]):
                with self.subTest(points=points),self.assertRaises(ValueError):
                    reader.evaluate_air(points)

    def test_native_hash_corruption_is_rejected_before_loading(self):
        path=self.run/'output/field_state/potential.sol'
        original=path.read_bytes(); path.write_bytes(b'X'+original[1:])
        with self.assertRaisesRegex(ValueError,'ハッシュ'):
            NativeFieldReader(self.run)

    def test_unconverged_and_mismatched_display_project_are_rejected(self):
        write_json(self.run/'worker_status.json',dict(status='failed'))
        with self.assertRaisesRegex(ValueError,'完了場'):
            NativeFieldReader(self.run)
        write_json(self.run/'worker_status.json',dict(status='completed'))
        path=self.run/'output/project.json'
        value=json.loads(path.read_text(encoding='utf-8')); value['roi']['center_mm'][0]+=1
        write_json(path,value)
        with self.assertRaisesRegex(ValueError,'条件が一致'):
            NativeFieldReader(self.run)

    def test_no_bundled_source_import_needed(self):
        malicious=self.run/'code/forward3d.py'; malicious.parent.mkdir()
        malicious.write_text("raise RuntimeError('DO NOT EXECUTE BUNDLED CODE')",encoding='utf-8')
        with NativeFieldReader(self.run) as reader:
            self.assertEqual(reader.evaluate_air([[500,500,500]]).shape,(1,3))


if __name__=='__main__':
    unittest.main()
