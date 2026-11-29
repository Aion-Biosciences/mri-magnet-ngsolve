from pathlib import Path
import shutil, json, hashlib
P=Path(__file__).resolve().parents[1]
R=P/'runs/opt_cylinder16_depth62_roi40_20261105_v1'
O=P/'artifacts/cylinder16_optimized_report_20261105_v1'
assert not O.exists(), 'Use a new report folder; preserve all previous artifacts'
assert json.loads((R/'completion.json').read_text())['complete']
for d in ('figures','output/pdf','tmp/pdfs','sources'):(O/d).mkdir(parents=True,exist_ok=True)
old=P/'artifacts/cylinder16_initial_uniformity_axis_20261105_v1'
src=(old/'evaluate_saved_fields.py').read_text(encoding='utf-8')
src=src.replace('converged INITIAL p4/p5 fields','converged FINAL p4/p5 fields')
src=src.replace("runs/validate_cylinder16_depth62_roi40_20261105_v1","runs/opt_cylinder16_depth62_roi40_20261105_v1")
src=src.replace("completion['optimization_iterations'] == 0","completion['selected'] == 'eval_0030'")
src=src.replace('initial_gpu_p4','final_cold').replace('independent_gpu_p5','final_p5')
src=src.replace("status='INITIAL_DESIGN_NOT_OPTIMIZED'","status='OPTIMIZED_SLSQP_LOCAL_CONVERGENCE'")
src=src.replace("initial_angles_deg=[180.]*5,initial_strengths=[1.]*5,ROI=cfg['ROI']","final_angles_deg=np.rad2deg(cfg['angle_rad']).tolist(),final_strengths=cfg['strengths'],ROI=cfg['ROI']")
needle="        if tag=='p5':\n            grids={}"
assert needle in src
src=src.replace(needle,"""        if tag=='p5':
            gx=np.linspace(-60,60,601);gz=np.linspace(-15,70,426);xx,zz=np.meshgrid(gx,gz)
            mm=mesh(xx.ravel()*.001,np.zeros(xx.size),zz.ravel()*.001)
            gb=np.asarray(Bcf(mm)).reshape(*xx.shape,3)
            assert np.isfinite(gb).all()
            np.savez_compressed(OUT/'full_field_p5.npz',x_mm=gx,z_mm=gz,B_T=gb)
            grids={} """)
(O/'evaluate_saved_fields.py').write_text(src,encoding='utf-8')
shutil.copy2(R/'linux_python.sh',O/'linux_python.sh')
for name in ('p5_axis_samples.npz','evaluation.json'):
    shutil.copy2(old/name,O/'sources'/('initial_'+name))
for name in ('FINAL_SUMMARY.json','angles_strengths.csv','iterations.csv','magnetization_vectors.csv','REPORT_ja.md'):
    shutil.copy2(R/'output'/name,O/'sources'/name)
shutil.copy2(R/'results/final_p5/case3d.json',O/'sources/case3d.json')
renderer=(P/'runs/validate_cylinder16_depth62_roi40_20261105_v1/code/render_geometry.py').read_text(encoding='utf-8')
body=renderer[renderer.index('def cap_triangles'):renderer.index('fig,axs=')]
body=body.replace("color=np.array(to_rgb(colors[kind]));screen=project(verts)","color=np.array(to_rgb('#c0c6cd' if cfg['magnets'].get(s['name'],{}).get('strength',1)<1e-8 else colors[kind]));screen=project(verts)")
header="""from pathlib import Path
import json,numpy as np
from matplotlib.colors import to_rgb
O=Path(__file__).resolve().parent
cfg=json.loads((O/'sources/case3d.json').read_text(encoding='utf-8'));solids=cfg['layout']['solids'];D=62.;HALF=31.;Z=40.
colors={'steel':'#8799b0','outer':'#d66762','large':'#e2a555','small':'#409c8e','ROI':'#5599da'}
"""
(O/'geometry_renderer.py').write_text(header+body,encoding='utf-8')
print(O)
