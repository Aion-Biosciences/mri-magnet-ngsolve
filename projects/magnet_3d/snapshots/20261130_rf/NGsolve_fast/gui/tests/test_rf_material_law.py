"""Material-domain, passive sign and loss-accounting checks; no FEM solves."""
import copy
import itertools
import math
import unittest

import numpy as np

from magnet_gui.rf_material_law import evaluate_material, loss_density, MU0, EPSILON0
from magnet_gui.rf_materials import default_materials


def material():
    m = copy.deepcopy(default_materials()['Cu'])
    m.update(status='documented', source='Synthetic passive test coefficients',
             frequency_hz=1000., bias_A_m=0., temperature_K=298.15,
             conductivity_S_m=2., mu_r_real=3., mu_r_loss=.4,
             epsilon_r=5., loss_tangent=.1)
    return m


class RfMaterialLawTests(unittest.TestCase):
    def test_rms_phasor_sign_and_power_are_passive_and_peak_has_half_power(self):
        m = evaluate_material(material(), 1000., required=('conductivity_S_m','mu_r_real','mu_r_loss','epsilon_r','loss_tangent'),
                              magnetic_loss_model='intrinsic', dielectric_loss_model='polarization_only')
        self.assertEqual(m['mu_r'], 3.-.4j)
        self.assertEqual(m['epsilon_r_complex'], 5.-.5j)
        E, H = np.array([1+1j, 2, 0]), np.array([2j, 0, 3])
        rms, peak = loss_density(m, E, H), loss_density(m, E, H, phasor='peak')
        self.assertAlmostEqual(rms['ohmic_W_m3'], 12.)
        self.assertAlmostEqual(rms['magnetic_W_m3'], 2*math.pi*1000*MU0*.4*13)
        self.assertAlmostEqual(rms['dielectric_W_m3'], 2*math.pi*1000*EPSILON0*5*.1*6)
        self.assertAlmostEqual(rms['total_W_m3'], 2*peak['total_W_m3'])

    def test_eddy_and_conduction_double_counting_is_rejected(self):
        for provenance in ('unspecified','effective'):
            with self.subTest(provenance=provenance), self.assertRaisesRegex(ValueError,'double counting'):
                evaluate_material(material(),1000.,magnetic_loss_model=provenance)
        m = material(); m['mu_r_loss']=0.
        with self.assertRaisesRegex(ValueError,'double counting'):
            evaluate_material(m,1000.,required=('conductivity_S_m','epsilon_r','loss_tangent'), dielectric_loss_model='effective')
        m['conductivity_S_m']=0.
        evaluated=evaluate_material(m,1000.,required=('conductivity_S_m','epsilon_r','loss_tangent'), dielectric_loss_model='effective')
        self.assertEqual(evaluated['epsilon_r_complex'],5.-.5j)

    def test_unset_assumed_active_or_nonfinite_data_never_enter_solver(self):
        m=material()
        for key,value in [('mu_r_loss',-.1),('conductivity_S_m',float('nan')),('status','unknown'),('mu_r_real',None),('source',''),('samples',[None])]:
            bad=copy.deepcopy(m);bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                evaluate_material(bad,1000.,magnetic_loss_model='intrinsic')
        with self.assertRaisesRegex(ValueError,'explicit acceptance'):
            evaluate_material(default_materials()['Cu'],1000.)
        cu=evaluate_material(default_materials()['Cu'],1000.,allow_assumed=True)
        self.assertEqual(cu['mu_r'],1.)
        self.assertTrue(cu['warnings'])
        self.assertFalse(cu['measured_validation'])

    def test_bias_frequency_temperature_trilinear_interpolation_matches_affine_data(self):
        m=material();m.update(interpolation='linear',samples=[])
        for f,h,t in itertools.product((1000.,3000.),(0.,100.),(290.,310.)):
            m['samples'].append(dict(frequency_hz=f,bias_A_m=h,temperature_K=t,
                conductivity_S_m=1e5+2*f+3*h+4*t,mu_r_real=2+.001*f+.01*h+.02*t,mu_r_loss=.2))
        original=copy.deepcopy(m)
        result=evaluate_material(m,1500.,bias_A_m=40.,temperature_K=298.,magnetic_loss_model='intrinsic')
        self.assertAlmostEqual(result['conductivity_S_m'],1e5+2*1500+3*40+4*298)
        self.assertAlmostEqual(result['mu_r_real'],2+.001*1500+.01*40+.02*298)
        self.assertEqual(m,original)
        with self.assertRaisesRegex(ValueError,'outside material support'):
            evaluate_material(m,4000.,bias_A_m=40.,temperature_K=298.,magnetic_loss_model='intrinsic')
        m['extrapolation']='hold'
        held=evaluate_material(m,4000.,bias_A_m=40.,temperature_K=298.,magnetic_loss_model='intrinsic')
        self.assertTrue(any('hold policy' in x for x in held['warnings']))
        self.assertAlmostEqual(held['mu_r_real'],2+.001*3000+.01*40+.02*298)

    def test_log_frequency_and_exact_sample_policy(self):
        m=material();m.update(interpolation='log_frequency',mu_r_loss=0.,samples=[
            dict(frequency_hz=f,bias_A_m=0.,temperature_K=298.15,conductivity_S_m=value,mu_r_real=1.,mu_r_loss=0.)
            for f,value in ((100.,2.),(10000.,6.))])
        self.assertAlmostEqual(evaluate_material(m,1000.)['conductivity_S_m'],4.)
        m['interpolation']='none'
        self.assertEqual(evaluate_material(m,100.)['conductivity_S_m'],2.)
        with self.assertRaisesRegex(ValueError,'exact material sample'):
            evaluate_material(m,1000.)

    def test_partial_grid_and_singleton_axis_cannot_be_extrapolated_silently(self):
        m=material();m.update(interpolation='linear',samples=[
            dict(frequency_hz=f,bias_A_m=h,temperature_K=298.15,conductivity_S_m=1.,mu_r_real=2.,mu_r_loss=0.)
            for f,h in ((100.,0.),(1000.,0.),(100.,100.))])
        with self.assertRaisesRegex(ValueError,'incomplete'):
            evaluate_material(m,500.,bias_A_m=50.)
        m['samples'].append(dict(frequency_hz=1000.,bias_A_m=100.,temperature_K=298.15,conductivity_S_m=1.,mu_r_real=2.,mu_r_loss=0.))
        with self.assertRaisesRegex(ValueError,'temperature_K outside'):
            evaluate_material(m,500.,bias_A_m=50.,temperature_K=299.)

    def test_static_or_tensor_inputs_cannot_be_called_incremental_scalar_rf(self):
        m=material();m['mu_tensor']=np.eye(3).tolist()
        with self.assertRaisesRegex(ValueError,'Anisotropic'):
            evaluate_material(m,1000.)
        m=material();m['frequency_hz']=None
        with self.assertRaisesRegex(ValueError,'unspecified frequency'):
            evaluate_material(m,1000.,magnetic_loss_model='intrinsic')


if __name__=='__main__':
    unittest.main()
