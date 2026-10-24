"""Classify saved central-line samples; no additional field evaluations."""
from pathlib import Path
import json
import numpy as np
R=Path(__file__).resolve().parents[1]

def main():
    path=R/'results/initial_diagnosis.json';d=json.loads(path.read_text())
    trial=json.loads((R/'config/trial.json').read_text());tol=np.array(trial['provisional_physical_gradient_tolerance_T_per_mm'])
    for row in d['branch_candidates']:
        row['native_h025_within_physical_tolerance']=bool(np.all(abs(np.array(row['native_gradient_h025_T_per_mm']))<=tol))
        row['root_scope']='Recovered vertical derivative root, not automatically a native FEM stationary point.'
    a=np.genfromtxt(R/'results/geometry_only_central_line.csv',names=True,delimiter=',')
    roots=[]
    for i in np.flatnonzero(a['gz_native_T_per_mm'][:-1]*a['gz_native_T_per_mm'][1:]<0):
        v0,v1=a['gz_native_T_per_mm'][i:i+2];t=-v0/(v1-v0)
        roots.append(dict(z_mm=float(a['z_mm'][i]+t*(a['z_mm'][i+1]-a['z_mm'][i])),kind='vertical_maximum' if v0>0 else 'vertical_minimum_or_low_field_cusp',B_interpolated_mT=float((a['B_native_T'][i]*(1-t)+a['B_native_T'][i+1]*t)*1000),bracket_mm=[float(a['z_mm'][i]),float(a['z_mm'][i+1])]))
    d['native_line_sign_change_candidates']=roots
    d['native_line_sampling_note']='Saved grid dz=0.025 mm; native central difference half-width=0.025 mm. Root locations here use linear interpolation and are diagnostic estimates, not independently refined point certifications. Only the selected high branch is used for optimization.'
    d['selected_root_native_gradient_passed']=bool(np.all(abs(np.array(d['initial']['native_gradient_h025_T_per_mm']))<=tol))
    path.write_text(json.dumps(d,indent=2),encoding='utf-8')
    print(json.dumps(dict(native_sign_changes=roots,selected_initial_z_mm=d['initial']['z_mm'],selected_native_gradient_passed=d['selected_root_native_gradient_passed'])))

if __name__=='__main__':main()
