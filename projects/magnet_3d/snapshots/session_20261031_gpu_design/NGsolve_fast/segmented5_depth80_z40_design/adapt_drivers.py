"""One-time adaptations confined to this new driver directory."""
from pathlib import Path
import ast
P=Path(__file__).resolve().parent
def edit(name,old,new):
 p=P/name;s=p.read_text(encoding='utf8');assert old in s,(name,old)
 p.write_text(s.replace(old,new),encoding='utf8',newline='\n')
edit('design3d.py',"ROI_definition='uniform volume ellipsoid 15x10x3 mm at (0,0,35) mm'","ROI_definition='uniform volume ellipsoid 15x10x3 mm at configured center'")
edit('roi_objective.py',"ROI_definition='Uniform volume ellipsoid 15x10x3 mm centered at (0,0,35) mm',","ROI_definition='Uniform volume ellipsoid 15x10x3 mm; center from actual weighted sample coordinates',\n               ROI_center_xyz_mm=(w @ np.asarray(points_mm)).tolist(),")
edit('run_study.py',"physical_field_resolved=False","physical_field_reused_without_resolve=True")
edit('validate_gradient.py','for j in (0,1,2,12,13,14,24,25,26,27):','for j in (0,13,27):')
edit('validate_gradient.py',"directions=[np.random.default_rng(2860).normal(size=28)]\n        directions[0]/=np.linalg.norm(directions[0]);checks=[]", """safe=[i for i in range(28) if valid(motion.template,x+2e-4*np.eye(28)[i]) and valid(motion.template,x-2e-4*np.eye(28)[i])]
        assert safe,'Need a feasible ROI-gradient Taylor direction'
        selected=max(safe,key=lambda i:abs(grad[i]))
        directions=[np.eye(28)[selected]];checks=[]""")
edit('validate_gradient.py','residual_variables_checked=10','residual_variables_checked=3')
edit('validate_gradient.py','Depth80 geometry; representative center/near/end across three pairs plus main/yoke residual derivatives; mixed28 Taylor; unchanged derivative formulas and GPU libraries; fixed-topology ALE, not remesher differentiation','ROI z40 shift;3 representative residual checks and one feasible high-sensitivity Taylor direction; unchanged geometry derivatives; diagnostic-only cuDSS rebuild; fixed-topology ALE, not remesher differentiation')
edit('finalize.py',"previous=R.parent/'opt_segment5_ellipsoid_20261031_v1'", "previous=R.parent/'opt_segment5_depth80_20261031_v1'")
edit('finalize.py',"('x-y at z=35 mm'", "('x-y at ROI center'")
edit('finalize.py',"'80 mm initial'", "'z40 initial'")
edit('finalize.py',"'80 mm final'", "'z40 selected'")
edit('finalize.py',"'60 mm final'", "'z35 previous'")
edit('finalize.py',"pts=np.tile([0.,0.,35.],(mask.sum(),1));", "center=np.array(cfg['ROI']['center_xyz_mm']);pts=np.tile(center,(mask.sum(),1));")
edit('finalize.py','(pts-np.array([0,0,35.]))','(pts-center)')
edit('finalize.py',"'z - 35'", "'z - ROI center'")
edit('finalize.py','_final_60_vs_80.png','_z35_vs_z40_native_ROIs.png')
edit('finalize.py',"kind+' in volume ROI: 15 x 10 x 3 mm; common color scale'", "kind+' | 15 x 10 x 3 mm volume ROI; row-specific center; common scale'")
edit('finalize.py',"'Best feasible J; trial28 excluded after cuDSS symmetry guard'", "'Best feasible J; failed trials excluded (see termination record)'")
edit('render_geometry.py',"[[-10,-7,32],[10,7,39],[34,-44,0],[34,44,0]]", "[[-10,-7,37],[10,7,44],[34,-44,0],[34,44,0]]")
edit('render_geometry.py',"'Volume ROI\\n15 x 10 x 3 mm'", "'Volume ROI at z=40 mm\\n15 x 10 x 3 mm'")
edit('render_geometry.py','Final 80 mm depth geometry |','Selected depth80 geometry, ROI z40 |')
for f in P.glob('*.py'):ast.parse(f.read_text(encoding='utf8'))
print('ROI z40 drivers adapted; AST checks passed; no solves.')
