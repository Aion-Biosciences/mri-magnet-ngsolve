import json
import numpy as np
import pytest
import axisym as a
from study_d100 import H,R,T,BOX,CASE,ROOT

def test_h_only_change_in_saved_conditions():
    before=json.loads((a.BASE/'fixtures/previous_H30_summary.json').read_text())['conditions']
    after=json.loads((ROOT/'conditions.json').read_text())
    assert H==25 and before['H_mm']==30 and after['H_mm']==25
    for key in ['diameter_mm','magnet_z_mm','magnet_thickness_mm','pole_back_z_mm','initial_pole_thickness_mm','ROI_D_mm','ROI_T_mm','parameter_count','render_vertices','actual_face_segments','initial_p_mm','coefficient_box_mm','physical_min_thickness_mm','zero_or_negative_thickness','center_field_lower_bound','slope_magnitude_penalty','slope_upper_bound_T_m','objective','sampling_n','near_air_radius_m','finite_air_L_m','Kelvin_equivalence_claim','materials']:
        assert after[key]==before[key],key
    assert R==50 and T==8 and BOX==4.5

@pytest.mark.parametrize('n',[24,96,192])
def test_h25_sampling_is_exact_translation_with_unchanged_weights(n):
    before=np.genfromtxt(a.BASE/'fixtures/previous_H30_flat'/f'femm_{n}.csv',names=True,delimiter=',')
    after=np.genfromtxt(a.BASE/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',')
    for key in ['r_mm','weight_mm3','Br_T','Bz_T']:np.testing.assert_array_equal(before[key],after[key])
    np.testing.assert_allclose(after['z_mm'],before['z_mm']-5,rtol=0,atol=8e-15)
    assert abs(np.average(after['z_mm'],weights=after['weight_mm3'])-25)<1e-12
