"""Small interpolated native DC fields; no assembly or field solve."""
import copy
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

import numpy as np

from magnet_gui.rf_bias_reader import RfBiasReader, SavedSteelInverse
from magnet_gui.native_field_reader import MU0
from magnet_gui.result_bundle import sha_file
from magnet_gui.schema import project_digest
from test_native_field_reader import make_native_fixture, write_json

ROOT=Path(__file__).resolve().parents[2]


def original_inverse():
    # Repository-owned DC law, never code from imported results.
    spec=importlib.util.spec_from_file_location('test_dc_material_inverse',ROOT/'template/code/material_inverse.py')
    module=importlib.util.module_from_spec(spec)
    saved_path=sys.path.copy()
    try:
        spec.loader.exec_module(module)
        return module.InverseSteel()
    finally:
        sys.path[:]=saved_path


def finish_fixture(run, inverse):
    import ngsolve as ng
    from netgen.occ import Box,Pnt,Glue,OCCGeometry
    state=run/'output/field_state'
    import json
    read=lambda path:json.loads(path.read_text(encoding='utf-8'))
    project=read(state/'project.json')
    project['bodies'].append(dict(id='magnet',name='Test magnet',role='magnet',material_id='N35',
        geometry=dict(kind='prism',vertices_mm=[[2000,0],[3000,0],[3000,1000],[2000,1000]],y_interval_mm=[0,1000]),
        magnetization=dict(Br_T=[.12,.03,-.08],mu_r=1.05,mode='fixed')))
    cfg=read(state/'case3d.json');cfg.update(mur=1.05,magnets=dict(magnet=dict(Br_xyz_T=[.12,.03,-.08],mur=1.05)))
    shapes=[Box(Pnt(i,0,0),Pnt(i+1,1,1)).mat(name) for i,name in enumerate(('air_roi','steel','magnet'))]
    mesh=ng.Mesh(OCCGeometry(Glue(shapes)).GenerateMesh(maxh=1.))
    space=ng.H1(mesh,order=2,dirichlet='outer');phi=ng.GridFunction(space)
    phi.Set(2*ng.x-3*ng.y+ng.z**2)
    mesh.ngmesh.Save(str(state/'mesh.vol'));phi.Save(str(state/'potential.sol'))
    metadata=read(state/'metadata.json')
    metadata.update(project_sha256=project_digest(project),cfg_sha256=project_digest(cfg),
        material_inverse=copy.deepcopy(inverse.metadata))
    metadata['material_inverse']['native_inverse_table']=dict(H_A_m=inverse.h.tolist(),B_T=inverse.b.tolist(),dB_dH=inverse.sl.tolist())
    metadata['space']['ndof']=space.ndof
    for path,data in ((state/'project.json',project),(run/'output/project.json',project),(state/'case3d.json',cfg),(state/'metadata.json',metadata)):
        write_json(path,data)
    manifest=read(run/'output/field_manifest.json')
    manifest.update(project_sha256=project_digest(project),cfg_sha256=project_digest(cfg),ndof=space.ndof)
    manifest['files']=[dict(path=p.relative_to(run).as_posix(),sha256=sha_file(p),bytes=p.stat().st_size) for p in sorted(state.iterdir())]
    write_json(run/'output/field_manifest.json',manifest)


class RfBiasReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import ngsolve as ng
        ng.SetNumThreads(1)
        cls.temp=tempfile.TemporaryDirectory(prefix='rf-bias-')
        cls.fixture=Path(cls.temp.name)
        cls.inverse=original_inverse()
        make_native_fixture(cls.fixture)
        finish_fixture(cls.fixture,cls.inverse)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_full_material_h_b_reconstruction_matches_original_law_without_source_execution(self):
        before={str(p.relative_to(self.fixture)):sha_file(p) for p in self.fixture.rglob('*') if p.is_file()}
        points=np.array([[500,400,500],[1500,400,500],[2500,400,500.]])
        h=np.array([-2.,3.,-1.]);norm=np.sqrt(h@h+1e-16)
        with RfBiasReader(self.fixture) as reader:
            result=reader.evaluate(points)
            np.testing.assert_allclose(result['H_A_m'],np.tile(h,(3,1)),rtol=1e-12,atol=1e-12)
            np.testing.assert_allclose(result['B_T'][0],MU0*h,rtol=1e-12)
            np.testing.assert_allclose(result['B_T'][1],self.inverse.evaluate(norm)*h/norm,rtol=1e-12)
            np.testing.assert_allclose(result['B_T'][2],MU0*1.05*h+[.12,.03,-.08],rtol=1e-12)
            self.assertEqual(result['material'],['air_roi','steel','magnet'])
            self.assertFalse(reader.provenance['static_differential_tensor_is_rf_permeability'])
            self.assertFalse(reader.provenance['bundled_python_executed'])
            self.assertEqual(reader.provenance['new_FEM_solves'],0)
            with self.assertRaisesRegex(ValueError,'固体'):
                reader.evaluate_air(points)
        self.assertEqual(before,{str(p.relative_to(self.fixture)):sha_file(p) for p in self.fixture.rglob('*') if p.is_file()})

    def test_static_differential_tensor_matches_original_inverse_directional_derivative(self):
        with RfBiasReader(self.fixture) as reader:
            result=reader.evaluate([[1500,400,500.]])
        h=result['H_A_m'][0];j=result['static_dB_dH_H_m'][0];step=1e-4
        def field(v):
            norm=np.sqrt(v@v+1e-16)
            return self.inverse.evaluate(norm)/norm*v
        fd=np.column_stack([(field(h+np.eye(3)[i]*step)-field(h-np.eye(3)[i]*step))/(2*step) for i in range(3)])
        np.testing.assert_allclose(j,fd,rtol=1e-8,atol=1e-12)
        self.assertTrue(np.all(np.linalg.eigvalsh(j)>0))

    def test_saved_table_reproduces_native_inverse_and_vacuum_tail(self):
        data=copy.deepcopy(self.inverse.metadata)
        data['native_inverse_table']=dict(H_A_m=self.inverse.h.tolist(),B_T=self.inverse.b.tolist(),dB_dH=self.inverse.sl.tolist())
        curve=SavedSteelInverse(data)
        h=np.r_[0.,np.geomspace(1e-8,self.inverse.h[-1]*10,300)]
        np.testing.assert_allclose(curve.evaluate(h),self.inverse.evaluate(h),rtol=1e-13,atol=1e-14)
        np.testing.assert_allclose(curve.evaluate(h,1),self.inverse.evaluate(h,1),rtol=1e-13)
        data['original_law']['id']='SS400'
        with self.assertRaisesRegex(ValueError,'substitute'):
            SavedSteelInverse(data)

    def test_invalid_outside_closed_empty_points(self):
        with RfBiasReader(self.fixture) as reader:
            self.assertEqual(reader.evaluate(np.empty((0,3)))['B_T'].shape,(0,3))
            for points in ([[4000,0,0]],[[float('nan'),0,0]],[0,0,0]):
                with self.subTest(points=points),self.assertRaises(ValueError):reader.evaluate(points)
        with self.assertRaisesRegex(ValueError,'closed'):reader.evaluate([[500,500,500.]])


if __name__=='__main__':
    unittest.main()

