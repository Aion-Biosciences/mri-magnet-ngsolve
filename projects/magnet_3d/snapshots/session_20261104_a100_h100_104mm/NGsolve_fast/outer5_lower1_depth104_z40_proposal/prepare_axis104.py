import ast
from pathlib import Path
P=Path(__file__).resolve().parents[1];S=P/'artifacts/axis_z40_20261102_v1';O=P/'artifacts/axis_depth104_z40_a100_20261103_v1'
O.mkdir(exist_ok=False)
old='opt_outer2_lower1_depth62_z40_20261102_v1';new='opt_outer5_lower1_depth104_z40_a100_20261103_v1'
for name in ('evaluate_axis.py','axis_features.py','make_deliverables.py'):
 text=(S/name).read_text(encoding='utf8').replace(old,new)
 ast.parse(text);(O/name).write_text(text,encoding='utf8')
print('Prepared saved-field postprocessing only: '+str(O))
