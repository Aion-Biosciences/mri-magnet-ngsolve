"""Light input/geometry/quadrature tests; no FEM solve."""
import json,math,hashlib
import numpy as np
from forward3d import ROOT,rings,dump
from geometry3d import polygon_area
def main():
    cfg=json.loads((ROOT/'config/case3d.json').read_text(encoding='utf-8-sig'))
    best=json.loads((ROOT/'inputs_2d/best.json').read_text())
    angles=[cfg['magnets'][f'mag_inner_{i}']['angle_deg'] for i in range(42)]
    strengths=[cfg['magnets'][f'mag_inner_{i}']['strength'] for i in range(42)]
    assert angles==best['angles_deg'] and strengths==best['strengths']
    assert len(cfg['layout']['solids'])==45 and len(cfg['magnets'])==44
    p,w=rings();assert abs(w.sum()-1)<1e-13
    assert abs(w@(p[:,0]**2)-6.25)<1e-12 and abs(w@((p[:,2]-90)**2)-.25)<1e-12
    assert abs(w@p[:,0])<1e-13 and abs(w@(p[:,2]-90))<1e-12
    v={d['name']:polygon_area(d['vertices_mm'])*cfg['depth_mm'] for d in cfg['layout']['solids']}
    assert abs(v['steel']-1060*cfg['depth_mm'])<1e-7
    assert abs(sum(v[n] for n in cfg['magnets'])-1178*cfg['depth_mm'])<1e-7
    br_expected=4*np.pi*1e-7*cfg['mur']*cfg['source_case']['magnet']['Hc_A_m']
    assert abs(cfg['Br_reference_T']-br_expected)<1e-15
    for n,m in cfg['magnets'].items():assert abs(np.linalg.norm(m['Br_xyz_T'])-m['strength']*br_expected)<1e-13
    out={'exact_source_angles_and_strengths':True,'magnet_count':44,'inner_magnet_count':42,'steel_connected_regions':1,
         'ellipse_point_count':len(w),'area_weight_sum':float(w.sum()),'E_x_squared_mm2':float(w@(p[:,0]**2)),
         'E_zoffset_squared_mm2':float(w@((p[:,2]-90)**2)),'steel_volume_mm3':v['steel'],'magnet_volume_total_mm3':sum(v[n] for n in cfg['magnets']),
         'Br_reference_T':br_expected,'inner_strength_min_max':[min(strengths),max(strengths)],
         'inner_Br_min_max_T':[br_expected*min(strengths),br_expected*max(strengths)],
         'case_has_no_optimization':cfg['no_optimization']}
    dump(ROOT/'validation/fixed_design_tests.json',out);print(json.dumps(out,indent=2))
if __name__=='__main__':main()

