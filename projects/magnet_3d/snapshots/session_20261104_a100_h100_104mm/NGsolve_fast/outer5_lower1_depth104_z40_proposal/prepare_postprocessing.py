import ast
from pathlib import Path
P=Path(__file__).resolve().parents[1];S=P/'outer2_lower1_depth62_z40_design';D=P/'outer5_lower1_depth104_z40_a100_design'
old='opt_outer2_lower1_depth62_z40_20261102_v1';new='opt_outer5_lower1_depth104_z40_a100_20261103_v1'
for name in ('export_surface.py','render_geometry.py','render_slit_detail.py','render_lower_row.py'):
 v=(S/name).read_text(encoding='utf8').replace(old,new)
 if name=='render_geometry.py':
  v=v.replace('len(solids)==97','len(solids)==101').replace('L=11.2','L=19.6').replace('96 magnets','100 magnets').replace('2 angle variables','3 angle variables').replace('Outer: 3 x 20 mm; 2 x 1 mm gaps','Outer: 5 x 20 mm; 4 x 1 mm gaps').replace('62 mm total','104 mm total').replace('11.2 mm','19.6 mm').replace('29 angles','30 angles')
 if name=='render_slit_detail.py':
  v=v.replace('HALF=31.','HALF=52.').replace("for y in (-13,-8)","for y in (-34,-29)").replace('[[40,-10.5,-7.2]]','[[40,-31.5,-7.2]]')
  v=v.replace("[(-11,-10,0),(10,11,1)]","[(-32,-31,0),(-11,-10,1)]")
 for marker in ('29 variables','29-variable'):v=v.replace(marker,marker.replace('29','30'))
 ast.parse(v);(D/name).write_text(v,encoding='utf8')
print('Prepared geometry postprocessing only; no new solve')
