"""Independent limits, passivity and loss contracts for RF local reductions."""
import math
import unittest
import numpy as np
from magnet_gui.rf_coatings import layered_surface_response, volume_slab_reference
from magnet_gui.rf_litz import litz_constitutive, strand_centers, solve_transposition_circuit
from magnet_gui.rf_capacitance import reduce_capacitance_matrix


class RFLocalModels(unittest.TestCase):
    cu = dict(conductivity_S_m=58e6,mu_r_real=1.,mu_r_loss=0.,material_id='Cu')
    steel = dict(conductivity_S_m=6e6,mu_r_real=20.,mu_r_loss=3.,material_id='SS400')

    def test_identical_layers_reduce_to_homogeneous_halfspace(self):
        direct = layered_surface_response(1e6,[],self.cu)
        for thickness in (1e-12,35e-6,.1):
            result = layered_surface_response(1e6,[dict(self.cu,thickness_m=thickness)],self.cu)
            self.assertAlmostEqual(result['surface_impedance_ohm'].real,direct['surface_impedance_ohm'].real,14)
            self.assertAlmostEqual(sum(row['power_fraction'] for row in result['layers']),1.,12)

    def test_multilayer_transfer_matches_independent_volume_discretization(self):
        ni = dict(conductivity_S_m=14e6,mu_r_real=10.,mu_r_loss=2.,thickness_m=10e-6)
        layers = [dict(self.cu,thickness_m=35e-6),ni]
        surface = layered_surface_response(1e6,layers,self.steel)
        errors = []
        for cells in (8,24):
            volume = volume_slab_reference(1e6,layers,self.steel,elements_per_skin_depth=cells)
            errors.append(abs(volume['surface_impedance_ohm']/surface['surface_impedance_ohm']-1))
            self.assertLess(volume['power_balance_relative'],1e-10)
            self.assertLess(volume['relative_residual'],1e-10)
        self.assertLess(errors[1],errors[0]/2)
        self.assertLess(errors[1],2e-4)

    def test_unknown_and_active_materials_are_rejected(self):
        for material in (dict(self.cu,mu_r_loss=-1),dict(self.cu,conductivity_S_m=None)):
            with self.assertRaises((ValueError,TypeError)):
                layered_surface_response(1e6,[],material)

    def test_litz_dc_and_low_frequency_proximity_limits(self):
        f=10.;a=20e-6;n=60;sigma=58e6
        result=litz_constitutive(f)
        self.assertAlmostEqual(result['longitudinal_impedance_ohm_m'].real,1/(math.pi*a*a*sigma*n),places=9)
        expected=sigma*(2*math.pi*f)**2*math.pi*a**4/4
        self.assertAlmostEqual(result['isolated_strand_proximity_W_m_T2']/expected,1.,places=5)
        self.assertFalse(result['optimization_eligible'])

    def test_litz_passivity_and_unphysical_packing(self):
        for frequency in (1e3,1e6,1e8):
            result=litz_constitutive(frequency)
            self.assertGreater(result['sigma_parallel_complex_S_m'].real,0)
            self.assertLessEqual(result['transverse_relative_mu'].imag,0)
            self.assertGreaterEqual(result['independent_strands_proximity_W_m_T2'],0)
        with self.assertRaises(ValueError):
            litz_constitutive(1e6,strands=100,bundle_diameter_m=.0002)
        centers=strand_centers(100,46e-6)
        distances=np.linalg.norm(centers[:,None,:]-centers[None,:,:],axis=2)+np.eye(100)
        self.assertGreaterEqual(distances.min(),46e-6*(1-1e-12))

    def test_actual_net_voltage_changes_capacitance_and_dielectric_loss(self):
        # Two overlapping conductors: equal voltage has no plate energy;
        # differential 1 V has C0, quadrature excitation has 2*C0.
        c=1e-12*np.array([[1.,-1.],[-1.,1.]])
        self.assertEqual(reduce_capacitance_matrix(c,[1,1])['capacitance_F'],0)
        self.assertAlmostEqual(reduce_capacitance_matrix(c,[1,0])['capacitance_F']/1e-12,1)
        self.assertAlmostEqual(reduce_capacitance_matrix(c,[1,1j])['capacitance_F']/1e-12,2)
        with self.assertRaises(ValueError):
            reduce_capacitance_matrix(-c,[1,0])

    def test_explicit_strand_exchange_changes_current_sharing(self):
        z=np.diag([1.+1j,2.+1j])
        straight=solve_transposition_circuit([dict(impedance_ohm_m=z,length_m=1.)])
        exchanged=solve_transposition_circuit([dict(impedance_ohm_m=z,length_m=.5),
                    dict(impedance_ohm_m=z,length_m=.5,permutation=[1,0])])
        self.assertGreater(abs(straight['strand_current_rms_A'][0]-.5),.1)
        self.assertLess(np.max(abs(exchanged['strand_current_rms_A']-.5)),1e-14)
        self.assertAlmostEqual(exchanged['loss_W'],.75)
        self.assertLess(exchanged['power_balance_relative'],1e-14)
        disconnected=solve_transposition_circuit([dict(impedance_ohm_m=z,length_m=1.)],connected_strands=[True,False])
        self.assertEqual(disconnected['strand_current_rms_A'][1],0)
        self.assertAlmostEqual(disconnected['loss_W'],1.)


if __name__=='__main__':
    unittest.main()
