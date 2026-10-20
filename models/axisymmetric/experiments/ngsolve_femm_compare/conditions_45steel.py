import json,platform,hashlib
from pathlib import Path
import numpy as np
import scipy,ngsolve
import axisym as a
from shape_adjoint import face_map
from study_45steel import ROOT
from optimization_run import write_json

u,M=face_map();_,mur,hc=a.material_data(a.BASE/'inputs/D80_H25_flat/initial_model.fem')
write_json(ROOT/'conditions.json',{
 'geometry_mm':{'diameter':80,'magnet_thickness':10,'magnet_z':[-15,-5],'fixed_pole_back_z':-5,'initial_flat_pole_thickness':5,'outer_front_reference_z':0,'ROI_center_z':25,'ROI_equatorial_diameter':10,'ROI_axial_thickness':3,'axisymmetric':True},
 'N40':{'recoil_mur':mur,'Hc_A_m':hc,'Br_T':a.MU0*mur*hc,'magnetization_direction':'+z','source':'Unchanged imported FEMM N40 values'},
 'sampling':{'n':[24,96,192],'r_mm':'5*sqrt((1-t^2)*q)','z_mm':'25+1.5*t','weight_mm3':'pi*25*1.5*(1-t^2)*w_t*w_q, t in [-1,1], q in [0,1], Gauss-Legendre','normalized_volume_weights':True,'fixed_physical_ROI':True,'center_evaluated_separately':True},
 'objective':'J = 1e8 * weighted_mean((|B|-a-g*(z-H))^2) / |B(0,H)|^2; RMS_ppm=100*sqrt(J). Weighted least-squares intercept and height slope are fitted anew per candidate.',
 'constraints':{'gradient_T_m_max':1e-10,'gradient_magnitude_penalty':False,'physical_thickness_min_mm':0,'positive_center_B_floor':None,'center_normalization_requires_finite_and_nonzero':True,'zero_thickness':'Any zero or roundoff-ambiguous or negative thickness evaluation causes fatal whole-run failure. No clipping or penalty continuation.'},
 'parameterization':{'coefficients':10,'rendered_vertices':49,'actual_front_segments':48,'r_mm':40*u,'face_matrix':M,'fixed_outer_end_z':0,'coefficient_unit':'mm'},
 'search':{'initial_shape':'Previously saved D80/H25 six-step candidate, not a changed H17 geometry','coefficient_box_mm':[-3,3],'physical_thickness_bound_changed':False,'primary_maxiter':60,'confirmation_maxiter':10,'ftol':1e-9,'mesh_quality_min_det':.2,'global_optimum_claim':False},
 'boundary':{'method':'Finite rectangular air domain with u=0 on outer boundary','L_m':[3.84,7.68],'Kelvin_equivalence_claim':False},
 'software':{'Python':platform.python_version(),'NGSolve':ngsolve.__version__,'numpy':np.__version__,'scipy':scipy.__version__,'NGSolve_threads':1,'environment':str(a.BASE/'.venv'),'new_installation_in_this_phase':False},
 'next_validation':'A 45# FEMM cross-check must first match the same constitutive curve. Direct insertion of the 2024 points into natural cubic H(B) causes a negative tangent and may trigger FEMM automatic smoothing; do not silently treat that as the same model.',
 'CAD_changes':False,'FEMM_ClassE_environment_or_process_changes':False,'new_Library_uploads':False
})
old=a.BASE/'implementation_backups/zero_stop_20261019_121640/before_sha256.json'
if old.exists():
    write_json(ROOT/'legacy_artifact_preservation_reference.json',{'previous_hash_manifest':str(old),'contents':json.loads(old.read_text())})
print('CONDITIONS SAVED',flush=True)
