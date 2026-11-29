"""Reference solver rejection contracts; FEM convergence lives in prepared runs."""
import json
from pathlib import Path
import tempfile
import unittest

from magnet_gui.rf_solver import RFState, solve_round_wire, solve_circular_loop, load_rf_state, _material


class RFReferenceContractTests(unittest.TestCase):
    def test_invalid_geometry_and_active_material_are_rejected_before_meshing(self):
        for kwargs in ({'radius_m':0},{'outer_radius_m':1e-5},{'frequency_hz':float('nan')},
                       {'mu_r_loss':-1},{'mu_r_real':0},{'order':True},{'sigma_S_m':-10}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                solve_round_wire(**kwargs)
        for kwargs in ({'radial_width_m':.003},{'outer_radius_m':.0002},{'order':0}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                solve_circular_loop(**kwargs)

    def test_conductive_magnetic_loss_cannot_double_count_effective_eddy_loss(self):
        for model in ('unspecified','effective'):
            with self.subTest(model=model),self.assertRaisesRegex(ValueError,'intrinsic'):
                solve_round_wire(mu_r_real=10,mu_r_loss=2,magnetic_loss_model=model)
        material=_material(dict(frequency_hz=1e6,conductivity_S_m=1e6,
                              mu_r_real=10,mu_r_loss=2,magnetic_loss_model='intrinsic'))
        self.assertEqual(material['mu_r'],10-2j)
        self.assertTrue(material['warnings'])

    def test_unverified_state_is_never_saved_as_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'state'
            with self.assertRaisesRegex(ValueError,'unverified'):
                RFState(None,None,{},dict(accepted=False)).save(target)
            self.assertFalse(target.exists())

    def test_unknown_native_contract_and_missing_manifest_are_rejected(self):
        for record in ({'format':'arbitrary'},dict(format='magnet-rf-native/1.1',
                      model_version='rf-complex-av/1.0',report={'accepted':True},files={})):
            with tempfile.TemporaryDirectory() as tmp,self.assertRaises(ValueError):
                (Path(tmp)/'metadata.json').write_text(json.dumps(record),encoding='utf-8')
                load_rf_state(tmp)

    def test_native_file_hash_is_verified_before_deserializing_mesh(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);(path/'mesh.native.json').write_bytes(b'not a mesh');(path/'solution.sol').write_bytes(b'not a field')
            record=dict(format='magnet-rf-native/1.1',model_version='rf-complex-av/1.0',
                report=dict(accepted=True,complex_dofs=100),
                config=dict(kind='round_wire',order=1,scale_m=.001,frequency_hz=1e6,
                    conductivity_S_m=5.8e7,voltage_rms_V=1,mu_r_real=1,mu_r_loss=0,magnetic_loss_model='unspecified'),
                files={name:dict(bytes=(path/name).stat().st_size,sha256='0'*64) for name in ('mesh.native.json','solution.sol')})
            (path/'metadata.json').write_text(json.dumps(record),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                load_rf_state(path)

    def test_sample_shape_contract_checks_before_field_access(self):
        for points in ([1,2,3],[[0,0,float('nan')]],[[0,0]]):
            with self.subTest(points=points),self.assertRaises(ValueError):
                RFState(None,None,{},{}).sample(points)
