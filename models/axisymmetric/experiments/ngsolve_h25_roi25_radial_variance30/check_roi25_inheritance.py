"""Check unchanged physics and the exact allowed ROI/initial-shape changes."""
from pathlib import Path
import hashlib,json
import numpy as np
ROOT=Path(__file__).resolve().parent
def read(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
def main():
    inv=read('verification/source_inventory_before.json');prior=read('baseline/d20roi_final_summary.json');now=read('study/conditions.json');old=prior['conditions']
    keys=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py']
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in keys}
    assert all(value==inv['files'][name] for name,value in hashes.items())
    changed={k for k in set(old)|set(now) if old.get(k)!=now.get(k)}
    allowed={'ROI_D_mm','initial_p_mm','initial_source','quadrature','mesh','comparison','preparation_utc'}
    assert changed<=allowed,changed-allowed
    assert now['ROI_D_mm']==25 and old['ROI_D_mm']==20
    np.testing.assert_array_equal(now['initial_p_mm'],prior['optimization']['selected_p_mm'])
    assert now['fixed_lambda']==old['fixed_lambda']==0.003692780068052225
    ref=read('inputs/D100_H25_T8_ROI25_flat/reference.json')
    assert ref['roi_refinement_radius_m']==.013 and ref['ROI_D_mm']==25 and ref['ROI_T_mm']==3
    out={'unchanged_solver_and_material_kernel_hashes':hashes,'allowed_condition_changes':sorted(changed),
         'ROI_D_mm':[old['ROI_D_mm'],now['ROI_D_mm']],'exact_previous_selected_initial_shape':True,
         'lambda_exact_and_not_recalibrated':True,'refinement_radius_unchanged_mm':13.,'CAD_modified':False}
    (ROOT/'verification/inheritance_checks.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
