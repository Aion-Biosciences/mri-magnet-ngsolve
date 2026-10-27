"""Pure first-stage contract: fixed ROI; no stationary-point constraints."""
import json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]

def require_resolved_roi(case):
    center=case['ROI']['center_mm']
    if len(center)!=2 or center[1] is None or not case['execution'].get('ROI_height_confirmed',False):
        raise RuntimeError('ROI coordinate is pending: absolute z44 or magnet-top+44=z71; no FEM/optimizer execution')
    if not all(np.isfinite(center)) or center[0]!=0:raise ValueError('Finite confirmed fixed center x=0 required')
    if case['ROI']['shape']!='ellipse' or case['ROI']['width_mm']!=10 or case['ROI']['thickness_mm']!=2:
        raise ValueError('Inherited 10 by 2 mm ellipse required')
    if case['ROI']['remove_linear_trend']:raise ValueError('Detrending is prohibited')
    return tuple(center)

def source_disk_values_and_jacobian(q):
    q=np.asarray(q,dtype=float)
    if q.shape!=(42,) or not np.all(np.isfinite(q)):raise ValueError('42 finite reduced source components required')
    value=9-q[:21]**2-q[21:]**2
    jac=np.zeros((21,42));idx=np.arange(21)
    jac[idx,idx]=-2*q[:21];jac[idx,21+idx]=-2*q[21:]
    return value,jac

def geometry_coordinate_options():
    return {'absolute_model_z':44.,'above_magnet_top':27.+44.}
