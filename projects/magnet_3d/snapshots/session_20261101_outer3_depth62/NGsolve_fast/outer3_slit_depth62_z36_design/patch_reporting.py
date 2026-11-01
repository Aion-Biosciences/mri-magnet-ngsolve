"""Adapt reporting to the authorized slit model; do not alter solver sources."""
from pathlib import Path
D=Path(__file__).parent
p=D/'report_run.py';s=p.read_text()
s=s.replace("repair=read(R/'validation/symmetry_repair_scope.json')", "repair=read(R/'validation/slit_scope.json')")
s=s.replace('previous_v1_candidate_not_adopted=True,','previous_continuous_yoke_v1_candidate_invalid=True,previous_continuous_yoke_v2_candidate_not_used=True,')
s=s.replace('one continuous yoke;manufacturability not certified','localized1mm slits with continuous3mm bottom and central yoke;manufacturability not certified')
s=s.replace("'Iteration limit is not convergence; no global optimality/strict KKT certification'", "'SLSQP success,iteration limit,and numerical stop are distinguished in termination; no global optimality/strict KKT certification'")
p.write_text(s)
p=D/'complete_local.py';s=p.read_text()
s=s.replace('actual_96_magnets_and_connected_yoke=True','actual_96_magnets_and_connected_yoke=True,localized_slit_floor_z_mm=-9.,continuous_bottom_mm=3.')
s=s.replace('six outer magnets and one-piece triangulated yoke','six outer magnets and one-piece slitted yoke')
p.write_text(s)
print('Slit result reporting prepared; no final report generated yet.')
