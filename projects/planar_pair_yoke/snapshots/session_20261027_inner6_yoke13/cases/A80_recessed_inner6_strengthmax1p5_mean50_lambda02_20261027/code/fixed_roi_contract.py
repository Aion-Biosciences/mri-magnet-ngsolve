"""Pure first-stage contract: fixed ROI; no stationary-point constraints."""
import json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
STRENGTH_MAX=float(json.loads((ROOT/'config/optimization.json').read_text())['strength_bounds'][1])

def require_resolved_roi(case):
    center=case['ROI']['center_mm']
    if len(center)!=2 or center[1] is None or not case['execution'].get('ROI_height_confirmed',False):
        raise RuntimeError('ROI coordinate is pending; no FEM/optimizer execution')
    if not all(np.isfinite(center)) or center[0]!=0:raise ValueError('Finite confirmed fixed center x=0 required')
    if case['ROI']['shape']!='ellipse' or case['ROI']['width_mm']!=15 or case['ROI']['thickness_mm']!=3:
        raise ValueError('Confirmed 15 by 3 mm ellipse required')
    if case['ROI']['remove_linear_trend'] and case['ROI'].get('objective_type')!='affine_residual_plus_weighted_slope':raise ValueError('Detrending is prohibited')
    return tuple(center)

def source_disk_values_and_jacobian(q):
    q=np.asarray(q,dtype=float)
    if q.shape!=(6,) or not np.all(np.isfinite(q)):raise ValueError('6 finite reduced source components required')
    value=STRENGTH_MAX**2-q[:3]**2-q[3:]**2
    jac=np.zeros((3,6));idx=np.arange(3)
    jac[idx,idx]=-2*q[:3];jac[idx,3+idx]=-2*q[3:]
    return value,jac

def geometry_coordinate_options():
    case=json.loads((ROOT/'config/case.json').read_text()); z=case['ROI']['center_mm'][1]
    top=max(v[1] for v in case['geometry_mm']['inner_centers_xz_mm'])+case['geometry_mm']['inner_size']/2
    return {'absolute_model_z':z,'above_magnet_top':z-top}
